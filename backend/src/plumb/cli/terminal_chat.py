"""Interactive conversation controls over the shared service, with one owned run at a time."""

import io
import time
from pathlib import Path
from threading import Event, RLock, Thread
from uuid import uuid4

from plumb.cli.dialogue_controller import DialogueController
from plumb.cli.delivery_display import publication_text
from plumb.cli.chat_commands import known_command
from plumb.cli.conversation_receipts import action_for_message, pending_authorization, project_dialogue_receipts
from plumb.cli.leader_inputs import project_leader_inputs
from plumb.cli.research_members import research_handoffs, research_questions
from plumb.cli.terminal_render import (
    Transcript, conversation_reply, extract_zero_day_findings, report_text, status_label, status_text,
)
from plumb.cli.terminal_runner import _save_report
from plumb.cli.terminal_settings import configure
from plumb.cli.usage_display import dialogue_usage_text
from plumb.cli.trace_display import trace_text


HELP = (
    '随时与 Leader 提问、讨论或提出执行请求；研究中的专家继续执行。\n'
    '研究暂停、阻塞、停止或完成后仍可对话；讨论不会自动恢复研究。\n\n'
    '/new [标题] 新会话 · /goal 目标 持续研究 · /resume [会话或任务] 打开历史\n'
    '/agents 查看专家 · /agent ID 查看完整过程 · /agent main 返回主对话\n'
    '/questions 待验证问题 · /trace [任务ID] 专家调用链路与耗时\n'
    '/status 状态 · /report 报告 · /continue 继续 · /pause 暂停 · /stop 终止任务\n'
    '/retry-publication 重试严格成果发布，不恢复研究\n'
    '/configure 授权配置 · /exit 暂停清理后退出\n\n'
    '/queue 待处理消息 · /edit 消息ID [新正文] 编辑 · /withdraw 消息ID 撤回\n'
    '/reply-stop 仅停止本次回复；不暂停研究，不撤销已生效的安排\n'
    '/retry [消息ID] 重试回复 · /apply [消息ID] 执行待处理请求 · /dismiss [消息ID] 忽略消息\n\n'
    '首次 Ctrl-C 暂停研究；2 秒内再按退出。Esc 返回或取消当前选择，不暂停研究。\n'
    'Alt-Enter 换行；Ctrl-P/N 召回输入历史；Tab 选择斜杠命令。\n'
    '宽屏侧栏中，非命令补全时 Tab 切换焦点，Shift-Tab 反向切换。\n'
    'Ctrl-G 专家 · F2 待处理消息 · F3 阅读主对话 · F4 宽屏专家侧栏。\n'
    'F6 停止本次回复 · F7 暂停研究；Esc 关闭菜单、取消编辑或历史选择。\n'
    '专家页实时更新，向上阅读时保留位置；End 跟随最新，Esc 返回并保留草稿。\n'
    '专家过程 a 查看产物、e 打开原始证据；选中工具记录后 c 复制完整记录、x 显式导出。\n'
    '方向键或 PgUp/PgDn 翻阅；主对话保留终端历史。'
)
_SETTLED = {'paused', 'blocked', 'completed', 'cancelled', 'failed', 'budget_exhausted'}


class ChatController:
    def __init__(self, terminal, *, diagnostics=None):
        self.terminal = terminal
        self.diagnostics = diagnostics
        self.conversation = None
        self.transcript = Transcript()
        self.state, self.agents, self.cursors = {}, [], {}
        self.worker, self.done, self.run_error = None, Event(), None
        self.publication_worker = None
        self.run_task_id, self.run_conversation_id, self.requested_run = None, None, None
        self.dialogue = DialogueController(self)
        self.agent_id = None
        self.expanded = False
        self.details_request = None
        self.exiting = False
        self.interrupted = False
        self._interrupt_until = 0
        self.pending = None
        self.pending_message_id = None
        self.pending_proposal_turn_id = None
        self.authorization_action = None
        self.action_error = None
        self.awaiting_goal = False
        self.choosing = []
        self._choosing_until = 0
        self.stream_error = None
        self._last_status, self.state_since = None, None
        self.message_submissions = {}
        self.message_edits = {}
        self.message_ack_count = 0
        self._io_lock = RLock()
        self.poll_version = 0
        self._last_task_version = None
        self._last_task_version_id = None
        self._cached_zero_days = []
        self._conversation_generation = 0

    @property
    def task_id(self):
        return self.conversation['task_id'] if self.conversation else None

    @property
    def working(self):
        return self.worker is not None

    @property
    def ctrl_c_armed(self):
        return time.monotonic() < self._interrupt_until

    def disarm_interrupt(self):
        self._interrupt_until = 0

    @property
    def selected_agent(self):
        return next((agent for agent in self.agents if agent['agent_id'] == self.agent_id), None)

    @property
    def cleanup_unconfirmed(self):
        # Returning from the owned worker does not prove its executor process group was cleaned.
        return not self.working and self.state.get('status') in ('pausing', 'cancelling')

    @property
    def exit_code(self):
        return 1 if self.cleanup_unconfirmed or self.dialogue.cleanup_unconfirmed else 0

    @property
    def exit_message(self):
        if self.dialogue.cleanup_unconfirmed:
            return ('本次交互已结束，但本次 Leader 回复的执行清理未确认；原消息和占用记录已保留，'
                    '没有重新发起回答或研究。')
        return (f'本次交互已结束，但任务 {self.task_id} 的执行清理未确认；'
                f'任务仍保持 {self.state.get("status")}，没有释放执行槽或恢复任务。'
                '可能仍有残留进程，请先处理清理失败。')

    @property
    def ready_to_exit(self):
        if not self.exiting or self.working or self.dialogue.working:
            return False
        if self.publication_worker is not None and self.publication_worker.is_alive():
            return False
        return not self.task_id or self.state.get('status') in _SETTLED or self.cleanup_unconfirmed

    def notice(self, text):
        self.transcript.notice(text, time.time())
        self.poll_version += 1

    def submit(self, text):
        with self._io_lock:
            if self.exiting:
                return
            self.disarm_interrupt()
            if known_command(text):
                self.command(text)
                self.poll_version += 1
                return
            if self.pending is not None:
                self._configure(text)
                self.poll_version += 1
                return
            if self.awaiting_goal and text.strip():
                self.awaiting_goal = False
                self.post(text.strip(), (text.strip(),))
                self.poll_version += 1
                return
            if self.choosing and time.monotonic() < self._choosing_until and text.strip().isdigit():
                self.resume(text.strip())
                self.poll_version += 1
                return
            if text.strip():
                self.choosing = []
                self.post(text.strip())
                self.poll_version += 1

    def post(self, text, criteria=()):
        self.choosing = []
        service = self.terminal._service()
        if self.conversation is None:
            self._open(service.new_conversation())
        if criteria:
            self.apply_action('start', text=text, criteria=criteria)
            return
        key = (self.conversation['conversation_id'], text)
        submission_id = self.message_submissions.setdefault(key, str(uuid4()))
        message = service.post_message(key[0], text, agent_id=None, submission_id=submission_id)
        self.message_ack_count += 1
        del self.message_submissions[key]
        self.transcript.message(message)
        self.dialogue.allow_next_reply()
        self._messages(service)
        self.dialogue.poll(service)

    def apply_action(self, action, *, text='', criteria=(), message_id=None, proposal_turn_id=None):
        settings = self.terminal.settings.as_dict() if self.terminal.settings else None
        result = self.terminal._service().request_conversation_action(
            self.conversation['conversation_id'], action=action, text=text, settings=settings,
            goal_criteria=criteria, message_id=message_id, proposal_turn_id=proposal_turn_id)
        self.conversation = result['conversation']
        self.terminal.task_id = self.task_id
        self._last_task_version = None
        self.action_error = result.get('reason') if result['status'] in ('rejected', 'uncertain') else None
        if result['status'] == 'needs_authorization':
            self.authorization_action = {'action': action, 'text': text, 'criteria': criteria,
                                         'message_id': result.get('message_id', message_id),
                                         'proposal_turn_id': result.get('proposal_turn_id', proposal_turn_id)}
            self.notice('开始研究需要明确读取授权。可用 /configure 配置后执行这项请求；现在仍可继续讨论。')
            return
        self.authorization_action = None
        if result.get('reason'):
            self.notice(result['reason'])
        if result.get('run_required') or result.get('resume_dispatch'):
            self.terminal._service().enqueue_conversation_action(result['action_id'])
            self.requested_run = (result['task_id'], result['action_id'])
            self._launch_requested()

    def _launch_requested(self):
        if self.requested_run and not self.working and not self.exiting:
            task_id, action_id = self.requested_run
            self.requested_run = None
            self._launch(task_id, action_id=action_id)

    def _launch(self, task_id=None, *, action_id=None):
        self.done = Event()
        self.run_error = None
        self.interrupted = False
        self.disarm_interrupt()
        self.run_task_id = task_id or self.task_id
        self.run_conversation_id = self.conversation['conversation_id']
        self.worker = Thread(target=self._run, args=(self.run_task_id, action_id),
                             name=f'plumb-chat-{self.run_task_id}', daemon=False)
        self.worker.start()

    def _run(self, task_id, action_id=None):
        try:
            if action_id:
                result = self.terminal._service().run_conversation_action(action_id)
                self.run_error = result.get('error')
            else:
                self.terminal._service().run(task_id)
        except Exception as error:
            self.run_error = str(error)
        finally:
            self.done.set()

    def poll(self):
        with self._io_lock:
            if self.diagnostics is not None:
                for notice in self.diagnostics.take_notices():
                    self.notice(notice)
            if self.conversation is None:
                return
            generation = self._conversation_generation
            service = self.terminal._service()
            self._messages(service)
            if self._conversation_generation != generation:
                return
            if self.task_id:
                self._poll_research(service)
            self.dialogue.poll(service)
            self._launch_requested()
            self.poll_version += 1

    def _task_version(self, service):
        repo = getattr(getattr(service, '_store', None), '_repo', None)
        version_fn = getattr(repo, 'task_version', None)
        if not callable(version_fn):
            return None
        try:
            return version_fn(self.task_id)
        except TypeError:
            try:
                return version_fn()
            except Exception:
                return None
        except Exception:
            return None

    def _refresh_zero_days(self, service, state):
        if not isinstance(state, dict) or not state.get('task_id'):
            self._cached_zero_days = []
            return
        if any(key in state for key in ('zero_day_outputs', 'zero_day_output', 'zero_day_exported',
                                        'zero_day_events', 'events')):
            self._cached_zero_days = []
            return
        store = getattr(service, '_store', None)
        if store is None or not hasattr(store, 'list_events'):
            self._cached_zero_days = []
            return
        try:
            try:
                events = store.list_events(
                    state['task_id'], kinds=('zero_day_exported', 'zero_day_retracted'),
                )
            except TypeError:
                events = store.list_events(state['task_id'])
        except Exception:
            return
        self._cached_zero_days = extract_zero_day_findings({'events': events})

    def _poll_research(self, service):
        worker_finished = False
        if self.worker is not None and self.done.is_set():
            self.worker.join()
            self.worker = None
            self._finished(service)
            worker_finished = True
        current_version = self._task_version(service)
        unchanged = (
            not worker_finished
            and current_version is not None
            and self.state.get('task_id') == self.task_id
            and self._last_task_version_id == self.task_id
            and current_version == self._last_task_version
        )
        if not unchanged:
            state = service.status(self.task_id)
            if hasattr(service, 'progress'):
                state['progress'] = service.progress(self.task_id)
            agents = service.agents(self.task_id)
            state['research_members'] = agents
            state['research_handoffs'] = research_handoffs(agents, state)
            self.agents = agents
            self.state = state
            self._note_status_change()
            self._refresh_zero_days(service, state)
            project_leader_inputs(self.transcript, state.get('leader_inputs', ()), time.time())
            if current_version is not None:
                self._last_task_version = current_version
                self._last_task_version_id = self.task_id
            elif isinstance(state, dict) and 'task_version' in state:
                self._last_task_version = state['task_version']
                self._last_task_version_id = self.task_id
        self._stream(service)
        if worker_finished:
            self._messages(service)

    def _member_state(self):
        self.state['research_members'] = self.agents
        self.state['research_handoffs'] = research_handoffs(self.agents, self.state)

    def _note_status_change(self):
        """Timestamp each observed status so the working row can show elapsed time."""
        status = self.state.get('status')
        if status != self._last_status:
            self._last_status, self.state_since = status, time.monotonic()

    def _stream(self, service):
        try:
            result = service.stream(self.task_id, cursors=self.cursors or None)
        except Exception as error:
            if str(error) != self.stream_error:
                self.notice(f'实时消息暂不可用：{error}。研究状态仍可查看。')
                self.stream_error = str(error)
            return
        self.stream_error = None
        for frame in result['events']:
            self.transcript.frame(frame)
        self.cursors = result['cursors']

    def _messages(self, service):
        self.conversation = service.open_conversation(self.conversation['conversation_id'])
        for message in self.conversation['messages']:
            self.transcript.message(message)
        project_dialogue_receipts(self.transcript, self.conversation['messages'])
        self.authorization_action = pending_authorization(self.conversation['messages'], self.authorization_action)
        project_leader_inputs(self.transcript, self.state.get('leader_inputs', ()), time.time())

    def _finished(self, service):
        report = service.report(self.run_task_id)
        summary = conversation_reply(report)
        if self.run_error:
            summary += '\n\n执行失败：' + self.run_error
            if report['status'] in ('pausing', 'cancelling'):
                summary += ('\n\n输入 /continue 可重新检查执行清理，确认后才会继续研究；'
                            '已用 /stop 终止的任务需要 /new。')
        try:
            path = _save_report(report, self.run_task_id, Path(self.terminal.args.workspace) / 'terminal-reports')
            summary += f'\n\n[完整研究报告]({path})'
        except OSError as error:
            summary += f'\n\n报告保存失败：{error}'
        reply = service.record_reply(self.run_conversation_id, summary, kind='summary', task_id=self.run_task_id)
        self.transcript.message(reply)

    def _open(self, view):
        self._conversation_generation += 1
        self.conversation = view
        self.terminal.task_id = view['task_id']
        self.transcript, self.cursors = Transcript(), {}
        self.state, self.agents, self.agent_id = {}, [], None
        self._last_task_version, self._last_task_version_id = None, None
        self._cached_zero_days = []
        self.details_request = None
        self._last_status, self.state_since = None, None
        self.choosing = []
        self.pending, self.awaiting_goal = None, False
        self.pending_message_id, self.pending_proposal_turn_id = None, None
        self.authorization_action = None
        self.disarm_interrupt()
        self.action_error = None
        self.dialogue.reset()
        for message in view['messages']:
            self.transcript.message(message)
        if self.task_id:
            self.notice(f'已打开任务 {self.task_id} 的对话。可以继续提问或讨论；/continue 明确继续研究。')
        else:
            self.notice('新对话已就绪。可以先讨论，明确请求后再开始研究；/resume 打开历史。')
        self.poll()

    def _idle_for_switch(self):
        if self.dialogue.working:
            raise ValueError('Leader 正在回复；请等待回复结束后切换会话。')
        if self.working or self.state.get('status') in ('pausing', 'cancelling'):
            raise ValueError('请先 Ctrl-C 暂停当前研究，等待清理完成后再切换会话。')

    def new(self, title=''):
        self._idle_for_switch()
        self._open(self.terminal._service().new_conversation(title=title))

    def resume(self, identifier=''):
        self._idle_for_switch()
        service = self.terminal._service()
        if not identifier:
            self.choosing = service.list_conversations()
            self._choosing_until = time.monotonic() + 30
            rows = [f'{i}. {row["title"] or "未命名会话"} · {status_label(row["status"])}'
                    f' · {row["conversation_id"]}' for i, row in enumerate(self.choosing, 1)]
            self.notice('30 秒内输入序号选择历史会话，或使用 /resume ID；其他正文会结束选择：\n\n' + '\n'.join(rows)
                        if rows else '还没有历史会话。')
            return
        if identifier.isdigit() and self.choosing and time.monotonic() < self._choosing_until:
            number = int(identifier)
            if not 1 <= number <= len(self.choosing):
                raise ValueError('请选择列表中的会话序号。')
            identifier = self.choosing[number - 1]['conversation_id']
        self._open(service.open_conversation(identifier))

    def interrupt(self, *, source='keyboard_interrupt'):
        if self.exiting:
            return
        if self.ctrl_c_armed:
            self.exit(source=source)
            return
        self._interrupt_until = time.monotonic() + 2
        self.notice('2 秒内再次按 Ctrl-C 退出；退出前会等待执行清理确认。')
        self.pause(source=source)

    def stop_reply(self):
        with self._io_lock:
            stopped = self.dialogue.stop(self.terminal._service())
            self.notice(self.dialogue.reply_state_text + '；未请求暂停或终止研究，未处理输入仍需评估。'
                        if stopped else '当前没有本终端持有的回复；待处理消息保留，研究状态未改变。')

    def queued_messages(self):
        from plumb.persistence.dialogue_state import queued_input

        return [row for row in (self.conversation or {}).get('messages', ()) if queued_input(row)]

    def show_queue(self):
        rows = self.queued_messages()
        self.notice('\n'.join(f'{row["message_id"]} · 等待认领 · {row["text"]}' for row in rows)
                    or '没有尚未认领的消息。')
        self.details_request = 'queue'

    def edit_command(self, argument):
        values = argument.split(maxsplit=1)
        if not values:
            raise ValueError('用 /queue 查看消息，再输入 /edit 消息ID 新正文。')
        if len(values) == 1:
            if not any(row['message_id'] == values[0] for row in self.queued_messages()):
                raise ValueError('消息已被认领或处理；请发送新的补充。')
            self.details_request = 'edit:' + values[0]
            self.notice('编辑尚未认领的消息；命令行也可输入 /edit 消息ID 新正文。')
            return
        self.edit_queued(values[0], values[1])

    def edit_queued(self, message_id, text):
        with self._io_lock:
            if not self.conversation:
                raise ValueError('当前没有对话消息。')
            identifier = self.conversation['conversation_id']
            key = identifier, message_id, text
            submission = self.message_edits.setdefault(key, str(uuid4()))
            service = self.terminal._service()
            result = service.edit_queued_message(identifier, message_id, text, submission_id=submission)
            del self.message_edits[key]
            self.message_ack_count += 1
            self.transcript.message(result)
            self._messages(service)
            self.notice('编辑已保存为新消息；原文保留，等待 Lead 认领后评估。')
            return result

    def withdraw_queued(self, message_id):
        with self._io_lock:
            if not self.conversation or not message_id:
                raise ValueError('请用 /queue 查看消息，再输入 /withdraw 消息ID。')
            service = self.terminal._service()
            result = service.withdraw_queued_message(self.conversation['conversation_id'], message_id)
            self._messages(service)
            self.notice('已撤回尚未认领的消息；原文保留，已生效的历史安排未改变。')
            return result

    def pause(self, *, source='command_pause', error_type=None):
        with self._io_lock:
            self.interrupted = True
            if not self.task_id:
                self.notice('当前没有正在执行的研究。')
                return
            self._last_task_version = None
            self.state = self.terminal._service().pause(self.task_id, source=source, error_type=error_type)
            reason = (self.state.get('pause') or {}).get('reason', '')
            if self.state['status'] == 'pausing':
                self.notice('已请求暂停；等待执行退出和清理确认后，可以继续当前研究。' + reason)
            elif self.state['status'] == 'paused':
                self.notice('研究已暂停；输入 /continue 可以继续。' + reason)
            else:
                self.notice('当前没有正在执行的研究。')

    def stop(self):
        with self._io_lock:
            if not self.task_id:
                raise ValueError('当前会话尚未创建研究任务。')
            self.interrupted = True
            self._last_task_version = None
            self.state = self.terminal._service().stop(self.task_id)
            self.notice('已请求终止任务。此任务的授权将停止，后续研究请创建新任务。')

    def continue_run(self):
        with self._io_lock:
            if not self.task_id:
                raise ValueError('当前会话尚未创建研究任务。')
            self._last_task_version = None
            if self.working:
                self.state = self.terminal._service().status(self.task_id)
                if (self.state.get('planning') or {}).get('state') != 'blocked':
                    raise ValueError('当前研究仍在执行；补充消息会进入当前会话。')
                self.state = self.terminal._service().continue_conversation(self.conversation['conversation_id'])
                self.notice('已请求重新规划；现有专家继续执行，仍由当前协调器处理。')
                return
            self.state = self.terminal._service().continue_conversation(self.conversation['conversation_id'])
            self._launch()

    def exit(self, *, source='command_exit', error_type=None):
        with self._io_lock:
            if self.exiting:
                return
            self.exiting = True
            self.poll_version += 1
            self.dialogue.cancel_owned(self.terminal._service())
            if self.state.get('status') in ('pausing', 'cancelling'):
                return
            if self.task_id and (self.working or self.state.get('status') not in _SETTLED):
                self.pause(source=source, error_type=error_type)

    def select_agent(self, identifier):
        if identifier in ('', 'main', 'leader', 'Leader', '主对话'):
            self.agent_id = None
            self.details_request = None
            return
        selected = self._find_agent(identifier)
        if selected['role'] == 'lead':
            self.select_agent('main')
            return
        self.agent_id = selected['agent_id']
        self.details_request = 'timeline'

    def _find_agent(self, identifier):
        selected = [agent for agent in self.agents
                    if identifier in (agent['agent_id'], agent['expert_id'])]
        if len(selected) != 1:
            raise ValueError('请用 /agents 查看成员，使用唯一的 Agent ID 选择；同类成员不能混选。')
        return selected[0]

    def agent_list(self):
        self.details_request = 'members'

    def read_artifact(self, reference):
        if self.selected_agent is None:
            raise ValueError('请先选择产物所属专家。')
        return self.terminal._service().agent_artifact(self.task_id, self.agent_id, reference)

    def read_evidence(self, reference):
        if self.selected_agent is None:
            raise ValueError('请先选择证据所属专家。')
        return self.terminal._service().agent_evidence(self.task_id, self.agent_id, reference)

    def command(self, text):
        words = text.split(maxsplit=1)
        command, argument = words[0], words[1].strip() if len(words) > 1 else ''
        handlers = {'/new': lambda: self.new(argument), '/resume': lambda: self.resume(argument),
                    '/agent': lambda: self.select_agent(argument), '/agents': self.agent_list,
                    '/experts': self.agent_list, '/reply-stop': self.stop_reply,
                    '/queue': self.show_queue, '/edit': lambda: self.edit_command(argument),
                    '/withdraw': lambda: self.withdraw_queued(argument),
                    '/questions': lambda: self.notice(research_questions(self.agents, self.state)),
                    '/pause': self.pause, '/stop': self.stop, '/exit': self.exit, '/quit': self.exit,
                    '/continue': self.continue_run,
                    '/retry': lambda: self.dialogue.retry(argument),
                    '/apply': lambda: self.apply_message_action(argument),
                    '/dismiss': lambda: self.dialogue.dismiss(argument),
                    '/help': lambda: self.notice(HELP), '/tools': self.toggle_tools,
                    '/status': lambda: self.notice(status_text(self.state)), '/report': self.report,
                    '/retry-publication': self.retry_publication,
                    '/trace': lambda: self.trace(argument),
                    '/configure': self.request_configuration, '/config': self.request_configuration,
                    '/goal': lambda: self.goal(argument)}
        if command not in handlers:
            raise ValueError('未知命令，输入 /help 查看。')
        handlers[command]()

    def goal(self, prompt):
        if not prompt:
            self.awaiting_goal = True
            self.notice('请输入目标与期望结果，原文将作为固定验收标准。')
            return
        self.post(prompt, (prompt,))

    def apply_message_action(self, identifier=''):
        if not self.conversation:
            raise ValueError('当前没有对话消息。')
        self.apply_action(**action_for_message(self.conversation['messages'], identifier))

    def report(self):
        if self.conversation is None:
            self.notice('当前没有对话。请用 /new 新建或 /resume 打开历史。')
            return
        service = self.terminal._service()
        view = service.conversation_usage(self.conversation['conversation_id'])
        sections = [dialogue_usage_text(view['usage'])]
        if task_id := view['current_task_id']:
            sections.append('当前研究任务报告\n' + report_text(service.report(task_id)))
        self.notice('\n\n'.join(sections))

    def trace(self, identifier=''):
        task_id = identifier or self.task_id
        if not task_id:
            self.notice('当前对话尚无研究任务；可用 /trace TASK_ID 查看已知任务的调用记录。')
            return
        self.notice(trace_text(self.terminal._service().trace(task_id)))

    def retry_publication(self):
        if not self.task_id:
            raise ValueError('当前会话尚未创建研究任务。')
        if self.publication_worker is not None and self.publication_worker.is_alive():
            raise ValueError('严格成果发布正在检查，请等待本次结果。')
        service = self.terminal._service()
        self.publication_worker = Thread(
            target=self._retry_publication, args=(service, self.task_id, self.transcript),
            name=f'plumb-publication-{self.task_id}', daemon=False)
        self.notice('正在重新检查严格发布条件并生成符合条件的成果。研究状态保持原样。')
        self.publication_worker.start()

    def _retry_publication(self, service, task_id, transcript):
        try:
            result = service.retry_publication(task_id)
            text = publication_text(result['publication'])
        except Exception as error:
            text = '严格成果发布重试失败：' + str(error)
        # Publish into the originating conversation even if the user switched views.
        # Local package I/O never holds the chat lock or delays a research pause request.
        with self._io_lock:
            transcript.notice(f'任务 {task_id}\n{text}', time.time())
            self.poll_version += 1

    def toggle_tools(self):
        self.details_request = 'timeline' if self.selected_agent else 'members'

    def request_configuration(self):
        self._idle_for_switch()
        action = self.authorization_action or {}
        self.pending = (action.get('text', ''), action.get('criteria', ()))
        self.pending_message_id = action.get('message_id')
        self.pending_proposal_turn_id = action.get('proposal_turn_id')
        roots = self.terminal.settings.read_roots if self.terminal.settings else (str(Path.cwd()),)
        self.notice('请输入允许读取的本地路径；直接回车保留：\n' + '\n'.join(roots))

    def _configure(self, text):
        output = io.StringIO()
        self.terminal.settings = configure(self.terminal.profile, ask=lambda _: text,
                                           out=output, current=self.terminal.settings)
        prompt, criteria = self.pending
        self.pending = None
        self.notice('授权读取范围已保存：\n' + '\n'.join(self.terminal.settings.read_roots))
        if prompt:
            self.apply_action('start', text=prompt, criteria=criteria, message_id=self.pending_message_id,
                              proposal_turn_id=self.pending_proposal_turn_id)
        self.pending_message_id, self.pending_proposal_turn_id = None, None
