"""Keep terminal replies and nested readers away from task-control shortcuts."""

from contextlib import contextmanager
import re

from prompt_toolkit.input.base import Input
from prompt_toolkit.keys import Keys


# prompt_toolkit already recognizes keys, paste and standard CPR. Its unsupported
# terminal reports arrive as Escape plus text and must not invoke the pause key.
_REPLY = re.compile(r'\x1b\[(?:[IO]|\?[\d;]+[Ruc])\Z')
_REPLY_PREFIX = re.compile(r'\x1b(?:\[(?:\?[\d;]*)?)?\Z')


class _TerminalReplies:
    def __init__(self):
        self.pending = []

    def read(self, keys, *, flush=False):
        result = []
        for key in keys:
            if self.pending and not (len(key.data) == 1 and key.key == key.data):
                result.extend(self.pending)
                self.pending.clear()
            if not self.pending and not (key.key == Keys.Escape and key.data == '\x1b'):
                result.append(key)
                continue
            self.pending.append(key)
            text = ''.join(item.data for item in self.pending)
            if _REPLY.fullmatch(text):
                self.pending.clear()
            elif not _REPLY_PREFIX.fullmatch(text):
                result.extend(self.pending)
                self.pending.clear()
        if flush and self.pending and not ''.join(key.data for key in self.pending).startswith('\x1b[?'):
            result.extend(self.pending)
            self.pending.clear()
        return result


class TerminalInput(Input):
    def __init__(self, source, *, shared=None):
        self.source = source
        self.shared = shared or self
        if shared is None:
            self.owner = None
            self.replies = _TerminalReplies()

    def reader(self):
        return TerminalInput(self.source, shared=self.shared)

    def fileno(self):
        return self.source.fileno()

    def typeahead_hash(self):
        return f'{self.source.typeahead_hash()}:{id(self)}'

    @property
    def closed(self):
        return self.source.closed

    def raw_mode(self):
        return self.source.raw_mode()

    def cooked_mode(self):
        return self.source.cooked_mode()

    def read_keys(self):
        if self.shared.owner is not self:
            return []
        return self.shared.replies.read(self.source.read_keys())

    def flush_keys(self):
        # in_terminal detaches the parent's input callback, but its pending flush
        # timer remains alive. Only the active reader may consume the shared parser.
        if self.shared.owner is not self:
            return []
        return self.shared.replies.read(self.source.flush_keys(), flush=True)

    @contextmanager
    def attach(self, callback):
        previous, self.shared.owner = self.shared.owner, self
        try:
            with self.source.attach(callback):
                yield
        finally:
            self.shared.owner = previous

    @contextmanager
    def detach(self):
        previous, self.shared.owner = self.shared.owner, None
        try:
            with self.source.detach():
                yield
        finally:
            self.shared.owner = previous
