"""Small JSON transport for credential-bearing vendor requests, with safe errors."""

import json
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode, urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener


class ExternalServiceError(RuntimeError):
    """A vendor operation failed; the message never includes credentials or a request URL."""


class _NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        # Query credentials and captcha payloads belong only to the configured vendor endpoint.
        return None


def json_request(method, url, *, params=None, body=None, timeout=30):
    if params:
        url += '?' + urlencode(params)
    data = None if body is None else json.dumps(body, ensure_ascii=False).encode('utf-8')
    if data is not None and len(data) >= 6 * 1024 * 1024:
        raise ExternalServiceError('Service request exceeds the supported JSON body size.')
    request = Request(url, data=data, method=method,
                      headers={'Accept': 'application/json', 'Content-Type': 'application/json'})
    try:
        with build_opener(_NoRedirect()).open(request, timeout=timeout) as response:
            payload = response.read(8 * 1024 * 1024 + 1)
    except HTTPError as error:
        raise ExternalServiceError(f'Service HTTP request failed (status {error.code}).') from None
    except (URLError, OSError, ValueError):
        raise ExternalServiceError('Service connection failed.') from None
    if len(payload) > 8 * 1024 * 1024:
        raise ExternalServiceError('Service response exceeds the supported JSON size.')
    try:
        result = json.loads(payload)
    except (UnicodeError, json.JSONDecodeError):
        raise ExternalServiceError('Service returned invalid JSON.') from None
    if not isinstance(result, dict):
        raise ExternalServiceError('Service response must be a JSON object.')
    return result


def endpoint(options, default, allowed):
    value = options.get('base_url', default)
    value = value.rstrip('/') if isinstance(value, str) else value
    if value not in allowed:
        raise ExternalServiceError('Service base_url must select a documented vendor endpoint.')
    parsed = urlsplit(value)
    if parsed.scheme != 'https' or parsed.query or parsed.fragment:
        raise ExternalServiceError('Service endpoint must use HTTPS without query or fragment.')
    return value.rstrip('/')


def require_service(config, name, authorized):
    if authorized is not True:
        raise ExternalServiceError('The task does not authorize this external service operation.')
    service = config.service(name)
    if service is None or not service.enabled:
        raise ExternalServiceError('The requested external service is not enabled.')
    return service
