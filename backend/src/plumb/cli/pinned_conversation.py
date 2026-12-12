"""Optional wide-screen conversation with a live, independently focused expert column."""

from prompt_toolkit.application import Application
from prompt_toolkit.data_structures import Point
from prompt_toolkit.filters import Condition, has_focus
from prompt_toolkit.key_binding import KeyBindings, merge_key_bindings
from prompt_toolkit.layout import ConditionalContainer, HSplit, Layout, VSplit, Window
from prompt_toolkit.layout.controls import FormattedTextControl
from prompt_toolkit.layout.margins import ScrollbarMargin
from prompt_toolkit.styles import Style

from plumb.cli.composer import completion_layout
from plumb.cli.conversation_projection import conversation_blocks
from plumb.cli.expert_document import ReaderDocument
from plumb.cli.expert_projection import expert_rows
from plumb.cli.scrollback import display_text
from plumb.cli.terminal_text import compact_line


class PinnedConversation:
    def __init__(self, ui, *, input, output):
        self.ui, self.controller = ui, ui.controller
        self.document = ReaderDocument()
        self.top = 0
        self.rows, self.choice, self.selected = [], 0, None
        self._last_refresh_sig = None
        self.control = FormattedTextControl(self._document_fragments, focusable=True,
                                           get_cursor_position=lambda: Point(0, self.document.cursor))
        self.window = Window(self.control, wrap_lines=False, right_margins=[ScrollbarMargin()])
        self.members = FormattedTextControl(self._members, focusable=True,
                                            get_cursor_position=lambda: Point(0, self.choice * 5))
        self.sidebar = Window(self.members, width=40, wrap_lines=False, right_margins=[ScrollbarMargin()])
        layout = completion_layout(self._layout())
        self.app = Application(layout=Layout(layout, ui.input), key_bindings=self._bindings(),
                               input=input, output=output, full_screen=True, erase_when_done=True,
                               style=Style.from_dict({'status': 'ansicyan', 'hint': 'ansibrightblack',
                                                     'cursor': 'ansicyan'}))
        self.app.ttimeoutlen, self.app.timeoutlen = 0.05, 0.25

    def wide(self):
        return self.app.output.get_size().columns >= 110

    def _document_fragments(self):
        rows = max(20, self.app.output.get_size().rows - 8)
        return self.document.fragments(viewport_rows=rows, scroll_top=self.window.vertical_scroll)

    def _layout(self):
        side = ConditionalContainer(VSplit([Window(width=1, char='│', style='class:hint'), self.sidebar]),
                                    filter=Condition(self.wide))
        return HSplit([Window(FormattedTextControl(self._title), height=1, style='class:status'),
                       VSplit([self.window, side]), self.ui.summary_window(),
                       Window(FormattedTextControl(self.ui._agents), height=1, style='class:status'),
                       self.ui.input, Window(FormattedTextControl(self._hint),
                                             height=lambda: len(self._hint().splitlines()), style='class:hint')])

    def _title(self):
        suffix = ' · 有新内容，Ctrl-L 跟随' if self.document.new_content else ''
        return display_text(' ' + self.ui._title() + suffix)

    def _hint(self):
        navigation = ' Tab 切换 · ↑↓ 阅读 · Ctrl-L 最新 · Esc 返回'
        if self.wide():
            navigation = ' Tab 切换输入/对话/专家 · ↑↓ 阅读 · Enter 查看专家 · Ctrl-L 最新 · F4/Esc 返回'
        return navigation + '\n' + self.ui._hint()

    def _members(self):
        if not self.rows:
            return ' 专家\n\n 尚未派出专家'
        lines = []
        for index, row in enumerate(self.rows):
            marker = '›' if index == self.choice else ' '
            lines.extend([f'{marker} {row["name"]} · {row["status_label"]}',
                          '  问题 ' + row['question'],
                          '  ' + (row['action'] or '尚无执行动作'),
                          '  ' + (row['wait_reason'] or row['progress'] or '尚无公开进展'), ''])
        return '\n'.join(compact_line(line, 38) for line in lines)

    def _bindings(self):
        keys = KeyBindings()
        reading = has_focus(self.control)
        members = has_focus(self.members)
        keys.add('tab')(lambda event: self.focus_next())
        keys.add('s-tab')(lambda event: self.focus_next(reverse=True))
        keys.add('up', filter=reading)(lambda event: self.move(-1))
        keys.add('down', filter=reading)(lambda event: self.move(1))
        keys.add('pageup')(lambda event: self.move(-self._page_size()))
        keys.add('pagedown')(lambda event: self.move(self._page_size()))
        keys.add('home', filter=reading)(lambda event: self.move(-len(self.document.lines)))
        keys.add('end', filter=reading)(lambda event: self.latest())
        keys.add('c-l')(lambda event: self.latest())
        keys.add('up', filter=members)(lambda event: self.select(-1))
        keys.add('down', filter=members)(lambda event: self.select(1))
        keys.add('enter', filter=members)(lambda event: self.open_expert())
        keys.add('c-g')(lambda event: self.app.exit(result=('experts', None)))
        keys.add('f2')(lambda event: self.app.exit(result=('queue', None)))
        keys.add('f4')(lambda event: self.app.exit())
        keys.add('escape')(lambda event: self.back())
        return merge_key_bindings([self.ui.composer_bindings(), keys])

    def _page_size(self):
        return max(1, self.app.output.get_size().rows - 12)

    def focus_next(self, *, reverse=False):
        if not self.wide() and self.app.layout.has_focus(self.sidebar):
            self.app.layout.focus(self.ui.input)
            return
        if not reverse and self.app.layout.has_focus(self.ui.input) and self.ui.composer.complete():
            return
        views = [self.ui.input, self.window, *([self.sidebar] if self.wide() else [])]
        current = next(index for index, view in enumerate(views) if self.app.layout.has_focus(view))
        self.app.layout.focus(views[(current + (-1 if reverse else 1)) % len(views)])

    def move(self, delta):
        self.document.move(delta)
        self.app.layout.focus(self.window)
        self.app.invalidate()

    def latest(self):
        self.document.latest()
        self.window.vertical_scroll = self.document.cursor
        self.app.invalidate()

    def select(self, delta):
        self.choice = max(0, min(len(self.rows) - 1, self.choice + delta))
        self.selected = self.rows[self.choice]['agent_id'] if self.rows else None
        self.app.invalidate()

    def open_expert(self):
        if self.rows:
            self.app.exit(result=('experts', self.rows[self.choice]['agent_id']))

    def back(self):
        if self.app.layout.has_focus(self.ui.input) and self.ui.composer.escape():
            self.app.invalidate()
        else:
            self.app.exit()

    def refresh(self):
        self.rows = expert_rows(self.controller.agents, self.controller.transcript.visible(details=True),
                                self.controller.state)
        self.choice = next((i for i, row in enumerate(self.rows) if row['agent_id'] == self.selected),
                           min(self.choice, max(0, len(self.rows) - 1)))
        self.selected = self.rows[self.choice]['agent_id'] if self.rows else None
        is_wide = self.wide()
        width = self.app.output.get_size().columns - (42 if is_wide else 1)
        changed, top = self.document.update(conversation_blocks(self.ui._main_entries()),
                                            width, self.window.vertical_scroll)
        if changed:
            self.window.vertical_scroll = top
        focus_changed = False
        if not is_wide and self.app.layout.has_focus(self.sidebar):
            self.app.layout.focus(self.ui.input)
            focus_changed = True
        refresh_sig = (
            is_wide,
            self.choice,
            self.selected,
            tuple((row['agent_id'], row['status'], row['status_label'], row['action'],
                   row['progress'], row['wait_reason']) for row in self.rows),
            self.document.signature,
            self.document.new_content,
            self.ui._title(),
            self.ui._summary(),
            self.ui._agents(),
        )
        if changed or focus_changed or refresh_sig != self._last_refresh_sig:
            self._last_refresh_sig = refresh_sig
            self.app.invalidate()

    def reset(self):
        self.document = ReaderDocument()
        self.top = 0
        self._last_refresh_sig = None
        self.control.text = self._document_fragments
        self.rows, self.choice, self.selected = [], 0, None

    async def run(self, identifier=None):
        self.app.layout.focus(self.ui.input)
        result = await self.app.run_async(pre_run=lambda: self._prepare(identifier), handle_sigint=False)
        self.top = self.window.vertical_scroll
        return result

    def _prepare(self, identifier):
        self._last_refresh_sig = None
        self.window.vertical_scroll = self.top
        self.refresh()
        if identifier == 'history':
            self.move(-self._page_size())
