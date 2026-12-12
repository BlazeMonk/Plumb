"""Terminal-width clipping for compact labels, never for the underlying records."""

from rich.text import Text

from plumb.cli.scrollback import display_text


def compact_line(value, width):
    text = Text(' '.join(display_text(value).split()))
    text.truncate(max(1, width), overflow='ellipsis')
    return text.plain
