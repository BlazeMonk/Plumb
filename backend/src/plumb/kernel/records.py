"""Kernel state records — the three that carry a lifecycle (docs/02 §6).

``tasks`` / ``work_orders`` / ``sessions`` are state machines: the kernel advances their
``status`` as scheduling proceeds. They are frozen (docs/06 §7.1), so a transition is a *new*
record (``dataclasses.replace``), never an in-place mutation — the store then CAS-writes it, and
the current state is always a persisted fact. The other five collections (deliveries, budgets,
goal_criteria, events, decisions) are write-mostly payloads the store handles as plain dicts.

Cross-table links are plain id fields in the body (``task_id`` on a work order, ``work_order_id``
on a session), not SQL foreign keys — the P0 Repository stores opaque ``(collection, id, body)``
rows, so references ride inside the body (reference: docs/06 §4 P1 "FK → id fields in records").
"""

from copy import deepcopy
from dataclasses import dataclass, field, replace

from plumb.contracts.budget import Budget
from plumb.kernel import statuses

ACCEPTANCE_SCOPE_RESEARCH = 'research'
ACCEPTANCE_SCOPE_DELIVERY_REPAIR = 'delivery_repair'


@dataclass(frozen=True, slots=True)
class Task:
    """One research task under one authorization contract (docs/02 §6).

    The task exists only because an ``Authorization`` did; ``scope`` / ``mode`` are copied off that
    contract so the simulation marker travels with the stored state. ``budget`` is the contract's
    *cap* — the original four-dim grant, a standing fact of the authorization. It is distinct from
    the ``budgets`` collection, which holds the drawn-down *remaining* ledger (one owner per fact):
    the cap never changes, the ledger counts down. The Lead brief reads both to show cap/used/remaining.
    """

    task_id: str
    product_id: str
    goal: str
    scope: str
    mode: str
    status: str = statuses.PENDING
    budget: Budget | None = None
    read_roots: tuple[str, ...] = ()
    goal_criteria: tuple[str, ...] = ()
    lab_observation: dict | None = None

    def __post_init__(self):
        object.__setattr__(self, 'lab_observation', deepcopy(self.lab_observation))

    def with_status(self, status: str) -> 'Task':
        return replace(self, status=status)

    def as_dict(self) -> dict:
        return {
            'task_id': self.task_id,
            'product_id': self.product_id,
            'goal': self.goal,
            'scope': self.scope,
            'mode': self.mode,
            'status': self.status,
            'budget': self.budget.as_dict() if self.budget is not None else None,
            'read_roots': list(self.read_roots),
            **({'goal_criteria': list(self.goal_criteria)} if self.goal_criteria else {}),
            **({'lab_observation': deepcopy(self.lab_observation)} if self.lab_observation is not None else {}),
        }

    @classmethod
    def from_dict(cls, body: dict) -> 'Task':
        # Rebuild the nested cap through Budget.from_dict; a legacy row with no budget key stays None.
        budget = body.get('budget')
        return cls(
            task_id=body['task_id'],
            product_id=body['product_id'],
            goal=body['goal'],
            scope=body['scope'],
            mode=body['mode'],
            status=body['status'],
            budget=Budget.from_dict(budget) if budget is not None else None,
            read_roots=tuple(body.get('read_roots', ())),
            goal_criteria=tuple(body.get('goal_criteria', ())),
            lab_observation=body.get('lab_observation'),
        )


@dataclass(frozen=True, slots=True)
class WorkOrder:
    """One unit of work dispatched to one expert (docs/02 §4).

    ``acceptance`` is the exit-gate criteria the Delivery gate judges. ``attempts`` counts rework
    rounds against ``max_attempts`` (docs/02 §7). ``parent_delivery`` is set for rework/challenger
    orders and ``None`` for an original order (docs/02 §6).
    """

    work_order_id: str
    task_id: str
    goal: str
    acceptance: tuple[str, ...]
    expert_id: str
    status: str = statuses.PENDING
    attempts: int = 0
    parent_delivery: str | None = None
    targets: tuple[str, ...] = ()
    operation: str = 'read'
    inputs: tuple[str, ...] = ()
    input_media: tuple[tuple[str, str], ...] = ()
    research_stage: str = ''
    research_questions: tuple[str, ...] = ()
    research_subjects: tuple[str, ...] = ()
    research_required_inputs: tuple[str, ...] = ()
    priority: int = 0
    waiting_for: str = ''
    wait_reason: str = ''
    wait_generation: int | None = None
    expert_exit_gate: dict = field(default_factory=dict)
    artifact_contract: dict = field(default_factory=dict)
    expert_forbidden: tuple[str, ...] = ()
    exit_review_for: str = ''
    exit_review_attempt: int = 0
    exit_review_delivery: str = ''
    exit_review_artifact_refs: tuple[str, ...] = ()
    depends_on: tuple[str, ...] = ()
    dependency_inputs: tuple[str, ...] = ()
    material_dependencies: tuple[dict, ...] = ()
    replacement_of: str = ''
    replacement_reason: str = ''
    material_requirements: tuple[dict, ...] = ()
    production_kind: str = ''
    prerequisite_request_ids: tuple[str, ...] = ()
    profile_source_session_id: str = ''
    acceptance_scope: str = ACCEPTANCE_SCOPE_RESEARCH
    effective_tags: tuple[str, ...] = ()
    port_bindings: dict = field(default_factory=dict)

    def with_status(self, status: str) -> 'WorkOrder':
        return replace(self, status=status)

    def with_expert(self, expert_id: str) -> 'WorkOrder':
        # The dispatcher's pick is stamped onto the order before it runs (docs/02 §4).
        return replace(self, expert_id=expert_id)

    def with_attempt(self) -> 'WorkOrder':
        # A rework consumes one attempt; the retry gate reads ``attempts`` against max_attempts.
        return replace(self, attempts=self.attempts + 1)

    def as_dict(self) -> dict:
        return {
            'work_order_id': self.work_order_id,
            'task_id': self.task_id,
            'goal': self.goal,
            'acceptance': list(self.acceptance),
            'expert_id': self.expert_id,
            'status': self.status,
            'attempts': self.attempts,
            'parent_delivery': self.parent_delivery,
            'targets': list(self.targets),
            'operation': self.operation,
            'inputs': list(self.inputs),
            'input_media': {key: value for key, value in self.input_media},
            'research_stage': self.research_stage,
            'research_questions': list(self.research_questions),
            'research_subjects': list(self.research_subjects),
            'research_required_inputs': list(self.research_required_inputs),
            'priority': self.priority,
            'waiting_for': self.waiting_for,
            'wait_reason': self.wait_reason,
            'wait_generation': self.wait_generation,
            'expert_exit_gate': self.expert_exit_gate,
            'artifact_contract': self.artifact_contract,
            'expert_forbidden': list(self.expert_forbidden),
            'exit_review_for': self.exit_review_for,
            'exit_review_attempt': self.exit_review_attempt,
            'exit_review_delivery': self.exit_review_delivery,
            'exit_review_artifact_refs': list(self.exit_review_artifact_refs),
            'depends_on': list(self.depends_on),
            'dependency_inputs': list(self.dependency_inputs),
            'material_dependencies': list(self.material_dependencies),
            'replacement_of': self.replacement_of,
            'replacement_reason': self.replacement_reason,
            'material_requirements': list(self.material_requirements),
            'production_kind': self.production_kind,
            'effective_tags': list(self.effective_tags),
            'prerequisite_request_ids': list(self.prerequisite_request_ids),
            'profile_source_session_id': self.profile_source_session_id,
            'acceptance_scope': self.acceptance_scope,
            **({'port_bindings': dict(self.port_bindings)} if self.port_bindings else {}),
        }

    @classmethod
    def from_dict(cls, body: dict) -> 'WorkOrder':
        return cls(
            work_order_id=body['work_order_id'],
            task_id=body['task_id'],
            goal=body['goal'],
            acceptance=tuple(body['acceptance']),
            expert_id=body['expert_id'],
            status=body['status'],
            attempts=body['attempts'],
            parent_delivery=body['parent_delivery'],
            targets=tuple(body.get('targets', ())),
            operation=body.get('operation', 'read'),
            inputs=tuple(body.get('inputs', ())),
            input_media=tuple(sorted((body.get('input_media') or {}).items())),
            research_stage=body.get('research_stage', ''),
            research_questions=tuple(body.get('research_questions', ())),
            research_subjects=tuple(body.get('research_subjects', ())),
            research_required_inputs=tuple(body.get('research_required_inputs', ())),
            priority=body.get('priority', 0),
            waiting_for=body.get('waiting_for', ''),
            wait_reason=body.get('wait_reason', ''),
            wait_generation=body.get('wait_generation'),
            expert_exit_gate=body.get('expert_exit_gate', {}),
            artifact_contract=body.get('artifact_contract', {}),
            expert_forbidden=tuple(body.get('expert_forbidden', ())),
            exit_review_for=body.get('exit_review_for', ''),
            exit_review_attempt=body.get('exit_review_attempt', 0),
            exit_review_delivery=body.get('exit_review_delivery', ''),
            exit_review_artifact_refs=tuple(body.get('exit_review_artifact_refs', ())),
            depends_on=tuple(body.get('depends_on', ())),
            dependency_inputs=tuple(body.get('dependency_inputs', ())),
            material_dependencies=tuple(body.get('material_dependencies', ())),
            replacement_of=body.get('replacement_of', ''),
            replacement_reason=body.get('replacement_reason', ''),
            material_requirements=tuple(body.get('material_requirements', ())),
            production_kind=body.get('production_kind', ''),
            effective_tags=tuple(body.get('effective_tags', ())),
            prerequisite_request_ids=tuple(body.get('prerequisite_request_ids', ())),
            profile_source_session_id=body.get('profile_source_session_id', ''),
            acceptance_scope=body.get('acceptance_scope', ACCEPTANCE_SCOPE_RESEARCH),
            port_bindings=dict(body.get('port_bindings') or {}),
        )


@dataclass(frozen=True, slots=True)
class Session:
    """One expert run = one executor invocation (docs/02 §6; lease per docs/02 §8).

    The lease is three fields on this record, not a separate table: ``lease_owner`` holds it,
    ``lease_expires_at`` is the TTL deadline, ``heartbeat_at`` is the last liveness beat. A reaper
    reclaims a session whose lease expired without a fresh heartbeat (``kernel/lease.py``).
    """

    session_id: str
    work_order_id: str
    task_id: str
    role: str
    status: str = statuses.SESSION_RUNNING
    lease_owner: str | None = None
    lease_expires_at: float | None = None
    heartbeat_at: float | None = None
    agent_id: str | None = None
    thread_id: str | None = None
    turn_id: str | None = None
    provider_id: str = 'default'
    delivery_contract_version: int = 1
    acceptance_items: tuple[dict, ...] = ()
    logical_delivery_id: str = ''
    delivery_round: int = 0
    format_revision: int = 0
    repair_of_session_id: str = ''

    def with_status(self, status: str) -> 'Session':
        return replace(self, status=status)

    def with_lease(self, owner: str, expires_at: float, heartbeat_at: float) -> 'Session':
        return replace(
            self,
            lease_owner=owner,
            lease_expires_at=expires_at,
            heartbeat_at=heartbeat_at,
        )

    def released(self) -> 'Session':
        # Clearing the lease on finish so a terminal session is never a reaper candidate.
        return replace(self, lease_owner=None, lease_expires_at=None)

    def as_dict(self) -> dict:
        return {
            'session_id': self.session_id,
            'work_order_id': self.work_order_id,
            'task_id': self.task_id,
            'role': self.role,
            'status': self.status,
            'lease_owner': self.lease_owner,
            'lease_expires_at': self.lease_expires_at,
            'heartbeat_at': self.heartbeat_at,
            'provider_id': self.provider_id,
            'delivery_contract_version': self.delivery_contract_version,
            'acceptance_items': list(self.acceptance_items),
            'logical_delivery_id': self.logical_delivery_id,
            'delivery_round': self.delivery_round,
            'format_revision': self.format_revision,
            'repair_of_session_id': self.repair_of_session_id,
            **{name: getattr(self, name) for name in ('agent_id', 'thread_id', 'turn_id')
               if getattr(self, name) is not None},
        }

    @classmethod
    def from_dict(cls, body: dict) -> 'Session':
        return cls(
            session_id=body['session_id'],
            work_order_id=body.get('work_order_id', ''),
            task_id=body['task_id'],
            role=body['role'],
            status=body.get('status', statuses.SESSION_RUNNING),
            lease_owner=body.get('lease_owner'),
            lease_expires_at=body.get('lease_expires_at'),
            heartbeat_at=body.get('heartbeat_at'),
            agent_id=body.get('agent_id'),
            thread_id=body.get('thread_id'),
            turn_id=body.get('turn_id'),
            provider_id=body.get('provider_id', 'default'),
            delivery_contract_version=body.get('delivery_contract_version', 1),
            acceptance_items=tuple(body.get('acceptance_items', ())),
            logical_delivery_id=body.get('logical_delivery_id', ''),
            delivery_round=body.get('delivery_round', 0),
            format_revision=body.get('format_revision', 0),
            repair_of_session_id=body.get('repair_of_session_id', ''),
        )
