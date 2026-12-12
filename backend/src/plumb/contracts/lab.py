"""A task may operate one explicitly authorized, dedicated experiment node."""

from dataclasses import dataclass
from copy import deepcopy
from pathlib import Path, PurePosixPath
import re
import uuid


@dataclass(frozen=True, slots=True)
class LabAuthorization:
    task_id: str
    node: dict
    local_roots: tuple[str, ...]
    remote_paths: tuple[str, ...] = ()
    allow_setup: bool = False
    owner: str = ''
    lab_observation: dict | None = None

    def as_dict(self):
        return {'task_id': self.task_id, 'node': self.node,
                'local_roots': list(self.local_roots), 'remote_paths': list(self.remote_paths),
                'allow_setup': self.allow_setup, 'owner': self.owner,
                'scope': 'dedicated_experiment_node',
                'simulation': True,
                **({'lab_observation': deepcopy(self.lab_observation)} if self.lab_observation else {})}

    @classmethod
    def from_dict(cls, body):
        return cls(body['task_id'], body['node'], tuple(body['local_roots']),
                   tuple(body['remote_paths']), body['allow_setup'], body['owner'],
                   deepcopy(body.get('lab_observation')))

    @property
    def workdir(self):
        return str(PurePosixPath(self.node['remote_root']) / f'{self.task_id}-{self.owner[:12]}')

    def receipt_path(self, operation_id, session_id=None):
        root = f'/tmp/plumb-lab-{self.owner}'
        if session_id is not None:
            root += f'/sessions/{session_id}'
        return f'{root}/{operation_id}.json'

    def session_directory(self, session_id):
        return str(PurePosixPath(self.workdir) / 'sessions' / session_id)


def lab_authorization(task, node, *, remote_paths=(), allow_setup=False):
    if not node.dedicated or not node.authorized:
        raise ValueError('Lab operations require a dedicated, explicitly authorized node.')
    if not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_-]*', task.task_id):
        raise ValueError('Task id is not suitable for an isolated lab directory.')
    if allow_setup and not node.allow_setup:
        raise ValueError('This node configuration does not authorize environment setup.')
    policy = task.lab_observation
    if policy and (policy['node_id'] != node.node_id or allow_setup or remote_paths):
        raise ValueError('Lab observation must bind its exact node without setup or inferred paths.')
    paths = tuple(remote_path(path) for path in remote_paths)
    return LabAuthorization(task.task_id, node.public(), tuple(task.read_roots), paths,
                            allow_setup, uuid.uuid4().hex, deepcopy(policy))


def remote_path(value):
    if not isinstance(value, str) or '\x00' in value:
        raise ValueError('Remote path must be an absolute POSIX path.')
    path = PurePosixPath(value)
    if not path.is_absolute() or '..' in path.parts:
        raise ValueError('Remote path must be absolute and must not traverse parents.')
    return str(path)


def upload_source(value, roots):
    source = Path(value).resolve(strict=True)
    if not any(source.is_relative_to(Path(root).resolve()) for root in roots):
        raise ValueError('Upload source is outside the task read authorization.')
    if not source.is_file() and not source.is_dir():
        raise ValueError('Upload source must be a regular file or directory.')
    return source
