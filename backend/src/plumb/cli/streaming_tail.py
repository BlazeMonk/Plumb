"""A redrawable tail; completed paragraphs are printed once by native scrollback."""

from prompt_toolkit.formatted_text import to_formatted_text
from prompt_toolkit.formatted_text.utils import split_lines

from plumb.cli.conversation_projection import conversation_body
from plumb.cli.conversation_streaming import temporary_entry, temporary_label
from plumb.cli.expert_document import markdown_ansi
from plumb.cli.terminal_render import entry_title
from plumb.cli.terminal_text import compact_line


def streaming_tail(entries, width=80, max_lines=6):
    active = [entry for entry in entries if temporary_entry(entry) and entry.text]
    if not active or max_lines < 1:
        return []
    markdown = '\n\n'.join(f'**{entry_title(entry)}**\n\n{conversation_body(entry)}' for entry in active)
    lines = list(split_lines(to_formatted_text(markdown_ansi(markdown, max(1, width)))))
    while lines and not any(fragment[1] for fragment in lines[-1]):
        lines.pop()
    label = compact_line(temporary_label(active[-1]) + ' · F3 全文', width)
    shown = [[('class:hint', label)], *lines[-max(0, max_lines - 1):]] if max_lines > 1 else [
        [('class:hint', label)]]
    return _join_lines(shown)


def _join_lines(lines):
    fragments = []
    for index, line in enumerate(lines):
        if index:
            fragments.append(('', '\n'))
        fragments.extend(line)
    return fragments
