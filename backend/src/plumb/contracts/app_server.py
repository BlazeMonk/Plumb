"""Startup controls are protocol limits, separate from research concurrency and budgets."""

from dataclasses import asdict, dataclass
import math
import os


APP_SERVER_ENV = {
    'initialize_timeout_s': 'PLUMB_CODEX_APP_SERVER_INITIALIZE_TIMEOUT_S',
    'rpc_timeout_s': 'PLUMB_CODEX_APP_SERVER_RPC_TIMEOUT_S',
    'max_starting': 'PLUMB_CODEX_APP_SERVER_MAX_STARTING',
}


@dataclass(frozen=True, slots=True)
class AppServerPolicy:
    initialize_timeout_s: float = 180.0
    rpc_timeout_s: float = 30.0
    max_starting: int = 4

    def __post_init__(self):
        for name in ('initialize_timeout_s', 'rpc_timeout_s'):
            value = getattr(self, name)
            if type(value) not in (int, float) or not math.isfinite(value) or value <= 0:
                raise ValueError(f'models.app_server.{name} must be a positive finite number.')
        if type(self.max_starting) is not int or self.max_starting < 1:
            raise ValueError('models.app_server.max_starting must be a positive integer.')

    @classmethod
    def from_dict(cls, values):
        if not isinstance(values, dict) or set(values) - APP_SERVER_ENV.keys():
            raise ValueError('models.app_server accepts initialize_timeout_s, rpc_timeout_s and max_starting.')
        return cls(**values)

    @classmethod
    def from_env(cls, environ=None):
        environ = os.environ if environ is None else environ
        values = {}
        for name, variable in APP_SERVER_ENV.items():
            if variable in environ:
                try:
                    values[name] = int(environ[variable]) if name == 'max_starting' else float(environ[variable])
                except ValueError:
                    raise ValueError(f'{variable} must be a positive {"integer" if name == "max_starting" else "number"}.') from None
        return cls(**values)

    def as_dict(self):
        return asdict(self)
