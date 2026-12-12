"""Stage one current Session knowledge script without exposing its host mount path."""

from pathlib import Path, PurePosixPath
import tempfile

from plumb.contracts.capability_stage import MAX_CAPABILITY_BYTES, capability_stage_plan
from plumb.service.session_paths import resolve_session_path


def stage_capability(lab, request, path, context):
    plan = capability_stage_plan(path)
    _logical, source = resolve_session_path(
        Path(request.session_dir), plan.logical_path,
        request.allowed_read_roots, request.denied_read_paths)
    source = Path(source)
    component = PurePosixPath(plan.logical_path).parts[0]
    script_root = (Path(request.session_dir) / component / 'scripts').resolve(strict=True)
    if not source.is_relative_to(script_root):
        raise ValueError('Capability must resolve within the current expert knowledge script mount.')
    if not source.is_file():
        raise ValueError('Capability path must identify a regular file inside the knowledge mount.')
    size = source.stat().st_size
    if size > MAX_CAPABILITY_BYTES:
        raise ValueError(f'Capability file exceeds the {MAX_CAPABILITY_BYTES}-byte limit.')
    data = source.read_bytes()
    if len(data) != size:
        raise ValueError('Capability file changed while it was being read.')
    with tempfile.TemporaryDirectory(prefix='plumb-capability-') as directory:
        snapshot = Path(directory) / 'capability'
        snapshot.write_bytes(data)
        snapshot.chmod(0o700)
        result = lab.stage_capability(
            request.task_id, snapshot, logical_path=plan.logical_path,
            cancelled=request.is_cancelled, context=context)
    if result.get('status') == 'succeeded':
        if result.get('bytes') != len(data):
            raise ValueError('Capability upload did not transfer the complete staged snapshot.')
        result.update(logical_path=plan.logical_path, bytes=len(data),
                      remote_path=result.get('remote_path'), staged=True)
    return result
