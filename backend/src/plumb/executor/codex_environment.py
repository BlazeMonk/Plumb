"""Resolve one host-owned Codex home without changing the ambient environment."""

import os
from pathlib import Path
import pwd
import stat

from plumb.executor.base import ExecutorError


def filtered_environment(secret_env_names=()):
    environment = dict(os.environ)
    transport_key = environment.get('PLUMB_CODEX_API_KEY_ENV')
    if transport_key in ('HOME', 'CODEX_HOME'):
        raise _configuration_error('the transport credential variable conflicts with a protected home variable')
    for name in secret_env_names:
        if name != transport_key:
            environment.pop(name, None)
    return environment


def _configuration_error(reason):
    return ExecutorError('executor_capability_unsupported: Codex home configuration is unreadable: '
        + reason + '.', diagnostics={'error_kind': 'executor_capability_unsupported',
            'capability_state': 'unreadable', 'probe_failure_code': 'capability_identity_unreadable',
            'process_started': False, 'turn_start_attempted': False, 'retryable_startup': False,
            'self_check_started': False})


def _resolve_home(environment):
    value = environment.get('CODEX_HOME')
    try:
        if value:
            # Relative values belong to the host call, not each temporary Session cwd.
            path = Path(value)
            path = path if path.is_absolute() else Path.cwd() / path
            if not stat.S_ISDIR(path.stat().st_mode):
                raise _configuration_error('the explicit CODEX_HOME is not a directory')
            return path.resolve(strict=True)
        home = environment.get('HOME') or pwd.getpwuid(os.getuid()).pw_dir
        if not home or not Path(home).is_absolute():
            raise _configuration_error('the effective default home is not an absolute directory path')
        # Default .codex may not exist yet; status and preflight must not create it.
        return (Path(home) / '.codex').resolve()
    except (OSError, ValueError, KeyError):
        raise _configuration_error('the selected directory could not be resolved') from None


def configuration_home(secret_env_names=()):
    return _resolve_home(filtered_environment(secret_env_names))


def executor_environment(secret_env_names=()):
    environment = filtered_environment(secret_env_names)
    home = _resolve_home(environment)
    if environment.get('CODEX_HOME'):
        environment['CODEX_HOME'] = str(home)
    return environment
