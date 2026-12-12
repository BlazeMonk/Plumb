"""Shared JSON envelope for the HTTP control plane."""


def success(data) -> dict:
    return {'success': True, 'data': data, 'error': None}


def error(message: str) -> dict:
    return {'success': False, 'data': None, 'error': message}
