"""Configured simultaneous execution capacity, separate from research usage."""

from dataclasses import dataclass


DEFAULT_CAPACITY = 32
DEFAULT_TASK_CONCURRENCY = 4


@dataclass(frozen=True, slots=True)
class SchedulingPolicy:
    max_inflight: int = DEFAULT_CAPACITY
    max_inflight_per_task: int = DEFAULT_TASK_CONCURRENCY
    provider_max_inflight: int | None = None
    provider_id: str = 'default'

    @classmethod
    def from_dict(cls, body, *, provider_id='default', provider_max_inflight=None):
        if not isinstance(body, dict) or set(body) - {'max_inflight', 'max_inflight_per_task'}:
            raise ValueError('scheduling accepts max_inflight and max_inflight_per_task.')
        total = body.get('max_inflight', DEFAULT_CAPACITY)
        per_task = body.get('max_inflight_per_task', min(total, DEFAULT_TASK_CONCURRENCY))
        for name, value in (('max_inflight', total), ('max_inflight_per_task', per_task),
                            ('provider max_inflight', provider_max_inflight)):
            if value is None and name.startswith('provider'):
                continue
            if type(value) is not int or value < 1:
                raise ValueError(f'{name} must be a positive integer.')
        return cls(total, per_task, provider_max_inflight, provider_id)

    @property
    def task_capacity(self):
        limits = [self.max_inflight, self.max_inflight_per_task]
        if self.provider_max_inflight is not None:
            limits.append(self.provider_max_inflight)
        return min(limits)

    def as_dict(self):
        return {'max_inflight': self.max_inflight,
                'max_inflight_per_task': self.max_inflight_per_task,
                'provider_max_inflight': self.provider_max_inflight,
                'provider_id': self.provider_id}
