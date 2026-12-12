"""plan/v1 — the conductor's proposal, Lead → kernel (docs/02 §2, §4).

The conductor (Lead) has **zero execution authority** (docs/02 §2): it never runs a command,
never reads source, never dispatches. Its entire output is this proposal — a ``plan/v1`` — which
the kernel then gates proposal-by-proposal before any of it becomes a real ``WorkOrder``. That
"propose → gate" seam is product identity (docs/06 §7.4), not defensive bloat: a hallucinated,
out-of-scope, or over-eager plan is stopped at the gate and recorded in ``decisions(by=kernel)``,
so it never reaches an expert session.

This file is only the *data* (the proposal the executor returns, deserialized at the boundary).
The gate logic lives in ``plumb.workflow.conductor.gate`` — the kernel judges typed records, not
raw dicts, exactly as the Delivery gate judges a typed ``Delivery``.
"""

from dataclasses import dataclass, field
from plumb.contracts.material_requirement import (
    MATERIAL_REQUIREMENT_SCHEMA, MaterialRequirementError, material_requirements,
)
from plumb.contracts.external_input import RESOLUTION_SCHEMA, REPAIR_RESOLUTION_SCHEMA, records
from plumb.contracts.environment_responsibility import RESPONSIBILITY_SCHEMA, responsibilities
from plumb.material_index import MATERIAL_NOTE_MAX_CHARS, materials_index_problem

# The schema id the conductor's structured output declares (docs/02 §2 seam name). Exposed so the
# executor's ``output_schema`` wiring and the gate can agree on one spelling of the version.
PLAN_SCHEMA = 'plan/v1'
INPUT_DISPOSITIONS = ('accepted', 'partial', 'deferred', 'rejected')
MATERIAL_INDEX_SOURCE_SCHEMA = {
    'type': 'object', 'additionalProperties': False,
    'required': ['task_id', 'work_order_id', 'session_id', 'delivery_id', 'artifact_ref'],
    'properties': {name: {'type': 'string'} for name in
                  ('task_id', 'work_order_id', 'session_id', 'delivery_id', 'artifact_ref')},
}
MATERIAL_INDEX_ENTRY_SCHEMA = {
    'type': 'object', 'additionalProperties': False,
    'required': ['key', 'name', 'type', 'status', 'absolute_path', 'source', 'evidence_refs', 'note'],
    'properties': {
        'key': {'type': 'string'},
        'name': {'type': 'string'},
        'type': {'type': 'string', 'enum': [
            'source_tree', 'extracted_tree', 'architecture', 'attack_surface', 'interface_inventory',
            'runtime_environment', 'sca_inventory', 'credentials', 'access_contract', 'static_baseline',
            'validation_results', 'poc', 'report']},
        'status': {'type': 'string', 'enum': ['available', 'superseded', 'unavailable']},
        'absolute_path': {'type': 'string'},
        'source': MATERIAL_INDEX_SOURCE_SCHEMA,
        'evidence_refs': {'type': 'array', 'items': {'type': 'string'}, 'minItems': 1},
        'note': {'type': 'string', 'maxLength': MATERIAL_NOTE_MAX_CHARS},
    },
}
MATERIAL_INDEX_SCHEMA = {
    'type': 'object', 'additionalProperties': False,
    'required': ['version', 'product_id', 'entries'],
    'properties': {
        'version': {'type': 'integer', 'enum': [1]},
        'product_id': {'type': 'string'},
        'entries': {'type': 'array', 'maxItems': 200, 'items': MATERIAL_INDEX_ENTRY_SCHEMA},
    },
}

GAP_ASSIGNMENT_SCHEMA = {
    'type': 'object', 'additionalProperties': False,
    'required': ['gap_id', 'consumer_work_order_id', 'work_order_index', 'reason'],
    'properties': {
        'gap_id': {'type': 'string'}, 'consumer_work_order_id': {'type': 'string'},
        'work_order_index': {'type': 'integer'}, 'reason': {'type': 'string'},
    },
}

RUNTIME_GAP_RESOLUTION_SCHEMA = {
    'type': 'object', 'additionalProperties': False,
    'required': [*REPAIR_RESOLUTION_SCHEMA['required'], 'gap_id'],
    'properties': {**REPAIR_RESOLUTION_SCHEMA['properties'], 'gap_id': {'type': 'string'}},
}

INPUT_ASSESSMENT_SCHEMA = {
    'type': 'object', 'additionalProperties': False,
    'required': ['input_id', 'disposition', 'reason', 'next_step'],
    'properties': {
        'input_id': {'type': 'string'},
        'disposition': {'type': 'string', 'enum': list(INPUT_DISPOSITIONS)},
        'reason': {'type': 'string'},
        'next_step': {'type': 'string'},
    },
}

PORT_BINDING_SCHEMA = {
    'type': 'object',
    'additionalProperties': False,
    'required': ['slot', 'selector'],
    'properties': {
        'slot': {'type': 'string'},
        'selector': {
            'anyOf': [
                {'type': 'string'},
                {'type': 'array', 'items': {'type': 'string'}},
            ],
        },
    },
}

# The wire schema requested from the backend. Other providers may ignore it, so decoding at the
# Plan boundary still checks required fields and types before the proposal gate. Codex submits ``--output-schema``
# in *strict* mode, which requires every object to carry ``additionalProperties: false`` and list all
# its properties in ``required``; this schema satisfies that. (The old ``{'schema': PLAN_SCHEMA}`` was a
# placeholder the FakeExecutor never validated, so it only surfaced against a real model.)
PLAN_OUTPUT_SCHEMA = {
    'type': 'object',
    'description': PLAN_SCHEMA,
    'additionalProperties': False,
    'required': ['next_work_orders', 'stop_recommendation', 'progress_narrative', 'input_assessments',
                 'input_resolutions', 'repair_resolutions', 'gap_assignments', 'materials_index',
                 'environment_responsibilities', 'runtime_gap_resolutions'],
    'properties': {
        'next_work_orders': {
            'type': 'array',
            'items': {
                'type': 'object',
                'additionalProperties': False,
                'required': ['goal', 'profile_id', 'priority', 'acceptance', 'targets', 'operation',
                             'purpose', 'work_order_id', 'independent_reason', 'depends_on',
                             'replacement_of', 'replacement_reason', 'rebind_dependents', 'material_requirements',
                             'production_kind', 'port_bindings'],
                'properties': {
                    'goal': {'type': 'string'},
                    'profile_id': {'type': 'string', 'description':
                        'Exact dispatchable_profile_ids value, without a label or expert: prefix.'},
                    'priority': {'type': 'integer'},
                    'acceptance': {'type': 'array', 'items': {'type': 'string'}, 'description':
                        'New work requires at least one nonblank criterion, with no exact duplicate '
                        'strings. Material criterion_ids copy entries from this same array. '
                        'Keep new criteria goal-level and aligned with the selected expert role '
                        'and mounted artifact_contract/exit_gate; do not add per-unit ledgers, '
                        'mapping proofs or process artifacts that that contract does not require. '
                        'Reuse and replacement preserve the stored acceptance contract.'},
                    'targets': {'type': 'array', 'items': {'type': 'string'}, 'description':
                        'Authorized local filesystem paths only. For an SSH target use [] and '
                        'declare remote material scope within the task-bound remote_target.'},
                    'operation': {'type': 'string', 'enum': ['read', 'research'], 'description':
                        'New full work with empty work_order_id and replacement_of must use research. '
                        'Read is retained for empty reference placeholders and exact frozen reuse or '
                        'replacement contracts; it does not change task permissions.'},
                    'purpose': {'type': 'string', 'enum': ['', 'environment', 'static', 'dynamic']},
                    'work_order_id': {'type': 'string', 'description':
                        'New full proposals use the empty string "". '
                        'Existing work normally needs no proposal. Prefer the separate compact '
                        '{work_order_id} alternative without other fields. A legacy full empty '
                        'reference uses priority 0, operation read, and other fields empty; otherwise '
                        'a full reuse proposal must match the exact stored contract.'},
                    'independent_reason': {'type': 'string'},
                    'depends_on': {'type': 'array', 'items': {'type': 'string'}},
                    'replacement_of': {'type': 'string'},
                    'replacement_reason': {'type': 'string'},
                    'rebind_dependents': {'type': 'array', 'items': {'type': 'string'}},
                    'material_requirements': {'type': 'array', 'items': MATERIAL_REQUIREMENT_SCHEMA},
                    'production_kind': {'type': 'string', 'enum': ['', 'analysis', 'preparation_plan', 'material_conversion']},
                    'port_bindings': {
                        'type': 'array',
                        'items': PORT_BINDING_SCHEMA,
                        'description': 'Optional slot->packet selector bindings; use [] when no explicit packet binding is needed.',
                    },
                },
            },
        },
        'stop_recommendation': {'type': 'boolean'},
        'progress_narrative': {'type': 'string'},
        'input_assessments': {'type': 'array', 'items': INPUT_ASSESSMENT_SCHEMA},
        'input_resolutions': {'type': 'array', 'items': RESOLUTION_SCHEMA},
        'repair_resolutions': {'type': 'array', 'items': REPAIR_RESOLUTION_SCHEMA},
        'gap_assignments': {'type': 'array', 'items': GAP_ASSIGNMENT_SCHEMA},
        'environment_responsibilities': {'type': 'array', 'items': RESPONSIBILITY_SCHEMA},
        'runtime_gap_resolutions': {'type': 'array', 'items': RUNTIME_GAP_RESOLUTION_SCHEMA},
        'materials_index': {
            'anyOf': [{'type': 'null'}, MATERIAL_INDEX_SCHEMA],
        },
    },
}

# Compact actions carry no editable contract. Full proposals remain a separate legacy
# alternative so mixing a reference with an edit cannot silently discard that edit.
FULL_PROPOSAL_SCHEMA = PLAN_OUTPUT_SCHEMA['properties']['next_work_orders']['items']
REUSE_SCHEMA = {
    'type': 'object', 'additionalProperties': False, 'required': ['work_order_id'],
    'properties': {'work_order_id': {'type': 'string'}},
}
REPLACEMENT_SCHEMA = {
    'type': 'object', 'additionalProperties': False,
    'required': ['replacement_of', 'replacement_reason', 'rebind_dependents'],
    'properties': {
        'replacement_of': {'type': 'string'}, 'replacement_reason': {'type': 'string'},
        'rebind_dependents': {'type': 'array', 'items': {'type': 'string'}},
    },
}
PLAN_OUTPUT_SCHEMA['properties']['next_work_orders']['items'] = {
    'anyOf': [FULL_PROPOSAL_SCHEMA, REUSE_SCHEMA, REPLACEMENT_SCHEMA],
}


@dataclass(frozen=True, slots=True)
class ProposedWorkOrder:
    """One proposed unit of work (docs/02 §2 ``next_work_orders[]``).

    ``profile_id`` names the expert the Lead wants (gated for existence against the mount roster);
    ``goal`` + ``acceptance`` are what make the work *judgable* (the Delivery gate needs both);
    ``priority`` orders dispatch. The Lead proposes these — it does not create them; only the
    kernel, after gating, materializes a real ``WorkOrder`` (docs/02 §4).
    """

    goal: str
    profile_id: str
    priority: int
    acceptance: tuple[str, ...] = field(default_factory=tuple)
    targets: tuple[str, ...] = field(default_factory=tuple)
    operation: str = 'read'
    purpose: str = ''
    work_order_id: str = ''
    independent_reason: str = ''
    depends_on: tuple[str, ...] = ()
    replacement_of: str = ''
    replacement_reason: str = ''
    rebind_dependents: tuple[str, ...] = ()
    material_requirements: tuple[dict, ...] = ()
    production_kind: str = ''
    port_bindings: dict = field(default_factory=dict)

    @classmethod
    def from_dict(cls, body: dict, *, path='$') -> 'ProposedWorkOrder':
        body = _proposal_wire_defaults(body)
        unknown = set(body) - set(FULL_PROPOSAL_SCHEMA['properties'])
        if unknown:
            raise ValueError('Proposal contains unknown fields: ' + ', '.join(sorted(unknown)))
        return cls(
            goal=_text(body['goal'], 'goal'),
            profile_id=_text(body['profile_id'], 'profile_id'),
            priority=_priority(body['priority']),
            acceptance=_strings(body, 'acceptance'),
            targets=_strings(body, 'targets'),
            operation=body.get('operation', 'read'),
            purpose=_text(body.get('purpose', ''), 'purpose'),
            work_order_id=_text(body.get('work_order_id', ''), 'work_order_id'),
            independent_reason=_text(body.get('independent_reason', ''), 'independent_reason'),
            depends_on=_strings(body, 'depends_on'),
            replacement_of=_text(body.get('replacement_of', ''), 'replacement_of'),
            replacement_reason=_text(body.get('replacement_reason', ''), 'replacement_reason'),
            rebind_dependents=_strings(body, 'rebind_dependents'),
            material_requirements=material_requirements(body.get('material_requirements', ()),
                _strings(body, 'acceptance'), path=path + '.material_requirements',
                acceptance_path=path + '.acceptance'),
            production_kind=_text(body.get('production_kind', ''), 'production_kind'),
            port_bindings=_port_bindings(body.get('port_bindings', {})),
        )

    def as_dict(self) -> dict:
        return {
            'goal': self.goal,
            'profile_id': self.profile_id,
            'priority': self.priority,
            'acceptance': list(self.acceptance),
            'targets': list(self.targets),
            'operation': self.operation,
            'purpose': self.purpose,
            'work_order_id': self.work_order_id,
            'independent_reason': self.independent_reason,
            'depends_on': list(self.depends_on),
            'replacement_of': self.replacement_of,
            'replacement_reason': self.replacement_reason,
            'rebind_dependents': list(self.rebind_dependents),
            'material_requirements': list(self.material_requirements),
            'production_kind': self.production_kind,
            **({'port_bindings': dict(self.port_bindings)} if self.port_bindings else {}),
        }


def _normalize_expert_alias(body: dict) -> dict:
    if 'expert_id' not in body:
        return body
    rest = {key: value for key, value in body.items() if key != 'expert_id'}
    if not rest.get('profile_id'):
        rest['profile_id'] = body['expert_id']
    elif rest['profile_id'] != body['expert_id']:
        raise ValueError(
            f"Conflicting profile_id={rest['profile_id']!r} and expert_id={body['expert_id']!r}."
        )
    return rest


def proposal_defaults(body):
    """Expand compact reference shapes and fill clean defaults for omitted legacy fields."""
    if not isinstance(body, dict):
        return body
    body = _normalize_expert_alias(body)
    names = set(body)
    reuse = names == {'work_order_id'}
    replacement = names in ({'replacement_of', 'replacement_reason'},
                            set(REPLACEMENT_SCHEMA['required']))
    if reuse or replacement:
        return {**ProposedWorkOrder('', '', 0).as_dict(), 'port_bindings': [], **body}
    if body.get('replacement_of') and not body.get('work_order_id'):
        return {**ProposedWorkOrder('', '', 0).as_dict(), 'port_bindings': [], **body}
    is_new_work = (
        ('goal' in names or 'profile_id' in names)
        and not body.get('work_order_id')
        and not body.get('replacement_of')
    )
    if not is_new_work:
        required = set(FULL_PROPOSAL_SCHEMA['required']) - {'work_order_id', 'port_bindings'}
        if required <= names:
            patched = dict(body)
            if 'work_order_id' not in names and not body.get('replacement_of'):
                patched['work_order_id'] = ''
            if 'port_bindings' not in names:
                patched['port_bindings'] = []
            return patched
        return body
    defaults = {
        'priority': 1,
        'targets': [],
        'operation': 'research',
        'purpose': '',
        'work_order_id': '',
        'independent_reason': '',
        'depends_on': [],
        'replacement_of': '',
        'replacement_reason': '',
        'rebind_dependents': [],
        'material_requirements': [],
        'production_kind': 'analysis',
        'port_bindings': [],
    }
    return {**defaults, **body}


_OPTIONAL_PROPOSAL_NULLABLE_FIELDS = frozenset({
    'work_order_id', 'independent_reason', 'replacement_of', 'replacement_reason',
    'purpose', 'production_kind', 'targets', 'depends_on', 'rebind_dependents',
    'material_requirements', 'port_bindings',
})


def _port_bindings_to_wire_list(value):
    """Normalize dict/list/None port_bindings into strict-schema array of {slot, selector}."""
    if value is None:
        return []
    if isinstance(value, dict):
        rows = []
        for slot, selector in value.items():
            if not isinstance(slot, str) or not slot.strip():
                return value
            if isinstance(selector, tuple):
                selector = list(selector)
            if not (isinstance(selector, str) or (isinstance(selector, list) and all(isinstance(x, str) for x in selector))):
                return value
            rows.append({'slot': slot, 'selector': selector})
        return rows
    return value


def _normalize_port_bindings_wire(value):
    if value is None:
        return {}
    if isinstance(value, list) and all(
        isinstance(row, dict) and set(row) <= {'slot', 'selector'} and isinstance(row.get('slot'), str)
        for row in value
    ):
        slots = [row['slot'] for row in value]
        if any(not slot.strip() for slot in slots) or len(set(slots)) != len(slots):
            raise ValueError('Port bindings require distinct nonempty slot names.')
        if any(set(row) != {'slot', 'selector'} for row in value):
            raise ValueError('Each port binding requires slot and selector.')
        return {row['slot']: row['selector'] for row in value}
    return value


def _port_bindings(value) -> dict:
    value = _normalize_port_bindings_wire(value)
    if not isinstance(value, dict):
        raise ValueError('Proposal port_bindings must be an object.')
    normalized = {}
    for key, val in value.items():
        if not isinstance(key, str) or not key.strip():
            raise ValueError('Proposal port_bindings keys must be nonempty strings.')
        if isinstance(val, tuple):
            val = list(val)
        if not isinstance(val, str) and not (
                isinstance(val, list) and all(isinstance(item, str) for item in val)):
            raise ValueError('Port binding selectors must be text or an array of text.')
        normalized[key] = val
    return normalized
_OPTIONAL_PLAN_LIST_FIELDS = (
    'input_resolutions', 'repair_resolutions', 'gap_assignments',
    'environment_responsibilities', 'runtime_gap_resolutions',
)


def _normalize_progress_alias(body: dict) -> dict:
    if 'progress_note' not in body:
        return body
    note = body['progress_note']
    if note is None:
        return {key: value for key, value in body.items() if key != 'progress_note'}
    if not isinstance(note, str):
        return body
    rest = {key: value for key, value in body.items() if key != 'progress_note'}
    existing = rest.get('progress_narrative')
    if existing is None or (isinstance(existing, str) and not existing.strip()):
        rest['progress_narrative'] = note
    elif isinstance(existing, str) and note.strip() and note.strip() not in existing:
        rest['progress_narrative'] = existing.rstrip() + '\n' + note.strip()
    return rest


def _normalize_optional_int(value):
    if isinstance(value, bool):
        return value
    if isinstance(value, int):
        return value
    if isinstance(value, float) and value.is_integer():
        return int(value)
    if isinstance(value, str):
        text = value.strip()
        if text and text.lstrip('+-').isdigit():
            return int(text)
    return value


def plan_wire_defaults(body):
    """Remove representational noise without changing a plan's claims.

    Providers commonly emit harmless forms while the schema requires a stricter wire:
    an empty legacy ``findings: []`` at the plan level, a ``progress_note`` narrative alias,
    quoted booleans/integers, ``None`` for omitted optional lists/strings, omitted mutually
    exclusive empty counterparts in ``material_requirements[]`` (``request_id=""`` when
    ``source_refs`` is set, or ``source_refs=[]`` when ``request_id`` is set), omitted empty
    ``coverage`` on direct/declared material bindings, a one-level list of strings where
    ``material_requirements[].coverage`` requires strings, or ``None`` for the optional
    ``replaces_dependency`` field. These transformations are deterministic: no text is split,
    reordered, inferred, or deleted for a nonempty substantive object.
    """
    if not isinstance(body, dict):
        return body
    body = dict(body)
    if body.get('findings') == []:
        body.pop('findings', None)
    body = _normalize_progress_alias(body)
    if body.get('progress_narrative') is None and 'progress_narrative' in body:
        body['progress_narrative'] = ''
    stop = body.get('stop_recommendation')
    if isinstance(stop, str) and stop.strip().lower() in ('true', 'false'):
        body['stop_recommendation'] = stop.strip().lower() == 'true'
    for field_name in _OPTIONAL_PLAN_LIST_FIELDS:
        if field_name in body and body[field_name] is None:
            body[field_name] = []
    orders = body.get('next_work_orders')
    if not isinstance(orders, list):
        return body
    normalized = [_proposal_wire_defaults(row) if isinstance(row, dict) else row for row in orders]
    return {**body, 'next_work_orders': normalized}


def _proposal_wire_defaults(proposal):
    if not isinstance(proposal, dict):
        return proposal
    cleaned = {
        key: value for key, value in proposal.items()
        if not (value is None and key in _OPTIONAL_PROPOSAL_NULLABLE_FIELDS)
    }
    # Strip read-only current_work projection echo when Lead copies a work order to reuse/replace it.
    if 'dependency_kinds' in cleaned and (
        cleaned['dependency_kinds'] is None or isinstance(cleaned['dependency_kinds'], list)
    ):
        cleaned.pop('dependency_kinds', None)
    if 'priority' in cleaned:
        cleaned['priority'] = _normalize_optional_int(cleaned['priority'])
    if 'port_bindings' in cleaned:
        cleaned['port_bindings'] = _port_bindings_to_wire_list(cleaned['port_bindings'])
    proposal = proposal_defaults(cleaned)
    requirements = proposal.get('material_requirements')
    if not isinstance(requirements, list):
        return proposal
    if 'port_bindings' not in proposal:
        proposal = {**proposal, 'port_bindings': []}
    rows = []
    for requirement in requirements:
        if not isinstance(requirement, dict):
            rows.append(requirement)
            continue
        requirement = dict(requirement)
        source_refs = requirement.get('source_refs')
        request_id = requirement.get('request_id')
        if (request_id is None or 'request_id' not in requirement) and isinstance(source_refs, list) and source_refs:
            requirement['request_id'] = ''
        if (source_refs is None or 'source_refs' not in requirement) and isinstance(request_id, str) and request_id.strip():
            requirement['source_refs'] = []
        if ('coverage' not in requirement or requirement.get('coverage') is None) and (
            requirement.get('access') == 'direct'
            or ('source_scope' in requirement and 'representation' in requirement
                and (requirement.get('source_refs') or requirement.get('request_id')))
        ):
            requirement['coverage'] = []
        coverage = requirement.get('coverage')
        if isinstance(coverage, list):
            flattened = []
            for row in coverage:
                if isinstance(row, list) and all(isinstance(item, str) and item for item in row):
                    flattened.extend(row)
                else:
                    flattened.append(row)
            requirement['coverage'] = flattened
        if requirement.get('replaces_dependency') is None:
            requirement.pop('replaces_dependency', None)
        rows.append(requirement)
    return {**proposal, 'material_requirements': rows}


def plan_defaults(body, *, normalize_wire=True):
    if not isinstance(body, dict) or not isinstance(body.get('next_work_orders'), list):
        return body
    normalized = plan_wire_defaults(body) if normalize_wire else {
        **body, 'next_work_orders': [proposal_defaults(row) for row in body['next_work_orders']]}
    defaults = {
        'stop_recommendation': False,
        'progress_narrative': '',
        'input_resolutions': [],
        'repair_resolutions': [],
        'gap_assignments': [],
        'environment_responsibilities': [],
        'runtime_gap_resolutions': [],
        'materials_index': None,
    }
    return {**defaults, **normalized, 'next_work_orders': normalized['next_work_orders']}


def _strings(body: dict, field: str) -> tuple[str, ...]:
    value = body.get(field, ())
    if not isinstance(value, (tuple, list)) or not all(isinstance(item, str) for item in value):
        raise ValueError(f'Proposal {field} must be an array of strings.')
    return tuple(value)


def new_acceptance_problem(acceptance):
    """Only validate newly supplied criteria; stored contracts keep their original text."""
    if not acceptance:
        return 'acceptance', 'New work requires at least one acceptance criterion.'
    seen = set()
    for index, criterion in enumerate(acceptance):
        if not criterion.strip():
            return f'acceptance[{index}]', 'New acceptance criteria must contain nonblank text.'
        if criterion in seen:
            return (f'acceptance[{index}]',
                    f'New acceptance criteria must be distinct exact strings; {criterion!r} is repeated.')
        seen.add(criterion)
    return None


def _text(value, field: str) -> str:
    if not isinstance(value, str):
        raise ValueError(f'Plan {field} must be a string.')
    return value


def _stop_recommendation(value) -> bool:
    # Some providers quote JSON booleans. Preserve their meaning; bool("false") would stop work.
    if isinstance(value, bool):
        return value
    if isinstance(value, str) and value.strip().lower() in ('true', 'false'):
        return value.strip().lower() == 'true'
    raise ValueError('Plan stop_recommendation must be true or false.')


def _priority(value) -> int:
    """Mirror the wire schema off the official backend: the gate orders on ``priority < 0``.

    A custom provider does not enforce ``{"type": "integer"}``, so tolerate the honest
    numeric shapes (int, integral float, decimal string) and reject everything else at
    this boundary rather than deep in the gate with a TypeError.
    """
    if isinstance(value, bool):  # bool is an int subclass; a plan priority is never one.
        raise ValueError('Proposal priority must be an integer, not a boolean.')
    if isinstance(value, int):
        return value
    if isinstance(value, float):
        if value.is_integer():
            return int(value)
    elif isinstance(value, str):
        text = value.strip()
        if text and (text.lstrip('+-').isdigit()):
            return int(text)
    raise ValueError('Proposal priority must be an integer (got ' f'{value!r}).')


def _gap_assignments(value):
    if not isinstance(value, (list, tuple)):
        raise ValueError('Plan gap_assignments must be an array.')
    rows = []
    for item in value:
        if not isinstance(item, dict) or set(item) != set(GAP_ASSIGNMENT_SCHEMA['required']):
            raise ValueError('Plan gap_assignments entries must contain exactly the declared fields.')
        index = item['work_order_index']
        if not isinstance(index, int) or isinstance(index, bool) or index < 0:
            raise ValueError('Plan gap_assignments.work_order_index must be a nonnegative integer.')
        for key in ('gap_id', 'consumer_work_order_id', 'reason'):
            if not isinstance(item[key], str) or not item[key].strip():
                raise ValueError(f'Plan gap_assignments.{key} must be nonempty text.')
        rows.append({key: item[key] for key in GAP_ASSIGNMENT_SCHEMA['required']})
    return tuple(rows)


@dataclass(frozen=True, slots=True)
class Plan:
    """A conductor proposal (docs/02 §2 ``plan/v1``).

    ``next_work_orders`` is what to do next; ``stop_recommendation`` is the Lead saying "I believe
    the goal is covered / not worth continuing" (advisory — the kernel still owns the stop, docs/02
    §4); ``progress_narrative`` is the human-readable account surfaced to the operator.
    """

    next_work_orders: tuple[ProposedWorkOrder, ...] = field(default_factory=tuple)
    stop_recommendation: bool = False
    progress_narrative: str = ''
    input_assessments: tuple[dict, ...] = ()
    input_resolutions: tuple[dict, ...] = ()
    repair_resolutions: tuple[dict, ...] = ()
    gap_assignments: tuple[dict, ...] = ()
    materials_index: dict | None = None
    environment_responsibilities: tuple[dict, ...] = ()
    runtime_gap_resolutions: tuple[dict, ...] = ()
    action_errors: tuple[dict, ...] = ()
    relation_indexes: dict = field(default_factory=dict)

    @classmethod
    def from_dict(cls, body: dict) -> 'Plan':
        if isinstance(body, dict):
            body = plan_wire_defaults(body)
        orders = body['next_work_orders']
        if not isinstance(orders, (list, tuple)):
            raise ValueError('Plan next_work_orders must be an array.')
        materials_index = body.get('materials_index')
        if materials_index is not None:
            if problem := materials_index_problem(materials_index):
                raise ValueError('Plan materials_index is invalid: ' + problem)
        parsed_orders = []
        material_errors = []
        for index, item in enumerate(orders):
            try:
                parsed_orders.append(ProposedWorkOrder.from_dict(item, path=f'$.next_work_orders[{index}]'))
            except MaterialRequirementError as error:
                material_errors.append(error)
        if material_errors:
            if len(material_errors) == 1:
                raise material_errors[0]
            combined = MaterialRequirementError(
                '$.next_work_orders',
                '; '.join(str(err) for err in material_errors),
            )
            combined.diagnostics = tuple(
                diag for err in material_errors for diag in getattr(err, 'diagnostics', ())
            )
            raise combined
        return cls(next_work_orders=tuple(parsed_orders),
                   stop_recommendation=_stop_recommendation(body.get('stop_recommendation', False)),
                   progress_narrative=_text(body.get('progress_narrative', ''), 'progress_narrative'),
                   input_assessments=_input_assessments(body.get('input_assessments', ())),
                   input_resolutions=records(body.get('input_resolutions', ()), RESOLUTION_SCHEMA,
                                             'input_resolutions'),
                   repair_resolutions=records(body.get('repair_resolutions', ()), REPAIR_RESOLUTION_SCHEMA,
                                              'repair_resolutions'),
                   gap_assignments=_gap_assignments(body.get('gap_assignments', ())),
                   environment_responsibilities=responsibilities(body.get('environment_responsibilities', ())),
                   runtime_gap_resolutions=records(body.get('runtime_gap_resolutions', ()),
                                                   RUNTIME_GAP_RESOLUTION_SCHEMA, 'runtime_gap_resolutions'),
                   materials_index=materials_index)

    def as_dict(self) -> dict:
        return {
            'next_work_orders': [proposal.as_dict() for proposal in self.next_work_orders],
            'stop_recommendation': self.stop_recommendation,
            'progress_narrative': self.progress_narrative,
            'input_assessments': list(self.input_assessments),
            'input_resolutions': list(self.input_resolutions),
            'repair_resolutions': list(self.repair_resolutions),
            'gap_assignments': list(self.gap_assignments),
            'materials_index': self.materials_index,
            'environment_responsibilities': list(self.environment_responsibilities),
            'runtime_gap_resolutions': list(self.runtime_gap_resolutions),
        }


def _input_assessments(value):
    if not isinstance(value, (tuple, list)):
        raise ValueError('Plan input_assessments must be an array.')
    rows = []
    for item in value:
        if not isinstance(item, dict):
            raise ValueError('Plan input assessment must be an object.')
        row = {key: _text(item[key], key) for key in INPUT_ASSESSMENT_SCHEMA['required']}
        if row['disposition'] not in INPUT_DISPOSITIONS:
            raise ValueError('Plan input assessment has an unknown disposition.')
        if not all(row[key].strip() for key in ('input_id', 'reason', 'next_step')):
            raise ValueError('Plan input assessment needs an ID, reason and next step.')
        rows.append(row)
    return tuple(rows)
