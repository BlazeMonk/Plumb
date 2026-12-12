"""Read-only JSON string prefixes shared by public reply projections."""

import json

def _path(stack):
    if not stack:
        return ()
    frame = stack[-1]
    return (*frame['path'], frame['index'] if frame['kind'] == '[' else frame['key'])


def string_prefixes(text):
    """Yield every received JSON string value with its complete structural path."""
    # Track JSON structure so quoted evidence or nested keys cannot impersonate public fields.
    stack, position = [], 0
    while position < len(text):
        character = text[position]
        if character in '{[':
            stack.append({'kind': character, 'path': _path(stack), 'key': None,
                          'index': 0, 'expect_key': character == '{'})
        elif character in '}]':
            if not stack:
                return
            stack.pop()
        elif character == ',' and stack:
            stack[-1]['index'] += 1
            stack[-1]['expect_key'] = stack[-1]['kind'] == '{'
        elif character == '"':
            value, position, complete = _quoted(text, position)
            if value is None or not stack:
                return
            if not complete and stack[-1]['expect_key']:
                return
            if stack[-1]['expect_key']:
                stack[-1].update(key=value, expect_key=False)
            else:
                yield _path(stack), value
            if not complete:
                return
            continue
        position += 1


def _quoted(text, start):
    position = start + 1
    while position < len(text):
        if text[position] == '"':
            return _decode(text[start:position + 1]), position + 1, True
        if text[position] == '\\':
            end = position + (6 if text[position:position + 2] == '\\u' else 2)
            if end > len(text):
                break  # A split escape contributes no visible character until it is complete.
            position = end
        else:
            position += 1
    value = _decode(text[start:position] + '"')
    if value and 0xD800 <= ord(value[-1]) <= 0xDBFF:
        value = value[:-1]  # Wait for the low surrogate instead of sending invalid UTF-8 to the TTY.
    return value, len(text), False


def _decode(value):
    try:
        return json.loads(value)
    except json.JSONDecodeError:
        return None  # Malformed content stays in the raw view; the host still rejects the original.
