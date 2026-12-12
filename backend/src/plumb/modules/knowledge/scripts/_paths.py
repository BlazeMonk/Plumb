"""Identifier and path safety layer for the knowledge module.

Mirrors the three gates used by ``plumb.adapters.evidence``: validate the identifier,
never let a resolved path escape its root, and treat symlinks as content (never as a
boundary — see knowledge_base_design.md §2.5 "别把软链当边界").

Stdlib only. ``yaml`` is development item F13 (not authorized), ``pydantic`` is not
importable in the P0 environment, so nothing here may depend on either.
"""
from __future__ import annotations

import os
import re
import tomllib
from pathlib import Path

EXPERT_ID_PATTERN = re.compile(r'[a-z][a-z0-9_]{1,62}')
SAFE_IDENTIFIER = re.compile(r'[A-Za-z0-9][A-Za-z0-9_-]{0,100}')

MODULE_ROOT = Path(__file__).resolve().parents[1]
CONTENT_ROOT = MODULE_ROOT / 'content'
DEFAULTS_PATH = MODULE_ROOT / 'defaults.toml'


class KnowledgeError(RuntimeError):
    """Base class for every error this module raises (the only exported exception)."""


class KnowledgePathError(KnowledgeError, ValueError):
    """Raised for invalid identifiers or paths that escape their root."""


def validate_expert_id(value: str) -> str:
    if not isinstance(value, str) or not EXPERT_ID_PATTERN.fullmatch(value):
        raise KnowledgePathError(f'Invalid expert_id: {value!r}')
    return value


def validate_identifier(value: str, label: str) -> str:
    if not isinstance(value, str) or not SAFE_IDENTIFIER.fullmatch(value):
        raise KnowledgePathError(f'Invalid {label}: {value!r}')
    return value


def validate_product_id(value: str) -> str:
    return validate_identifier(value, 'product_id')


def validate_work_order_id(value: str) -> str:
    return validate_identifier(value, 'work_order_id')


def load_defaults(path: Path = DEFAULTS_PATH) -> dict:
    """Read defaults.toml (module-level global policy and gate thresholds)."""
    with open(path, 'rb') as handle:
        return tomllib.load(handle)


#: Fallback workspace when neither an explicit path nor the environment is given
#: (operator ruling, 2026-10-18). A constant on purpose: the key list of defaults.toml is owned
#: by knowledge_metadata_schema.md §5.3, which does not define a workspace key — adding one here
#: would be unlisted configuration (registered as spec drift).
DEFAULT_WORKSPACE = '~/.Plumb'


def workspace(explicit: str | os.PathLike | None = None, *, allow_env: bool = True,
              env: os._Environ | None = None) -> Path:
    """Resolve the runtime workspace root without creating anything.

    Resolution order: an explicit path always wins → the environment variable (only when
    ``allow_env`` is true; ``resolve()`` passes False because it must never read the environment
    itself) → the ``~/.Plumb`` default. Nothing is created here.
    """
    if explicit is not None:
        return Path(explicit).expanduser()
    if allow_env:
        value = (os.environ if env is None else env).get('PLUMB_WORKSPACE')
        if value:
            return Path(value).expanduser()
    return Path(DEFAULT_WORKSPACE).expanduser()


def kb_root(workspace_root: str | os.PathLike) -> Path:
    """Global knowledge layer: $PLUMB_WORKSPACE/kb (the only versioned knowledge tree)."""
    return Path(workspace_root).expanduser() / 'kb'


def contained(root: Path, candidate: Path) -> Path:
    """Realpath-normalize both sides and require containment (gate 3 of the evidence idiom)."""
    resolved_root = Path(os.path.realpath(root))
    resolved = Path(os.path.realpath(candidate))
    if not resolved.is_relative_to(resolved_root):
        raise KnowledgePathError(f'{resolved} escapes {resolved_root}')
    return resolved


def no_symlinked_storage_dir(path: Path) -> Path:
    """Gate 2 for directories the module itself owns (workdir, products/, sessions/).

    Designated links (``docs``, ``AGENTS.md``, the embedded ``common`` link) are files or
    intentional links and are checked by their own rules, not here.
    """
    if path.is_symlink():
        raise KnowledgePathError(f'symlinked storage directory is prohibited: {path}')
    return path


def relative_link_target(link_path: Path, target: Path) -> str:
    """Relative symlink target, derived with os.path.relpath (never an absolute path)."""
    return os.path.relpath(os.path.realpath(target), os.path.dirname(Path(link_path)))


def doc_id(kb_root: Path, path: Path) -> str | None:
    """doc_id = the path relative to the kb/ root without its extension.

    ⛔ Never part of the doc_id space: ``overview.md`` (structure part), role dossiers
    (``AGENTS.md``) and anything under ``benchmark/``.
    """
    relative = Path(path).relative_to(Path(kb_root)).as_posix()
    name = os.path.basename(relative)
    if name in ('overview.md', 'AGENTS.md') or relative.startswith('benchmark/'):
        return None
    return relative[:-3] if relative.endswith('.md') else relative


def embedded_common_link(expert_root: Path) -> Path:
    """The in-tree base link ``<expert_root>/common -> ../../common``."""
    return Path(expert_root) / 'common'


def check_embedded_common(expert_root: Path, kb_root: Path) -> Path:
    """Verify the embedded base link exists and resolves inside kb/common (gate for mount)."""
    link = embedded_common_link(expert_root)
    if not link.is_symlink():
        raise KnowledgePathError(f'embedded common link missing: {link} (run init())')
    resolved = contained(kb_root, link)
    expected = Path(os.path.realpath(Path(kb_root) / 'common'))
    if resolved != expected:
        raise KnowledgePathError(f'embedded common link resolves to {resolved}, expected {expected}')
    return resolved


def resolve(expert_id: str, workspace: str | os.PathLike, *, product_id: str | None = None) -> dict:
    """Pure path resolution for diagnostics and ``kb.path``.

    ⛔ Never reads the environment (the workspace must be passed explicitly) and ⛔ has side
    effects: nothing is created, nothing is written.
    """
    validate_expert_id(expert_id)
    root = Path(os.path.realpath(Path(workspace).expanduser()))
    kb = root / 'kb'
    expert = kb / 'experts' / expert_id
    if not expert.is_dir():
        raise KnowledgePathError(f'no such expert in kb/: {expert}')
    link = embedded_common_link(expert)
    common = contained(kb, link) if link.is_symlink() else Path(os.path.realpath(kb / 'common'))
    result = {'expert': expert, 'common': common}
    if product_id is not None:
        validate_product_id(product_id)
        result['product'] = root / 'products' / product_id
    return result
