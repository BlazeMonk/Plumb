"""Factory materialization (init) and atomic publication (freeze) of the knowledge tree.

``init()``
    Copy the shipped ``content/`` into ``$PLUMB_WORKSPACE/kb/``, ``git init``, first commit,
    **explicitly rebuild the embedded base links** (⛔ rely on packaged symlinks — a wheel
    loses them, a measured defect) and create the skeleton directories declared in
    ``defaults.toml``. Idempotent: on an initialized workspace it repairs links/skeleton and
    reports drift instead of clobbering (evolution belongs to ``freeze()``).

``freeze()``
    Atomic tree swap + commit: build the new tree in a staging directory, swap it into
    ``kb/`` in one step, commit with the ``Plumb-Bundle:`` / ``Plumb-Gate:`` trailers, then
    ``chmod a-w`` to take the write bits back. ``try/finally`` guarantees a rollback to the
    recorded head and restores write permission on failure.

⛔ A publish barrier (D3): freeze does not need to know whether sessions are in flight; the
"latest wins" rule is the session's business. ⛔ ``chown`` (D5) — ``chmod a-w`` only protects
against accidents, the owner can always undo it in one step.

Git identity: a machine-generated repository must never inherit a developer's global
identity, so both entry points configure a local identity (defaults below) before committing.
"""
from __future__ import annotations

import hashlib
import os
import shutil
import subprocess
from pathlib import Path

from . import _paths, gates, manifest

DEFAULT_IDENTITY = ('Plumb KB', 'kb@localhost')

# 宿主产物名单（copytree ignore）：`_HOST_JUNK_PATTERNS` 给 ignore_patterns，`_HOST_JUNK` 是直接可用的忽略函数。
_HOST_JUNK_PATTERNS = ('.DS_Store', '._*', 'Thumbs.db', '.Spotlight-V100', '.Trashes')
_HOST_JUNK = shutil.ignore_patterns(*_HOST_JUNK_PATTERNS)


class KnowledgeFreezeError(_paths.KnowledgeError):
    """Publication refused: gates failed, kb not initialized, or the swap could not complete."""


def _git(repo: Path, *args: str) -> str:
    result = subprocess.run(['git', '-C', str(repo), *args], capture_output=True, text=True)
    if result.returncode != 0:
        raise KnowledgeFreezeError(f'git {" ".join(args)} failed: {result.stderr.strip()[:300]}')
    return result.stdout.strip()


def _set_identity(repo: Path, identity: tuple[str, str] = DEFAULT_IDENTITY) -> None:
    name, email = identity
    _git(repo, 'config', 'user.name', name)
    _git(repo, 'config', 'user.email', email)


def _lock(root: Path) -> int:
    """chmod a-w over the tree (bottom-up so directories are still writable while walking)."""
    count = 0
    for dirpath, dirnames, filenames in os.walk(root, topdown=False):
        if '.git' in Path(dirpath).parts:
            continue                       # git must keep writing inside its own directory
        for name in filenames + dirnames:
            path = Path(dirpath) / name
            try:
                path.chmod(path.stat().st_mode & ~0o222)
                count += 1
            except OSError:
                continue
    return count


def _unlock(root: Path) -> None:
    for dirpath, dirnames, filenames in os.walk(root):
        if '.git' in Path(dirpath).parts:
            continue
        for name in dirnames + filenames:
            path = Path(dirpath) / name
            if path.is_symlink():
                continue
            try:
                mode = path.stat().st_mode | (0o300 if path.is_dir() else 0o400)
                path.chmod(mode)
            except OSError:
                continue


def _ensure_skeleton(kb: Path, defaults: dict) -> dict:
    """Build the skeleton and rebuild embedded base links; refuse documents under benchmark/."""
    skeleton, experts = defaults['skeleton'], sorted(
        p.name for p in (kb / 'experts').iterdir() if p.is_dir()) if (kb / 'experts').is_dir() else []
    created, links = 0, 0
    for expert_id in experts:
        _paths.validate_expert_id(expert_id)
        root = kb / 'experts' / expert_id
        for name in skeleton['class_dirs']:
            directory = root / str(name)
            if not directory.exists():
                directory.mkdir(parents=True, exist_ok=True)
                created += 1
        link = _paths.embedded_common_link(root)
        if not link.is_symlink():
            if link.exists():
                raise KnowledgeFreezeError(f'embedded base link position is occupied by a real path: {link}')
            os.symlink('../../common', link)      # ⛔ depend on the packaged symlink: rebuild it
            links += 1
        elif Path(os.path.realpath(link)) != Path(os.path.realpath(kb / 'common')):
            raise KnowledgeFreezeError(f'embedded base link points outside kb/common: {link}')
        for required in skeleton['per_expert_required_files']:
            if not (root / required).is_file():
                raise KnowledgeFreezeError(f'expert {expert_id} is missing {required}')
    for name in skeleton['common_dirs']:
        directory = kb / 'common' / name
        if not directory.exists():
            directory.mkdir(parents=True, exist_ok=True)
            created += 1
    for name in skeleton['extra_dirs']:
        directory = kb / name
        directory.mkdir(parents=True, exist_ok=True)
        created += 1
        stray = sorted(directory.rglob('*.md'))
        if stray:
            raise KnowledgeFreezeError(f'{name}/ must stay empty in P0: found {[str(p) for p in stray[:3]]}')
    return {'experts': len(experts), 'dirs_created': created, 'links_rebuilt': links}


def _tree_hashes(root: Path) -> dict[str, str]:
    out = {}
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [d for d in dirnames if d != '.git']
        for name in sorted(filenames):
            path = Path(dirpath) / name
            key = str(Path(os.path.realpath(path)).relative_to(Path(os.path.realpath(root))))
            out[key] = manifest.sha256_file(path)
    return out


def init(workspace: str | os.PathLike | None = None, *, env: os._Environ | None = None,
         identity: tuple[str, str] = DEFAULT_IDENTITY) -> dict:
    """Materialize the factory content into ``$PLUMB_WORKSPACE/kb/`` (idempotent)."""
    defaults = _paths.load_defaults()
    factory = _paths.CONTENT_ROOT
    if not (factory / 'experts').is_dir():
        raise FileNotFoundError(f'shipped content is missing: {factory}')
    root = Path(os.path.realpath(_paths.workspace(workspace, env=env)))
    kb = root / 'kb'

    if (kb / '.git').is_dir():
        _unlock(kb)
        try:
            stats = _ensure_skeleton(kb, defaults)
        finally:
            _lock(kb)
        drifted = [key for key, digest in _tree_hashes(factory).items()
                   if not (kb / key).exists() or manifest.sha256_file(kb / key) != digest]
        return {'status': 'already-initialized' if not drifted else 'drifted', 'kb': str(kb),
                'head': _git(kb, 'rev-parse', 'HEAD'), 'drift_count': len(drifted),
                'drifted_files': drifted[:20], **stats}

    root.mkdir(parents=True, exist_ok=True)
    _paths.no_symlinked_storage_dir(root)
    if kb.exists():
        raise KnowledgeFreezeError(f'kb/ exists without a git repository: {kb} (refusing to clobber)')
    # 宿主垃圾件 ⛔ 进 kb/：macOS Finder 会在被浏览过的目录里写 `.DS_Store`（本轮实证：仓库出厂树被写入
    # 67 个，物化后把 kb/experts/ 污染成"多出一个非档目录"，内嵌基座软链的断言因此误判失败）。
    shutil.copytree(factory, kb, symlinks=True, ignore=_HOST_JUNK)
    stats = _ensure_skeleton(kb, defaults)
    _git(kb, 'init', '-q', '-b', 'main')
    _set_identity(kb, identity)
    _git(kb, 'add', '-A')
    _git(kb, 'commit', '-q', '-m', f'kb: factory seed ({stats["experts"]} experts)')
    locked = _lock(kb)
    docs = len(manifest.doc_paths(kb))
    return {'status': 'initialized', 'kb': str(kb), 'head': _git(kb, 'rev-parse', 'HEAD'),
            'docs': docs, 'locked_paths': locked, **stats}


def _apply_bundle(tree: Path, bundle: Path, descriptor: dict) -> list[str]:
    applied = []
    for entry in descriptor.get('docs', []):
        source = Path(bundle) / entry['path']
        if not source.is_file():
            raise KnowledgeFreezeError(f'bundle entry missing: {source}')
        relative = entry.get('doc_id') or str(source.relative_to(bundle))[:-3]
        target = _paths.contained(tree, tree / f'{relative}.md')
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source, target)
        applied.append(relative)
    return sorted(applied)


def freeze(bundle: str | os.PathLike, workspace: str | os.PathLike | None = None, *,
           kb_root: str | os.PathLike | None = None, gate_report: gates.GateReport | None = None,
           message: str = 'kb: publish bundle', identity: tuple[str, str] = DEFAULT_IDENTITY,
           env: os._Environ | None = None) -> dict:
    """Publish a change bundle: gates → atomic swap → commit with trailers → chmod a-w."""
    kb = Path(kb_root) if kb_root is not None else _paths.kb_root(_paths.workspace(workspace, env=env))
    if not (kb / '.git').is_dir():
        raise KnowledgeFreezeError(f'kb/ is not initialized: {kb}')
    bundle = Path(bundle).expanduser()
    report = gate_report or gates.publish_check(bundle, kb_root=kb)
    if not report.passed:
        raise KnowledgeFreezeError(
            f'publish gates failed ({len(report.failures)}): '
            + '; '.join(f'{f["gate"]}:{f["doc_id"]}' for f in report.failures[:5]))
    descriptor = gates._read_bundle(bundle)                     # noqa: SLF001 - same package
    bundle_sha = hashlib.sha256(
        '\n'.join(f'{k}:{manifest.sha256_file(bundle / k)}'
                  for k in sorted(str(p.relative_to(bundle)) for p in bundle.rglob('*') if p.is_file())
                  ).encode()).hexdigest()
    gate_value = report.recorded.get('gate_delta') or 'none'
    head_before = _git(kb, 'rev-parse', 'HEAD')

    staging = kb.parent / f'.kb-freeze-{os.getpid()}'
    old_tree = kb.parent / f'.kb-old-{os.getpid()}'
    swapped = False
    _unlock(kb)
    try:
        if staging.exists():
            shutil.rmtree(staging)
        shutil.copytree(kb, staging, symlinks=True, ignore=shutil.ignore_patterns('.git', *_HOST_JUNK_PATTERNS))
        applied = _apply_bundle(staging, bundle, descriptor)
        os.replace(kb / '.git', staging / '.git')
        kb.rename(old_tree)
        staging.rename(kb)
        swapped = True
        shutil.rmtree(old_tree, ignore_errors=True)
        _set_identity(kb, identity)
        _git(kb, 'add', '-A')
        _git(kb, 'commit', '-q', '-m', f'{message}\n\nPlumb-Bundle: {bundle_sha}\nPlumb-Gate: {gate_value}')
        head_after = _git(kb, 'rev-parse', 'HEAD')
    except BaseException:
        if swapped:
            # the tree is already in place but publication failed ⇒ restore the recorded head
            _unlock(kb)
            try:
                _git(kb, 'reset', '--hard', head_before)
                _git(kb, 'clean', '-fd')
            finally:
                _lock(kb)
        if staging.exists():
            shutil.rmtree(staging, ignore_errors=True)
        if old_tree.exists() and not kb.exists():
            old_tree.rename(kb)
        raise
    locked = _lock(kb)
    return {'status': 'frozen', 'kb': str(kb), 'head_before': head_before, 'head_after': head_after,
            'bundle_sha256': bundle_sha, 'gate': gate_value, 'docs_applied': applied,
            'warnings': len(report.warnings), 'locked_paths': locked}
