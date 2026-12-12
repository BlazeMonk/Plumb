"""Static submission vocabulary and shared parsed state; no supply or runtime access."""

import re
from collections import defaultdict
from dataclasses import dataclass

STATIC_AUDIT_SCHEMA = 'vuln-static-audit/v1'
CROSS_CLASS_INTEGRITY_SCHEMA = 'static-audit-cross-class-integrity/v1'
COVERAGE_UNIT_INTERFACE = 'interface_identity'
COVERAGE_UNITS = ('interface_identity', 'method_family', 'semantic_unit')
SEMANTIC_COVERAGE_UNITS = ('method_family', 'semantic_unit')
STATIC_AUDIT_GATE = 'static-audit'
STATIC_AUDIT_CORE_PROFILE = 'static-audit-core-v1'
STATIC_AUDIT_REVIEW_MODE = 'catalog-delivery-v1'
STATIC_AUDIT_LIGHT_REVIEW_PRODUCTION = 'static_audit_catalog_review'
STATIC_AUDIT_LIGHT_REQUEST_TIMEOUT_S = 300.0
STATIC_AUDIT_CHECKPOINT_PROJECTION = (
    'schema', 'acceptance_profile', 'review_mode', 'coverage_policy', 'contract_doc',
    'materials_index_ref', 'materials_index_path', 'assigned_baseline_identities',
    'provenance_anchor_role',
    'materials_binding', 'material_scope', 'source_packets', 'report_summary_requirements',
)
STATIC_AUDIT_CONTRACT_DOC = 'common/contract/vuln_static_audit_gate'
TOP_LEVEL_ARTIFACTS = ('analysis_report.md', 'coverage_matrix.csv',
                        'coverage_reconciliation.json')
MATRIX_COLUMNS = (
    'coverage_id', 'baseline_key', 'baseline_identifier', 'sub_item_id', 'row_locator',
    'group_id', 'analysis_state', 'result', 'trace_ref', 'class_state', 'class_reason',
    'evidence_refs', 'point_ids', 'gap_ids', 'unresolved_reason', 'makeup_owner', 'next_step',
)
JSON_MATRIX_FIELDS = ('evidence_refs', 'point_ids', 'gap_ids')
ANALYSIS_STATES = ('not_analyzed', 'analyzed', 'static_unknown')
RESULT_STATES = ('candidate', 'refuted', 'not_applicable', 'unresolved')
TRACE_KINDS = ('reverse_trace', 'applicability_trace')
TRACE_STOP_STATES = ('entry', 'unreachable', 'blocked', 'static_unknown', 'not_applicable')
# Presentation or duplicate provenance metadata. These are retained as advisory feedback so
# the Lead can see drift, but they cannot reject an otherwise complete audit consequence.
STATIC_AUDIT_ADVISORY_CODES = frozenset({
    'point.baseline_extra',
    'expert.execution_identity_attribution_engine_version',
    # In the lightweight catalog pipeline these are presentational trace/group plumbing,
    # not evidence provenance or candidate conclusions. The required artifacts, baseline
    # coverage, points, and citations stay hard gates; a malformed reverse-trace envelope
    # must not consume the remaining end-to-end budget.
    'reconciliation.schema',
    'reconciliation.traces',
    'reconciliation.gaps',
    'reconciliation.summary',
    'trace.kind',
    'trace.stop_state',
    'trace.hops',
    'trace.entries',
    'trace.gap_type',
    'group.trace',
    'group.conditions',
    'group.bindings',
    'group.binding_mismatch',
    'group.row_trace_mismatch',
    # Flow-first catalog delivery: these are trace/group/count presentation contracts
    # and local negative-reason heuristics. They can be recorded as open_items without
    # invalidating the source, interfaces, candidate points, blocking controls, or
    # dynamic-verification materials consumed downstream.
    'matrix.evidence_refs.json',
    'matrix.point_ids.json',
    'matrix.gap_ids.json',
    'group.members',
    'group.member_mismatch',
    'reconciliation.summary_missing',
    'reconciliation.summary_mismatch',
    'baseline.missing_identity',
    'matrix.trace_ref',
    'matrix.trace_missing',
    'matrix.candidate_point_missing',
    'matrix.semantic_unit_anchor_mismatch',
    'matrix.semantic_unit_row_count',
    'matrix.semantic_unit_missing',
    'expert.weak_group_negative',
    'expert.generic_negative_reason',
    'report.summary_missing',
    # Flow-first interface/catalog bookkeeping. The substantive source, entry, sink,
    # point, citations and request files remain hard gates; row/report counts and gap
    # housekeeping do not justify dead-ending the downstream dynamic chain.
    'matrix.empty_field',
    'matrix.unresolved_state',
    'matrix.unresolved_gap',
    'matrix.not_applicable_reason',
    'group.row_group_missing',
    'group.trace_ref_missing',
    'report.interface_denominator',
    'report.interface_closed',
    'report.interface_status',
    'report.top_gaps_ref',
    'gap.id',
    'gap.duplicate',
    'gap.field',
    'gap.affected',
    'gap.row_missing',
    'gap.row_ref',
    'gap.not_blocking',
    'trace.entry_identity',
    'trace.entry_refs',
    # A valid point can still carry trace/control envelope drift.  The candidate's
    # source, sink, request files and citations stay blocking; runtime verification owns
    # exact blocker behavior, so these presentation deltas must not hide a real candidate.
    'point.reverse_trace',
    'point.control_contract',
    'point.control_state',
})
STATIC_AUDIT_ADVISORY_PREFIXES = (
    'gap.affected_',
)
POINT_FILES = ('audit_report.md', 'trigger.md', 'chain.md', 'expected_response.md')
REQUIRED_CHAIN_LINES = (
    'entry_point:', 'source_input:', 'sanitizer_or_bypass:', 'controlled_data_path:',
    'sink:', 'execution_context:', 'observable_side_effect:',
    'downstream_impact_boundary:', 'next_expert_or_verification:',
    'blocking_controls:', 'confirmed:', 'machine_observed:', 'status:',
)
POINT_SECTIONS = (
    '1. Point identity', '2. Vulnerability mechanism',
    '3. Source-to-sink trigger path and reverse trace',
    '4. Auth and access preconditions with blocking controls', '5. Complete trigger chain',
    '6. Simulated Burp request', '7. Expected response delta', '8. Counterexample and negative control',
    '9. Exploitation requirements when not directly request-triggerable',
    '10. Follow-up and provisional status',
)
REQUIRED_POINT_FIELDS = (
    'point_id', 'expert_id', 'coverage_ids', 'expert_class_state', 'baselines', 'trace_ref',
    'auth_precondition', 'blocking_controls', 'blocking_control_coverage', 'evidence_refs',
    'coverage_status', 'state',
)
AUTH_PRECONDITIONS = ('anonymous', 'user', 'admin', 'internal', 'local', 'unknown')
AUTH_PRECONDITION_ALIASES = {
    'unauth': 'anonymous',
    'unauthenticated': 'anonymous',
    'public': 'anonymous',
    'none': 'anonymous',
    'authenticated': 'user',
    'auth': 'user',
    'logged_in': 'user',
    'low_priv': 'user',
}


def normalize_auth_precondition(value):
    if not isinstance(value, str):
        return value
    cleaned = value.strip().lower()
    return AUTH_PRECONDITION_ALIASES.get(cleaned, cleaned)
CONTROL_COVERAGE = ('covered', 'partial', 'unclear')
SUMMARY_FIELDS = (
    'schema', 'vulnerability_found', 'vulnerability_count', 'confirmed_vulnerability_count',
    'full_analysis_status', 'interface_analysis_status', 'interface_denominator',
    'interface_closed_count', 'non_interface_surface_analysis_status', 'top_gaps',
)
SEMANTIC_SUMMARY_FIELDS = (
    'semantic_unit_analysis_status', 'semantic_unit_denominator',
    'semantic_unit_closed_count',
)
RECONCILIATION_SUMMARY = (
    'baseline_identity_count', 'matrix_identity_count', 'missing_identity_count',
    'synthetic_identity_count', 'analyzed_identity_count', 'closed_identity_count',
    'unresolved_row_count', 'candidate_point_count',
)
REPORT_BLOCK = re.compile(r'```json[ \t]+static-audit-summary[ \t]*\n(.*?)\n```',
                          re.IGNORECASE | re.DOTALL)
_BASELINE_JOIN = '{key}|{identifier}'


@dataclass
class _Row:
    raw: dict
    values: dict


@dataclass
class _ParsedState:
    matrix: list[_Row] = None
    reconciliation: dict | None = None
    report: dict | None = None
    baseline: dict[str, dict] = None
    coverage_baseline: dict[str, dict] = None
    matrix_identities: set[str] = None
    traces: dict[str, dict] = None
    groups: dict[str, dict] = None
    gaps: dict[str, dict] = None
    points: dict[str, dict] = None
    counts: dict[str, int] = None
    semantic_coverage: bool = False
    core_acceptance_profile: bool = False

    def __post_init__(self):
        self.matrix = self.matrix or []
        self.baseline = self.baseline or {}
        self.coverage_baseline = self.coverage_baseline if self.coverage_baseline is not None else self.baseline
        self.matrix_identities = self.matrix_identities or set()
        self.traces = self.traces or {}
        self.groups = self.groups or {}
        self.gaps = self.gaps or {}
        self.points = self.points or {}
        self.counts = self.counts or {}



def uses_catalog_static_review(work):
    """Whether a new research static-audit order uses the lightweight catalog reviewer."""
    static = work.artifact_contract.get('static_audit', {}) if isinstance(work.artifact_contract, dict) else {}
    return (work.acceptance_scope == 'research' and work.operation == 'research'
            and not work.exit_review_for and not work.parent_delivery
            and work.expert_id.startswith('vuln_')
            and static.get('review_mode') == STATIC_AUDIT_REVIEW_MODE)


def is_catalog_static_review(work):
    """Identify the host-created reviewer, never an author-declared mode."""
    return (bool(work.exit_review_for) and work.expert_id in ('conductor', 'review_falsifier')
            and work.production_kind == STATIC_AUDIT_LIGHT_REVIEW_PRODUCTION)


def _semantic_coverage(policy):
    return isinstance(policy, dict) and policy.get('unit') in SEMANTIC_COVERAGE_UNITS


def _coverage_unit_label(unit):
    return 'method family' if unit == 'method_family' else 'semantic unit'


def _is_list(value):
    return type(value) in (list, tuple)


def _problem(code, artifact, pointer, message, repair_kind='content', **extra):
    value = {'code': code, 'artifact': artifact, 'pointer': pointer, 'message': message,
             'repair_kind': repair_kind}
    value.update(extra)
    return value


def _checker_relative_path(expert_id: str) -> str:
    return f'experts/{expert_id}/scripts/static_audit_check.py'


def _matrix_identities(state: _ParsedState):
    return {_BASELINE_JOIN.format(key=row.values['baseline_key'],
                                identifier=row.values['baseline_identifier'])
            for row in state.matrix}


def _identity_counts(state: _ParsedState):
    rows_by_identity = defaultdict(list)
    for row in state.matrix:
        identity = _BASELINE_JOIN.format(key=row.values['baseline_key'],
                                         identifier=row.values['baseline_identifier'])
        rows_by_identity[identity].append(row)
    rows_by_coverage = {row.values['coverage_id']: row for row in state.matrix}
    closed, analyzed, unresolved = set(), set(), []
    for identity, rows in rows_by_identity.items():
        if any(row.values['analysis_state'] in ('analyzed', 'static_unknown') for row in rows):
            analyzed.add(identity)
        if all(row.values['analysis_state'] == 'analyzed'
               and row.values['result'] in ('candidate', 'refuted', 'not_applicable')
               and row.values['trace_ref'] in state.traces
               and state.traces[row.values['trace_ref']].get('stop_state') != 'static_unknown'
               for row in rows):
            closed.add(identity)
        unresolved.extend(row.values['coverage_id'] for row in rows
                          if row.values['result'] == 'unresolved')
    return rows_by_identity, rows_by_coverage, closed, analyzed, unresolved


def _ref_in_baseline(ref, baseline):
    return _identity_from_ref(ref) in baseline


def _identity_from_ref(ref):
    if not isinstance(ref, dict):
        return None
    key, identifier = ref.get('key'), ref.get('identifier')
    if not isinstance(key, str) or not isinstance(identifier, str):
        return None
    return _BASELINE_JOIN.format(key=key, identifier=identifier)


def _extend(target, source):
    if source:
        target.extend(source)
