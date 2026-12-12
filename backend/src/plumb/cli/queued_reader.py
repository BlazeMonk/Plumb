"""A live selector for messages the service still permits editing or withdrawing."""

from prompt_toolkit.application import Application
from prompt_toolkit.data_structures import Point
from prompt_toolkit.key_binding import KeyBindings
from prompt_toolkit.layout import HSplit, Layout, Window
from prompt_toolkit.layout.controls import FormattedTextControl
from prompt_toolkit.styles import Style

from plumb.cli.scrollback import display_text
from plumb.cli.terminal_text import compact_line


class QueuedReader:
    def __init__(self, controller, *, input, output):
        self.controller = controller
        self.rows, self.choice, self.selected, self.error = [], 0, None, ''
        self._last_refresh_sig = None
        self.control = FormattedTextControl(self._body, focusable=True,
                                           get_cursor_position=lambda: Point(0, self.choice * 3))
        self.window = Window(self.control, wrap_lines=False)
        layout = HSplit([Window(FormattedTextControl(self._title), height=1, style='class:title'),
                         self.window, Window(FormattedTextControl(self._hint), height=2, style='class:hint')])
        self.app = Application(layout=Layout(layout, self.window), key_bindings=self._bindings(),
                               input=input, output=output, full_screen=True, erase_when_done=True,
                               style=Style.from_dict({'title': 'ansicyan', 'hint': 'ansibrightblack'}))

    def _title(self):
        return f' 待处理消息 · {len(self.rows)} 条 · 已保存，尚未被 Lead 领取'

    def _hint(self):
        return (' ' + self.error + '\n' if self.error else '') + ' ↑↓ 选择 · Enter/E 编辑 · W 撤回 · Esc 返回'

    def _body(self):
        if not self.rows:
            return ' 暂无可修改的排队消息。已开始处理的消息请通过新消息补充。'
        lines = []
        width = max(1, self.app.output.get_size().columns - 4)
        for index, row in enumerate(self.rows):
            marker = '›' if row['message_id'] == self.selected else ' '
            lines.extend([f'{marker} {row["message_id"]}', '  ' + compact_line(row['text'], width), ''])
        return '\n'.join(lines)

    def _bindings(self):
        keys = KeyBindings()
        keys.add('up')(lambda event: self.move(-1))
        keys.add('down')(lambda event: self.move(1))
        keys.add('enter')(lambda event: self.edit())
        keys.add('e')(lambda event: self.edit())
        keys.add('w')(lambda event: self.withdraw())
        keys.add('escape')(lambda event: self.app.exit())
        keys.add('c-c')(lambda event: self._control(self.controller.interrupt))
        keys.add('c-d')(lambda event: self._control(lambda: self.controller.exit(source='keyboard_eof')))
        keys.add('f6')(lambda event: self._control(self.controller.stop_reply))
        keys.add('f7')(lambda event: self._control(self.controller.pause))
        return keys

    def _control(self, action):
        try:
            action()
        except Exception as error:
            self.error = display_text(str(error))
            self.app.invalidate()
        else:
            self.app.exit()

    def move(self, delta):
        if self.selected is None:
            self.choice = 0 if delta >= 0 else max(0, len(self.rows) - 1)
        else:
            self.choice = max(0, min(len(self.rows) - 1, self.choice + delta))
        self.selected = self.rows[self.choice]['message_id'] if self.rows else None
        self.error = ''
        self.app.invalidate()

    def edit(self):
        if row := self._selected_message():
            self.app.exit(result=('edit', row))

    def withdraw(self):
        row = self._selected_message()
        if row is None:
            return
        try:
            self.controller.withdraw_queued(row['message_id'])
        except (ValueError, OSError) as error:
            self.error = display_text(str(error))
        else:
            self.selected = None
            self.error = '消息已撤回，原文保留；请用 ↑↓ 重新选择下一条。'
        self.refresh()

    def _selected_message(self):
        self.refresh()
        row = next((row for row in self.rows if row['message_id'] == self.selected), None)
        if row is None:
            self.error = '请用 ↑↓ 明确选择一条尚未认领的消息；当前没有操作目标。'
            self.app.invalidate()
        return row

    def refresh(self):
        self.rows = self.controller.queued_messages()
        selected = next((index for index, row in enumerate(self.rows) if row['message_id'] == self.selected), None)
        if self.selected is not None and selected is None:
            self.selected = None
            self.error = '原选中消息已开始处理或离开队列；请用 ↑↓ 重新选择，未操作其他消息。'
        self.choice = selected if selected is not None else min(self.choice, max(0, len(self.rows) - 1))
        refresh_sig = (
            tuple((row['message_id'], row.get('text', ''), row.get('status', '')) for row in self.rows),
            self.selected,
            self.choice,
            self.error,
        )
        if refresh_sig != self._last_refresh_sig:
            self._last_refresh_sig = refresh_sig
            self.app.invalidate()

    async def run(self, identifier=None):
        self.error = ''
        self._last_refresh_sig = None
        self.refresh()
        return await self.app.run_async(handle_sigint=False)
