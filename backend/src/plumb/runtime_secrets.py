"""Host-only credential references; loading configuration never resolves a secret."""

import os
import re
from dataclasses import dataclass, field
from pathlib import Path


class RuntimeConfigError(ValueError):
    """An explicit runtime setting cannot be used as written."""


@dataclass(frozen=True, slots=True)
class Secret:
    source: str | dict = field(repr=False)

    def __post_init__(self):
        value = self.source
        if isinstance(value, str):
            return
        if not isinstance(value, dict) or len(value) != 1 or set(value) - {'env', 'file'}:
            raise RuntimeConfigError('A secret must be text, {env: NAME}, or {file: absolute_path}.')
        name, location = next(iter(value.items()))
        if not isinstance(location, str) or not location:
            raise RuntimeConfigError('A secret reference requires a nonempty location.')
        if name == 'env' and not re.fullmatch(r'[A-Za-z_][A-Za-z0-9_]*', location):
            raise RuntimeConfigError('A secret environment reference must name a variable.')
        if name == 'file' and not Path(location).is_absolute():
            raise RuntimeConfigError('A secret file reference must use an absolute path.')

    def resolve(self, environ=None):
        value = self.source
        if isinstance(value, str):
            resolved = value
        elif 'env' in value:
            environ = os.environ if environ is None else environ
            resolved = environ.get(value['env'], '')
        else:
            try:
                resolved = Path(value['file']).read_text(encoding='utf-8').rstrip('\r\n')
            except (OSError, UnicodeError):
                raise RuntimeConfigError('The configured secret file could not be read.') from None
        if not resolved:
            raise RuntimeConfigError('The configured credential is empty or unavailable.')
        return resolved
