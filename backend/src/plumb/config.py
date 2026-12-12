"""Boot-time configuration — the $PLUMB_WORKSPACE convention (docs/04 §9 G2).

The workspace root holds `kb/` and `products/` and is the one hard dependency of
`mount()`. We resolve it once at boot rather than re-reading the environment deep in
the call stack, so there is a single, explicit place where "where is the workspace?"
is answered (and a single place tests inject a different root).
"""

import os
from pathlib import Path

WORKSPACE_ENV = 'PLUMB_WORKSPACE'


class WorkspaceNotConfigured(RuntimeError):
    """$PLUMB_WORKSPACE is neither passed explicitly nor set in the environment."""


def resolve_workspace(explicit: str | os.PathLike[str] | None = None) -> Path:
    """Return the realpath of the workspace root.

    Precedence: an explicit argument wins; otherwise $PLUMB_WORKSPACE. This is a system
    boundary (reading the environment), so it is the one place we validate presence — if
    neither is given we fail loudly instead of guessing a path and mounting into it.
    """
    raw = explicit if explicit is not None else os.environ.get(WORKSPACE_ENV)
    if not raw:
        raise WorkspaceNotConfigured(
            f'Set ${WORKSPACE_ENV} or pass an explicit workspace root.'
        )
    return Path(raw).resolve()
