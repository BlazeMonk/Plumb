"""Give each execution its own writable artifacts beside the shared expert supply.

Mount owns product-level profiles and knowledge links. The kernel owns per-session
taskpacks, briefs and outputs; none of those belong in a reusable mount directory.
Knowledge stays shared and read-only under the executor policy (docs/03-04), while
product-scoped pitfalls and constraints sync new non-duplicate entries back atomically.
"""

from __future__ import annotations

import fcntl
import os
import tempfile
from pathlib import Path
from shutil import copyfile

_NOTE_KEYS = ('pitfalls', 'constraints')


def prepare_session_workspace(
    expert_entry: dict,
    *,
    root: Path,
    product_id: str,
    task_id: str,
    session_id: str,
) -> Path:
    """Prepare a new session using kernel-owned ids; an existing session is never reused.

    Only the dossier, manifest and product notes are snapshotted. Large knowledge
    trees remain linked to mount's sources, without changing the colleague module.
    Both ``out-{session_id}`` / ``work-{session_id}`` and ``out`` / ``work`` symlinks
    are created so canonical session-suffixed and shorthand paths resolve identically.
    """
    source = Path(expert_entry['path']).resolve()
    directory = Path(root).resolve() / product_id / task_id / session_id
    directory.mkdir(parents=True)
    if expert_entry.get('host_protocol'):
        from plumb.kernel.goal_review import INSTRUCTIONS

        (directory / 'AGENTS.md').write_text(INSTRUCTIONS, encoding='utf-8')
        (directory / 'MANIFEST.json').write_text('{"must_read": []}', encoding='utf-8')
    else:
        for name in ('AGENTS.md', 'MANIFEST.json'):
            copyfile(source / name, directory / name)
    for name in ('docs', 'common'):
        link = source / name
        if not expert_entry.get('host_protocol') and link.exists():
            # A relative mount link is meaningful only at its original location.
            (directory / name).symlink_to(link.resolve(), target_is_directory=True)
    product_notes = expert_entry.get('product_notes') or {}
    for key in _NOTE_KEYS:
        filename = f'product_{key}.md'
        note = Path(product_notes[key]) if key in product_notes else (source / filename)
        if not expert_entry.get('host_protocol') and note.exists():
            copyfile(note.resolve(), directory / filename)
    for name in ('tmp', 'logs', 'inputs'):
        (directory / name).mkdir(exist_ok=True)
    for name in ('work', 'out'):
        (directory / f'{name}-{session_id}').mkdir()
        (directory / name).symlink_to(f'{name}-{session_id}', target_is_directory=True)
    return directory


def sync_product_notes(expert_entry: dict, session_dir: Path) -> dict[str, int]:
    """Atomically append non-duplicate lines written in session notes back to shared product notes."""
    if expert_entry.get('host_protocol'):
        return {'pitfalls': 0, 'constraints': 0}
    session_path = Path(session_dir).resolve()
    targets = _resolve_shared_note_paths(expert_entry)
    added_counts = {'pitfalls': 0, 'constraints': 0}
    if not targets:
        return added_counts

    lock_dir = next(iter(targets.values())).parent
    lock_dir.mkdir(parents=True, exist_ok=True)
    lock_path = lock_dir / '.product_notes.lock'
    with lock_path.open('a+b') as lock_stream:
        fcntl.flock(lock_stream.fileno(), fcntl.LOCK_EX)
        try:
            for key, shared_path in targets.items():
                local_note = session_path / f'product_{key}.md'
                if not local_note.is_file() or local_note.is_symlink():
                    continue
                local_lines = local_note.read_text(encoding='utf-8').splitlines()
                shared_text = shared_path.read_text(encoding='utf-8') if shared_path.is_file() else ''
                existing_lines = {line.strip() for line in shared_text.splitlines() if line.strip()}
                new_lines = []
                for line in local_lines:
                    stripped = line.strip()
                    if stripped and stripped not in existing_lines:
                        new_lines.append(line)
                        existing_lines.add(stripped)
                if not new_lines:
                    continue
                prefix = shared_text if (not shared_text or shared_text.endswith('\n')) else (shared_text + '\n')
                merged = prefix + '\n'.join(new_lines) + '\n'
                _atomic_write_text(shared_path, merged)
                added_counts[key] = len(new_lines)
        finally:
            fcntl.flock(lock_stream.fileno(), fcntl.LOCK_UN)
    return added_counts


def _resolve_shared_note_paths(expert_entry: dict) -> dict[str, Path]:
    resolved: dict[str, Path] = {}
    explicit = expert_entry.get('product_notes')
    if isinstance(explicit, dict):
        for key in _NOTE_KEYS:
            raw = explicit.get(key)
            if isinstance(raw, (str, Path)) and str(raw).strip():
                candidate = Path(raw)
                if not candidate.is_symlink():
                    resolved[key] = candidate.resolve()
    if len(resolved) == len(_NOTE_KEYS) or 'path' not in expert_entry:
        return resolved
    source = Path(expert_entry['path']).resolve()
    for key in _NOTE_KEYS:
        if key in resolved:
            continue
        link = source / f'product_{key}.md'
        if link.exists():
            resolved[key] = link.resolve()
    return resolved


def _atomic_write_text(destination: Path, text: str) -> None:
    destination.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(prefix=f'.{destination.name}.', dir=destination.parent)
    try:
        with os.fdopen(fd, 'wb') as stream:
            stream.write(text.encode('utf-8'))
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(tmp_name, destination)
    finally:
        if os.path.exists(tmp_name):
            os.unlink(tmp_name)
