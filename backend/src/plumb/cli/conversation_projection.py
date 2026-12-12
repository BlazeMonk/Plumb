"""One observed conversation history for the native terminal and its full reader."""

import json

from plumb.cli.conversation_streaming import temporary_entry
from plumb.cli.terminal_progress import progress_records
from plumb.cli.terminal_render import ChatEntry, entry_title, public_message, tool_text


class ConversationProjection:
    def __init__(self):
        self.progress, self.order = {}, {}
        self.sequence = 0
        self._cache_key = None
        self._cached_entries = []

    def update(self, controller):
        transcript = controller.transcript
        state_obj = controller.state
        agents = controller.agents
        progress_list = state_obj.get('progress') or ()
        progress_sig = (
            state_obj.get('status'),
            tuple((row.get('id'), row.get('work_order_id'), row.get('stage'), row.get('phase'),
                   row.get('attempt'), row.get('agent_id'), row.get('environment_outcome'),
                   row.get('wait_reason'), row.get('text'), len(row.get('evidence_ids', ())))
                  for row in progress_list),
            tuple((agent.get('agent_id'), agent.get('role'), agent.get('label'),
                   len(agent.get('work_orders', ())))
                  for agent in agents),
        )
        cache_key = (id(transcript), transcript.revision, len(transcript.entries), progress_sig)
        if cache_key == self._cache_key:
            return self._cached_entries
        entries = _main_entries(controller)
        state = {**state_obj, 'research_members': agents}
        for record in progress_records(state):
            key = 'host:' + json.dumps(record['key'], ensure_ascii=False, separators=(',', ':'))
            if key not in self.progress:
                self.progress[key] = ChatEntry(key, 'assistant', record['text'], None,
                    label=record['title'], kind='host_progress', content_format='plain_text', version=1)
        settled, temporary = [], []
        for entry in [*entries, *self.progress.values()]:
            if temporary_entry(entry):
                temporary.append(entry)
                continue
            if entry.key not in self.order:
                self.order[entry.key] = self.sequence
                self.sequence += 1
            settled.append(entry)
        # Host snapshots have no source wall time. Keep their first observed order,
        # with unfinished text in a temporary tail, rather than inventing a timeline.
        result = sorted(settled, key=lambda entry: self.order[entry.key]) + temporary
        self._cache_key = cache_key
        self._cached_entries = result
        return result


def _main_entries(controller):
    leaders = {agent['agent_id'] for agent in controller.agents if agent.get('role') == 'lead'}
    return [entry for entry in controller.transcript.visible()
            if entry.role in ('user', 'system') or entry.kind == 'leader_input'
            or entry.actor_role == 'lead' or entry.agent_id in leaders
            or entry.label in ('', 'conductor', 'Plumb')]


def conversation_blocks(entries):
    return [{'key': entry.key, 'markdown': f'**{entry_title(entry)}**\n\n{conversation_body(entry)}',
             'kind': entry.kind, 'expandable': False, 'expanded': False, 'artifacts': []}
            for entry in entries]


def conversation_body(entry):
    if entry.kind == 'tool':
        return tool_text(entry, False)
    if entry.role == 'assistant' and entry.kind == 'message' and entry.content_format != 'plain_text':
        return public_message(entry.text, streaming=entry.streaming or bool(entry.stream_outcome))
    return entry.text
