"""An expert names missing upstream material without claiming a research result."""

from dataclasses import dataclass
from pathlib import PurePosixPath


MATERIAL_DEPENDENCY_SCHEMA = {
    'type': 'object', 'additionalProperties': False,
    'required': ['work_order_id', 'artifact_paths', 'criterion_ids', 'evidence_refs', 'reason'],
    'properties': {
        'work_order_id': {'type': 'string'},
        'artifact_paths': {'type': 'array', 'items': {'type': 'string'}},
        'criterion_ids': {'type': 'array', 'items': {'type': 'string'}},
        'evidence_refs': {'type': 'array', 'items': {'type': 'string'}},
        'reason': {'type': 'string'},
    },
}


@dataclass(frozen=True, slots=True)
class MaterialDependency:
    work_order_id: str
    artifact_paths: tuple[str, ...]
    criterion_ids: tuple[str, ...]
    evidence_refs: tuple[str, ...]
    reason: str

    @classmethod
    def from_dict(cls, body):
        fields = MATERIAL_DEPENDENCY_SCHEMA['properties']
        if not isinstance(body, dict) or set(body) != set(fields):
            raise ValueError('Material dependencies require an upstream work ID, paths, criteria, evidence and reason.')
        for key in ('work_order_id', 'reason'):
            if not isinstance(body[key], str) or not body[key].strip():
                raise ValueError(f'Material dependency {key} must be nonempty text.')
        paths = _strings(body, 'artifact_paths')
        if any(not _relative_path(path) for path in paths):
            raise ValueError('Material dependency artifact_paths must be exact relative artifact names.')
        criteria = _strings(body, 'criterion_ids')
        if not criteria:
            raise ValueError('Material dependencies must name the blocked acceptance criteria.')
        return cls(body['work_order_id'], paths, criteria, _strings(body, 'evidence_refs'), body['reason'])

    def as_dict(self):
        return {'work_order_id': self.work_order_id, 'artifact_paths': list(self.artifact_paths),
                'criterion_ids': list(self.criterion_ids), 'evidence_refs': list(self.evidence_refs),
                'reason': self.reason}


def _strings(body, key):
    values = body[key]
    if not isinstance(values, (list, tuple)) or not all(isinstance(item, str) and item for item in values):
        raise ValueError(f'Material dependency {key} must contain nonempty strings.')
    if len(set(values)) != len(values):
        raise ValueError(f'Material dependency {key} cannot contain duplicates.')
    return tuple(values)


def _relative_path(path):
    return (not PurePosixPath(path).is_absolute() and '\\' not in path and '\x00' not in path
            and not any(part in ('', '.', '..') for part in path.split('/')))
