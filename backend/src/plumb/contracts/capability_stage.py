"""A language-neutral contract for staging expert capability files.

Expert knowledge is read-only to the model, and laboratory execution is remote.
A capability script therefore needs one host-controlled bridge between those two
domains.  The model supplies only a logical knowledge path; the host resolves it
against the current Session knowledge mounts and chooses the remote destination.
This contract never knows an interpreter, framework, or expert.
"""

from dataclasses import dataclass
from pathlib import PurePosixPath

MAX_CAPABILITY_BYTES = 4 * 1024 * 1024
MAX_CAPABILITY_PATH_PARTS = 32
CAPABILITY_SCRIPT_PREFIXES = (
    ('docs', 'scripts'),
    ('common', 'scripts'),
)


@dataclass(frozen=True, slots=True)
class CapabilityStagePlan:
    logical_path: str
    destination_relative_path: str


def capability_stage_plan(path):
    """Normalize one authorized knowledge path to its private remote path."""
    if (not isinstance(path, str) or not path
            or any(ord(character) < 32 or ord(character) == 127 for character in path)):
        raise ValueError('Capability path must be nonempty text without control characters.')
    if len(path.encode('utf-8')) > 4096 or '\x00' in path:
        raise ValueError('Capability path is too long.')
    raw_parts = path.split('/')
    if any(part == '' for part in raw_parts):
        raise ValueError('Capability path cannot contain empty path components.')
    supplied = PurePosixPath(path)
    if supplied.is_absolute() or '..' in supplied.parts:
        raise ValueError('Capability path must be relative and cannot traverse parents.')
    if any(part in ('', '.') for part in supplied.parts):
        raise ValueError('Capability path cannot contain empty or current-directory components.')
    if len(supplied.parts) > MAX_CAPABILITY_PATH_PARTS:
        raise ValueError('Capability path has too many components.')
    for prefix in CAPABILITY_SCRIPT_PREFIXES:
        if supplied.parts[:2] == prefix:
            if len(supplied.parts) <= 2:
                raise ValueError('Capability path must name a file, not the scripts directory.')
            destination = PurePosixPath('capabilities') / supplied
            return CapabilityStagePlan(str(supplied), str(destination))
    raise ValueError('Capability path must be under docs/scripts/ or common/scripts/.')
