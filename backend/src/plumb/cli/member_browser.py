"""Searchable expert overview; reading and filtering never changes execution."""

from collections import Counter

from plumb.cli.expert_projection import expert_rows
from plumb.cli.research_members import _clip

FILTERS = (('all', '全部'), ('running', '执行中'), ('waiting', '等待'),
           ('reviewing', '复核'), ('completed', '已结束'), ('paused', '暂停/清理'),
           ('blocked', '受阻'), ('other', '其他'))


def input_height(rows):
    return 1 if rows < 16 else 3


class MemberBrowser:
    def __init__(self):
        self.agents, self.rows, self.visible = [], [], []
        self.agent_id, self.choice = None, 0
        self.query, self.filter = '', 'all'

    def update(self, agents, entries=(), state=None, *, keep_selection=False):
        unique = {row['agent_id']: row for row in agents if row.get('role') != 'lead'}
        self.agents = list(unique.values())
        self.rows = expert_rows(self.agents, entries, state)
        self._filter(keep_selection=keep_selection)

    def _filter(self, *, keep_selection=False):
        query = self.query.casefold().strip()
        self.visible = [row for row in self.rows
                        if (self.filter == 'all' or row['category'] == self.filter)
                        and query in ' '.join(str(row[key] or '') for key in
                            ('name', 'role', 'question', 'progress', 'wait_reason', 'agent_id')).casefold()]
        self.choice = next((index for index, row in enumerate(self.visible)
                            if row['agent_id'] == self.agent_id), min(self.choice, max(0, len(self.visible) - 1)))
        if not keep_selection:
            self.agent_id = self.visible[self.choice]['agent_id'] if self.visible else None

    @property
    def agent(self):
        return next((row for row in self.agents if row['agent_id'] == self.agent_id), None)

    @property
    def cursor_line(self):
        return self.choice * 5

    def select(self, identifier):
        self.agent_id = identifier
        self._filter(keep_selection=True)

    def move(self, delta):
        if self.visible:
            self.choice = max(0, min(len(self.visible) - 1, self.choice + delta))
            self.agent_id = self.visible[self.choice]['agent_id']

    def search(self, text):
        self.query = text
        self._filter()

    def cycle_filter(self):
        index = next(index for index, row in enumerate(FILTERS) if row[0] == self.filter)
        self.filter = FILTERS[(index + 1) % len(FILTERS)][0]
        self._filter()

    def summary(self):
        counts = Counter(row['category'] for row in self.rows)
        return ' · '.join([f'专家 {len(self.rows)} 位', *[
            f'{label} {counts[key]}' for key, label in FILTERS[1:] if counts[key]]])

    def lines(self, width=80):
        if not self.rows:
            return ['尚未派出专家；开始工作后可在此查看每位专家的完整公开过程。']
        if not self.visible:
            return ['没有匹配的专家；/ 修改搜索，Tab 切换状态。']
        lines = []
        for index, row in enumerate(self.visible):
            marker = '›' if index == self.choice else ' '
            detail = ('等待：' + row['wait_reason']) if row['wait_reason'] else row['action'] or row['role']
            lines.extend([_clip(f'{marker} {row["name"]} · {row["status_label"]} · {row["agent_id"]}', width),
                '  问题：' + _clip(row['question'], max(0, width - 8)),
                '  当前：' + _clip(detail, max(0, width - 8)),
                '  进展：' + _clip(row['progress'], max(0, width - 8)), ''])
        return lines
