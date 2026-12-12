"""One draft buffer shared by the native conversation and the pinned view."""

from prompt_toolkit.completion import Completer, Completion
from prompt_toolkit.history import InMemoryHistory
from prompt_toolkit.layout import Float, FloatContainer
from prompt_toolkit.layout.menus import CompletionsMenu
from prompt_toolkit.widgets import TextArea


from plumb.cli.chat_commands import COMMANDS


class SlashCompleter(Completer):
    def get_completions(self, document, complete_event):
        for command, description in command_candidates(document):
            yield Completion(command, start_position=-len(document.text_before_cursor), display_meta=description)


def command_candidates(document):
    prefix = document.text_before_cursor
    if (document.text_after_cursor or not prefix.startswith('/') or '/' in prefix[1:]
            or any(char.isspace() for char in prefix)):
        return ()
    return tuple((command, description) for command, description in COMMANDS.items() if command.startswith(prefix))


def completion_layout(content):
    return FloatContainer(content=content, floats=[
        Float(xcursor=True, ycursor=True, content=CompletionsMenu(max_height=7, scroll_offset=1))])


class Composer:
    def __init__(self, rows):
        self.rows = rows
        self.context, self.drafts = None, {}
        self.edit_id, self.saved_draft = None, ''
        self.area = TextArea(height=self._height, multiline=True, wrap_lines=True,
                             prompt=self._prompt, history=InMemoryHistory(),
                             completer=SlashCompleter(), complete_while_typing=True)

    def _height(self):
        # Long pastes remain a single draft; only its viewport grows.
        maximum = max(1, min(6, self.rows() // 4))
        return min(maximum, max(2, self.area.text.count('\n') + 1))

    def _prompt(self):
        return '修改 › ' if self.edit_id else '› '

    def sync(self, conversation):
        context = conversation['conversation_id'] if conversation else None
        if context == self.context:
            return
        self.cancel_edit()
        self.drafts[self.context] = self.area.text
        self.area.buffer.reset()
        self.area.text = self.drafts.get(context, '')
        self.context = context

    def edit(self, message):
        if self.edit_id is not None:
            if self.edit_id == message['message_id']:
                return
            raise ValueError('当前消息仍在编辑；草稿已保留，请先保存或按 Esc 取消，再编辑另一条。')
        self.saved_draft = self.area.text
        self.edit_id = message['message_id']
        self.area.text = message['text']
        self.area.buffer.cursor_position = len(self.area.text)

    def cancel_edit(self):
        if self.edit_id is None:
            return False
        self.edit_id = None
        self.area.buffer.reset()
        self.area.text, self.saved_draft = self.saved_draft, ''
        return True

    def accepted(self):
        self.area.buffer.append_to_history()
        if not self.cancel_edit():
            self.area.buffer.reset()

    def complete(self):
        buffer = self.area.buffer
        if not command_candidates(buffer.document):
            return False
        if buffer.complete_state is not None and buffer.complete_state.completions:
            buffer.complete_next()
        else:
            buffer.start_completion(select_first=True)
        return True

    def escape(self):
        if self.area.buffer.complete_state is not None:
            self.area.buffer.cancel_completion()
            return True
        return self.cancel_edit()

    def select_completion(self):
        state = self.area.buffer.complete_state
        if state is None or state.current_completion is None:
            return False
        self.area.buffer.complete_state = None
        self.area.buffer.insert_text(' ')
        return True
