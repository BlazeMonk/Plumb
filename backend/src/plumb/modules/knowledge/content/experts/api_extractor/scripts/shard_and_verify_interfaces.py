#!/usr/bin/env python3
"""Deterministically shard, deduplicate, and verify api_extractor interface inventories.

Splits structured JSONL or CSV interface records into <=30-row CSV shards
(``interfaces_0001.csv`` ...), generates a local ``index.csv`` lookup table,
verifies 10-column schema, 13 protocol families, and global ``interface_id``
uniqueness, and atomically writes the O(1) 9-key ``interface_location.json``
pointer (``schema == "interface-inventory/v1"``).
"""

from __future__ import annotations

import argparse
from collections import Counter
import csv
import io
import json
import math
import os
from pathlib import Path, PurePosixPath
import re
import sys
import tempfile
from typing import Any

SCHEMA = 'interface-inventory/v1'
MAX_ROWS_PER_SHARD = 30
CSV_COLUMNS: tuple[str, ...] = (
    'interface_id',
    'product_component',
    'protocol',
    'listen_or_entry_path',
    'bind_scope',
    'ingress_or_gateway',
    'auth_boundary',
    'evidence_ref',
    'source_path',
    'notes',
)
INDEX_COLUMNS: tuple[str, ...] = (
    'shard_file',
    'row_count',
    'first_interface_id',
    'last_interface_id',
    'protocols',
    'components',
)
VALID_PROTOCOLS: frozenset[str] = frozenset({
    'http',
    'https',
    'ws',
    'wss',
    'grpc',
    'graphql',
    'soap',
    'xmlrpc',
    'jsonrpc',
    'mqtt',
    'amqp',
    'binary',
    'custom',
})
PROTOCOL_ALIASES: dict[str, str] = {
    'xml-rpc': 'xmlrpc',
    'xml_rpc': 'xmlrpc',
    'json-rpc': 'jsonrpc',
    'json_rpc': 'jsonrpc',
    'websocket': 'ws',
    'websockets': 'ws',
}
LOCATION_KEYS: tuple[str, ...] = (
    'schema',
    'inventory_dir_abs',
    'shard_count',
    'interface_count',
    'protocol_counts',
    'sample_interface_id',
    'coverage_state',
    'open_gaps',
    'evidence_refs',
)
LOCATION_OPTIONAL_KEYS: tuple[str, ...] = (
    'unknown_auth_boundary_count',
    'unresolved_prefix_count',
    'product_components',
    'detected_stacks',
)
SHARD_NAME_RE = re.compile(r'^interfaces_(\d{4,})\.csv$')


class InventoryShardError(ValueError):
    """Raised when interface records, shards, or pointer metadata violate contract invariants."""


def _atomic_write_text(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(prefix=f'.{path.name}.tmp-', dir=path.parent)
    tmp_path = Path(tmp_name)
    try:
        with os.fdopen(fd, 'w', encoding='utf-8', newline='') as handle:
            handle.write(content)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(tmp_path, path)
    finally:
        tmp_path.unlink(missing_ok=True)


def _normalize_protocol(raw: Any, locator: str) -> str:
    val = str(raw or '').strip().lower()
    val = PROTOCOL_ALIASES.get(val, val)
    if val not in VALID_PROTOCOLS:
        raise InventoryShardError(
            f'{locator}: invalid protocol {raw!r}; expected one of {sorted(VALID_PROTOCOLS)}'
        )
    return val


def _scalar_str(value: Any) -> str:
    if value is None:
        return ''
    if isinstance(value, (list, dict)):
        return json.dumps(value, ensure_ascii=False, separators=(',', ':'))
    return str(value).strip()


def _normalize_row(raw_row: dict[str, Any], index: int) -> dict[str, str]:
    if not isinstance(raw_row, dict):
        raise InventoryShardError(f'record {index}: expected object, got {type(raw_row).__name__}')
    locator = f'record {index}'
    proto = _normalize_protocol(raw_row.get('protocol'), locator)
    iid = _scalar_str(raw_row.get('interface_id'))
    comp = _scalar_str(raw_row.get('product_component')) or 'unknown'
    entry = _scalar_str(raw_row.get('listen_or_entry_path'))
    if not entry:
        raise InventoryShardError(f'{locator}: listen_or_entry_path must be nonempty')
    return {
        'interface_id': iid,
        'product_component': comp,
        'protocol': proto,
        'listen_or_entry_path': entry,
        'bind_scope': _scalar_str(raw_row.get('bind_scope')) or 'unknown',
        'ingress_or_gateway': _scalar_str(raw_row.get('ingress_or_gateway')) or 'unknown',
        'auth_boundary': _scalar_str(raw_row.get('auth_boundary')) or 'unknown',
        'evidence_ref': _scalar_str(raw_row.get('evidence_ref')) or 'unknown',
        'source_path': _scalar_str(raw_row.get('source_path')) or 'unknown',
        'notes': _scalar_str(raw_row.get('notes')),
    }


def _load_jsonl_records(path: Path) -> list[dict[str, str]]:
    if not path.is_file():
        raise InventoryShardError(f'JSONL input file does not exist: {path}')
    rows: list[dict[str, str]] = []
    with path.open(encoding='utf-8') as handle:
        for line_no, raw_line in enumerate(handle, 1):
            stripped = raw_line.strip()
            if not stripped:
                continue
            try:
                obj = json.loads(stripped)
            except json.JSONDecodeError as exc:
                raise InventoryShardError(f'{path}:{line_no}: invalid JSON: {exc}') from exc
            rows.append(_normalize_row(obj, len(rows) + 1))
    return rows


def _load_csv_records(path: Path) -> list[dict[str, str]]:
    if not path.is_file():
        raise InventoryShardError(f'CSV input file does not exist: {path}')
    try:
        with path.open(encoding='utf-8', newline='') as handle:
            reader = csv.DictReader(handle)
            if not reader.fieldnames:
                raise InventoryShardError(f'{path}: CSV has no header row')
            missing = [c for c in ('protocol', 'listen_or_entry_path') if c not in reader.fieldnames]
            if missing:
                raise InventoryShardError(f'{path}: CSV missing required columns {missing!r}')
            raw_rows = list(reader)
    except csv.Error as exc:
        raise InventoryShardError(f'{path}: CSV parse error: {exc}') from exc
    rows: list[dict[str, str]] = []
    for idx, raw_row in enumerate(raw_rows, 1):
        if None in raw_row:
            raise InventoryShardError(f'{path}: row {idx} has extra unquoted columns')
        rows.append(_normalize_row(raw_row, idx))
    return rows


def _prepare_and_dedup_rows(
    rows: list[dict[str, str]],
    *,
    dedup: bool,
) -> list[dict[str, str]]:
    prepared: list[dict[str, str]] = []
    seen_ids: set[str] = set()
    seen_semantic: set[tuple[str, str, str, str]] = set()
    auto_seq = 1

    for idx, row in enumerate(rows, 1):
        rec = dict(row)
        iid = rec['interface_id']
        semantic_key = (
            rec['product_component'],
            rec['protocol'],
            rec['listen_or_entry_path'],
            rec['source_path'],
        )
        if dedup:
            if (iid and iid in seen_ids) or semantic_key in seen_semantic:
                continue
            if not iid:
                while f'api_{auto_seq:04d}' in seen_ids:
                    auto_seq += 1
                iid = f'api_{auto_seq:04d}'
                auto_seq += 1
                rec['interface_id'] = iid
        else:
            if not iid:
                raise InventoryShardError(f'record {idx}: interface_id must be nonempty')
            if iid in seen_ids:
                raise InventoryShardError(f'record {idx}: duplicate interface_id {iid!r}')

        seen_ids.add(iid)
        seen_semantic.add(semantic_key)
        prepared.append(rec)

    return prepared


VALID_COMPONENT_STATUSES: frozenset[str] = frozenset({
    'scanned',
    'done',
    'complete',
    'completed',
    'excluded',
    'skipped',
    'pending',
    'unscanned',
    'todo',
    'open',
    'in_progress',
    'partial',
})
UNSCANNED_COMPONENT_STATUSES: frozenset[str] = frozenset({
    'pending',
    'unscanned',
    'todo',
    'open',
})
PARTIAL_COMPONENT_STATUSES: frozenset[str] = frozenset({
    'in_progress',
    'partial',
})
SCANNED_COMPONENT_STATUSES: frozenset[str] = frozenset({
    'scanned',
    'done',
    'complete',
    'completed',
})
EXCLUDED_COMPONENT_STATUSES: frozenset[str] = frozenset({
    'excluded',
    'skipped',
})
UNKNOWN_AUTH_VALUES: frozenset[str] = frozenset({
    '',
    'unknown',
    'tbd',
    'unverified',
    'none_recorded',
})
EXECUTABLE_PAGE_EXCLUSION_RE = re.compile(
    r'(?:'
    r'(?:^|[\s._*/-])(?:jsp|jspx|jsf|aspx|ashx|asmx|php|phtml|cfm|erb|ftl)\b'
    r'|(?:\*\.|\.)(?:do|action|vm)\b'
    r'|\b(?:do|action|vm)_(?:pages?|files?|endpoints?|routes?|mappings?|handlers?)\b'
    r')',
    re.IGNORECASE,
)
NEGATED_EXCLUSION_RE = re.compile(
    r'\b(?:not|never)\s+excluded\b|\bwere\s+kept\b|\bretained\b',
    re.IGNORECASE,
)
STATIC_REASON_RE = re.compile(
    r'(static|asset|resource|jsp_excluded|jsp\s+class|excluded.*jsp|not_api)',
    re.IGNORECASE,
)
UNRESOLVED_HANDLER_REASON_RE = re.compile(
    r'(unresolved_handler|missing_servlet_ref|no_servlet_ref|without_servlet_ref|handler_missing)',
    re.IGNORECASE,
)


def _check_component_progress(
    progress_path: Path,
    coverage_state: str,
    *,
    emitted_components: set[str] | None = None,
) -> dict[str, Any]:
    if not progress_path.is_file():
        raise InventoryShardError(f'component progress file does not exist: {progress_path}')
    try:
        doc = json.loads(progress_path.read_text(encoding='utf-8'))
    except json.JSONDecodeError as exc:
        raise InventoryShardError(f'{progress_path}: invalid JSON: {exc}') from exc
    if not isinstance(doc, dict):
        raise InventoryShardError(f'{progress_path}: top-level value must be a JSON object')

    has_list_schema = any(
        isinstance(doc.get(key), list)
        for key in ('scanned_components', 'pending_components', 'unscanned_components', 'remaining_components')
    )
    raw_components = doc.get('components')
    has_components_schema = isinstance(raw_components, list) and len(raw_components) > 0

    if not has_components_schema and not has_list_schema:
        raise InventoryShardError(
            f'{progress_path}: missing required per-component scan status fields; supply either '
            'non-empty "components": [{"name": "...", "active": true, '
            '"status": "scanned|pending|partial|excluded"}] or explicit '
            '"scanned_components" / "unscanned_components" / "pending_components" lists '
            '(metadata-only progress files cannot prove interface completeness)'
        )

    scanned: list[str] = []
    unscanned: list[str] = []
    partial_comps: list[str] = []
    excluded: list[str] = []
    justified_zero_hit: set[str] = set()

    for key in ('pending_components', 'unscanned_components', 'remaining_components'):
        val = doc.get(key)
        if isinstance(val, list):
            unscanned.extend(str(x).strip() for x in val if str(x).strip())

    scanned_list = doc.get('scanned_components')
    if isinstance(scanned_list, list):
        scanned.extend(str(x).strip() for x in scanned_list if str(x).strip())

    if has_components_schema:
        for idx, comp in enumerate(raw_components, 1):
            if not isinstance(comp, dict):
                raise InventoryShardError(
                    f'{progress_path}: components[{idx}] must be an object with name and status'
                )
            name = str(comp.get('name') or comp.get('component_id') or comp.get('id') or '').strip()
            if not name:
                raise InventoryShardError(
                    f'{progress_path}: components[{idx}] missing non-empty name/component_id'
                )
            state = str(comp.get('status') or comp.get('state') or '').strip().lower()
            if state not in VALID_COMPONENT_STATUSES:
                raise InventoryShardError(
                    f'{progress_path}: components[{idx}] ({name!r}) missing or invalid status {state!r}; '
                    f'expected one of {sorted(VALID_COMPONENT_STATUSES)}'
                )
            if not comp.get('active', True):
                excluded.append(name)
                continue
            if state in UNSCANNED_COMPONENT_STATUSES:
                unscanned.append(name)
            elif state in PARTIAL_COMPONENT_STATUSES:
                partial_comps.append(name)
            elif state in EXCLUDED_COMPONENT_STATUSES:
                excluded.append(name)
            elif state in SCANNED_COMPONENT_STATUSES:
                scanned.append(name)
                if comp.get('expected_zero_interfaces') is True or str(comp.get('zero_interface_reason') or '').strip():
                    justified_zero_hit.add(name)

    scanned = list(dict.fromkeys(scanned))
    unscanned = list(dict.fromkeys(unscanned))
    partial_comps = list(dict.fromkeys(partial_comps))
    excluded = list(dict.fromkeys(excluded))

    if coverage_state == 'complete' and not scanned and not excluded:
        raise InventoryShardError(
            f'{progress_path}: cannot declare coverage_state="complete" without at least one '
            'explicitly scanned active component in "components" or "scanned_components"'
        )

    all_scanned = doc.get('all_active_components_scanned')
    if coverage_state == 'complete' and (unscanned or partial_comps or all_scanned is False):
        remaining = list(dict.fromkeys(unscanned + partial_comps))
        raise InventoryShardError(
            'cannot declare coverage_state="complete" while active first-party components '
            f'remain unscanned or partial: {remaining[:10]!r}'
        )

    zero_hit: list[str] = []
    if emitted_components is not None and scanned:
        emitted_lower = {c.strip().lower() for c in emitted_components if c and c.strip()}
        for comp_name in scanned:
            if comp_name in justified_zero_hit:
                continue
            if comp_name.lower() not in emitted_lower:
                zero_hit.append(comp_name)

    return {
        'component_progress_verified': True,
        'active_component_count': len(scanned) + len(unscanned) + len(partial_comps),
        'scanned_active_components': scanned,
        'unscanned_active_components': unscanned,
        'partial_active_components': partial_comps,
        'excluded_components': excluded,
        'zero_hit_active_components': zero_hit,
    }


def _check_exclusion_summary(
    summary_path: Path,
    emitted_count: int,
    coverage_state: str,
) -> dict[str, Any]:
    if not summary_path.is_file():
        raise InventoryShardError(f'exclusion summary file does not exist: {summary_path}')
    try:
        doc = json.loads(summary_path.read_text(encoding='utf-8'))
    except json.JSONDecodeError as exc:
        raise InventoryShardError(f'{summary_path}: invalid JSON: {exc}') from exc
    if not isinstance(doc, dict):
        raise InventoryShardError(f'{summary_path}: top-level value must be a JSON object')

    warnings: list[str] = []
    raw_exclusions = doc.get('exclusions')
    if isinstance(raw_exclusions, list):
        for idx, item in enumerate(raw_exclusions, 1):
            if not isinstance(item, dict):
                continue
            cat = str(item.get('category') or item.get('name') or f'exclusion_{idx}').strip()
            reason = str(item.get('reason') or '').strip()
            count = item.get('count', 0)
            try:
                count_int = int(count)
            except (TypeError, ValueError):
                count_int = 0
            combined = f'{cat} {reason}'
            cat_hits_exec = bool(EXECUTABLE_PAGE_EXCLUSION_RE.search(cat))
            reason_hits_exec = bool(
                EXECUTABLE_PAGE_EXCLUSION_RE.search(reason)
                and not NEGATED_EXCLUSION_RE.search(reason)
            )
            if count_int > 0 and (cat_hits_exec or reason_hits_exec) and STATIC_REASON_RE.search(combined):
                raise InventoryShardError(
                    f'{summary_path}: wholesale exclusion of {count_int} dynamic server-side page '
                    f'mappings ({cat!r}: {reason!r}) as static files is forbidden; executable '
                    'templates/pages (JSP/JSPX/DO/ACTION/ASPX/PHP) carry business logic and must '
                    'remain in the interface inventory unless each excluded group is individually '
                    'proven non-executable'
                )
            if count_int > 0 and UNRESOLVED_HANDLER_REASON_RE.search(combined):
                deduped = doc.get('deduped_registrations') or doc.get('raw_registrations') or 0
                try:
                    denom = int(deduped)
                except (TypeError, ValueError):
                    denom = 0
                if denom > 0 and (count_int / denom) > 0.5:
                    msg = (
                        f'over-filtering alert: {count_int}/{denom} registrations dropped solely due to '
                        f'unresolved handler/servlet_ref ({cat!r}); preserve unresolved registrations '
                        'as unresolved_handler:<registrar_or_path> rows instead of discarding them'
                    )
                    if coverage_state == 'complete':
                        raise InventoryShardError(f'{summary_path}: {msg}')
                    warnings.append(msg)

    raw_reg = doc.get('deduped_registrations') or doc.get('raw_registrations')
    if isinstance(raw_reg, int) and raw_reg > 0 and emitted_count < (raw_reg * 0.4):
        warnings.append(
            f'steep funnel contraction: emitted {emitted_count} rows from {raw_reg} registrations '
            f'({round(emitted_count * 100.0 / raw_reg, 1)}%); audit exclusions for over-filtering'
        )
    return {
        'exclusion_summary_checked': True,
        'over_filtering_warnings': warnings,
    }


def _serialize_csv(columns: tuple[str, ...], rows: list[dict[str, Any]]) -> str:
    buf = io.StringIO(newline='')
    writer = csv.DictWriter(buf, fieldnames=list(columns), lineterminator='\n', extrasaction='raise')
    writer.writeheader()
    writer.writerows(rows)
    return buf.getvalue()


def write_shards(out_dir: Path, rows: list[dict[str, str]]) -> int:
    out_dir.mkdir(parents=True, exist_ok=True)
    for existing in out_dir.iterdir():
        if existing.is_file() and SHARD_NAME_RE.match(existing.name):
            existing.unlink()

    index_rows: list[dict[str, Any]] = []
    shard_count = math.ceil(len(rows) / MAX_ROWS_PER_SHARD) if rows else 0
    width = max(4, len(str(shard_count)))

    for shard_idx in range(shard_count):
        chunk = rows[shard_idx * MAX_ROWS_PER_SHARD:(shard_idx + 1) * MAX_ROWS_PER_SHARD]
        shard_name = f'interfaces_{shard_idx + 1:0{width}d}.csv'
        _atomic_write_text(out_dir / shard_name, _serialize_csv(CSV_COLUMNS, chunk))
        protos = ','.join(sorted({r['protocol'] for r in chunk}))
        comps = ','.join(sorted({r['product_component'] for r in chunk}))
        index_rows.append({
            'shard_file': shard_name,
            'row_count': len(chunk),
            'first_interface_id': chunk[0]['interface_id'],
            'last_interface_id': chunk[-1]['interface_id'],
            'protocols': protos,
            'components': comps,
        })

    _atomic_write_text(out_dir / 'index.csv', _serialize_csv(INDEX_COLUMNS, index_rows))
    return shard_count


def verify_inventory_dir(
    inv_dir: Path,
    location_path: Path | None = None,
) -> dict[str, Any]:
    if not inv_dir.is_dir():
        raise InventoryShardError(f'inventory directory does not exist: {inv_dir}')

    shard_files = sorted(
        (p for p in inv_dir.iterdir() if p.is_file() and SHARD_NAME_RE.match(p.name)),
        key=lambda p: (int(SHARD_NAME_RE.match(p.name).group(1)), p.name),
    )
    seen_ids: set[str] = set()
    protocol_counts: Counter[str] = Counter()
    component_counts: Counter[str] = Counter()
    unknown_auth_boundary_count = 0
    unresolved_prefix_count = 0
    sample_id = ''
    total_rows = 0

    for idx, shard_path in enumerate(shard_files, 1):
        expected_num = idx
        actual_num = int(SHARD_NAME_RE.match(shard_path.name).group(1))
        if actual_num != expected_num:
            raise InventoryShardError(
                f'{shard_path.name}: non-contiguous shard numbering (expected #{expected_num})'
            )
        try:
            with shard_path.open(encoding='utf-8', newline='') as handle:
                reader = csv.DictReader(handle)
                cols = tuple(reader.fieldnames or ())
                shard_rows = list(reader)
        except (OSError, csv.Error) as exc:
            raise InventoryShardError(f'{shard_path}: unreadable CSV shard: {exc}') from exc

        if cols != CSV_COLUMNS:
            raise InventoryShardError(
                f'{shard_path.name}: header mismatch; expected {list(CSV_COLUMNS)!r}, got {list(cols)!r}'
            )
        if not shard_rows:
            raise InventoryShardError(f'{shard_path.name}: shard CSV must not have 0 data rows')
        if len(shard_rows) > MAX_ROWS_PER_SHARD:
            raise InventoryShardError(
                f'{shard_path.name}: shard has {len(shard_rows)} rows (max {MAX_ROWS_PER_SHARD})'
            )

        for row_idx, row in enumerate(shard_rows, 1):
            if None in row or any(v is None for v in row.values()):
                raise InventoryShardError(
                    f'{shard_path.name}: row {row_idx} column width mismatch'
                )
            iid = (row.get('interface_id') or '').strip()
            if not iid:
                raise InventoryShardError(f'{shard_path.name}: row {row_idx} blank interface_id')
            if iid in seen_ids:
                raise InventoryShardError(
                    f'{shard_path.name}: row {row_idx} duplicate interface_id {iid!r}'
                )
            seen_ids.add(iid)
            if not sample_id:
                sample_id = iid
            proto = (row.get('protocol') or '').strip().lower()
            if proto not in VALID_PROTOCOLS:
                raise InventoryShardError(
                    f'{shard_path.name}: row {row_idx} invalid protocol {proto!r}'
                )
            entry_path = (row.get('listen_or_entry_path') or '').strip()
            if not entry_path:
                raise InventoryShardError(
                    f'{shard_path.name}: row {row_idx} blank listen_or_entry_path'
                )
            comp = (row.get('product_component') or '').strip() or 'unknown'
            component_counts[comp] += 1
            auth_val = (row.get('auth_boundary') or '').strip().lower()
            if auth_val in UNKNOWN_AUTH_VALUES:
                unknown_auth_boundary_count += 1
            if entry_path.startswith(('unresolved_prefix:', 'unresolved_handler:')):
                unresolved_prefix_count += 1
            protocol_counts[proto] += 1
            total_rows += 1

    summary = {
        'inventory_dir_abs': str(inv_dir.resolve()),
        'shard_count': len(shard_files),
        'interface_count': total_rows,
        'protocol_counts': dict(sorted(protocol_counts.items())),
        'sample_interface_id': sample_id,
        'product_components': sorted(component_counts),
        'component_counts': dict(sorted(component_counts.items())),
        'unknown_auth_boundary_count': unknown_auth_boundary_count,
        'unresolved_prefix_count': unresolved_prefix_count,
        'attribute_gaps': {
            'unknown_auth_boundary_count': unknown_auth_boundary_count,
            'note': 'auth_boundary=unknown is an attribute gap on extracted interfaces, not missing interfaces',
        },
    }

    if location_path is not None and location_path.is_file():
        _verify_location_against_summary(location_path, summary)

    return summary


def _verify_location_against_summary(location_path: Path, summary: dict[str, Any]) -> None:
    try:
        doc = json.loads(location_path.read_text(encoding='utf-8'))
    except (OSError, json.JSONDecodeError) as exc:
        raise InventoryShardError(f'{location_path}: invalid JSON: {exc}') from exc
    if not isinstance(doc, dict):
        raise InventoryShardError(f'{location_path}: must be a JSON object')
    for forbidden in ('shards', 'interfaces', 'candidates'):
        if forbidden in doc:
            raise InventoryShardError(
                f'{location_path}: forbidden embedded array key {forbidden!r}'
            )
    missing = [k for k in LOCATION_KEYS if k not in doc]
    extra = sorted(set(doc) - set(LOCATION_KEYS) - set(LOCATION_OPTIONAL_KEYS))
    if missing or extra:
        raise InventoryShardError(
            f'{location_path}: invalid keys (missing={missing!r}, extra={extra!r})'
        )
    if doc.get('schema') != SCHEMA:
        raise InventoryShardError(f'{location_path}: schema must be {SCHEMA!r}')
    inv_abs = doc.get('inventory_dir_abs', '')
    if (
        not isinstance(inv_abs, str)
        or not inv_abs.startswith('/')
        or '..' in PurePosixPath(inv_abs).parts
        or Path(inv_abs).resolve() != Path(summary['inventory_dir_abs']).resolve()
    ):
        raise InventoryShardError(
            f"{location_path}: inventory_dir_abs {inv_abs!r} does not match {summary['inventory_dir_abs']!r}"
        )
    if doc.get('shard_count') != summary['shard_count']:
        raise InventoryShardError(
            f"{location_path}: shard_count {doc.get('shard_count')!r} != {summary['shard_count']}"
        )
    if doc.get('interface_count') != summary['interface_count']:
        raise InventoryShardError(
            f"{location_path}: interface_count {doc.get('interface_count')!r} != {summary['interface_count']}"
        )
    norm_doc_protos = {
        PROTOCOL_ALIASES.get(str(k).lower(), str(k).lower()): v
        for k, v in (doc.get('protocol_counts') or {}).items()
    }
    if norm_doc_protos != summary['protocol_counts']:
        raise InventoryShardError(
            f"{location_path}: protocol_counts {doc.get('protocol_counts')!r} != {summary['protocol_counts']!r}"
        )
    if doc.get('coverage_state') not in ('complete', 'partial'):
        raise InventoryShardError(f'{location_path}: coverage_state must be complete or partial')
    for list_key in ('open_gaps', 'evidence_refs'):
        val = doc.get(list_key)
        if not isinstance(val, list) or not all(isinstance(x, str) and x.strip() for x in val):
            raise InventoryShardError(f'{location_path}: {list_key} must be a list of nonempty strings')


def build_location_payload(
    verified: dict[str, Any],
    *,
    coverage_state: str,
    open_gaps: list[str],
    evidence_refs: list[str],
) -> dict[str, Any]:
    payload: dict[str, Any] = {
        'schema': SCHEMA,
        'inventory_dir_abs': verified['inventory_dir_abs'],
        'shard_count': verified['shard_count'],
        'interface_count': verified['interface_count'],
        'protocol_counts': verified['protocol_counts'],
        'sample_interface_id': verified['sample_interface_id'],
        'coverage_state': coverage_state,
        'open_gaps': open_gaps,
        'evidence_refs': evidence_refs,
    }
    if isinstance(verified.get('unknown_auth_boundary_count'), int) and verified['unknown_auth_boundary_count'] >= 0:
        payload['unknown_auth_boundary_count'] = verified['unknown_auth_boundary_count']
    if isinstance(verified.get('unresolved_prefix_count'), int) and verified['unresolved_prefix_count'] > 0:
        payload['unresolved_prefix_count'] = verified['unresolved_prefix_count']
    return payload


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--from-jsonl', type=Path, default=None,
                        help='Input JSONL file of extracted interface records')
    parser.add_argument('--from-csv', type=Path, default=None,
                        help='Input CSV file of extracted interface records')
    parser.add_argument('--out-dir', type=Path, default=None,
                        help='Output directory for <=30-row CSV shards and index.csv')
    parser.add_argument('--location', type=Path, default=None,
                        help='Output or verification path for interface_location.json')
    parser.add_argument('--component-progress', type=Path, default=None,
                        help='Optional component_progress.json to verify active module coverage')
    parser.add_argument('--exclusion-summary', type=Path, default=None,
                        help='Optional extraction funnel / exclusion summary JSON to guard against over-filtering')
    parser.add_argument('--dedup', action='store_true',
                        help='Deduplicate records and auto-mint missing interface_id values')
    parser.add_argument('--coverage-state', choices=('complete', 'partial'), default='partial',
                        help='Route enumeration coverage state (default: partial)')
    parser.add_argument('--gap', action='append', default=[],
                        help='Open route enumeration gap (repeatable)')
    parser.add_argument('--evidence-ref', action='append', default=[],
                        help='Evidence receipt ID (repeatable)')
    parser.add_argument('--verify-dir', type=Path, default=None,
                        help='Verify an existing shard directory (and optional --location)')
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    try:
        has_input = args.from_jsonl is not None or args.from_csv is not None
        if not has_input and args.verify_dir is None:
            raise InventoryShardError(
                'supply --from-jsonl / --from-csv (with --out-dir) or --verify-dir'
            )

        open_gaps = list(dict.fromkeys(g.strip() for g in (args.gap or []) if g and g.strip()))
        evidence_refs = list(
            dict.fromkeys(r.strip() for r in (args.evidence_ref or []) if r and r.strip())
        )
        progress_meta: dict[str, Any] = {}
        exclusion_meta: dict[str, Any] = {}

        if has_input:
            if args.out_dir is None:
                raise InventoryShardError('--out-dir is required when sharding from --from-jsonl/--from-csv')
            records: list[dict[str, str]] = []
            if args.from_jsonl is not None:
                records.extend(_load_jsonl_records(args.from_jsonl))
            if args.from_csv is not None:
                records.extend(_load_csv_records(args.from_csv))
            prepared = _prepare_and_dedup_rows(records, dedup=args.dedup)
            emitted_comps = {r['product_component'] for r in prepared}
            if args.component_progress is not None:
                progress_meta = _check_component_progress(
                    args.component_progress,
                    args.coverage_state,
                    emitted_components=emitted_comps,
                )
            if args.exclusion_summary is not None:
                exclusion_meta = _check_exclusion_summary(
                    args.exclusion_summary,
                    len(prepared),
                    args.coverage_state,
                )
            write_shards(args.out_dir, prepared)
            verified = verify_inventory_dir(args.out_dir)
            location_doc = build_location_payload(
                verified,
                coverage_state=args.coverage_state,
                open_gaps=open_gaps,
                evidence_refs=evidence_refs,
            )
            if args.location is not None:
                _atomic_write_text(
                    args.location,
                    json.dumps(location_doc, ensure_ascii=False, indent=2) + '\n',
                )
                _verify_location_against_summary(args.location, verified)
            print(json.dumps({
                'ok': True,
                'mode': 'shard_and_verify',
                'location': location_doc,
                'unknown_auth_boundary_count': verified['unknown_auth_boundary_count'],
                'unresolved_prefix_count': verified['unresolved_prefix_count'],
                'attribute_gaps': verified['attribute_gaps'],
                **progress_meta,
                **exclusion_meta,
            }, ensure_ascii=False, indent=2))
            return 0

        verified = verify_inventory_dir(args.verify_dir, location_path=args.location)
        if args.component_progress is not None:
            progress_meta = _check_component_progress(
                args.component_progress,
                args.coverage_state,
                emitted_components=set(verified.get('product_components') or ()),
            )
        if args.exclusion_summary is not None:
            exclusion_meta = _check_exclusion_summary(
                args.exclusion_summary,
                verified['interface_count'],
                args.coverage_state,
            )
        print(json.dumps({
            'ok': True,
            'mode': 'verify',
            **verified,
            **progress_meta,
            **exclusion_meta,
        }, ensure_ascii=False, indent=2))
        return 0
    except (InventoryShardError, OSError) as exc:
        print(json.dumps({'ok': False, 'error': str(exc)}, ensure_ascii=False), file=sys.stderr)
        return 2


if __name__ == '__main__':
    raise SystemExit(main())
