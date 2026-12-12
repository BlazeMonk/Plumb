"""FastAPI app over ``PlumbService`` — the HTTP control plane (docs/06 §4 P3).

REST endpoints map one-to-one onto service operations; CLI and API are thin shells over the
same ``PlumbService`` (DRY, docs/06 §4 P3). The generic task operations are:

    POST /tasks                 -> start     (body: contract — scope, goal, read roots)
    POST /tasks/{id}/run        -> run       (drive to convergence autonomously)
    GET  /tasks/{id}            -> status
    GET  /tasks/{id}/plan       -> plan      (runs one planning round; held pending approval)
    POST /tasks/{id}/approve    -> approve
    POST /tasks/{id}/reject     -> reject
    POST /tasks/{id}/stop       -> stop
    POST /tasks/{id}/notes      -> inject_note   (body: {"note": "..."})
    GET  /tasks/{id}/report     -> report

JSON responses wear one envelope (patterns.md): ``{"success", "data", "error"}`` — ``data`` is null on
error, ``error`` is null on success. An unknown task id raises ``TaskNotFound`` in the service and maps
to 404 here; a malformed body maps to 422. Source recipe routes add explicit execution authorization
and downloads of immutable report artifacts, served as attachments rather than JSON.

``create_app(service)`` takes the service as an argument so a test injects a controlled one (over a
``FakeExecutor``) and the HTTP code under test is identical to production. The module attribute ``app``
is built lazily (``__getattr__``) from the environment, so ``uvicorn plumb.api.app:app`` boots a real
service while merely importing this module for ``create_app`` never reads the environment.
"""

import json
import os
from contextlib import asynccontextmanager

from fastapi import FastAPI, Response
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, StrictBool

from plumb.api.responses import error as _err, success as _ok
from plumb.api.research_routes import add_research_routes
from plumb.api.workspace_routes import add_workspace_routes
from plumb.api.local_boundary import add_local_boundary
from plumb.api.conversation_routes import add_conversation_routes
from plumb.config import resolve_workspace
from plumb.executor.factory import configured_executor
from plumb.executor.base import ExecutorError
from plumb.adapters.knowledge_supply import KnowledgeSupply
from plumb.service import PlumbService, TaskNotFound
from plumb.service.facade import build_service
from plumb.service.source_reports import ArtifactNotFound
from plumb.persistence.repository import RevisionConflict
from plumb.persistence.message_submissions import MessageSubmissionConflict
from plumb.persistence.source_runtime import RuntimeBusy
from plumb.workflow.knowledge.service import PromotionError

# Env the real boot reads (shared convention with the CLI, docs/04 §9 G2).
PRODUCT_ENV = 'PLUMB_PRODUCT'
CORS_ORIGINS_ENV = 'PLUMB_CORS_ORIGINS'
DB_FILENAME = 'plumb.db'
EVIDENCE_DIRNAME = 'evidence'

# Where the web dev server runs by default (Vite). Override with $PLUMB_CORS_ORIGINS (comma-separated).
DEFAULT_CORS_ORIGINS = ('http://localhost:5173', 'http://127.0.0.1:5173')


class StartBody(BaseModel):
    """The task contract carries scope, goal and read roots; old budget fields are optional.

    Pydantic validates the body at the HTTP boundary (types coerced/rejected before the service runs),
    so a malformed contract is a 422 in the envelope, not a crash deep in ``start``.
    """

    scope: str
    goal: str
    rounds: int | None = None
    tokens: int | None = None
    wall_clock_s: float | None = None
    cost_usd: float | None = None
    read_roots: list[str] = []
    workflow: str = 'adaptive'


class NoteBody(BaseModel):
    """An operator note to append to the decisions trail (``POST /tasks/{id}/notes``)."""

    note: str


class ContinueBody(BaseModel):
    """Optional scheduling instruction when continuing a paused or blocked task."""

    model_config = ConfigDict(extra='forbid')
    enqueue: StrictBool = False


def create_app(service: PlumbService, *, background_worker: bool = False) -> FastAPI:
    """Wire the REST endpoints onto an injected service. The service is the only dependency."""
    @asynccontextmanager
    async def lifespan(_app):
        if background_worker:
            service.start_worker()
        try:
            yield
        finally:
            if background_worker:
                service.shutdown_worker()

    app = FastAPI(title='Plumb control plane', version='1.0.0', lifespan=lifespan)
    _add_cors(app)
    _add_error_handlers(app)
    _add_routes(app, service)
    add_research_routes(app, service)
    add_workspace_routes(app, service)
    add_conversation_routes(app, service)
    return app


def _add_routes(app: FastAPI, service: PlumbService) -> None:
    # Each route is a one-liner onto the service; the envelope + error mapping are handled around it.
    @app.post('/tasks')
    def start(body: StartBody):
        return _ok(service.start(**body.model_dump()))

    @app.post('/tasks/{task_id}/run')
    def run(task_id: str):
        return _ok(service.run(task_id))

    @app.get('/tasks/{task_id}')
    def status(task_id: str, response: Response):
        data = service.status(task_id)
        version = data.get('task_version') if isinstance(data, dict) else None
        if version is None:
            repo = getattr(getattr(service, '_store', None), '_repo', None)
            version_fn = getattr(repo, 'task_version', None)
            if callable(version_fn):
                try:
                    version = version_fn(task_id)
                except TypeError:
                    try:
                        version = version_fn()
                    except Exception:
                        version = None
                except Exception:
                    version = None
        if version is not None:
            response.headers['X-Plumb-Task-Version'] = str(version)
        return _ok(data)

    @app.get('/tasks/{task_id}/plan')
    @app.post('/tasks/{task_id}/plan')
    def plan(task_id: str):
        return _ok(service.plan(task_id))

    @app.post('/tasks/{task_id}/approve')
    def approve(task_id: str):
        return _ok(service.approve(task_id))

    @app.post('/tasks/{task_id}/reject')
    def reject(task_id: str):
        return _ok(service.reject(task_id))

    @app.post('/tasks/{task_id}/stop')
    def stop(task_id: str):
        return _ok(service.stop(task_id))

    @app.post('/tasks/{task_id}/pause')
    def pause(task_id: str):
        return _ok(service.pause(task_id, source='command_pause'))

    @app.post('/tasks/{task_id}/continue')
    def continue_task(task_id: str, body: ContinueBody | None = None):
        result = service.continue_task(task_id)
        if body and body.enqueue and result.get('status') == 'running':
            result = {**result, 'invocation': service.enqueue(task_id)}
        return _ok(result)

    @app.post('/tasks/{task_id}/notes')
    def notes(task_id: str, body: NoteBody):
        return _ok(service.inject_note(task_id, body.note))

    @app.get('/tasks/{task_id}/report')
    def report(task_id: str):
        return _ok(service.report(task_id))

    @app.get('/tasks/{task_id}/trace')
    def trace(task_id: str):
        return _ok(service.trace(task_id))

    @app.get('/tasks/{task_id}/agents')
    def agents(task_id: str):
        return _ok(service.agents(task_id))

    @app.get('/tasks/{task_id}/stream')
    def stream(task_id: str, cursor: str | None = None):
        # Live-digest poll: cursor carries the cursors dict echoed by a previous response.
        return _ok(service.stream(task_id, cursors=json.loads(cursor) if cursor else None))


def _add_error_handlers(app: FastAPI) -> None:
    # One envelope on every failure path too, so a client parses success and error identically.
    @app.exception_handler(TaskNotFound)
    @app.exception_handler(ArtifactNotFound)
    def _not_found(_request, exc: LookupError):
        return JSONResponse(status_code=404, content=_err(str(exc)))

    @app.exception_handler(RequestValidationError)
    def _bad_request(_request, exc: RequestValidationError):
        return JSONResponse(status_code=422, content=_err('Invalid request body.'))

    @app.exception_handler(ValueError)
    def _invalid_contract(_request, exc: ValueError):
        return JSONResponse(status_code=422, content=_err(str(exc)))

    @app.exception_handler(ExecutorError)
    def _execution_failed(_request, exc: ExecutorError):
        return JSONResponse(status_code=500, content=_err(str(exc)))

    @app.exception_handler(RevisionConflict)
    @app.exception_handler(MessageSubmissionConflict)
    @app.exception_handler(PromotionError)
    @app.exception_handler(RuntimeBusy)
    def _conflict(_request, exc: Exception):
        return JSONResponse(status_code=409, content=_err(str(exc)))


def _add_cors(app: FastAPI) -> None:
    raw = os.environ.get(CORS_ORIGINS_ENV)
    origins = [o.strip() for o in raw.split(',') if o.strip()] if raw else list(DEFAULT_CORS_ORIGINS)
    # CORS wraps boundary refusals too, so an allowed browser can read the actual rejection.
    add_local_boundary(app, origins)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=origins,
        allow_methods=['GET', 'POST'],
        allow_headers=['*'],
        expose_headers=['X-Plumb-Task-Version'],
    )


def _default_service() -> PlumbService:
    # Real boot: resolve the workspace + product from the environment, wire to the Codex executor.
    workspace = resolve_workspace()
    from plumb.runtime_boot import configure_runtime

    runtime_config, transport = configure_runtime(workspace)
    product_id = os.environ.get(PRODUCT_ENV)
    if not product_id:
        raise ValueError(f'Set ${PRODUCT_ENV}.')
    return build_service(
        db_path=workspace / DB_FILENAME,
        evidence_root=workspace / EVIDENCE_DIRNAME,
        executor=configured_executor(default=transport),
        product_id=product_id,
        mount=_workspace_mount(workspace),
        runtime_config=runtime_config,
    )


def _workspace_mount(workspace):
    return KnowledgeSupply(workspace)


def __getattr__(name: str):
    # Lazy module attribute: ``uvicorn plumb.api.app:app`` builds the real app on first access, while
    # ``from plumb.api import create_app`` (the test path) never touches the environment.
    if name == 'app':
        return create_app(_default_service(), background_worker=True)
    raise AttributeError(f'module {__name__!r} has no attribute {name!r}')
