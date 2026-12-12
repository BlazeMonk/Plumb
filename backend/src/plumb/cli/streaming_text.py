"""Read-only previews of received JSON string prefixes; never a delivery parser."""

import re

from plumb.contracts.json_preview import string_prefixes


def object_start(text):
    text = text.lstrip('\ufeff \t\r\n')
    if text.startswith('{'):
        return text, 0
    quoted, escaped, brackets, outer = False, False, 0, 0
    for position, character in enumerate(text):
        if escaped:
            escaped = False
        elif quoted and character == '\\':
            escaped = True
        elif character == '"':
            quoted = not quoted
        elif not quoted:
            if character == '[':
                outer = position if not brackets else outer
                brackets += 1
            elif character == ']':
                brackets = max(0, brackets - 1)
            elif character == '{' and re.match(r'\s*(?:"|$)', text[position + 1:]):
                return text, outer if brackets else position
    return text, None


def without_fence(text):
    text = re.sub(r'(?m)^\s*`{1,3}(?:j(?:s(?:o(?:n)?)?)?)?\s*$', '', text)
    text = re.sub(r'```(?:json)?', '', text, flags=re.IGNORECASE)
    return text.strip().rstrip('`').rstrip()


def fragments(text):
    """Stable field identities let the terminal append deltas without rewriting earlier rows."""
    for path, value in string_prefixes(text):
        if path == ('progress_narrative',):
            yield path, 'Lead 提议（是否执行以宿主接纳结果为准）：' + value
        elif len(path) == 2 and path[0] in ('findings', 'open_items') and isinstance(path[1], int):
            title = '观察' if path[0] == 'findings' else '未决'
            yield path, f'- {title}：{value}'
        elif len(path) == 3 and path[0] == 'next_work_orders' and isinstance(path[1], int):
            if path[2] == 'goal':
                yield path, '- ' + value
            elif path[2] == 'profile_id':
                yield path, '计划调用专家：' + value


def preview(text):
    parts = [value for _, value in fragments(text)]
    return '\n\n'.join(parts) or '正在生成回复…'
