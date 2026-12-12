"""Explicit acquisition permission; local and numeric loopback sources only."""

import ipaddress
import math
import re
from pathlib import Path
from urllib.parse import unquote, urlsplit

from plumb.contracts.scope import read_targets


def source_permit(value):
    required = {'permit_id', 'location', 'artifact_type', 'version', 'license', 'reason',
                'not_before', 'expires_at', 'max_bytes', 'timeout_s'}
    if not isinstance(value, dict) or set(value) - required - {'read_roots'} or required - set(value):
        raise ValueError('Source permit fields are incomplete or unknown.')
    identifier(value['permit_id'])
    for key in ('location', 'version', 'license', 'reason'):
        if not isinstance(value[key], str) or not value[key].strip():
            raise ValueError(f'Source {key} must be nonempty text.')
    if value['artifact_type'] not in ('source', 'jar', 'elf'):
        raise ValueError('Source artifact_type must be source, jar or elf.')
    for key in ('not_before', 'expires_at', 'timeout_s'):
        number = value[key]
        if type(number) not in (int, float) or not math.isfinite(number) or number < 0:
            raise ValueError(f'Source {key} must be a finite nonnegative number.')
    if value['expires_at'] <= value['not_before'] or not 0 < value['timeout_s'] <= 120:
        raise ValueError('Source validity window or timeout is invalid.')
    if type(value['max_bytes']) is not int or not 0 < value['max_bytes'] <= 64 * 1024 * 1024:
        raise ValueError('Source max_bytes must be between 1 and 64 MiB.')
    location = value['location']
    roots = _roots(value.get('read_roots', []))
    if location.startswith('http://'):
        loopback_url(location)
    else:
        if not Path(location).is_absolute():
            raise ValueError('Local source must be an absolute file path.')
        location = read_targets((location,), roots)[0]
    return {**value, 'location': location, 'read_roots': list(roots)}


def _roots(value):
    if not isinstance(value, (list, tuple)):
        raise ValueError('Source read_roots must be an array of absolute local paths.')
    roots = []
    for root in value:
        if not isinstance(root, str) or not Path(root).is_absolute() or not Path(root).exists():
            raise ValueError('Source read root must be an existing absolute local path.')
        roots.append(str(Path(root).resolve()))
    return roots


def identifier(value):
    if not isinstance(value, str) or not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_-]{0,80}', value):
        raise ValueError('Invalid source identifier.')
    return value


def loopback_url(location):
    url = urlsplit(location)
    try:
        local = ipaddress.ip_address(url.hostname or '').is_loopback
        port = url.port
    except ValueError:
        raise ValueError('Source URL requires a numeric loopback address and valid port.') from None
    path = unquote(url.path)
    if (url.scheme != 'http' or not local or port == 0 or url.username or url.password or url.query or url.fragment
            or any(part == '..' for part in path.split('/')) or '\\' in path
            or any(ord(char) < 32 for char in location + path)):
        raise ValueError('Source URL must be credential-free loopback HTTP without traversal.')
    return url.hostname, 80 if port is None else port, url.path or '/'
