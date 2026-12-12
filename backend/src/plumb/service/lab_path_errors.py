"""Return a precise discovery action after a remote path lookup fails."""

import errno
from pathlib import PurePosixPath


def path_error_details(operation, request, error):
    if operation not in ('inspect', 'read', 'material') or not isinstance(error, OSError):
        return {}
    path = request['path']
    if error.errno == errno.ENOENT:
        return {'code': 'remote_path_missing', 'path': path,
                'read_action': {'tool': 'plumb_lab_inspect', 'arguments': {'path': str(PurePosixPath(path).parent)}},
                'lookup_action': {'tool': 'plumb_observations', 'arguments': {'query': PurePosixPath(path).name}},
                'guidance': 'The requested remote path does not exist. Inspect its parent or search stored '
                            'observations for an exact discovered path; do not invent another filename.'}
    if error.errno in (errno.EACCES, errno.EPERM):
        return {'code': 'remote_path_denied', 'path': path,
                'guidance': 'The remote account cannot access this path. Record the actual permission '
                            'blocker; changing the filename cannot repair access.'}
    return {}
