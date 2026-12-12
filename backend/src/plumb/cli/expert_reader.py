"""A searchable alternate-screen expert reader, separate from the main conversation."""

import re

from prompt_toolkit.application import Application
from prompt_toolkit.data_structures import Point
from prompt_toolkit.filters import Condition, has_focus
from prompt_toolkit.key_binding import KeyBindings
from prompt_toolkit.layout import ConditionalContainer, HSplit, Layout, Window
from prompt_toolkit.layout.controls import FormattedTextControl
from prompt_toolkit.layout.margins import ScrollbarMargin
from prompt_toolkit.styles import Style
from prompt_toolkit.utils import get_cwidth
from prompt_toolkit.widgets import TextArea
from rich.text import Text

from plumb.cli.expert_content import timeline_blocks
from plumb.cli.expert_document import ReaderDocument
from plumb.cli.expert_projection import current_work
from plumb.cli.expert_transfer import copy_record, export_record, record_text
from plumb.cli.member_browser import FILTERS, MemberBrowser
from plumb.cli.research_members import member_name, member_status
from plumb.cli.scrollback import display_text
from plumb.service.source_reports import ArtifactNotFound


class ExpertReader:
    def __init__(self, controller, *, input, output):
        self.controller = controller
        self.browser, self.documents, self.expanded = MemberBrowser(), {}, {}
        self.positions, self.queries = {}, {}
        self.mode, self.artifact, self.error = 'members', None, ''
        self.choices, self.artifact_choice, self.choices_top = None, 0, 0
        self.searching, self.return_view = False, 'members'
        self._last_input_sig, self._last_refresh_sig = None, None
        self.search = TextArea(height=1, multiline=False, prompt='查找 › ')
        self.search.buffer.on_text_changed += self._search_changed
        self.control = FormattedTextControl(self._body, focusable=True, show_cursor=False,
                                           get_cursor_position=self._cursor)
        self.window = Window(self.control, wrap_lines=False, always_hide_cursor=True,
                             right_margins=[ScrollbarMargin(display_arrows=True)])
        self.app = Application(layout=Layout(self._layout(), self.window), key_bindings=self._bindings(),
            input=input, output=output, full_screen=True, mouse_support=False, erase_when_done=True,
            style=Style.from_dict({'heading': 'bold ansicyan', 'hint': 'ansibrightblack',
                                  'cursor': 'ansicyan'}))
        self.app.ttimeoutlen, self.app.timeoutlen = 0.05, 0.25

    def _layout(self):
        return HSplit([Window(FormattedTextControl(self._title), height=1, style='class:heading'),
                       self.window, ConditionalContainer(self.search, filter=Condition(lambda: self.searching)),
                       Window(FormattedTextControl(self._hint), height=lambda: len(self._hint().splitlines()),
                              style='class:hint')])

    def reset_context(self):
        self.documents.clear()
        self.expanded.clear()
        self.positions.clear()
        self.queries.clear()
        self.browser = MemberBrowser()
        self.mode, self.artifact, self.choices, self.error = 'members', None, None, ''
        self.searching = False
        self._last_input_sig, self._last_refresh_sig = None, None

    @property
    def document(self):
        if self.artifact is not None:
            return self.artifact['document']
        return self.documents.setdefault(self.browser.agent_id, ReaderDocument())

    def _body(self):
        size = self.app.output.get_size()
        width = max(1, size.columns - 1)
        if self.mode == 'members':
            return [('', display_text('\n'.join(self.browser.lines(width))))]
        if self.choices is not None and self.artifact is None:
            return self._artifact_list(width)
        viewport_rows = max(20, size.rows - 4)
        return self.document.fragments(viewport_rows=viewport_rows, scroll_top=self.window.vertical_scroll)

    def _cursor(self):
        line = self.browser.cursor_line if self.mode == 'members' else self.document.cursor
        if self.choices is not None and self.artifact is None:
            line = self.artifact_choice
        return Point(x=0, y=line)

    def _title(self):
        if self.mode == 'members':
            label = dict(FILTERS)[self.browser.filter]
            return self._fit(' ' + self.browser.summary() + f' · 筛选：{label} · 显示 {len(self.browser.visible)} 位')
        if self.artifact is not None:
            status = self.artifact['result']['status']
            label = {'accepted': '已接纳', 'submitted': '已提交', 'staged': '已暂存',
                     'evidence': '原始证据（可读不等于验收）'}.get(status, status)
            return self._fit(' 记录 · ' + label + ' · ' + self.artifact['name'])
        if self.choices is not None:
            kind = '原始证据' if self.choices[0]['status'] == 'evidence' else '产物'
            return self._fit(f' {kind} · {len(self.choices)} 份 · 选择后读取完整内容')
        agent = self.browser.agent
        name = member_name(agent, self.browser.agents) if agent else '专家'
        suffix = ' · 有新内容，End 查看' if self.document.new_content else ''
        follow = ' · 跟随最新' if self.document.following else ' · 保留阅读位置'
        goal = current_work(agent).get('goal', '') if agent else ''
        return self._fit(f' {name} · {member_status(agent) if agent else "等待内容"}{suffix}{follow} · {goal}')

    def _fit(self, text):
        value = Text(display_text(' '.join(text.split())))
        value.truncate(max(1, self.app.output.get_size().columns), overflow='ellipsis')
        return value.plain

    def _hint(self):
        return _wrap_hint(self._hint_text(), max(1, self.app.output.get_size().columns - 1))

    def _hint_text(self):
        if self.error:
            return ' ' + self.error + '\n/ 搜索 · Esc 返回'
        if self.searching:
            return ' 输入关键词 · Enter 确认 · Esc 结束搜索；不影响研究执行'
        if self.mode == 'members':
            return ' ↑↓ 选择 · Enter 过程 · / 搜索 · Tab 状态 · Esc 返回\nF6 停止回复 · F7 暂停研究'
        if self.artifact is not None:
            return ' ↑↓ / PgUp/PgDn 阅读 · Home 开头 · End 末尾 · Esc 返回'
        if self.choices is not None:
            return ' ↑↓ 选择记录 · Enter 阅读 · Esc 返回过程'
        block = self.document.current_block
        action = ('Enter 展开/收起' if block and block['expandable'] else
                  'Enter 选择记录' if block and block['artifacts'] else '')
        transfer = 'c 复制完整工具 · x 导出工具原文\n' if block and 'raw_record' in block else ''
        navigation = ' · '.join(value for value in (' ↑↓ 阅读', action, '/ 搜索', 'n 下一处',
            'a 产物', 'e 证据') if value)
        return navigation + '\n' + transfer + 'f 跟随 · End 最新 · Ctrl-G 总览 · Esc 返回'

    def _bindings(self):
        bindings = KeyBindings()
        body = has_focus(self.window)
        bindings.add('up', filter=body)(lambda event: self.move(-1))
        bindings.add('down', filter=body)(lambda event: self.move(1))
        bindings.add('pageup', filter=body)(lambda event: self.move(-self._page_size()))
        bindings.add('pagedown', filter=body)(lambda event: self.move(self._page_size()))
        bindings.add('home', filter=body)(lambda event: self.first())
        bindings.add('end', filter=body)(lambda event: self.latest())
        bindings.add('enter', filter=body)(lambda event: self.activate())
        bindings.add('enter', filter=has_focus(self.search))(lambda event: self.finish_search())
        bindings.add('/', filter=body)(lambda event: self.start_search())
        bindings.add('n', filter=body)(lambda event: self.find_next())
        bindings.add('N', filter=body)(lambda event: self.find_next(backward=True))
        bindings.add('a', filter=body)(lambda event: self.show_artifacts())
        bindings.add('e', filter=body)(lambda event: self.show_evidence())
        bindings.add('c', filter=body)(lambda event: self.copy_tool())
        bindings.add('x', filter=body)(lambda event: self.export_tool())
        bindings.add('f', filter=body)(lambda event: self.toggle_follow())
        bindings.add('tab', filter=body)(lambda event: self.cycle_filter())
        bindings.add('f6')(lambda event: self._control(self.controller.stop_reply))
        bindings.add('f7')(lambda event: self._control(self.controller.pause))
        bindings.add('c-g')(lambda event: self.show_members())
        bindings.add('escape')(lambda event: self.back())
        bindings.add('c-c')(lambda event: self._control(self.controller.interrupt))
        bindings.add('c-d')(lambda event: self._control(lambda: self.controller.exit(source='keyboard_eof')))
        return bindings

    def _page_size(self):
        rows = max(1, self.app.output.get_size().rows - 2 - len(self._hint().splitlines()))
        return max(1, rows // 5) if self.mode == 'members' else rows

    def move(self, delta):
        self.error = ''
        if self.mode == 'members':
            self.browser.move(delta)
        elif self.choices is not None and self.artifact is None:
            self.artifact_choice = max(0, min(len(self.choices) - 1, self.artifact_choice + delta))
        else:
            self.document.move(delta)
        self.app.invalidate()

    def first(self):
        self.move(-max(len(self.browser.visible), len(self.document.lines), len(self.choices or ())))

    def latest(self):
        if self.mode == 'members' or self.choices is not None and self.artifact is None:
            self.move(max(len(self.browser.visible), len(self.choices or ())))
        else:
            self.document.latest()
        self.app.invalidate()

    def activate(self):
        self.error = ''
        if self.mode == 'members':
            if self.browser.agent is not None:
                self._enter_timeline(return_view='members')
            return
        if self.choices is not None and self.artifact is None:
            selected = self.choices[self.artifact_choice]
            self._open_artifact(selected['reference'], evidence=selected['status'] == 'evidence')
            return
        if self.artifact is not None:
            return
        block = self.document.current_block
        if block and block['expandable']:
            self.document.following = False
            self.expanded.setdefault(self.browser.agent_id, set()).symmetric_difference_update({block['key']})
            self.refresh(announce=False)
        elif block and block['artifacts']:
            self._choose_artifacts(block['artifacts'])

    def _enter_timeline(self, *, return_view):
        self.controller.select_agent(self.browser.agent_id)
        self.controller.details_request = None
        self.mode, self.return_view = 'timeline', return_view
        self.window.vertical_scroll = self.positions.get(self.browser.agent_id, 0)
        self.refresh()

    def show_artifacts(self):
        if self.mode != 'timeline' or self.artifact is not None or self.choices is not None:
            return
        choices = {}
        ranks = {'staged': 0, 'submitted': 1, 'accepted': 2}
        for block in self._timeline_blocks():
            for row in block['artifacts']:
                if row['status'] == 'evidence':
                    continue
                previous = choices.get(row['reference'])
                if previous is None or ranks[row['status']] >= ranks[previous['status']]:
                    choices[row['reference']] = row
        if choices:
            self._choose_artifacts(list(choices.values()))
        else:
            self.error = '本专家当前没有可读取的已保存产物。'
            self.app.invalidate()

    def show_evidence(self):
        if self.mode != 'timeline' or self.artifact is not None or self.choices is not None:
            return
        references = self.browser.agent.get('evidence_references', ())
        if references:
            self._choose_artifacts(references)
        else:
            self.error = '本专家当前没有已分配或已记录的可读证据引用。'
            self.app.invalidate()

    def _choose_artifacts(self, artifacts):
        self.choices_top = self.window.vertical_scroll
        self.choices, self.artifact_choice = list(artifacts), 0
        self.window.vertical_scroll = 0
        self.app.invalidate()

    def _artifact_list(self, width):
        rows = []
        for index, row in enumerate(self.choices):
            label = {'staged': '已暂存', 'submitted': '已提交', 'accepted': '已接纳',
                     'evidence': row.get('source', '原始证据')}[row['status']]
            marker = '›' if index == self.artifact_choice else ' '
            text = Text(f'{marker} {row["name"]} · {label} · {row["reference"]}')
            text.truncate(width, overflow='ellipsis')
            rows.append(('class:cursor' if index == self.artifact_choice else '', display_text(text.plain)))
            if index < len(self.choices) - 1:
                rows.append(('', '\n'))
        return rows

    def _open_artifact(self, reference, *, evidence=False):
        try:
            read = self.controller.read_evidence if evidence else self.controller.read_artifact
            result = read(reference)
        except (ArtifactNotFound, OSError, ValueError) as error:
            self.error = str(error)
            self.app.invalidate()
            return
        document = ReaderDocument()
        document.following = False
        self.artifact = {'name': result['name'], 'document': document, 'result': result,
                         'return_top': self.window.vertical_scroll}
        self.window.vertical_scroll = 0
        self.refresh()

    def _tool_text(self):
        block = self.document.current_block
        if self.mode != 'timeline' or self.choices is not None or self.artifact is not None:
            raise ValueError('请返回过程，选中需要复制或导出的工具记录。')
        if not block or 'raw_record' not in block:
            raise ValueError('请选中工具记录；c 复制全部已获取字段，x 显式导出。')
        return record_text(block['raw_record'], self.controller.task_id)

    def copy_tool(self):
        try:
            copy_record(self._tool_text())
        except (OSError, ValueError) as error:
            self.error = str(error)
        else:
            self.error = '已复制该工具全部已获取原始字段；来源分页/截断信息原样保留。'
        self.app.invalidate()

    def export_tool(self):
        try:
            path = export_record(self._tool_text(), self.controller.terminal.args.workspace)
        except (OSError, ValueError) as error:
            self.error = '未导出：' + str(error)
        else:
            self.error = '已导出完整记录（0600）：' + str(path)
            self.controller.notice(self.error)
        self.app.invalidate()

    def show_members(self):
        self._remember_position()
        self.mode, self.artifact, self.choices, self.error = 'members', None, None, ''
        self.searching = False
        self._last_input_sig, self._last_refresh_sig = None, None
        self.app.layout.focus(self.window)
        self.window.vertical_scroll = 0
        self.refresh()

    def back(self):
        if self.searching:
            self.finish_search(find=False)
        elif self.artifact is not None:
            self.window.vertical_scroll = self.artifact['return_top']
            self.artifact = None
            self.refresh(announce=False)
        elif self.choices is not None:
            self.choices = None
            self.window.vertical_scroll = self.choices_top
            self.app.invalidate()
        elif self.mode == 'timeline' and self.return_view == 'members':
            self.show_members()
        elif self.app.is_running:
            self._remember_position()
            self.app.exit()

    def _remember_position(self):
        if self.mode == 'timeline':
            top = self.choices_top if self.choices is not None else self.window.vertical_scroll
            self.positions[self.browser.agent_id] = top

    def _control(self, action):
        try:
            action()
        except Exception as error:  # The terminal boundary keeps an explicit failure on screen.
            self.error = str(error)
            self.app.invalidate()
        else:
            self._remember_position()
            self.app.exit()

    def refresh(self, *, announce=True):
        transcript = self.controller.transcript
        poll_version = getattr(self.controller, 'poll_version', None)
        width = max(1, self.app.output.get_size().columns - 1)
        expanded_set = frozenset(self.expanded.get(self.browser.agent_id, ()))
        input_sig = (
            self.mode,
            self.browser.agent_id,
            self.browser.filter,
            self.browser.query,
            self.artifact['name'] if self.artifact is not None else None,
            len(self.choices) if self.choices is not None else None,
            expanded_set,
            width,
            poll_version,
            id(transcript),
            transcript.revision,
            id(self.controller.agents),
            len(self.controller.agents),
            id(self.controller.state),
            self.controller.state.get('status') if isinstance(self.controller.state, dict) else None,
            self.error,
        )
        if poll_version is not None and input_sig == self._last_input_sig:
            return
        self._last_input_sig = input_sig
        entries = transcript.visible(details=True)
        self.browser.update(self.controller.agents, entries,
                            self.controller.state, keep_selection=self.mode == 'timeline')
        if self.mode == 'timeline' and self.browser.agent is None:
            self.mode, self.artifact, self.choices = 'members', None, None
        doc_changed = False
        if self.mode == 'timeline' and (self.choices is None or self.artifact is not None):
            doc_changed = self._refresh_document(announce=announce, entries=entries)
        refresh_sig = (
            self.mode,
            self.browser.agent_id,
            self.artifact['name'] if self.artifact is not None else None,
            len(self.choices) if self.choices is not None else None,
            self.browser.summary(),
            tuple((row['agent_id'], row['status'], row['status_label'], row['action'],
                   row['progress'], row['wait_reason']) for row in self.browser.visible),
            self.document.signature if self.mode == 'timeline' else None,
            self.document.new_content if self.mode == 'timeline' else False,
            self.error,
        )
        if doc_changed or refresh_sig != self._last_refresh_sig:
            self._last_refresh_sig = refresh_sig
            self.app.invalidate()

    def _timeline_blocks(self, entries=None):
        entries = self.controller.transcript.visible(details=True) if entries is None else entries
        return timeline_blocks(self.browser.agent, entries,
            expanded=self.expanded.get(self.browser.agent_id, ()), agents=self.controller.agents)

    def _refresh_document(self, *, announce=True, entries=None):
        width = max(1, self.app.output.get_size().columns - 1)
        blocks = ([_artifact_block(self.artifact['result'])] if self.artifact is not None
                  else self._timeline_blocks(entries=entries))
        changed, top = self.document.update(blocks, width, self.window.vertical_scroll, announce=announce)
        if changed:
            self.window.vertical_scroll = top
        return changed

    def start_search(self):
        if self.choices is not None:
            return
        self.searching = True
        self.search.text = self.browser.query if self.mode == 'members' else self.queries.get(self.browser.agent_id, '')
        self.app.layout.focus(self.search)
        self.app.invalidate()

    def _search_changed(self, _buffer):
        if not self.searching:
            return
        if self.mode == 'members':
            self.browser.search(self.search.text)
            self.window.vertical_scroll = 0
        else:
            self.queries[self.browser.agent_id] = self.search.text
        self.app.invalidate()

    def finish_search(self, *, find=True):
        self.searching = False
        self.app.layout.focus(self.window)
        if find and self.mode == 'timeline':
            self.find_next()
        self.app.invalidate()

    def find_next(self, *, backward=False):
        if self.mode != 'timeline' or self.choices is not None:
            return
        query = self.queries.get(self.browser.agent_id, '').strip()
        key = self.document.find(query, backward=backward) if query else None
        self.error = '' if key else '未找到匹配记录；/ 修改搜索词。'
        if key and self.artifact is None:
            self.expanded.setdefault(self.browser.agent_id, set()).add(key)
            self.refresh(announce=False)
        self.app.invalidate()

    def cycle_filter(self):
        if self.mode == 'members':
            self.browser.cycle_filter()
            self.window.vertical_scroll = 0
            self.app.invalidate()

    def toggle_follow(self):
        if self.mode != 'timeline' or self.choices is not None:
            return
        if self.document.following:
            self.document.following = False
        else:
            self.document.latest()
        self.app.invalidate()

    async def run(self, identifier=None):
        self.browser.update(self.controller.agents, self.controller.transcript.visible(details=True), self.controller.state)
        self.artifact, self.choices, self.error, self.searching = None, None, '', False
        self.mode = 'members'
        if identifier is not None:
            self.browser.select(identifier)
            if self.browser.agent is not None:
                self._enter_timeline(return_view='main')
        return await self.app.run_async(pre_run=self._prepare_screen, handle_sigint=False)

    def _prepare_screen(self):
        # Application.reset clears Window offsets on every entry into the alternate screen.
        self._last_input_sig, self._last_refresh_sig = None, None
        self.app.layout.focus(self.window)
        self.window.vertical_scroll = self.positions.get(self.browser.agent_id, 0) if self.mode == 'timeline' else 0
        self.refresh()


def _artifact_block(result):
    if result.get('binary'):
        text = f'本记录为二进制，共 {result["bytes"]} 字节；当前阅读器不将其解码为正文。'
    else:
        text = result['text']
        if result.get('media_type') not in ('text/markdown', 'text/x-markdown'):
            fence = '`' * max(3, max((len(run) for run in re.findall(r'`+', text)), default=0) + 1)
            text = f'{fence}\n{text}\n{fence}'
    return {'key': 'artifact', 'markdown': text, 'kind': 'artifact', 'expandable': False,
            'expanded': True, 'artifacts': []}


def _wrap_hint(text, width):
    lines = []
    for paragraph in text.splitlines():
        line, cells = '', 0
        for character in paragraph:
            size = get_cwidth(character)
            if line and cells + size > width:
                lines.append(line)
                line, cells = '', 0
            line += character
            cells += size
        lines.append(line)
    return '\n'.join(lines)
