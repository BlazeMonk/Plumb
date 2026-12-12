#!/usr/bin/env python3
"""Mechanically normalize an existing static-audit delivery to vuln-static-audit/v1.

This is a **format tool, not an audit tool**.  It preserves every baseline identity, result,
class_reason, evidence reference, point ID, gap reason, next step and owner that already exists
in the delivery.  It never:

* invents a vulnerability or refutation;
* promotes ``not_analyzed`` to ``analyzed``;
* invents an entry trace for an unresolved row;
* removes an honest ``partial`` status from the report;
* changes any target source, configuration or runtime state.

The intended use is a retry after a legacy static-audit shape failed the kernel gate, or a new
author session that needs to repair its own final files before batch staging.  The final
semantic and cross-artifact verdict remains the host gate's responsibility.
"""

from __future__ import annotations

import argparse
import csv
import json
import re
from collections import defaultdict
from pathlib import Path
from typing import Any

SCHEMA = 'vuln-static-audit/v1'
MATRIX_COLUMNS = (
    'coverage_id', 'baseline_key', 'baseline_identifier', 'sub_item_id', 'row_locator',
    'group_id', 'analysis_state', 'result', 'trace_ref', 'class_state', 'class_reason',
    'evidence_refs', 'point_ids', 'gap_ids', 'unresolved_reason', 'makeup_owner', 'next_step',
)
JSON_FIELDS = ('evidence_refs', 'point_ids', 'gap_ids')
ANALYSIS_STATE_ALIASES = {
    'code_trace': 'analyzed',
    'reviewed': 'analyzed',
    'reviewed_grouped': 'analyzed',
}
SUMMARY_BLOCK = re.compile(r'```json[ \t]+static-audit-summary[ \t]*\n(.*?)\n```',
                           re.IGNORECASE | re.DOTALL)
MEDIA_TYPES = {
    '.md': 'text/markdown', '.csv': 'text/csv', '.json': 'application/json',
    '.txt': 'text/plain', '.burp': 'application/octet-stream', '.bin': 'application/octet-stream',
}


def as_json_list(value: Any) -> list[str]:
    """Convert a missing scalar or legacy comma list to the contract's JSON array."""
    if isinstance(value, list):
        return [str(item).strip() for item in value if str(item).strip()]
    if isinstance(value, str):
        text = value.strip()
        if not text or text == '[]':
            return []
        try:
            parsed = json.loads(text)
        except json.JSONDecodeError:
            parsed = [part.strip() for part in text.split(',') if part.strip()]
        if not isinstance(parsed, list):
            raise ValueError('legacy JSON field is not an array')
        return [str(item).strip() for item in parsed if str(item).strip()]
    return []


def slug(value: str) -> str:
    text = re.sub(r'[^A-Za-z0-9_.-]+', '-', str(value).strip()).strip('-').lower()
    return (text or 'unknown')[:120]


def media_type(path: Path) -> str:
    return MEDIA_TYPES.get(path.suffix.lower(), 'application/octet-stream')


def identity(row: dict[str, str]) -> str:
    return f"{row.get('baseline_key', '')}|{row.get('baseline_identifier', '')}"


def safe_write(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + '.tmp-normalize')
    temporary.write_text(content, encoding='utf-8')
    temporary.replace(path)


def write_json(path: Path, body: Any) -> None:
    safe_write(path, json.dumps(body, ensure_ascii=False, indent=2) + '\n')


def load_matrix(root: Path) -> list[dict[str, str]]:
    with (root / 'coverage_matrix.csv').open(newline='', encoding='utf-8') as stream:
        reader = csv.DictReader(stream)
        if reader.fieldnames != list(MATRIX_COLUMNS):
            raise ValueError(f'coverage_matrix.csv header cannot be normalized: {reader.fieldnames!r}')
        rows = list(reader)
    if not rows:
        raise ValueError('coverage_matrix.csv has no rows to preserve')
    return rows


def normalize_matrix(rows: list[dict[str, str]], owner: str) -> dict[str, Any]:
    no_such_group: dict[str, list[dict[str, str]]] = defaultdict(list)
    gap_members: dict[str, list[dict]] = defaultdict(list)
    warnings: list[str] = []
    closed_rows, unresolved_rows = [], []
    cleared_legacy_groups: list[str] = []

    for row in rows:
        original_state = row.get('analysis_state', '').strip()
        row['analysis_state'] = ANALYSIS_STATE_ALIASES.get(original_state, original_state)
        if row['analysis_state'] not in ('not_analyzed', 'analyzed', 'static_unknown'):
            warnings.append(f"Row {row['coverage_id']} has unsupported analysis_state {original_state!r}; it is preserved.")
        for field in JSON_FIELDS:
            row[field] = as_json_list(row.get(field))
        if row.get('result') == 'unresolved':
            if not row['gap_ids']:
                row['gap_ids'] = [f"gap-{slug(row['coverage_id'])}"]
            if row.get('group_id'):
                # A nonempty group forces a trace object in v1.  Grouping metadata for
                # unresolved rows moves to the row's gap and next_step; a static_unknown
                # trace is still retained so the matrix and reconciliation can reconcile.
                cleared_legacy_groups.append(row['coverage_id'])
            row['group_id'] = ''
            if row.get('analysis_state') == 'not_analyzed':
                row['trace_ref'] = ''
            unresolved_rows.append(row)
        elif row.get('analysis_state') == 'analyzed':
            if row.get('result') in ('candidate', 'refuted', 'not_applicable'):
                closed_rows.append(row)
            else:
                row['result'] = 'unresolved'
                row['trace_ref'] = ''
                unresolved_rows.append(row)
                warnings.append(
                    f"Row {row['coverage_id']} with analyzed state and result {row['result']!r} was normalized to unresolved.")
        for gap_id in row['gap_ids']:
            gap_members[gap_id].append(row)
        if not row.get('makeup_owner'):
            row['makeup_owner'] = owner

    traces, trace_by_group = {}, {}
    for row in unresolved_rows:
        if row.get('analysis_state') != 'static_unknown' or not row.get('trace_ref'):
            continue
        traces[row['trace_ref']] = {
            'trace_id': row['trace_ref'],
            'kind': 'reverse_trace',
            'stop_state': 'static_unknown',
            'hops': [{
                'location': row.get('row_locator') or row.get('coverage_id', ''),
                'action': row.get('unresolved_reason') or row.get('class_reason') or 'Static reverse trace stopped before a closed entry.',
            }],
            'entry_refs': [{'key': row['baseline_key'], 'identifier': row['baseline_identifier']}],
            'gap_ids': row.get('gap_ids', []),
        }
    for group_id in sorted({row['group_id'] for row in closed_rows if row['group_id']}):
        members = [row for row in closed_rows if row['group_id'] == group_id]
        trace_id = f'trace-{slug(group_id)}'
        trace_by_group[group_id] = trace_id
        traces[trace_id] = _trace_for_rows(trace_id, members)

    groups: list[dict[str, Any]] = []
    for group_id, trace_id in sorted(trace_by_group.items()):
        members = [row for row in closed_rows if row['group_id'] == group_id]
        groups.append({
            'group_id': group_id,
            'member_coverage_ids': [row['coverage_id'] for row in members],
            'trace_ref': trace_id,
            'equivalence_conditions': [
                f'Preserved from the source matrix group_id {group_id}; this normalizer did not infer a new group.',
            ],
            'member_bindings': {row['coverage_id']: row.get('row_locator', '') for row in members},
            'exceptions': [],
        })
        for row in members:
            row['trace_ref'] = trace_id

    for row in closed_rows:
        if row.get('group_id'):
            continue
        trace_id = f"trace-{slug(row['coverage_id'])}"
        row['trace_ref'] = trace_id
        traces[trace_id] = _trace_for_rows(trace_id, [row])

    gaps: list[dict[str, Any]] = []
    for gap_id in sorted(gap_members):
        members = gap_members[gap_id]
        first = members[0]
        if first.get('result') == 'unresolved' and first.get('analysis_state') == 'not_analyzed':
            kind = 'not_analyzed'
        elif first.get('result') == 'unresolved':
            kind = 'source_unavailable'
        else:
            # A candidate may still retain a concrete baseline/entry-mapping gap without
            # weakening its source-to-sink conclusion.
            kind = 'baseline_gap'
        gaps.append({
            'gap_id': gap_id,
            'kind': kind,
            'affected_coverage_ids': [row['coverage_id'] for row in members],
            'reason': first.get('unresolved_reason') or first.get('class_reason') or 'Blocking static-analysis gap preserved from the source matrix.',
            'next_action': first.get('next_step') or 'Continue the static audit with the assigned owner.',
            'owner': first.get('makeup_owner') or owner,
            'blocks_closure': True,
        })

    if cleared_legacy_groups:
        warnings.append(
            f'Cleared legacy group_id on {len(cleared_legacy_groups)} unresolved rows; '
            'row.next_step and the concrete gap preserve the next static pass without implying a trace.')
    if not gaps and unresolved_rows:
        warnings.append('Unresolved rows exist but no concrete gap ID could be retained or generated.')
    return {
        'traces': traces,
        'groups': groups,
        'gaps': gaps,
        'gap_members': gap_members,
        'warnings': warnings,
    }


def _trace_for_rows(trace_id: str, members: list[dict[str, str]]) -> dict[str, Any]:
    return {
        'trace_id': trace_id,
        'kind': 'reverse_trace' if any(row.get('result') == 'candidate' for row in members) else 'applicability_trace',
        'stop_state': 'entry' if any(row.get('result') == 'candidate' for row in members) else 'not_applicable',
        'hops': [{
            'location': row.get('row_locator') or row.get('coverage_id', ''),
            'action': f"Preserved source row result={row.get('result', '')}; {row.get('class_reason', '')}",
        } for row in members if row.get('row_locator') or row.get('coverage_id')],
        'entry_refs': [{'key': row['baseline_key'], 'identifier': row['baseline_identifier']}
                       for row in members],
        'gap_ids': [],
    }


def attach_candidate_trace_details(rows: list[dict[str, str]], root: Path, traces: dict[str, Any]) -> None:
    for row in rows:
        if row.get('result') != 'candidate' or not row.get('point_ids'):
            continue
        path = root / 'points' / row['point_ids'][0] / 'point.json'
        if not path.is_file():
            continue
        try:
            point = json.loads(path.read_text(encoding='utf-8'))
        except (OSError, UnicodeError, json.JSONDecodeError):
            continue
        reverse = point.get('reverse_trace') if isinstance(point, dict) else None
        hops = reverse.get('hops') if isinstance(reverse, dict) else None
        if isinstance(hops, list) and hops:
            traces[row['trace_ref']]['hops'] = hops


def _request_texts_for_point(root: Path, point: dict[str, Any]) -> list[str]:
    texts: list[str] = []
    for filename in point.get('burp_request_file') or ():
        path = root / 'points' / point.get('point_id', '') / str(filename)
        if path.is_file():
            try:
                texts.append(path.read_text(encoding='utf-8'))
            except (OSError, UnicodeError):
                continue
    return texts


def _align_controlled_input_locators(point: dict[str, Any], root: Path) -> None:
    """Copy request locators from submitted request contracts, without inventing values.

    The machine checker locators must be literal tokens from the request file.  Authors often
    record the short ``name=`` form while the request already has ``name=value``.  This helper
    mechanically replaces the short locator with the exact submitted token when present.
    """
    texts = _request_texts_for_point(root, point)
    for controlled_input in point.get('controlled_inputs') or []:
        if not isinstance(controlled_input, dict):
            continue
        name = str(controlled_input.get('name') or '').strip()
        if not name:
            continue
        current = str(controlled_input.get('request_locator') or '')
        if current not in ('', name + '='):
            continue
        match = re.search(rf'(?<![A-Za-z0-9_]){re.escape(name)}=[^\s&]+', '\n'.join(texts))
        if match:
            controlled_input['request_locator'] = match.group(0)


def normalize_points(rows: list[dict[str, str]], root: Path, expert_id: str) -> None:
    rows_by_point = defaultdict(list)
    for row in rows:
        for point_id in row.get('point_ids', []):
            rows_by_point[point_id].append(row)
    for point_id, point_rows in rows_by_point.items():
        path = root / 'points' / point_id / 'point.json'
        if not path.is_file():
            continue
        try:
            point = json.loads(path.read_text(encoding='utf-8'))
        except (OSError, UnicodeError, json.JSONDecodeError):
            continue
        if not isinstance(point, dict):
            continue
        baselines = sorted({(row['baseline_key'], row['baseline_identifier']) for row in point_rows})
        point['point_id'] = point_id
        point['expert_id'] = point.get('expert_id') or expert_id
        point['coverage_ids'] = [row['coverage_id'] for row in point_rows]
        point['baselines'] = [{'key': key, 'identifier': identifier} for key, identifier in baselines]
        point.setdefault('expert_class_state', point_rows[0].get('class_state', ''))
        point['trace_ref'] = point_rows[0].get('trace_ref', '')
        point['coverage_status'] = 'candidate' if point_rows[0].get('result') == 'candidate' else 'excluded'
        point['state'] = 'included'
        point.setdefault('evidence_refs', [item for row in point_rows for item in row.get('evidence_refs', [])])
        _align_controlled_input_locators(point, root)
        write_json(path, point)


def summary(rows: list[dict[str, str]], model: dict[str, Any], previous_summary: dict[str, Any] | None = None) -> dict[str, Any]:
    rows_by_identity = defaultdict(list)
    for row in rows:
        rows_by_identity[identity(row)].append(row)

    def closed(values: list[dict[str, str]]) -> bool:
        return bool(values) and all(
            row.get('analysis_state') == 'analyzed' and row.get('result') in (
                'candidate', 'refuted', 'not_applicable')
            for row in values)

    closed_identities = sum(closed(values) for values in rows_by_identity.values())
    analyzed_identities = sum(
        any(row.get('analysis_state') != 'not_analyzed' for row in values)
        for values in rows_by_identity.values())
    unresolved_rows = [row for row in rows if row.get('result') == 'unresolved']
    candidate_points = sorted({point for row in rows if row.get('result') == 'candidate'
                               for point in row.get('point_ids', [])})
    blocking_gap_ids = [gap['gap_id'] for gap in model['gaps'] if gap['blocks_closure'] is True]
    report_summary = {
        'schema': SCHEMA,
        'vulnerability_found': 'yes' if candidate_points else 'no',
        'vulnerability_count': len(candidate_points),
        'confirmed_vulnerability_count': 0,
        'full_analysis_status': 'partial' if unresolved_rows else 'complete',
        'interface_analysis_status': f'{closed_identities}/{len(rows_by_identity)}',
        'interface_denominator': len(rows_by_identity),
        'interface_closed_count': closed_identities,
        'non_interface_surface_analysis_status': (
            'No synthetic non-interface denominator was introduced; accepted non-interface '
            'identities remain governed by the host static baseline.'),
        'top_gaps': blocking_gap_ids,
    }
    previous_summary = previous_summary or {}
    denominator = previous_summary.get('semantic_unit_denominator')
    if isinstance(denominator, int) and denominator >= 0:
        closed_units = len({
            row.get('sub_item_id') for row in rows
            if row.get('sub_item_id') and row.get('result') in ('candidate', 'refuted', 'not_applicable')
        })
        report_summary['semantic_unit_denominator'] = denominator
        report_summary['semantic_unit_closed_count'] = closed_units
        report_summary['semantic_unit_analysis_status'] = f'{closed_units}/{denominator}'
    return report_summary, {
        'baseline_identity_count': len(rows_by_identity),
        'matrix_identity_count': len(rows_by_identity),
        'missing_identity_count': 0,
        'synthetic_identity_count': 0,
        'analyzed_identity_count': analyzed_identities,
        'closed_identity_count': closed_identities,
        'unresolved_row_count': len(unresolved_rows),
        'candidate_point_count': len(candidate_points),
    }


def write_matrix(root: Path, rows: list[dict[str, str]]) -> None:
    path = root / 'coverage_matrix.csv'
    with path.open('w', newline='', encoding='utf-8') as stream:
        writer = csv.DictWriter(stream, fieldnames=list(MATRIX_COLUMNS), lineterminator='\n')
        writer.writeheader()
        for row in rows:
            output = dict(row)
            for field in JSON_FIELDS:
                output[field] = json.dumps(output[field], ensure_ascii=False, separators=(',', ':'))
            writer.writerow(output)


def write_reconciliation(root: Path, previous: dict[str, Any], model: dict[str, Any],
                        declared: dict[str, int]) -> None:
    document = dict(previous) if isinstance(previous, dict) else {}
    previous_traces = {
        trace.get('trace_id'): trace
        for trace in previous.get('traces', []) if isinstance(trace, dict) and trace.get('trace_id')
    } if isinstance(previous, dict) else {}
    previous_gaps = {
        gap.get('gap_id'): gap
        for gap in previous.get('gaps', []) if isinstance(gap, dict) and gap.get('gap_id')
    } if isinstance(previous, dict) else {}
    traces = []
    for trace in model['traces'].values():
        source = dict(previous_traces.get(trace['trace_id'], {}))
        source.update(trace)
        source['kind'] = source.get('kind') or 'reverse_trace'
        traces.append(source)
    gaps = []
    for gap in model['gaps']:
        source = dict(previous_gaps.get(gap['gap_id'], {}))
        source.update(gap)
        gaps.append(source)
    document.update({
        'schema': SCHEMA,
        'traces': traces,
        'groups': model['groups'],
        'gaps': gaps,
        'declared_summary': declared,
    })
    write_json(root / 'coverage_reconciliation.json', document)


def write_report(root: Path, report_summary: dict[str, Any]) -> None:
    path = root / 'analysis_report.md'
    body = path.read_text(encoding='utf-8') if path.is_file() else ''
    body = SUMMARY_BLOCK.sub('', body).strip()
    content = ('# Static audit normalized delivery summary\n\n'
               '```json static-audit-summary\n'
               + json.dumps(report_summary, ensure_ascii=False, indent=2)
               + '\n```\n\n' + body + '\n')
    safe_write(path, content)


def build_batch_plan(root: Path, source_prefix: str) -> dict[str, Any]:
    items = []
    for path in sorted(item for item in root.rglob('*') if item.is_file()):
        relative = path.relative_to(root).as_posix()
        if relative == 'artifact_batch_plan.json' or relative.startswith('.plumb'):
            continue
        items.append({
            'kind': 'file',
            'path': f'{source_prefix}/{relative}',
            'relative_path': relative,
            'media_type': media_type(path),
        })
    return {'version': 1, 'items': items}


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root', required=True, type=Path,
                        help='Expert final-output directory (containing coverage_matrix.csv).')
    parser.add_argument('--expert-id', required=True,
                        help='Current expert ID; used for required point fields and new owners of last resort.')
    parser.add_argument('--source-prefix', default='out',
                        help='Stable artifact wire prefix, normally out. The physical root '
                             'may be out-<session_id>; the host maps the two paths.')
    parser.add_argument('--dry-run', action='store_true',
                        help='Print the mechanical transformation summary without writing files.')
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    root = args.root.resolve()
    matrix_path = root / 'coverage_matrix.csv'
    reconciliation_path = root / 'coverage_reconciliation.json'
    report_path = root / 'analysis_report.md'
    if not root.is_dir() or not matrix_path.is_file() or not reconciliation_path.is_file() or not report_path.is_file():
        raise SystemExit('The output root must contain coverage_matrix.csv, coverage_reconciliation.json and analysis_report.md.')

    rows = load_matrix(root)
    model = normalize_matrix(rows, args.expert_id)
    attach_candidate_trace_details(rows, root, model['traces'])
    normalize_points(rows, root, args.expert_id)
    previous_summary: dict[str, Any] = {}
    if report_path.is_file():
        match = SUMMARY_BLOCK.search(report_path.read_text(encoding='utf-8'))
        if match:
            try:
                candidate = json.loads(match.group(1).strip())
                if isinstance(candidate, dict):
                    previous_summary = candidate
            except json.JSONDecodeError:
                previous_summary = {}
    report_summary, declared = summary(rows, model, previous_summary)
    plan = build_batch_plan(root, args.source_prefix)

    outcome = {
        'schema': SCHEMA,
        'root': str(root),
        'expert_id': args.expert_id,
        'matrix_rows': len(rows),
        'trace_count': len(model['traces']),
        'group_count': len(model['groups']),
        'gap_count': len(model['gaps']),
        'candidate_point_count': report_summary['vulnerability_count'],
        'artifact_count': len(plan['items']),
        'artifact_batch_plan_path': str(root / 'artifact_batch_plan.json'),
        'warnings': model['warnings'][:20],
        'principle': 'Mechanical format normalization only: results and coverage states are preserved.',
    }
    if args.dry_run:
        print(json.dumps({**outcome, 'dry_run': True, 'report_summary': report_summary,
                          'declared_summary': declared}, ensure_ascii=False, indent=2))
        return 0

    write_matrix(root, rows)
    previous = json.loads(reconciliation_path.read_text(encoding='utf-8'))
    write_reconciliation(root, previous, model, declared)
    write_report(root, report_summary)
    plan = build_batch_plan(root, args.source_prefix)
    write_json(root / 'artifact_batch_plan.json', plan)
    outcome['artifact_count'] = len(plan['items'])
    print(json.dumps(outcome, ensure_ascii=False, indent=2))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
