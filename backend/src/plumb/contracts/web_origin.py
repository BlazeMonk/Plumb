"""Canonical web origins used by explicit captcha access grants."""

from urllib.parse import urlsplit


def web_origin(value, *, origin_only=False):
    if not isinstance(value, str) or any(character.isspace() for character in value):
        raise ValueError('An authorized origin requires an HTTP or HTTPS URL.')
    try:
        url = urlsplit(value)
        port, host = url.port, url.hostname
    except ValueError:
        raise ValueError('An authorized origin requires a valid web URL.') from None
    if (url.scheme not in ('http', 'https') or not host or port == 0
            or url.username is not None or url.password is not None):
        raise ValueError('An authorized origin requires a web URL without credentials.')
    if origin_only and (url.path not in ('', '/') or url.query or url.fragment):
        raise ValueError('Authorized origins contain only scheme, hostname, and optional port.')
    authority = f'[{host}]' if ':' in host else host
    if port is not None and port != {'http': 80, 'https': 443}[url.scheme]:
        authority += f':{port}'
    return f'{url.scheme}://{authority}'
