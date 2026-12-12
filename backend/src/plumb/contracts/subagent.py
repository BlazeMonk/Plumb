"""Typed boundaries for Codex child-agent delegation.

The parent Plumb task owns authorization and delivery. A child receives a bounded request from
that parent; it never chooses a new workspace, target, credential or capability on its own.
"""

from dataclasses import dataclass, field


SUBAGENT_FEATURE = 'subagents'
SUBAGENT_TOOLS = (
    'plumb_subagent_spawn',
    'plumb_subagent_list',
    'plumb_subagent_wait',
    'plumb_subagent_stop',
)
SUBAGENT_STATES = ('queued', 'running', 'completed', 'blocked', 'cancelled')


@dataclass(frozen=True, slots=True)
class SubagentSpec:
    """A child request with the parent's authorization roots already bound."""

    parent_task_id: str
    parent_session_id: str
    parent_agent_id: str
    expert_id: str
    prompt: str
    scope: str = ''
    read_roots: tuple[str, ...] = field(default_factory=tuple)
    operation: str = 'read'

    def __post_init__(self):
        for name in ('parent_task_id', 'parent_session_id', 'parent_agent_id', 'expert_id', 'prompt'):
            if not isinstance(getattr(self, name), str) or not getattr(self, name).strip():
                raise ValueError(f'{name} must not be empty.')
        if self.operation != 'read':
            raise ValueError('Child agents currently support read operations only.')
        if any(not isinstance(path, str) or not path.strip() for path in self.read_roots):
            raise ValueError('Child read roots must be non-empty strings.')

    def as_dict(self) -> dict:
        return {
            'parent_task_id': self.parent_task_id,
            'parent_session_id': self.parent_session_id,
            'parent_agent_id': self.parent_agent_id,
            'expert_id': self.expert_id,
            'prompt': self.prompt,
            'scope': self.scope,
            'read_roots': list(self.read_roots),
            'operation': self.operation,
        }


@dataclass(frozen=True, slots=True)
class SubagentHandle:
    """Durable identity returned by a child runner."""

    child_id: str
    parent_session_id: str
    expert_id: str
    status: str = 'queued'
    result: dict | None = None

    def __post_init__(self):
        identities = (self.child_id, self.parent_session_id, self.expert_id)
        if any(not isinstance(value, str) or not value.strip() for value in identities):
            raise ValueError('Subagent handle identity must not be empty.')
        if self.status not in SUBAGENT_STATES:
            raise ValueError(f'Unknown subagent status: {self.status}.')

    def as_dict(self) -> dict:
        return {
            'child_id': self.child_id,
            'parent_session_id': self.parent_session_id,
            'expert_id': self.expert_id,
            'status': self.status,
            **({'result': self.result} if self.result is not None else {}),
        }
