"""HTTP control-plane for Plumb — a thin FastAPI shell over ``PlumbService`` (docs/06 §4 P3).

This is the one subpackage permitted to import FastAPI (an optional-dependency group, ``[api]``); the
core packages stay ``dependencies = []``. ``create_app(service)`` wires the REST endpoints onto the
shared service so the HTTP face and the CLI share identical control-plane behavior (DRY). The import of
``create_app`` is deferred to call time so merely importing the package name never requires FastAPI.
"""

__all__ = ['create_app']


def __getattr__(name: str):
    # Lazy: ``from plumb.api import create_app`` pulls FastAPI only when actually used, so the package
    # is importable (and discoverable) even in a core-only install without the [api] extra.
    if name == 'create_app':
        from plumb.api.app import create_app

        return create_app
    raise AttributeError(f'module {__name__!r} has no attribute {name!r}')
