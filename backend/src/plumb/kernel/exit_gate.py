"""Mechanical checks use collected bytes; semantic assertions require an independent work order."""

from fnmatch import fnmatchcase

from plumb.kernel.artifact_validation import artifact_content_problem
from plumb.contracts.delivery import MET, NOT_APPLICABLE, UNMET, UNRESOLVED, EXIT_GATE_VERDICTS
from plumb.kernel.audit_citations import missing_artifact_citation
from plumb.kernel.static_audit_validation import static_audit_gate_checks


class ExitGateFormatError(ValueError):
    """Raised when exit_gate_coverage has a repairable gate_id/item_id format mismatch."""

    def __init__(self, message, *, diagnostics=()):
        super().__init__(message)
        self.diagnostics = tuple(diagnostics)


def check_exit_gate(delivery, work, artifacts, evidence, task_id, *, static_checks=None):
    gate = work.expert_exit_gate
    checks = list(_artifact_checks(work.artifact_contract, artifacts, evidence, task_id))
    restoration_location_handoff = _restoration_location_handoff(work)
    if static_checks is None:
        static_checks = static_audit_gate_checks(work, artifacts, evidence, task_id,
            produced_evidence=tuple(item.evidence_id for item in delivery.evidence_produced))
    checks.extend(static_checks)
    if not gate:
        return tuple(checks)
    rows = _coverage_rows(delivery.exit_gate_coverage, gate)
    names = {row['relative_path'] for row in artifacts}
    eager_completion = _eager_static_analysis(work)
    for item in gate['items']:
        row = rows.get(item['id'])
        reason = _item_problem(row, names, evidence, task_id, item,
                               eager_completion=eager_completion,
                               restoration_location_handoff=restoration_location_handoff)
        passed_reason = (row or {}).get('reason', '').strip() or 'Evidence and artifact references exist.'
        checks.append({'gate_id': gate['id'], 'item_id': item['id'],
                       'verdict': UNMET if reason else MET, 'reason': reason or passed_reason,
                       'check_kind': item['check_kind'], 'source_doc': item.get('source_doc'),
                       'applicability': item.get('applicability', 'manual' if item['check_kind'] == 'manual' else ''),
                       # A profile can delegate a deterministic fast-path item
                       # completely to the host machine gate. 'met_only' is the
                       # narrow conditional mode used by final packaging gates: an
                       # applied/met claim still independently reviews, while an
                       # explicitly not-applicable branch does not.
                       'semantic_review_required': _semantic_review_required(item, row)})
    return tuple(checks)


def _semantic_review_required(item, row):
    mode = item.get('semantic_review_required', True)
    if mode == 'met_only':
        return row is not None and row['verdict'] == MET
    if isinstance(mode, bool):
        return mode
    return True


def check_exit_audit(delivery, work, evidence, task_id):
    goals = {row.criterion_id for row in delivery.goal_coverage}
    if goals != set(work.acceptance):
        raise ValueError('Exit audit must assess every original acceptance criterion exactly once.')
    for row in delivery.goal_coverage:
        if not row.reason.strip():
            raise ValueError('Every exit audit verdict needs a specific reason.')
        if row.verdict == 'unmet' and not row.evidence_ref:
            raise ValueError('An unmet audit criterion must cite the evidence or submission it checked.')
        if any(ref not in work.inputs for ref in row.evidence_ref):
            raise ValueError('Exit audits may cite only host-assigned inputs.')
    gate = work.expert_exit_gate
    if not gate:
        return ()
    rows = _coverage_rows(delivery.exit_gate_coverage, gate)
    if len(rows) != len(gate['items']):
        raise ValueError('Exit audit must assess every original exit gate item.')
    checks = []
    eager_completion = _eager_static_analysis(work)
    for item in gate['items']:
        row = rows[item['id']]
        _audit_item(row, work, evidence, task_id, item,
                    eager_completion=eager_completion)
        checks.append({'gate_id': gate['id'], 'item_id': item['id'],
                       'verdict': row['verdict'], 'reason': row['reason'],
                       'check_kind': item['check_kind'], 'source_doc': item.get('source_doc'),
                       'applicability': item.get('applicability', 'manual' if item['check_kind'] == 'manual' else ''),
                       'semantic_review_required': False})
    return tuple(checks)


def _eager_static_analysis(work):
    """Keep the research pipeline running despite static-stage applicability bookeeping.

    Static auditors legitimately encounter not_applicable method families. In the default
    flow they still must provide a reason and evidence/artifact references, but historical
    expert profiles should not reject an honest not_applicable merely because they omitted
    an applicability marker in their frontmatter.
    """
    return (str(getattr(work, 'research_stage', '')).endswith('static_analysis')
            and getattr(work, 'expert_id', '') in {
                'vuln_route_bypass', 'vuln_code_exec', 'conductor',
            })


def _audit_item(row, work, evidence, task_id, item=None, *, eager_completion=False):
    if not row['reason'].strip():
        raise ValueError('Every exit audit verdict needs a specific reason.')
    if row['artifact_paths']:
        raise ValueError('Exit audits cite archived artifacts, not their own output paths.')
    if any(ref not in work.inputs or not evidence.exists(task_id, ref) for ref in row['evidence_refs']):
        raise ValueError('Exit audit evidence must exist and belong to its assigned inputs.')
    if row['verdict'] == UNMET and not row['evidence_refs']:
        raise ValueError('An unmet audit item must cite the evidence or submission it checked.')
    if row['verdict'] == NOT_APPLICABLE and not _applicability_allowed(
            item, eager_completion=eager_completion):
        raise ValueError('not_applicable is not declared for this exit gate item.')
    if row['verdict'] not in (MET, NOT_APPLICABLE):
        return
    if not row['evidence_refs']:
        raise ValueError('A met or not_applicable exit audit item needs assigned evidence.')
    if problem := missing_artifact_citation(work, row):
        raise ValueError(problem)


def _coverage_rows(rows, gate):
    expected = {item['id'] for item in gate['items']}
    indexed = {}
    keys = {'gate_id', 'item_id', 'verdict', 'reason', 'evidence_refs', 'artifact_paths'}
    for index, row in enumerate(rows):
        if not isinstance(row, dict) or set(row) != keys:
            raise ValueError('Exit gate coverage must use the six declared fields.')
        if not isinstance(row['gate_id'], str) or not isinstance(row['item_id'], str):
            raise ValueError('Exit gate and item ids must be strings.')
        if row['gate_id'] != gate['id'] or row['item_id'] not in expected or row['item_id'] in indexed:
            field = 'gate_id' if row['gate_id'] != gate['id'] else 'item_id'
            code = 'duplicate_item_id' if (field == 'item_id' and row['item_id'] in indexed) else 'enum'
            message = (
                f"Exit gate coverage has an unknown or duplicate gate/item id: "
                f"{row['gate_id']!r}/{row['item_id']!r}. Expected gate_id={gate['id']!r} "
                f"and each item_id once from {sorted(expected)!r}."
            )
            raise ExitGateFormatError(
                message,
                diagnostics=({
                    'path': f'$.exit_gate_coverage[{index}].{field}',
                    'code': code,
                    'expected_gate_id': gate['id'],
                    'expected_item_ids': sorted(expected),
                    'actual': row[field],
                    'message': message,
                },),
            )
        if row['verdict'] not in EXIT_GATE_VERDICTS or not isinstance(row['reason'], str):
            raise ValueError('Exit gate coverage has an invalid verdict or reason.')
        for name in ('evidence_refs', 'artifact_paths'):
            if not isinstance(row[name], list) or not all(isinstance(value, str) for value in row[name]):
                raise ValueError(f'Exit gate {name} must be an array of strings.')
        indexed[row['item_id']] = row
    return indexed


def _applicability_allowed(item, *, eager_completion=False):
    if item is None:
        return True
    declared = str(item.get('applicability') or '').strip().lower()
    if declared in ('always', 'mandatory', 'unconditional', 'required'):
        return False
    # Allow experts to report not_applicable (with mandatory reasoning and existing
    # evidence/artifact backing enforced by callers) for conditional, scoped, or
    # undeclared profile clauses whose target precondition is absent (e.g. no .NET,
    # no IP allowlist, or no server-side session storage).
    return True


def _restoration_location_handoff(work):
    """Recognize the minimal code-restorer handoff contract.

    Representative files inside ``source_root_abs`` are point-in-time evidence behind the
    immutable ``location.json`` pointer.  They are deliberately not controller-staged
    artifacts, so a schema row describing the tree must not demand one receipt per source
    file.
    """
    return (work.expert_id == 'code_restorer'
            and any(isinstance(pattern, str) and pattern.startswith('restored_code/')
                    and pattern.endswith('/location.json')
                    for pattern in work.artifact_contract.get('required_paths', ())))


def _item_problem(row, names, evidence, task_id, item=None, *,
                  eager_completion=False, restoration_location_handoff=False):
    if row is None:
        return 'Exit gate item was not assessed.'
    if row['verdict'] == NOT_APPLICABLE:
        if not _applicability_allowed(item, eager_completion=eager_completion):
            return 'not_applicable is not declared for this exit gate item.'
    elif row['verdict'] not in (MET, NOT_APPLICABLE):
        return row['reason'] or f'Expert reported {row["verdict"]}.'
    if not row['reason'].strip():
        return 'A met or not_applicable exit gate item needs its reasoning.'
    if not row['evidence_refs'] and not row['artifact_paths']:
        return 'A met or not_applicable exit gate item needs evidence or a collected artifact.'
    if any(not evidence.exists(task_id, ref) for ref in row['evidence_refs']):
        return 'Exit gate evidence reference does not exist.'
    if (restoration_location_handoff and item is not None and item.get('id') == 'g2'
            and any(name.endswith('/location.json') or name == 'location.json' for name in names)):
        # g2 verifies the restored tree semantics through the accepted location manifest.
        # Other restoration gates anchor and validate that manifest and its source root.
        return ''
    if invalid := [path for path in row['artifact_paths'] if path not in names]:
        return f'Exit gate artifact paths were not collected: {invalid!r}; available paths: {sorted(names)!r}.'
    return ''


def _artifact_checks(contract, artifacts, evidence, task_id):
    names = {row['relative_path'] for row in artifacts}
    for pattern in contract.get('required_paths', ()):
        found = any(fnmatchcase(name, pattern) for name in names)
        yield _check('artifact:' + pattern, found, f'Required expert output {pattern!r} is missing.')
    for row in artifacts:
        problem = _artifact_problem(row, contract, evidence, task_id)
        yield _check('artifact:' + row['relative_path'], not problem, problem)


def _check(identifier, passed, reason):
    return {'gate_id': 'artifacts', 'item_id': identifier, 'verdict': 'met' if passed else 'unmet',
            'reason': 'Collected expert output verified.' if passed else reason,
            'check_kind': 'schema', 'semantic_review_required': False}


def _artifact_problem(row, contract, evidence, task_id):
    if not evidence.exists(task_id, row['artifact_ref']):
        return 'Collected artifact receipt is missing.'
    if any(not evidence.exists(task_id, ref) for ref in row['evidence_refs']):
        return 'Artifact cites evidence that does not exist.'
    if row.get('binary'):
        return ''  # Exact binary bytes are validated at staging; no gate needs to decode product code.
    content = evidence.read_bytes(task_id, row['artifact_ref']).decode('utf-8')
    return artifact_content_problem(row['relative_path'], content, contract)
