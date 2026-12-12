"""Delivery — what an expert session returns for one work order (docs/02 §5, docs/06 §4 P2 seam).

The kernel runs every Delivery through a fixed four-step gate (schema → evidence existence →
goal_coverage per criterion → budget). This file is only the *data* — the gate logic lives in
the kernel. Per-criterion coverage is the heart of "did we meet the goal", which is domain logic,
not defensive validation (docs/06 §7.4): each acceptance criterion is judged met / unmet /
unresolved, and a claim must cite the evidence ids that back it.
"""

from dataclasses import dataclass, field

from plumb.contracts.host_wait import HOST_WAIT_SCHEMA
from plumb.contracts.material_dependency import MATERIAL_DEPENDENCY_SCHEMA, MaterialDependency
from plumb.contracts.external_input import (
    REQUEST_SCHEMA, RUNTIME_PREREQUISITE_GAP_SCHEMA, records,
)

MET = 'met'
UNMET = 'unmet'
UNRESOLVED = 'unresolved'
COVERAGE_VERDICTS = (MET, UNMET, UNRESOLVED)
# ``partial`` is a display-friendly alias for an unresolved exit item.  Inventory handoffs
# already allow explicit open items; rejecting only this spelling blocked real completed
# material delivery on a non-core presentation matching rule.
PARTIAL = 'partial'
NOT_APPLICABLE = 'not_applicable'
EXIT_GATE_VERDICTS = (*COVERAGE_VERDICTS, PARTIAL, NOT_APPLICABLE)
INCOMPLETE_EXIT_GATE_VERDICTS = (UNMET, UNRESOLVED, PARTIAL)
COMPLETE_EXIT_GATE_VERDICTS = (MET, NOT_APPLICABLE)
# Conditional profile gates need an explicit scope-absent verdict. Goal criteria never accept it.

# The schema id an expert's structured delivery declares (docs/02 §5 seam name).
DELIVERY_SCHEMA = 'delivery/v1'


def _items(body: dict, key: str) -> list | tuple:
    value = body.get(key, ())
    if not isinstance(value, (list, tuple)):
        # tuple('ev-1') silently turns a malformed citation into four different evidence ids.
        raise ValueError(f'Delivery {key} must be an array.')
    return value


# The *wire* schema the executor enforces on an expert session's structured reply (docs/03 §1:
# ``output_schema`` is "a JSON Schema the backend enforces"). It mirrors ``Delivery`` /
# ``CoverageItem`` below so ``Delivery.from_dict`` always has every field, and is the exact twin of
# ``plan.PLAN_OUTPUT_SCHEMA`` on the Lead side. Codex submits ``--output-schema`` in *strict* mode:
# every object must carry ``additionalProperties: false`` and list all its properties in ``required``.
# Without it, a real model returns prose and ``json.loads`` fails — the FakeExecutor never hits this
# (it ignores the schema and hands back a dict), so the gap only surfaces against a live model.
# ``usage`` is deliberately absent: honest token counts come from the executor's event stream
# (``turn.completed``), not from the model self-reporting, so ``Delivery.from_dict`` defaults it.
DELIVERY_OUTPUT_SCHEMA = {
    'type': 'object',
    'description': DELIVERY_SCHEMA,
    'additionalProperties': False,
    'required': [
        'work_order_id',
        'status',
        'findings',
        'goal_coverage',
        'open_items',
        'evidence_produced',
        'material_dependencies',
        'exit_gate_coverage',
        'artifacts',
        'artifact_refs',
        'external_input_requests',
        'runtime_prerequisite_gaps',
    ],
    'properties': {
        'work_order_id': {'type': 'string'},
        'status': {'type': 'string'},
        'findings': {'type': 'array', 'items': {'type': 'string'}},
        'goal_coverage': {
            'type': 'array',
            'items': {
                'type': 'object',
                'additionalProperties': False,
                'required': ['criterion_id', 'verdict', 'evidence_ref', 'reason'],
                'properties': {
                    'criterion_id': {'type': 'string'},
                    # ``verdict`` is the machine token the gate matches (gates.py _check_goal_coverage
                    # does ``verdict == MET``). A real model, unconstrained, writes prose like
                    # "met=true；<理由>" which can never equal 'met'; the enum forces the bare token
                    # and ``reason`` below gives the rationale a home of its own.
                    'verdict': {'type': 'string', 'enum': list(COVERAGE_VERDICTS)},
                    'evidence_ref': {'type': 'array', 'items': {'type': 'string'}},
                    'reason': {'type': 'string'},
                },
            },
        },
        'open_items': {'type': 'array', 'items': {'type': 'string'}},
        'external_input_requests': {'type': 'array', 'items': REQUEST_SCHEMA,
            'description': 'Missing inputs that only the user or an external owner can supply. '
                           'Cite affected unmet/unresolved criteria or exit items and observed evidence; '
                           'request the minimum condition for rechecking, never secret values. Otherwise [].'},
        'runtime_prerequisite_gaps': {'type': 'array', 'items': RUNTIME_PREREQUISITE_GAP_SCHEMA,
            'description': 'Machine-readable runtime prerequisites unavailable to this consumer, without '
                           'asserting whether an internal expert can repair them. Use for observed target '
                           'listener/route/binding/lifecycle/runtime-context gaps only. Keep true '
                           'user/platform-owned material in external_input_requests instead. Otherwise [].'},
        'artifact_refs': {'type': 'array', 'items': {'type': 'string'},
                          'description': 'Immutable artifact staging receipts owned by this logical delivery.'},
        'material_dependencies': {'type': 'array', 'items': MATERIAL_DEPENDENCY_SCHEMA,
            'description': 'For a blocked material handoff only. Name existing upstream work and '
                           'blocked criteria. Empty artifact_paths requests its accepted files; '
                           'empty evidence_refs is allowed when no original is readable. Otherwise use [].'},
        # C2 evidence channel (docs/02 §5 seam; discipline/evidence_externalization §1): a read-only
        # expert session has no live ``evidence.append``, so it returns raw observations inline here;
        # the kernel lands each in the append-only store *before* the gate's evidence-existence check.
        # ``content`` is UTF-8 text (the no-hash rule drops the doc shape's sha256 — we never checksum
        # our own bytes). The session then cites these ids in ``goal_coverage[].evidence_ref``.
        'evidence_produced': {
            'type': 'array',
            'description': 'Only newly produced raw observations. Use [] when citing existing evidence. '
                           'Host tool evidence_ids are already stored: cite them in goal_coverage.evidence_ref; '
                           'do not repeat or summarize them here, even under a new ID.',
            'items': {
                'type': 'object',
                'additionalProperties': False,
                'required': ['evidence_id', 'kind', 'content'],
                'properties': {
                    'evidence_id': {'type': 'string'},
                    'kind': {'type': 'string'},
                    'content': {'type': 'string'},
                },
            },
        },
        'exit_gate_coverage': {
            'type': 'array', 'items': {
                'type': 'object', 'additionalProperties': False,
                'required': ['gate_id', 'item_id', 'verdict', 'reason', 'evidence_refs', 'artifact_paths'],
                'properties': {
                    'gate_id': {'type': 'string'}, 'item_id': {'type': 'string'},
                    'verdict': {'type': 'string', 'enum': list(EXIT_GATE_VERDICTS),
                                'description': 'Use met/unmet/unresolved normally. not_applicable is only for a profile-declared or manual conditional gate whose precondition is absent; it still needs evidence.'},
                    'reason': {'type': 'string'},
                    'evidence_refs': {'type': 'array', 'items': {'type': 'string'}},
                    'artifact_paths': {'type': 'array', 'items': {'type': 'string'}},
                },
            },
        },
        'artifacts': {
            'type': 'array', 'description': 'Own final files, submitted as UTF-8 content for host collection.',
            'items': {
                'type': 'object', 'additionalProperties': False,
                'required': ['relative_path', 'media_type', 'content', 'evidence_refs'],
                'properties': {
                    'relative_path': {'type': 'string'}, 'media_type': {'type': 'string'},
                    'content': {'type': 'string'},
                    'evidence_refs': {'type': 'array', 'items': {'type': 'string'}},
                },
            },
        },
    },
}


@dataclass(frozen=True, slots=True)
class CoverageItem:
    """One acceptance criterion's verdict plus the evidence that backs it.

    ``evidence_ref`` holds append-only Evidence ids (docs/01 §3) — conclusions cite evidence,
    they do not inline it. An ``unresolved`` item is the honest "we could not decide" state, kept
    distinct from ``unmet`` so a challenger knows whether to re-attempt or refute.
    """

    criterion_id: str
    verdict: str
    evidence_ref: tuple[str, ...] = field(default_factory=tuple)
    # Free-text rationale for the verdict (docs/02 §5). Kept distinct from ``verdict`` — which is the
    # machine token the gate matches — so a real model has a place for its prose instead of polluting
    # the token. Optional: a FakeExecutor delivery that omits it round-trips unchanged.
    reason: str = ''

    @classmethod
    def from_dict(cls, body: dict) -> 'CoverageItem':
        return cls(
            criterion_id=body['criterion_id'],
            verdict=body['verdict'],
            evidence_ref=tuple(_items(body, 'evidence_ref')),
            reason=body.get('reason', ''),
        )


@dataclass(frozen=True, slots=True)
class ProducedEvidence:
    """One raw observation an expert session produced and wants to cite (docs/02 §5 C2 channel).

    A read-only ``codex exec`` session has no live ``evidence.append`` tool, so it returns its
    observations inline in the Delivery; the kernel lands each in the append-only EvidenceStore
    during the gate's evidence step. ``content`` is UTF-8 text — the no-hash rule (docs/06 §7.3) drops the
    doc shape's sha256, since we never checksum our own bytes. The id is then cited in
    ``CoverageItem.evidence_ref``.
    """

    evidence_id: str
    kind: str
    content: str

    @classmethod
    def from_dict(cls, body: dict) -> 'ProducedEvidence':
        return cls(
            evidence_id=body['evidence_id'],
            kind=body['kind'],
            content=body['content'],
        )


@dataclass(frozen=True, slots=True)
class Delivery:
    """A work order's result. ``status`` is the expert's self-reported outcome; the kernel gate
    re-derives the authoritative disposition (a session cannot self-declare achieved — docs/04 §5).

    ``findings`` are the research claims (empty for a Lead, whose Delivery status means "is the
    plan self-consistent" — docs/02 §6). ``usage`` is the best-effort meter from the session.
    """

    work_order_id: str
    status: str
    findings: tuple[str, ...] = field(default_factory=tuple)
    goal_coverage: tuple[CoverageItem, ...] = field(default_factory=tuple)
    open_items: tuple[str, ...] = field(default_factory=tuple)
    evidence_produced: tuple[ProducedEvidence, ...] = field(default_factory=tuple)
    usage: dict = field(default_factory=dict)
    exit_gate_coverage: tuple[dict, ...] = field(default_factory=tuple)
    artifacts: tuple[dict, ...] = field(default_factory=tuple)
    material_dependencies: tuple[MaterialDependency, ...] = field(default_factory=tuple)
    artifact_refs: tuple[str, ...] = ()
    external_input_requests: tuple[dict, ...] = ()
    runtime_prerequisite_gaps: tuple[dict, ...] = ()
    host_control_waits: tuple[dict, ...] = ()

    @classmethod
    def from_dict(cls, body: dict) -> 'Delivery':
        # Boundary deserialize: an executor's structured ``output`` becomes a Delivery before the
        # kernel gate ever runs — the gate judges typed records, not raw dicts. ``evidence_produced``
        # defaults empty so a legacy delivery (no C2 channel) round-trips unchanged.
        return cls(
            work_order_id=body['work_order_id'],
            status=body['status'],
            findings=tuple(_items(body, 'findings')),
            goal_coverage=tuple(
                CoverageItem.from_dict(item) for item in _items(body, 'goal_coverage')
            ),
            open_items=tuple(_items(body, 'open_items')),
            # The wire schema keeps evidence_produced required for v2; this boundary still
            # tolerates pre-C2/legacy records whose only meaningful inventory is empty.
            evidence_produced=tuple(
                ProducedEvidence.from_dict(item) for item in body.get('evidence_produced', ())
            ),
            usage=dict(body.get('usage', {})),
            exit_gate_coverage=tuple(_items(body, 'exit_gate_coverage')),
            artifacts=tuple(_items(body, 'artifacts')),
            material_dependencies=tuple(MaterialDependency.from_dict(item)
                                        for item in _items(body, 'material_dependencies')),
            artifact_refs=tuple(_items(body, 'artifact_refs')),
            external_input_requests=records(body.get('external_input_requests', ()), REQUEST_SCHEMA,
                                            'external_input_requests'),
            runtime_prerequisite_gaps=records(body.get('runtime_prerequisite_gaps', ()),
                                               RUNTIME_PREREQUISITE_GAP_SCHEMA,
                                               'runtime_prerequisite_gaps'),
            host_control_waits=records(body.get('host_control_waits', ()), HOST_WAIT_SCHEMA,
                                       'host_control_waits'),
        )

    def as_dict(self) -> dict:
        body = {
            'work_order_id': self.work_order_id,
            'status': self.status,
            'findings': list(self.findings),
            'goal_coverage': [
                {
                    'criterion_id': item.criterion_id,
                    'verdict': item.verdict,
                    'evidence_ref': list(item.evidence_ref),
                    'reason': item.reason,
                }
                for item in self.goal_coverage
            ],
            'open_items': list(self.open_items),
            'evidence_produced': [
                {
                    'evidence_id': item.evidence_id,
                    'kind': item.kind,
                    'content': item.content,
                }
                for item in self.evidence_produced
            ],
            'usage': self.usage,
            'exit_gate_coverage': list(self.exit_gate_coverage),
            'artifacts': list(self.artifacts),
            'material_dependencies': [item.as_dict() for item in self.material_dependencies],
            'artifact_refs': list(self.artifact_refs),
            'external_input_requests': list(self.external_input_requests),
            'runtime_prerequisite_gaps': list(self.runtime_prerequisite_gaps),
        }
        if self.host_control_waits:
            body['host_control_waits'] = list(self.host_control_waits)
        return body
