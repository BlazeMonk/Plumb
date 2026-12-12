"""Leader conversation in native scrollback, with a separate expert reader."""

import asyncio
import io
import time

from prompt_toolkit.application import Application, in_terminal
from prompt_toolkit.application.current import set_app
from prompt_toolkit.filters import has_focus
from prompt_toolkit.formatted_text.utils import fragment_list_to_text
from prompt_toolkit.key_binding import KeyBindings
from prompt_toolkit.layout import HSplit, Layout, Window
from prompt_toolkit.layout.controls import FormattedTextControl
from prompt_toolkit.renderer import print_formatted_text
from prompt_toolkit.styles import Style
from rich.console import Console
from rich.markdown import Markdown
from rich.text import Text

from plumb.cli.expert_document import markdown_ansi
from plumb.cli.expert_reader import ExpertReader
from plumb.cli.composer import Composer, completion_layout
from plumb.cli.conversation_projection import ConversationProjection
from plumb.cli.conversation_streaming import temporary_entry
from plumb.cli.pinned_conversation import PinnedConversation
from plumb.cli.queued_reader import QueuedReader
from plumb.cli.research_summary import summary_lines
from plumb.cli.scrollback import ScrollbackTranscript, display_text
from plumb.cli.terminal_input import TerminalInput
from plumb.cli.streaming_tail import streaming_tail
from plumb.cli.terminal_render import entry_title, public_message, tool_text
from plumb.cli.working import activity_prefix
from plumb.cli.cleanup_display import display_status


def _render_entries(entries, width, expanded):
    """Static export uses the same public prose without interpreting embedded escapes."""
    output = io.StringIO()
    console = Console(file=output, width=width, force_terminal=True, color_system='standard')
    for entry in entries:
        console.print(Text(entry_title(entry), style='bold cyan' if entry.role == 'user' else 'bold'))
        if entry.kind == 'tool':
            console.print(Text(display_text(tool_text(entry, expanded)), style='dim'))
        else:
            body = (public_message(entry.text, streaming=entry.streaming)
                    if entry.role == 'assistant' and entry.kind == 'message'
                    and entry.content_format != 'plain_text' else entry.text)
            console.print(Markdown(display_text(body), hyperlinks=False))
        console.print()
    return output.getvalue()


class ChatUI:
    POLL_INTERVAL_S = 0.5
    SPINNER_INTERVAL_S = 0.25

    def __init__(self, controller):
        self.controller = controller
        self.transcripts, self.projections = {}, {}
        self.tail_signature, self.tail_fragments = None, []
        self._summary_cache_key, self._summary_text, self._summary_height_val = None, '', 1
        self._streaming_cache_key, self._streaming_fragments, self._streaming_height_val = None, [], 0
        self._poll_running = False
        self._poll_task = None
        self._last_poll_finished = 0.0
        self.context, self.footer = None, None
        self.reader_context = controller.transcript
        self.reader_active = False
        self.terminal_lock = asyncio.Lock()
        self.reader_task = None
        self.composer = Composer(lambda: self.app.output.get_size().rows)
        self.input = self.composer.area
        self.app = Application(layout=Layout(self._layout(), focused_element=self.input),
            key_bindings=self._bindings(), full_screen=False, mouse_support=False, erase_when_done=True,
            style=Style.from_dict({'status': 'fg:ansicyan', 'hint': 'fg:ansibrightblack'}))
        self.app.ttimeoutlen, self.app.timeoutlen = 0.05, 0.25
        self.app.input = TerminalInput(self.app.input)
        self.reader = ExpertReader(controller, input=self.app.input.reader(), output=self.app.output)
        self.queue = QueuedReader(controller, input=self.app.input.reader(), output=self.app.output)
        self.pinned = PinnedConversation(self, input=self.app.input.reader(), output=self.app.output)
        self.active_view = None
        self.composer.sync(controller.conversation)

    def _layout(self):
        return completion_layout(HSplit([
            Window(FormattedTextControl(self._streaming), height=self._streaming_height,
                   wrap_lines=False, always_hide_cursor=True),
            self.summary_window(), Window(FormattedTextControl(self._agents), height=1, style='class:status'),
            self.input, Window(FormattedTextControl(self._hint),
                               height=lambda: len(self._hint().splitlines()), style='class:hint')]))

    def summary_window(self):
        return Window(FormattedTextControl(self._summary), height=self._summary_height,
                      style='class:hint')

    def _summary_height(self):
        self._summary()
        return self._summary_height_val

    def _summary(self):
        size = self.app.output.get_size()
        state = self.controller.state
        agents = self.controller.agents
        key = (
            getattr(self.controller, 'poll_version', 0),
            id(state),
            state.get('status') if isinstance(state, dict) else None,
            state.get('task_id') if isinstance(state, dict) else None,
            len(state) if isinstance(state, dict) else 0,
            id(agents),
            len(agents),
            self.controller.authorization_action is not None,
            size.columns,
            size.rows < 16,
        )
        if key != self._summary_cache_key:
            lines = summary_lines(self.controller, width=size.columns - 2)
            if size.rows < 16:
                lines = lines[-1:]
            text = display_text('\n'.join(' ' + line for line in lines))
            self._summary_text = text
            self._summary_height_val = max(1, len(text.splitlines()))
            self._summary_cache_key = key
        return self._summary_text

    def _streaming(self):
        size = self.app.output.get_size()
        width, limit = max(1, size.columns - 1), max(1, min(6, size.rows // 4))
        transcript = self.controller.transcript
        rev = transcript.revision
        key = (
            getattr(self.controller, 'poll_version', 0),
            id(transcript),
            rev,
            width,
            limit,
        )
        if key == self._streaming_cache_key:
            return self._streaming_fragments
        entries = self._main_entries()
        active = [(row.key, row.version, row.text if row.version == 0 else None, row.status, row.streaming,
                   row.reply_id, row.message_phase, row.response_format, row.stream_outcome)
                  for row in entries if temporary_entry(row)]
        signature = transcript, active, width, limit
        if signature != self.tail_signature:
            self.tail_fragments = streaming_tail(entries, width=width, max_lines=limit)
            self.tail_signature = signature
            text = fragment_list_to_text(self.tail_fragments)
            self._streaming_height_val = text.count('\n') + 1 if text else 0
        self._streaming_fragments = self.tail_fragments
        self._streaming_cache_key = key
        return self._streaming_fragments

    def _streaming_height(self):
        self._streaming()
        return self._streaming_height_val

    def _logo(self):
        return 'Plumb · 研究与对话'

    def _title(self):
        view = self.controller.conversation
        return 'Plumb · ' + ((view['title'] or '新会话') if view else '开始对话')

    def _agents(self):
        state_obj = self.controller.state
        agents = self.controller.agents
        reply_state = self.controller.dialogue.reply_state_text
        reply = ' · ' + reply_state if reply_state else ''
        active = self.controller.working or any(agent['status'] == 'running' for agent in agents)
        status = display_status(state_obj)
        state = activity_prefix(status or 'idle', time.monotonic(),
                                self.controller.state_since, active=active)
        if status == 'cleanup_pending':
            return f' {state}{reply} · 可继续对话；查看清理未确认操作'
        if state_obj.get('status') in ('pausing', 'cancelling'):
            return f' {state}{reply} · 等待执行退出，可继续对话'
        queued = len(self.controller.queued_messages())
        waiting = f' · {queued} 条待处理（F2）' if queued else ''
        return f' {state}{reply}{waiting}'

    def _hint(self):
        if self.controller.exiting:
            if self.controller.dialogue.working:
                return ' 正在结束本终端发起的 Leader 回复，确认退出后关闭。'
            if self.controller.cleanup_unconfirmed:
                return ' 执行清理未确认；终端将以错误状态退出。'
            return ' 正在等待暂停和清理确认，完成后退出。'
        if self.controller.ctrl_c_armed:
            return ' 2 秒内再按 Ctrl-C 退出（等待清理） · /continue 继续研究'
        if self.composer.edit_id:
            return ' 正在编辑未处理消息 · Enter 保存 · Esc 取消并恢复草稿'
        if self.controller.pending is not None:
            return ' 输入授权读取路径 · 回车使用默认路径 · /exit 取消'
        size = self.app.output.get_size()
        if size.rows < 16:
            return ' Ctrl-G 专家 · / 操作 · F7 暂停'
        if size.columns < 65:
            return ' Enter 发送 · Ctrl-G 专家 · / 操作\n F6 停回复 · F7 暂停 · Esc 返回'
        return (' Enter 发送 · Alt-Enter 换行 · Ctrl-G 专家\n'
                ' F2 消息 · F3 阅读 · F4 侧栏 · F6 停回复 · F7 暂停 · / 操作')

    def _bindings(self):
        bindings = self.composer_bindings()
        bindings.add('escape')(lambda event: self._escape())
        bindings.add('c-g')(lambda event: self._open_view('experts'))
        bindings.add('f2')(lambda event: self._open_view('queue'))
        bindings.add('f3')(lambda event: self._open_view('pinned', 'history'))
        bindings.add('pageup')(lambda event: self._open_view('pinned', 'history'))
        bindings.add('f4')(lambda event: self._open_view('pinned'))
        bindings.add('c-l')(lambda event: self._latest())
        bindings.add('tab', filter=has_focus(self.input))(lambda event: self.composer.complete())
        return bindings

    def composer_bindings(self):
        bindings = KeyBindings()
        bindings.add('enter', filter=has_focus(self.input))(lambda event: self._submit())
        bindings.add('escape', 'enter', filter=has_focus(self.input))(
            lambda event: self.input.buffer.insert_text('\n'))
        bindings.add('c-p', filter=has_focus(self.input))(lambda event: self.input.buffer.history_backward())
        bindings.add('c-n', filter=has_focus(self.input))(lambda event: self.input.buffer.history_forward())
        bindings.add('f6')(lambda event: self._action(self.controller.stop_reply))
        bindings.add('f7')(lambda event: self._action(self.controller.pause))
        bindings.add('c-c')(lambda event: self._action(self.controller.interrupt))
        bindings.add('c-d')(lambda event: self._action(
            lambda: self.controller.exit(source='keyboard_eof')))
        return bindings

    def _escape(self):
        self.composer.escape()
        self.controller.choosing = []
        self.controller.awaiting_goal = False
        self.app.invalidate()

    def _main_entries(self):
        projection = self.projections.setdefault(self.controller.transcript, ConversationProjection())
        return projection.update(self.controller)

    def _open_view(self, kind, identifier=None):
        if self.reader_active:
            return
        if kind == 'pinned' and identifier != 'history' and self.app.output.get_size().columns < 110:
            kind = 'experts'
        self.reader_active = True
        self.reader_task = self.app.create_background_task(self._read_view(kind, identifier))

    async def _read_view(self, kind, identifier):
        try:
            # Only the child application owns terminal input/output while its alternate screen is open.
            async with self.terminal_lock:
                await self._view_on_terminal(kind, identifier)
        except Exception as error:
            self.controller.notice('视图打开失败：' + str(error))
        finally:
            self.reader_active = False
            self.active_view = None
            self.controller.agent_id, self.controller.details_request = None, None
            self.app.invalidate()

    async def _view_on_terminal(self, kind, identifier):
        with set_app(self.app):
            async with in_terminal():
                await self._view_loop(kind, identifier)

    async def _view_loop(self, kind, identifier):
        origin = kind
        views = {'experts': self.reader, 'queue': self.queue, 'pinned': self.pinned}
        while True:
            self.active_view = views[kind]
            result = await self.active_view.run(identifier)
            if result and result[0] == 'edit':
                self._action(lambda: self.composer.edit(result[1]))
                result = None
            if result:
                kind, identifier = result
            elif origin == 'pinned' and kind != 'pinned' and not self.controller.exiting:
                kind, identifier = 'pinned', None
            else:
                return

    def _latest(self):
        self.app.invalidate()

    def _sync_reader(self):
        if self.reader_context is not self.controller.transcript:
            if self.active_view and self.active_view.app.is_running:
                self.active_view.app.exit()
            self.reader.reset_context()
            self.reader_context = self.controller.transcript
            self.pinned.reset()
            self.composer.sync(self.controller.conversation)
        request = self.controller.details_request
        if request in ('members', 'timeline', 'queue'):
            self.controller.details_request = None
            kind = 'queue' if request == 'queue' else 'experts'
            identifier = self.controller.agent_id if request == 'timeline' else None
            if self.active_view and self.active_view.app.is_running:
                self.active_view.app.exit(result=(kind, identifier))
            else:
                self._open_view(kind, identifier)
        elif request and request.startswith('edit:'):
            self.controller.details_request = None
            message = next((row for row in self.controller.queued_messages()
                            if row['message_id'] == request[5:]), None)
            if message:
                self._action(lambda: self.composer.edit(message))
            else:
                self.controller.notice('消息已开始处理或不存在；请发送新消息补充。')
        if self.active_view:
            self.active_view.refresh()

    def _submit(self):
        if self.composer.select_completion():
            return
        text = self.input.text
        prior_ack = self.controller.message_ack_count
        prior = self.controller.transcript.user_keys()
        try:
            if self.composer.edit_id:
                self.controller.edit_queued(self.composer.edit_id, text)
            else:
                self.controller.submit(text)
        except Exception as error:
            saved = (self.controller.message_ack_count != prior_ack
                     or bool(self.controller.transcript.user_keys() - prior))
            if saved:
                self.composer.accepted()
            prefix = '输入已保存，后续操作未完成：' if saved else ''
            self.controller.notice(prefix + str(error))
        else:
            self.composer.accepted()
        self.app.invalidate()

    def _action(self, action, *, invalidate=True):
        try:
            action()
        except Exception as error:
            self.controller.notice(str(error))
        if invalidate:
            self.app.invalidate()

    def _pending_output(self):
        if self.reader_active:
            return ''
        controller, blocks = self.controller, []
        context = controller.transcript
        if context != self.context:
            blocks.append(f'\n{self._title()}\n')
            self.context = context
        transcript = self.transcripts.setdefault(context, ScrollbackTranscript())
        responding = controller.working or controller.dialogue.working
        blocks.append(transcript.render(self._main_entries(), flush=not responding))
        return display_text(''.join(blocks))

    async def _flush(self):
        if self.reader_active:
            return
        async with self.terminal_lock:
            text = self._pending_output()
            if text:
                await self._write_output(text)

    async def _append(self, text, *, markdown=True):
        async with self.terminal_lock:
            if not self.reader_active:
                await self._write_output(text, markdown=markdown)

    async def _write_output(self, text, *, markdown=True):
        if self.app.output.responds_to_cpr:
            await self.app.renderer.wait_for_cpr_responses()
        self.app.renderer.erase()
        if markdown:
            text = markdown_ansi(text, self.app.output.get_size().columns)
        print_formatted_text(self.app.output, text, self.app.style)
        if not self.app.is_done:
            self.app.renderer.request_absolute_cursor_position()
            self.app.invalidate()

    def _poll_sync(self):
        self._action(self.controller.poll, invalidate=False)

    def _refresh_footer(self):
        footer = self._summary(), self._agents(), self._hint(), self._streaming()
        if footer != self.footer:
            self.footer = footer
            self.app.invalidate()

    async def _run_poll_once(self):
        try:
            await asyncio.to_thread(self._poll_sync)
            self._sync_reader()
            await self._flush()
            self._refresh_footer()
        finally:
            self._poll_running = False
            self._last_poll_finished = time.monotonic()

    async def _poll(self):
        await self._append(self._logo() + '\n', markdown=False)
        self._last_poll_finished = 0.0
        while True:
            now = time.monotonic()
            if not self._poll_running and (now - self._last_poll_finished) >= self.POLL_INTERVAL_S:
                self._poll_running = True
                self._poll_task = self.app.create_background_task(self._run_poll_once())
            else:
                self._refresh_footer()
            if self.controller.ready_to_exit and not self._poll_running:
                if self.active_view and self.active_view.app.is_running:
                    self.active_view.app.exit()
                elif not self.reader_active:
                    self.app.exit(result=self.controller.exit_code)
                    return
            await asyncio.sleep(self.SPINNER_INTERVAL_S)

    def run(self):
        return self.app.run(pre_run=lambda: self.app.create_background_task(self._poll()))
