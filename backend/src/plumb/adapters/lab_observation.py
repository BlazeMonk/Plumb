"""Standalone remote reader: project an operator-selected file before emitting any bytes."""

import codecs
import json
import math
import os
import re
import stat
import subprocess
import sys

# JSON and properties are parsed as one bounded document, not truncated evidence.
CONFIG_BYTES = 16 * 1024 * 1024
CHUNK_BYTES = 65536
ERRORS = {
    'invalid_request': 'The fixed observation request is invalid.',
    'container_unavailable': 'The selected container has no accessible running process.',
    'container_changed': 'The selected container process changed before file access.',
    'file_unavailable': 'The exact selected file cannot be opened without following links.',
    'not_regular_file': 'The selected object is not a regular file.',
    'configuration_limit': 'The configuration exceeds the fixed parser input limit.',
    'unsupported_properties': 'The properties file uses unsupported or ambiguous syntax.',
    'invalid_json': 'The selected file is not unambiguous standard JSON.',
    'non_scalar_field': 'A selected JSON field is an object or array, not a scalar.',
    'invalid_text': 'The selected text is not valid UTF-8 at the requested position.',
    'source_changed': 'The selected file ended before its observed size.',
    'read_failed': 'The selected file could not be read.',
    'reader_failed': 'The fixed reader could not complete the observation.',
}


class ObservationError(ValueError):
    def __init__(self, code):
        self.code = code
        super().__init__(ERRORS[code])


def _reject(code):
    raise ObservationError(code)


def _pages(descriptor, offset, limit):
    if type(offset) is not int or offset < 0 or type(limit) is not int or not 1 <= limit <= 1048576:
        _reject('invalid_request')
    if descriptor['reader'] != 'material_text' and (offset != 0 or limit != 65536):
        _reject('invalid_request')


def _path_parts(path):
    if not isinstance(path, str) or not path.startswith('/'):
        _reject('invalid_request')
    parts = path.split('/')[1:]
    if (not parts or any(part in ('', '.', '..') for part in parts)
            or any(char in path for char in '*?[]')
            or any(ord(char) < 32 or ord(char) == 127 for char in path)):
        _reject('invalid_request')
    return parts


def _container_pid(container):
    if not isinstance(container, str) or re.fullmatch(r'[0-9a-f]{64}', container) is None:
        _reject('invalid_request')
    try:
        result = subprocess.run(['docker', 'inspect', '--type=container', '--format',
                                 '{{.State.Pid}}', container], stdin=subprocess.DEVNULL,
                                stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=15,
                                check=False)
    except (OSError, subprocess.TimeoutExpired):
        _reject('container_unavailable')
    if result.returncode or re.fullmatch(rb'[0-9]+\s*', result.stdout) is None:
        _reject('container_unavailable')
    pid = int(result.stdout)
    if pid <= 1:
        _reject('container_unavailable')
    return pid


def _process_identity(pid):
    # A single process identity prevents an ordinary PID-reuse race; this is not a
    # promise to resist a malicious host administrator changing /proc underneath us.
    try:
        with open(f'/proc/{pid}/stat', 'rb') as source:
            fields = source.read(65536).rsplit(b')', 1)[1].split()
        return fields[19]
    except (OSError, IndexError):
        _reject('container_unavailable')


def _open_root(descriptor):
    container = descriptor.get('container')
    if container is None:
        return os.open('/', os.O_RDONLY | os.O_DIRECTORY)
    pid = _container_pid(container)
    identity = _process_identity(pid)
    root = os.open(f'/proc/{pid}/root', os.O_RDONLY | os.O_DIRECTORY)
    try:
        if _container_pid(container) != pid or _process_identity(pid) != identity:
            _reject('container_changed')
    except BaseException:
        os.close(root)
        raise
    return root


def _open_file(descriptor):
    parts = _path_parts(descriptor['path'])
    directory = _open_root(descriptor)
    try:
        for part in parts[:-1]:
            child = os.open(part, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=directory)
            os.close(directory)
            directory = child
        descriptor_fd = os.open(parts[-1], os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK,
                                dir_fd=directory)
    finally:
        os.close(directory)
    try:
        if not stat.S_ISREG(os.fstat(descriptor_fd).st_mode):
            _reject('not_regular_file')
    except BaseException:
        os.close(descriptor_fd)
        raise
    return descriptor_fd


def _configuration(descriptor_fd):
    if os.fstat(descriptor_fd).st_size > CONFIG_BYTES:
        _reject('configuration_limit')
    with os.fdopen(os.dup(descriptor_fd), 'rb') as source:
        content = source.read(CONFIG_BYTES + 1)
    if len(content) > CONFIG_BYTES:
        _reject('configuration_limit')
    return content.decode('utf-8-sig')


def _properties(descriptor_fd, descriptor):
    values = {}
    for line in _configuration(descriptor_fd).splitlines():
        line = line.strip()
        if not line or line.startswith(('#', '!')):
            continue
        # This deliberately supports plain key=value/key:value only. Guessing Java
        # continuations or escapes could turn a secret continuation into another key.
        if '\\' in line:
            _reject('unsupported_properties')
        match = re.fullmatch(r'([^\s=:]+)\s*[=:]\s*(.*)', line)
        if match is None or match[1] in values:
            _reject('unsupported_properties')
        values[match[1]] = match[2]
    fields = descriptor['fields']
    return {'fields': {key: values[key] for key in fields if key in values},
            'missing_fields': [key for key in fields if key not in values]}


def _unique_object(pairs):
    value = {}
    for key, item in pairs:
        if key in value:
            _reject('invalid_json')
        value[key] = item
    return value


def _json_constant(_value):
    _reject('invalid_json')


def _json_float(value):
    number = float(value)
    if not math.isfinite(number):
        _reject('invalid_json')
    return number


def _pointer(document, pointer):
    if not isinstance(pointer, str) or not pointer.startswith('/') or re.search(r'~(?![01])', pointer):
        _reject('invalid_request')
    value = document
    for part in pointer[1:].split('/'):
        key = part.replace('~1', '/').replace('~0', '~')
        if isinstance(value, dict) and key in value:
            value = value[key]
        elif (isinstance(value, list) and re.fullmatch(r'0|[1-9][0-9]*', key)
              and int(key) < len(value)):
            value = value[int(key)]
        else:
            return False, None
    if isinstance(value, (dict, list)):
        _reject('non_scalar_field')
    if isinstance(value, str):
        value.encode('utf-8')
    return True, value


def _json_fields(descriptor_fd, descriptor):
    try:
        document = json.loads(_configuration(descriptor_fd), object_pairs_hook=_unique_object,
                              parse_constant=_json_constant, parse_float=_json_float)
    except (json.JSONDecodeError, RecursionError):
        _reject('invalid_json')
    result, missing = {}, []
    for pointer in descriptor['fields']:
        found, value = _pointer(document, pointer)
        if found:
            result[pointer] = value
        else:
            missing.append(pointer)
    return {'fields': result, 'missing_fields': missing}


def _log_counts(descriptor_fd, descriptor):
    markers = {label: text.encode('utf-8') for label, text in descriptor['markers'].items()}
    if not markers or any(not marker for marker in markers.values()):
        _reject('invalid_request')
    counts = dict.fromkeys(markers, 0)
    tails = dict.fromkeys(markers, b'')
    size = remaining = os.fstat(descriptor_fd).st_size
    while remaining:
        chunk = os.read(descriptor_fd, min(CHUNK_BYTES, remaining))
        if not chunk:
            _reject('source_changed')
        remaining -= len(chunk)
        for label, marker in markers.items():
            pieces = (tails[label] + chunk).split(marker)
            counts[label] += len(pieces) - 1
            tails[label] = pieces[-1][-(len(marker) - 1):] if len(marker) > 1 else b''
    return {'counts': counts, 'scanned_bytes': size,
            'selection': 'non-overlapping literal UTF-8 byte matches in the initially observed file range'}


def _material_text(descriptor_fd, descriptor, offset, limit):
    if descriptor.get('full_text') is not True:
        _reject('invalid_request')
    size = os.fstat(descriptor_fd).st_size
    os.lseek(descriptor_fd, offset, os.SEEK_SET)
    data = os.read(descriptor_fd, limit)
    decoder = codecs.getincrementaldecoder('utf-8')('strict')
    text = decoder.decode(data, final=offset + len(data) >= size)
    pending = decoder.getstate()[0]
    consumed = len(data) - len(pending)
    # A one-byte page must still advance over a UTF-8 character, never invent a
    # replacement character or return an unchanged continuation offset forever.
    if data and not consumed:
        for _ in range(3):
            extra = os.read(descriptor_fd, 1)
            if not extra:
                _reject('source_changed')
            data += extra
            text += decoder.decode(extra, final=offset + len(data) >= size)
            if not decoder.getstate()[0]:
                break
        consumed = len(data) - len(decoder.getstate()[0])
    if not data and offset < size:
        _reject('source_changed')
    next_offset = offset + consumed if offset + consumed < size else None
    return {'text': text, 'offset': offset, 'bytes': consumed, 'next_offset': next_offset,
            'encoding': 'utf-8', 'selection': 'explicitly authorized full text; a UTF-8 character may '
            'extend a tiny page by at most three bytes'}


def _project(descriptor_fd, descriptor, offset, limit):
    readers = {'properties': _properties, 'json_fields': _json_fields, 'log_counts': _log_counts}
    if descriptor['reader'] == 'material_text':
        result = _material_text(descriptor_fd, descriptor, offset, limit)
    elif descriptor['reader'] in readers:
        result = readers[descriptor['reader']](descriptor_fd, descriptor)
    else:
        _reject('invalid_request')
    return result


def collect(descriptor, offset=0, limit=65536):
    _pages(descriptor, offset, limit)
    descriptor_fd = _open_file(descriptor)
    try:
        selected = _project(descriptor_fd, descriptor, offset, limit)
        body = {'object_id': descriptor['id'], 'reader': descriptor['reader'],
                'path': descriptor['path'], 'source_bytes': os.fstat(descriptor_fd).st_size, **selected}
        if 'container' in descriptor:
            body['container'] = descriptor['container']
        return {'status': 'succeeded', 'observation': body}
    finally:
        os.close(descriptor_fd)


def observe(descriptor, offset=0, limit=65536):
    try:
        return collect(descriptor, offset, limit)
    except ObservationError as error:
        code = error.code
    except UnicodeError:
        code = 'invalid_text'
    except (FileNotFoundError, PermissionError):
        code = 'file_unavailable'
    except OSError:
        code = 'read_failed'
    return {'status': 'blocked', 'blocker_code': code, 'error': ERRORS[code]}


def main():
    try:
        request = json.loads(sys.argv[1])
        result = observe(request['descriptor'], request.get('offset', 0), request.get('limit', 65536))
        payload = json.dumps(result, ensure_ascii=False, allow_nan=False)
        payload.encode('utf-8')
    except Exception:
        # The process boundary must never serialize parser exceptions or Docker output;
        # those can contain the very values this reader was asked not to collect.
        result = {'status': 'blocked', 'blocker_code': 'reader_failed', 'error': ERRORS['reader_failed']}
        payload = json.dumps(result)
    print(payload)


if __name__ == '__main__':
    main()
