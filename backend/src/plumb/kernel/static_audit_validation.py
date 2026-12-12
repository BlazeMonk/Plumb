"""Judge submitted static artifacts; independent review still owns research acceptance."""

import csv
import json
import re
from pathlib import PurePosixPath

from plumb.kernel.static_audit_contract import (
    bind_static_audit_contract, bind_cross_class_integrity_snapshot, _cross_class_integrity_problems,
)
from plumb.kernel.static_audit_checker import _expert_problems
from plumb.kernel.static_audit_citations import validate_citations
from plumb.kernel.static_audit_inputs import _read_baseline
from plumb.kernel.static_audit_matrix import _read_matrix, _validate_matrix
from plumb.kernel.static_audit_points import _validate_points
from plumb.kernel.static_audit_reconciliation import _validate_reconciliation, _semantic_unit_problems
from plumb.kernel.static_audit_report import _read_report_summary, _validate_report
from plumb.kernel.static_audit_shared import (
    STATIC_AUDIT_SCHEMA, STATIC_AUDIT_GATE, STATIC_AUDIT_CONTRACT_DOC, MATRIX_COLUMNS,
    TOP_LEVEL_ARTIFACTS, _ParsedState, _problem, _semantic_coverage,
    STATIC_AUDIT_CORE_PROFILE, STATIC_AUDIT_ADVISORY_CODES,
    STATIC_AUDIT_ADVISORY_PREFIXES,
)


def static_audit_gate_checks(work, artifacts, evidence, task_id, *, produced_evidence=()):
    config = work.artifact_contract.get('static_audit', {})
    if not config:
        return ()
    texts, problems = _artifact_texts(artifacts, evidence, task_id)
    state = _parse_submission(texts, problems)
    state.semantic_coverage = _semantic_coverage(config.get('coverage_policy', {}))
    state.core_acceptance_profile = config.get('acceptance_profile') == STATIC_AUDIT_CORE_PROFILE
    state.baseline, baseline_problems = _read_baseline(config, evidence)
    problems.extend(baseline_problems)
    if _semantic_coverage(config.get('coverage_policy', {})):
        state.coverage_baseline = {}
        for item in config.get('assigned_baseline_identities', ()):
            identity = f"{item.get('key')}|{item.get('identifier')}"
            if identity in state.baseline:
                state.coverage_baseline = {identity: state.baseline[identity]}
                break
    else:
        state.coverage_baseline = state.baseline
    problems.extend(_validate_reconciliation(state))
    problems.extend(_semantic_unit_problems(state, config))
    problems.extend(_validate_matrix(state))
    problems.extend(_validate_points(state, texts, {row['relative_path'] for row in artifacts}))
    problems.extend(validate_citations(work, state, evidence, task_id, produced_evidence))
    problems.extend(_validate_report(state, config))
    requests = _request_texts(artifacts, evidence, task_id, problems)
    problems.extend(_expert_problems(work, config, state, {**texts, **requests}))
    problems.extend(_cross_class_integrity_problems(config, evidence, task_id))
    return tuple(_check(problem, config) for problem in problems)


def _artifact_texts(artifacts, evidence, task_id):
    by_path = {row['relative_path']: row for row in artifacts if not row.get('binary')}
    problems = [_problem('artifact.missing', path, '$',
                        f'Required static-audit artifact {path!r} is missing.', 'format')
                for path in TOP_LEVEL_ARTIFACTS if path not in by_path]
    texts = {}
    for path, row in by_path.items():
        try:
            texts[path] = evidence.read_bytes(task_id, row['artifact_ref']).decode('utf-8')
        except (OSError, UnicodeDecodeError, ValueError) as error:
            problems.append(_problem('artifact.read', path, '$', str(error), 'runtime'))
    return texts, problems


def _request_texts(artifacts, evidence, task_id, problems):
    # Binary request bodies still carry protocol locators the exported checker must see.
    texts = {}
    for row in artifacts:
        path = row['relative_path']
        parts = PurePosixPath(path).parts
        if (len(parts) < 3 or parts[0] != 'points'
                or not re.fullmatch(r'request(_\d+)?\.burp', parts[-1])):
            continue
        try:
            content = evidence.read_bytes(task_id, row['artifact_ref'])
        except (OSError, ValueError) as error:
            problems.append(_problem('artifact.read', path, '$', str(error), 'runtime'))
            continue
        try:
            texts[path] = content.decode('utf-8')
        except UnicodeDecodeError:
            texts[path] = content.decode('latin-1')
    return texts



def _parse_submission(texts, problems):
    state = _ParsedState()
    if 'coverage_matrix.csv' in texts:
        try:
            state.matrix, found = _read_matrix(texts['coverage_matrix.csv'])
            problems.extend(found)
        except csv.Error as error:
            problems.append(_problem('matrix.parse', 'coverage_matrix.csv', '$', str(error), 'format'))
    state.reconciliation = _read_reconciliation(texts, problems)
    if 'analysis_report.md' in texts:
        summary = _read_report_summary(texts['analysis_report.md'])
        state.report = summary if isinstance(summary, dict) else None
        if state.report is None:
            problems.append(_problem('report.summary_missing', 'analysis_report.md', '$',
                'The report must contain one ```json static-audit-summary block.', 'format'))
    return state


def _read_reconciliation(texts, problems):
    if 'coverage_reconciliation.json' not in texts:
        return None
    try:
        document = json.loads(texts['coverage_reconciliation.json'])
    except json.JSONDecodeError as error:
        problems.append(_problem('reconciliation.parse', 'coverage_reconciliation.json', '$',
                                 f'Invalid JSON: {error}', 'format'))
        return None
    if not isinstance(document, dict):
        problems.append(_problem('reconciliation.type', 'coverage_reconciliation.json', '$',
                                 'Reconciliation must be a JSON object.', 'format'))
        return None
    return document


def _check(problem, config):
    reason = (f"{problem['artifact']} {problem['pointer']}: {problem['message']} "
              f"[repair={problem['repair_kind']}]")
    details = {key: value for key, value in problem.items()
               if key not in ('code', 'artifact', 'pointer', 'message', 'repair_kind')}
    if details:
        # Keep every affected identity available to the author through the existing
        # gate reason; the formatter must not discard repair context from a full check.
        reason += ' ' + json.dumps(details, ensure_ascii=False)
    # Profile selection is explicit. Existing frozen contracts have no core profile and
    # therefore retain their historical blocking enforcement.
    profile = config.get('acceptance_profile') if isinstance(config, dict) else ''
    explicit = problem.get('problem_severity')
    code = problem['code']
    catalog_advisory = (code in STATIC_AUDIT_ADVISORY_CODES
                        or code.startswith(STATIC_AUDIT_ADVISORY_PREFIXES))
    advisory = (
        profile == STATIC_AUDIT_CORE_PROFILE
        and (explicit == 'advisory' or catalog_advisory))
    if advisory:
        reason = f'Advisory, non-blocking: {reason}'
    return {'gate_id': STATIC_AUDIT_GATE, 'item_id': problem['code'],
            # Advisory rows remain machine-readable for diagnosis and future normalization,
            # but acceptance treats them as satisfied instead of forcing audit rework.
            'verdict': 'met' if advisory else 'unmet',
            'reason': reason, 'check_kind': 'schema', 'source_doc': STATIC_AUDIT_CONTRACT_DOC,
            'issue_severity': 'advisory' if advisory else 'blocking',
            'semantic_review_required': False}
