#!/usr/bin/env python3
"""Mechanically prepare and preflight a route-bypass method-family delivery.

This is a local format tool, not an audit tool.  It never invents a bypass,
refutes a family, promotes an unresolved row, or fabricates evidence.  It only
serializes an already-made route decision with the shared static-audit contract:

* standard CSV quoting for fields that contain commas or quotes;
* ``evidence_refs``, ``point_ids`` and ``gap_ids`` as JSON string arrays;
* candidate method ids/counts that exactly match candidate matrix rows;
* one-row method-family groups with explicit machine-equivalence conditions;
* a report summary and ``route_bypass_method_catalog`` that agree with the matrix.

The final host gate remains authoritative.  Semantic work must have happened
before this script is invoked.
"""

from __future__ import annotations

import argparse
import csv
import json
import re
import sys
from collections import defaultdict
from pathlib import Path
from typing import Any

SCHEMA = 'vuln-static-audit/v1'
EXPERT_ID = 'vuln_route_bypass'
ROUTE_METHOD_IDS = tuple(f'mf{number:02d}' for number in range(1, 13))
MATRIX_COLUMNS = (
    'coverage_id', 'baseline_key', 'baseline_identifier', 'sub_item_id', 'row_locator',
    'group_id', 'analysis_state', 'result', 'trace_ref', 'class_state', 'class_reason',
    'evidence_refs', 'point_ids', 'gap_ids', 'unresolved_reason', 'makeup_owner', 'next_step',
)
JSON_FIELDS = ('evidence_refs', 'point_ids', 'gap_ids')
CLOSED_RESULTS = {'candidate', 'refuted', 'not_applicable'}
SUMMARY_BLOCK = re.compile(
    r'```json[ \t]+static-audit-summary[ \t]*\n(.*?)\n```',
    re.IGNORECASE | re.DOTALL,
)


class DeliveryError(Exception):
    """A machine-format or cross-artifact consistency error."""


def _load_json(path: Path) -> dict[str, Any]:
    try:
        value = json.loads(path.read_text(encoding='utf-8'))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise DeliveryError(f'{path}: invalid JSON: {exc}') from exc
    if not isinstance(value, dict):
        raise DeliveryError(f'{path}: top-level JSON must be an object')
    return value


def _safe_write(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + '.tmp-route-delivery')
    temporary.write_text(content, encoding='utf-8')
    temporary.replace(path)


def _string_list(value: Any) -> list[str]:
    if isinstance(value, list):
        return [str(item).strip() for item in value if str(item).strip()]
    if isinstance(value, str) and value.strip():
        return [value.strip()]
    return []


def as_json_list(value: Any, field: str, coverage_id: str) -> list[str]:
    """Parse a list, JSON array, or a legacy scalar into contract list[str]."""
    if isinstance(value, list):
        return [str(item).strip() for item in value if str(item).strip()]
    if not isinstance(value, str) or not value.strip():
        return []
    text = value.strip()
    if text.startswith('['):
        try:
            parsed = json.loads(text)
        except json.JSONDecodeError as exc:
            raise DeliveryError(
                f'coverage_matrix.csv {coverage_id}/{field}: invalid JSON array: {exc}'
            ) from exc
        if not isinstance(parsed, list):
            raise DeliveryError(
                f'coverage_matrix.csv {coverage_id}/{field}: JSON value must be an array'
            )
        return [str(item).strip() for item in parsed if str(item).strip()]
    try:
        parsed = json.loads(text)
    except json.JSONDecodeError:
        parsed = None
    if isinstance(parsed, list):
        return [str(item).strip() for item in parsed if str(item).strip()]
    if isinstance(parsed, str):
        return [parsed] if parsed.strip() else []
    # Legacy writers occasionally emit a scalar wrapped in extra CSV quote
    # characters.  Unwrap only the outer quote runs; do not split or alter IDs.
    unwrapped = text
    while len(unwrapped) >= 2 and unwrapped[0] == '"' and unwrapped[-1] == '"':
        unwrapped = unwrapped[1:-1]
    unwrapped = unwrapped.strip()
    return [unwrapped] if unwrapped else []


def load_matrix(path: Path) -> list[dict[str, Any]]:
    try:
        with path.open(newline='', encoding='utf-8') as stream:
            reader = csv.DictReader(stream)
            if reader.fieldnames != list(MATRIX_COLUMNS):
                raise DeliveryError(
                    f'coverage_matrix.csv header must be exactly {list(MATRIX_COLUMNS)}; got {reader.fieldnames}'
                )
            rows = list(reader)
    except (OSError, UnicodeError, csv.Error) as exc:
        raise DeliveryError(f'coverage_matrix.csv: cannot read: {exc}') from exc
    if not rows:
        raise DeliveryError('coverage_matrix.csv: no route-method-family rows')

    parsed_rows: list[dict[str, Any]] = []
    for line_number, row in enumerate(rows, 2):
        if None in row:
            raise DeliveryError(
                'coverage_matrix.csv line:%d: row has %d fields; expected %d. '
                'Use csv.DictWriter so commas and quotes are escaped.' % (
                    line_number, len(row), len(MATRIX_COLUMNS)
                )
            )
        parsed = dict(row)
        for field in JSON_FIELDS:
            parsed[field] = as_json_list(parsed.get(field, ''), field, str(parsed.get('coverage_id', '')))
        if parsed.get('result') == 'candidate' and not parsed['point_ids']:
            raise DeliveryError(
                f"coverage_matrix.csv {parsed.get('coverage_id', '')}: candidate row needs point_ids"
            )
        if parsed.get('result') == 'unresolved' and not parsed['gap_ids']:
            raise DeliveryError(
                f"coverage_matrix.csv {parsed.get('coverage_id', '')}: unresolved row needs gap_ids"
            )
        parsed_rows.append(parsed)
    return parsed_rows


def write_matrix(path: Path, rows: list[dict[str, Any]]) -> None:
    with path.open('w', newline='', encoding='utf-8') as stream:
        writer = csv.DictWriter(stream, fieldnames=list(MATRIX_COLUMNS), lineterminator='\n')
        writer.writeheader()
        for row in rows:
            output = dict(row)
            for field in JSON_FIELDS:
                output[field] = json.dumps(output[field], ensure_ascii=False, separators=(',', ':'))
            writer.writerow(output)


def normalize_reconciliation(
    path: Path, rows: list[dict[str, Any]]
) -> dict[str, Any]:
    document = _load_json(path)
    if document.get('schema') != SCHEMA:
        document['schema'] = SCHEMA

    rows_by_group: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for row in rows:
        group_id = row.get('group_id', '')
        if group_id:
            rows_by_group[group_id].append(row)
    groups = document.get('groups')
    if not isinstance(groups, list):
        raise DeliveryError('coverage_reconciliation.json: groups must be an array')
    group_by_id = {
        group.get('group_id'): group
        for group in groups
        if isinstance(group, dict) and isinstance(group.get('group_id'), str)
    }
    output_groups: list[dict[str, Any]] = []
    for group_id, members in sorted(rows_by_group.items()):
        if len(members) != 1:
            group = group_by_id.get(group_id)
            if not isinstance(group, dict):
                raise DeliveryError(
                    f'reconciliation group {group_id}: multi-row group has no group object'
                )
            conditions = group.get('equivalence_conditions')
            if not (
                isinstance(conditions, list)
                and all(isinstance(item, str) and item.strip() for item in conditions)
            ):
                raise DeliveryError(
                    f'reconciliation group {group_id}: multi-row group needs explicit equivalence_conditions'
                )
            member_ids = group.get('member_coverage_ids')
            if not isinstance(member_ids, list) or set(member_ids) != {
                row['coverage_id'] for row in members
            }:
                raise DeliveryError(
                    f'reconciliation group {group_id}: member_coverage_ids must exactly match matrix rows'
                )
            normalized = dict(group)
        else:
            group = group_by_id.get(group_id)
            normalized = dict(group) if isinstance(group, dict) else {
                'trace_ref': members[0].get('trace_ref', ''),
                'exceptions': [],
            }
            normalized['group_id'] = group_id
            normalized.setdefault('trace_ref', members[0].get('trace_ref', ''))
            normalized['member_coverage_ids'] = [members[0]['coverage_id']]
            normalized['member_bindings'] = {
                members[0]['coverage_id']: members[0]['coverage_id']
            }
            normalized.setdefault('exceptions', [])
            normalized['equivalence_conditions'] = [
                'One route-method-family row; no equivalence with another method family is claimed.',
            ]
        if normalized.get('trace_ref') != members[0].get('trace_ref'):
            raise DeliveryError(
                f'reconciliation group {group_id}: trace_ref must match its matrix rows'
            )
        output_groups.append(normalized)

    # Keep unbound group objects only when they still match a matrix row.
    matrix_group_ids = set(rows_by_group)
    for group in groups:
        if not isinstance(group, dict):
            raise DeliveryError('coverage_reconciliation.json: every group must be an object')
        group_id = group.get('group_id')
        if isinstance(group_id, str) and group_id not in matrix_group_ids:
            raise DeliveryError(
                f'reconciliation group {group_id}: group has no matrix row'
            )
    document['groups'] = output_groups

    identities: dict[tuple[str, str], list[dict[str, Any]]] = defaultdict(list)
    for row in rows:
        identities[(row.get('baseline_key', ''), row.get('baseline_identifier', ''))].append(row)
    unresolved_rows = [row for row in rows if row.get('result') == 'unresolved']
    candidate_point_ids = _ordered_candidate_point_ids(rows)
    analyzed_identities = sum(
        any(row.get('analysis_state') in {'analyzed', 'static_unknown'} for row in members)
        for members in identities.values()
    )
    closed_identities = sum(
        all(row.get('analysis_state') == 'analyzed' and row.get('result') in CLOSED_RESULTS for row in members)
        for members in identities.values()
    )
    declared = document.get('declared_summary')
    document['declared_summary'] = declared if isinstance(declared, dict) else {}
    summary = document['declared_summary']
    summary.update({
        'baseline_identity_count': len(identities),
        'matrix_identity_count': len(identities),
        'missing_identity_count': 0,
        'synthetic_identity_count': 0,
        'analyzed_identity_count': analyzed_identities,
        'closed_identity_count': closed_identities,
        'unresolved_row_count': len(unresolved_rows),
        'candidate_point_count': len(candidate_point_ids),
    })
    # Leave existing gaps untouched; unresolved ownership and reasons are semantic content.
    if unresolved_rows and not isinstance(document.get('gaps'), list):
        raise DeliveryError('coverage_reconciliation.json: gaps must be an array for unresolved rows')
    return document


def _ordered_candidate_point_ids(rows: list[dict[str, Any]]) -> list[str]:
    values: list[str] = []
    for row in rows:
        if row.get('result') != 'candidate':
            continue
        for point_id in row.get('point_ids', []):
            if point_id not in values:
                values.append(point_id)
    return values


def _parse_summary(path: Path) -> tuple[str, dict[str, Any]]:
    try:
        body = path.read_text(encoding='utf-8')
    except (OSError, UnicodeError) as exc:
        raise DeliveryError(f'analysis_report.md: cannot read: {exc}') from exc
    matches = list(SUMMARY_BLOCK.finditer(body))
    if len(matches) != 1:
        raise DeliveryError(
            'analysis_report.md: exactly one ```json static-audit-summary block is required'
        )
    try:
        value = json.loads(matches[0].group(1))
    except json.JSONDecodeError as exc:
        raise DeliveryError(f'analysis_report.md: invalid static-audit-summary JSON: {exc}') from exc
    if not isinstance(value, dict):
        raise DeliveryError('analysis_report.md: static-audit-summary must be an object')
    return body, value


def _candidate_points_have_witnesses(root: Path, candidate_point_ids: list[str]) -> bool:
    for point_id in candidate_point_ids:
        path = root / 'points' / point_id / 'point.json'
        if not path.is_file():
            return False
        try:
            point = _load_json(path)
        except DeliveryError:
            return False
        method = point.get('route_bypass_method')
        witness_refs = method.get('representative_witness_refs') if isinstance(method, dict) else None
        if not _string_list(witness_refs):
            return False
    return True


def validate_candidates(root: Path, rows: list[dict[str, Any]]) -> None:
    for point_id in _ordered_candidate_point_ids(rows):
        path = root / 'points' / point_id / 'point.json'
        if not path.is_file():
            raise DeliveryError(f'candidate point {point_id}: {path} is missing')
        point = _load_json(path)
        if point.get('point_id') != point_id:
            point['point_id'] = point_id
            _safe_write(path, json.dumps(point, ensure_ascii=False, indent=2) + '\n')
        method = point.get('route_bypass_method')
        if not isinstance(method, dict) or not method.get('method_id'):
            raise DeliveryError(
                f'candidate point {point_id}: point.json must contain route_bypass_method.method_id'
            )
        if not _string_list(method.get('representative_witness_refs')):
            raise DeliveryError(
                f'candidate point {point_id}: representative_witness_refs must be a nonempty string array'
            )


def normalize_report(
    path: Path,
    root: Path,
    rows: list[dict[str, Any]],
    candidate_point_ids: list[str],
    reconciliation: dict[str, Any],
) -> str:
    body, summary = _parse_summary(path)
    catalog = summary.get('route_bypass_method_catalog')
    if not isinstance(catalog, dict):
        raise DeliveryError(
            'analysis_report.md: route_bypass_method_catalog is required; an interface list is not this denominator'
        )
    points_have_witnesses = _candidate_points_have_witnesses(root, candidate_point_ids)
    if candidate_point_ids and not points_have_witnesses:
        raise DeliveryError(
            'candidate points must have route_bypass_method.representative_witness_refs before formatting'
        )
    results = [row.get('result', '') for row in rows]
    unresolved = [row for row in rows if row.get('result') == 'unresolved']
    actual_sub_item_ids = [str(row.get('sub_item_id', '')) for row in rows]
    if sorted(actual_sub_item_ids) != sorted(ROUTE_METHOD_IDS):
        raise DeliveryError(
            'coverage_matrix.csv sub_item_id values must exactly equal the frozen '
            'vuln_route_bypass method families: '
            f'{sorted(ROUTE_METHOD_IDS)}; got {sorted(actual_sub_item_ids)}'
        )
    traces_by_id = {
        trace.get('trace_id'): trace
        for trace in reconciliation.get('traces') or []
        if isinstance(trace, dict) and isinstance(trace.get('trace_id'), str)
    }

    def row_is_closed(row):
        if row.get('analysis_state') != 'analyzed' or row.get('result') not in CLOSED_RESULTS:
            return False
        trace = traces_by_id.get(row.get('trace_ref', ''))
        if not isinstance(trace, dict) or trace.get('stop_state') == 'static_unknown':
            return False
        return True

    declared = reconciliation.get('declared_summary') if isinstance(
        reconciliation.get('declared_summary'), dict) else {}
    baseline_count = int(declared.get('baseline_identity_count', 0))
    interface_closed = int(declared.get('closed_identity_count', 0))
    semantic_closed = sum(row_is_closed(row) for row in rows)
    blocking_gaps = [
        gap for gap in reconciliation.get('gaps') or []
        if isinstance(gap, dict) and gap.get('blocks_closure') is True
    ]
    summary['schema'] = SCHEMA
    summary['vulnerability_found'] = 'yes' if candidate_point_ids else 'no'
    summary['vulnerability_count'] = len(candidate_point_ids)
    summary['confirmed_vulnerability_count'] = 0
    summary['interface_denominator'] = baseline_count
    summary['interface_closed_count'] = interface_closed
    summary['interface_analysis_status'] = f'{interface_closed}/{baseline_count}'
    summary['semantic_unit_denominator'] = len(ROUTE_METHOD_IDS)
    summary['semantic_unit_closed_count'] = semantic_closed
    summary['semantic_unit_analysis_status'] = f'{semantic_closed}/{len(ROUTE_METHOD_IDS)}'
    summary['full_analysis_status'] = (
        'complete' if semantic_closed == len(ROUTE_METHOD_IDS) and not blocking_gaps else 'partial'
    )
    summary['non_interface_surface_analysis_status'] = f'{semantic_closed}/{len(ROUTE_METHOD_IDS)}'
    if blocking_gaps:
        blocking_gap_ids = []
        for gap in blocking_gaps:
            gap_id = gap.get('gap_id')
            if isinstance(gap_id, str) and gap_id.strip() and gap_id not in blocking_gap_ids:
                blocking_gap_ids.append(gap_id)
        summary['top_gaps'] = blocking_gap_ids

    gap_ids = []
    for gap in catalog.get('missing_evidence_gap_ids') or []:
        if isinstance(gap, str) and gap not in gap_ids:
            gap_ids.append(gap)
    for gap in blocking_gaps:
        gap_id = gap.get('gap_id')
        if isinstance(gap_id, str) and gap_id.strip() and gap_id not in gap_ids:
            gap_ids.append(gap_id)
    if unresolved or blocking_gaps:
        for row in unresolved:
            for gap_id in row.get('gap_ids', []):
                if gap_id not in gap_ids:
                    gap_ids.append(gap_id)
        catalog['missing_evidence_gap_ids'] = gap_ids
        catalog['status'] = 'partial'
    else:
        catalog['missing_evidence_gap_ids'] = []
        catalog['status'] = 'complete'
    catalog['method_family_count'] = len(rows)
    catalog['candidate_method_count'] = len(candidate_point_ids)
    catalog['candidate_method_ids'] = candidate_point_ids
    catalog['refuted_method_count'] = results.count('refuted')
    catalog['not_applicable_method_count'] = results.count('not_applicable')
    catalog['unresolved_method_count'] = len(unresolved)
    catalog['representative_witness_count'] = len(candidate_point_ids) if points_have_witnesses else 0

    # Route experts occasionally inherit unrelated aggregate tables from other
    # work orders.  “Lineage totals” is not a route-method-family denominator
    # and cannot support this report.  Remove only that complete section; do not
    # alter any route analysis text.
    lineage_section = re.compile(
        r'^#{1,6}[^\n]*Lineage totals[^\n]*\n.*?(?=^#{1,6}[^\n]*|\n```json[ \t]+static-audit-summary|\Z)',
        re.IGNORECASE | re.MULTILINE | re.DOTALL,
    )
    body = lineage_section.sub('', body)
    body = re.sub(r'\n{4,}', '\n\n\n', body).strip() + '\n'

    replacement = '```json static-audit-summary\n' + json.dumps(
        summary, ensure_ascii=False, indent=2
    ) + '\n```'
    return SUMMARY_BLOCK.sub(replacement, body, count=1)


def _normalize_class_states(rows: list[dict[str, Any]]) -> list[str]:
    """Normalize not_applicable rows to class_state='other' per expert contract."""
    normalized_ids: list[str] = []
    for row in rows:
        if row.get('result') == 'not_applicable' and row.get('class_state') != 'other':
            row['class_state'] = 'other'
            normalized_ids.append(str(row.get('coverage_id') or row.get('sub_item_id') or ''))
    return normalized_ids


def _extract_frozen_baselines(taskpack_path: Path) -> set[tuple[str, str]]:
    """Extract host-assigned baseline identities from taskpack.json when present."""
    tp = _load_json(taskpack_path)
    found: set[tuple[str, str]] = set()

    def _collect(value: Any) -> None:
        if isinstance(value, dict):
            key = value.get('key') or value.get('baseline_key')
            ident = value.get('identifier') or value.get('baseline_identifier')
            if isinstance(key, str) and key.strip() and isinstance(ident, str) and ident.strip():
                found.add((key.strip(), ident.strip()))
        elif isinstance(value, list):
            for item in value:
                _collect(item)

    for container in (
        tp,
        tp.get('artifact_contract') if isinstance(tp.get('artifact_contract'), dict) else {},
        (tp.get('artifact_contract') or {}).get('static_audit')
        if isinstance(tp.get('artifact_contract'), dict)
        and isinstance((tp.get('artifact_contract') or {}).get('static_audit'), dict)
        else {},
    ):
        for field in (
            'assigned_baseline_identities',
            'accepted_identities',
            'baseline_identities',
            'frozen_baselines',
            'assigned_baselines',
            'baselines',
        ):
            if field in container:
                _collect(container.get(field))
        _collect(container)

    sa = (
        (tp.get('artifact_contract') or {}).get('static_audit')
        if isinstance(tp.get('artifact_contract'), dict)
        else None
    )
    if isinstance(sa, dict):
        idx_rel = sa.get('materials_index_path')
        if isinstance(idx_rel, str) and idx_rel.strip():
            idx_path = Path(idx_rel)
            if not idx_path.is_absolute():
                idx_path = taskpack_path.parent / idx_rel
            if idx_path.is_file():
                try:
                    idx_doc = _load_json(idx_path)
                    for field in ('accepted_identities', 'identities', 'baselines', 'entries'):
                        if field in idx_doc:
                            _collect(idx_doc.get(field))
                except DeliveryError:
                    pass
    return found


def _verify_taskpack_baselines(
    taskpack_path: Path,
    rows: list[dict[str, Any]],
    root: Path,
) -> dict[str, Any]:
    frozen = _extract_frozen_baselines(taskpack_path)
    if not frozen:
        return {'checked': False, 'frozen_count': 0}
    mismatched: list[str] = []
    for row in rows:
        ident = (str(row.get('baseline_key') or '').strip(), str(row.get('baseline_identifier') or '').strip())
        if ident not in frozen:
            mismatched.append(f"{row.get('coverage_id')}: {ident[0]}|{ident[1]}")
    for point_id in _ordered_candidate_point_ids(rows):
        pt_path = root / 'points' / point_id / 'point.json'
        if not pt_path.is_file():
            continue
        pt = _load_json(pt_path)
        baselines = pt.get('baselines')
        if isinstance(baselines, list):
            for item in baselines:
                if isinstance(item, dict):
                    ident = (str(item.get('key') or '').strip(), str(item.get('identifier') or '').strip())
                    if ident not in frozen:
                        mismatched.append(f"point:{point_id}: {ident[0]}|{ident[1]}")
    if mismatched:
        raise DeliveryError(
            'Baseline identity mismatch against frozen taskpack baselines '
            f'{sorted(f"{k}|{v}" for k, v in frozen)}: {mismatched[:5]}'
        )
    return {'checked': True, 'frozen_count': len(frozen)}


def _run_local_preflight(
    root: Path,
    rows: list[dict[str, Any]],
    reconciliation: dict[str, Any],
    report_body: str,
) -> dict[str, Any]:
    import importlib.util

    checker_path = Path(__file__).resolve().with_name('static_audit_check.py')
    if not checker_path.is_file():
        raise DeliveryError(f'preflight checker missing next to preparer: {checker_path}')
    spec = importlib.util.spec_from_file_location('_vuln_route_bypass_static_audit_check', checker_path)
    if spec is None or spec.loader is None:
        raise DeliveryError(f'unable to load preflight checker from {checker_path}')
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)

    match = SUMMARY_BLOCK.search(report_body)
    report_summary = json.loads(match.group(1)) if match else {}
    points: dict[str, Any] = {}
    points_dir = root / 'points'
    if points_dir.is_dir():
        for pt_file in sorted(points_dir.glob('*/point.json')):
            points[pt_file.parent.name] = _load_json(pt_file)

    snapshot = {
        'expert_id': EXPERT_ID,
        'rows': rows,
        'points': points,
        'groups': reconciliation.get('groups') or [],
        'gaps': reconciliation.get('gaps') or [],
        'traces': reconciliation.get('traces') or [],
        'report': report_summary,
    }
    errors = mod.check(snapshot)
    warnings = mod.audit_breadth_warnings(snapshot) if hasattr(mod, 'audit_breadth_warnings') else []
    return {
        'preflight_ok': len(errors) == 0,
        'error_count': len(errors),
        'warning_count': len(warnings),
        'errors': errors,
        'warnings': warnings,
    }


def prepare(
    root: Path,
    write: bool = False,
    *,
    taskpack: Path | None = None,
    preflight: bool = False,
) -> dict[str, Any]:
    matrix_path = root / 'coverage_matrix.csv'
    reconciliation_path = root / 'coverage_reconciliation.json'
    report_path = root / 'analysis_report.md'
    if not matrix_path.is_file():
        raise DeliveryError('output root must contain coverage_matrix.csv')
    if not reconciliation_path.is_file():
        raise DeliveryError('output root must contain coverage_reconciliation.json')
    if not report_path.is_file():
        raise DeliveryError('output root must contain analysis_report.md')

    rows = load_matrix(matrix_path)
    normalized_class_state_rows = _normalize_class_states(rows)
    candidate_point_ids = _ordered_candidate_point_ids(rows)
    if len(rows) != len(ROUTE_METHOD_IDS):
        raise DeliveryError(
            f'route-bypass delivery has {len(rows)} rows; exactly '
            f'{len(ROUTE_METHOD_IDS)} frozen method-family rows are required'
        )
    if len({row.get('coverage_id') for row in rows}) != len(rows):
        raise DeliveryError('coverage_matrix.csv: coverage_id values must be unique')
    validate_candidates(root, rows)
    baseline_check = (
        _verify_taskpack_baselines(taskpack, rows, root)
        if taskpack is not None else {'checked': False, 'frozen_count': 0}
    )
    reconciliation = normalize_reconciliation(reconciliation_path, rows)
    report_body = normalize_report(report_path, root, rows, candidate_point_ids, reconciliation)

    changes = {
        'matrix': True,
        'reconciliation': True,
        'report': True,
        'candidate_point_ids': candidate_point_ids,
        'method_family_count': len(rows),
        'unresolved_row_count': sum(row.get('result') == 'unresolved' for row in rows),
        'normalized_class_state_rows': normalized_class_state_rows,
        'baseline_check': baseline_check,
    }
    if write:
        write_matrix(matrix_path, rows)
        _safe_write(reconciliation_path, json.dumps(reconciliation, ensure_ascii=False, indent=2) + '\n')
        _safe_write(report_path, report_body)

    outcome: dict[str, Any] = {
        'schema': SCHEMA,
        'expert_id': EXPERT_ID,
        'root': str(root),
        'write': write,
        'changes': changes,
    }
    if preflight:
        pf = _run_local_preflight(root, rows, reconciliation, report_body)
        outcome['preflight'] = pf
        outcome['preflight_ok'] = pf['preflight_ok']
    return outcome


def parse_args(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root', required=True, type=Path, help='out-<session_id> delivery directory')
    parser.add_argument('--write', action='store_true', help='write normalized files; default only validates and previews')
    parser.add_argument('--taskpack', type=Path, default=None, help='optional taskpack.json to verify frozen baseline identities')
    parser.add_argument('--preflight', action='store_true', help='run local static_audit_check preflight and breadth warnings')
    return parser.parse_args(argv)


def main(argv: list[str]) -> int:
    args = parse_args(argv)
    try:
        outcome = prepare(
            args.root.resolve(),
            write=args.write,
            taskpack=args.taskpack.resolve() if args.taskpack else None,
            preflight=args.preflight,
        )
    except DeliveryError as exc:
        print(json.dumps({'ok': False, 'error': str(exc)}, ensure_ascii=False), file=sys.stderr)
        return 2
    ok = outcome.get('preflight_ok', True) if args.preflight else True
    print(json.dumps({'ok': ok, **outcome}, ensure_ascii=False, indent=2))
    return 0 if ok else 2


if __name__ == '__main__':
    raise SystemExit(main(sys.argv[1:]))
