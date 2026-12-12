#!/usr/bin/env python3
"""Deterministically validate, root-cause deduplicate, and emit chain_analyst deliverables.

Reads ``verified_chains.jsonl`` (allowing missing or empty files to directly emit a
compliant ``no-chain`` empty ``chain_index.csv`` + ``attack_chain_report.md``),
verifies every complete chain's ``exploit.py`` exists, is non-empty, and parses as
valid Python 3, deduplicates chains sharing the same root cause, and atomically
writes ``chain_index.csv`` (17 columns), ``attack_chain_report.md``, and
``chains/<chain_id>/{exploit.py,chain_summary.md}``.
"""

from __future__ import annotations

import argparse
import ast
import csv
import io
import json
import os
from pathlib import Path, PurePosixPath
import re
import shutil
import sys
import tempfile
from typing import Any

CHAIN_INDEX_COLUMNS: tuple[str, ...] = (
    'chain_id',
    'family_id',
    'secondary_families',
    'auth_mode',
    'chain_status',
    'entry_point',
    'prerequisites',
    'materials_collected',
    'material_usages',
    'final_effect',
    'owner_experts',
    'step_scripts',
    'evidence_refs',
    'runtime_binding_refs',
    'missing_capability',
    'missing_reason',
    'notes',
)
VALID_AUTH_MODES: frozenset[str] = frozenset({'unauth_rce', 'auth_rce', 'not_rce_unknown'})
VALID_CHAIN_STATUSES: frozenset[str] = frozenset({'complete', 'partial', 'gap', 'blocked'})
SAFE_CHAIN_ID_RE = re.compile(r'^[A-Za-z0-9][A-Za-z0-9_.-]{0,127}$')


class ChainDeliveryError(ValueError):
    """Raised when attack chain records or exploit scripts violate delivery rules."""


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


def _format_cell(value: Any, *, json_list: bool = False) -> str:
    if value is None:
        return '[]' if json_list else ''
    if isinstance(value, list):
        cleaned = [str(x).strip() for x in value if str(x).strip()]
        if json_list:
            return json.dumps(cleaned, ensure_ascii=False, separators=(',', ':'))
        return ','.join(cleaned)
    if isinstance(value, dict):
        return json.dumps(value, ensure_ascii=False, separators=(',', ':'))
    text = str(value).strip()
    if json_list and not text:
        return '[]'
    return text


def _string_list(value: Any) -> list[str]:
    if isinstance(value, list):
        return [str(x).strip() for x in value if str(x).strip()]
    if isinstance(value, str) and value.strip():
        txt = value.strip()
        if txt.startswith('['):
            try:
                parsed = json.loads(txt)
                if isinstance(parsed, list):
                    return [str(x).strip() for x in parsed if str(x).strip()]
            except json.JSONDecodeError:
                pass
        return [tok.strip() for tok in re.split(r'[,;]+', txt) if tok.strip()]
    return []


def _is_rce_effect(effect: str) -> bool:
    norm = re.sub(r'[^a-z0-9]+', '_', (effect or '').lower()).strip('_')
    return (
        'remote_code_execution' in norm
        or norm in ('rce', 'unauth_rce', 'auth_rce')
    )


def _resolve_exploit_source(
    raw_obj: dict[str, Any],
    chain_id: str,
    jsonl_base: Path,
    out_dir: Path,
    locator: str,
) -> str:
    for path_key in ('exploit_script_path', 'exploit_path', 'script_path'):
        raw_p = raw_obj.get(path_key)
        if isinstance(raw_p, str) and raw_p.strip():
            if '\x00' in raw_p or '..' in PurePosixPath(raw_p.strip()).parts:
                raise ChainDeliveryError(f'{locator}: unsafe {path_key}: {raw_p!r}')
            cand = Path(raw_p.strip())
            if not cand.is_absolute():
                if (out_dir / cand).is_file():
                    cand = (out_dir / cand).resolve()
                else:
                    cand = (jsonl_base / cand).resolve()
            if not cand.is_file():
                raise ChainDeliveryError(f'{locator}: exploit script does not exist: {cand}')
            if cand.stat().st_size <= 0:
                raise ChainDeliveryError(f'{locator}: exploit script is empty: {cand}')
            code = cand.read_text(encoding='utf-8')
            if not code.strip():
                raise ChainDeliveryError(f'{locator}: exploit script has only whitespace: {cand}')
            try:
                ast.parse(code, filename=str(cand))
            except SyntaxError as exc:
                raise ChainDeliveryError(
                    f'{locator}: exploit script syntax error at line {exc.lineno}: {exc.msg}'
                ) from exc
            return code

    for code_key in ('exploit_code', 'exploit_py'):
        raw_code = raw_obj.get(code_key)
        if isinstance(raw_code, str) and raw_code.strip():
            try:
                ast.parse(raw_code, filename=f'chains/{chain_id}/exploit.py')
            except SyntaxError as exc:
                raise ChainDeliveryError(
                    f'{locator}: inline {code_key} syntax error at line {exc.lineno}: {exc.msg}'
                ) from exc
            return raw_code

    existing = out_dir / 'chains' / chain_id / 'exploit.py'
    if existing.is_file():
        if existing.stat().st_size <= 0:
            raise ChainDeliveryError(f'{locator}: existing {existing} is empty (0 bytes)')
        code = existing.read_text(encoding='utf-8')
        if not code.strip():
            raise ChainDeliveryError(f'{locator}: existing {existing} contains only whitespace')
        try:
            ast.parse(code, filename=str(existing))
        except SyntaxError as exc:
            raise ChainDeliveryError(
                f'{locator}: existing {existing} syntax error at line {exc.lineno}: {exc.msg}'
            ) from exc
        return code

    raise ChainDeliveryError(
        f'{locator}: complete chain {chain_id!r} requires a real non-empty exploit.py '
        f'(via exploit_script_path or chains/{chain_id}/exploit.py)'
    )


def _root_cause_signature(raw_obj: dict[str, Any], row: dict[str, str]) -> tuple[Any, ...]:
    explicit_rc = str(
        raw_obj.get('root_cause_key') or raw_obj.get('root_cause_id') or ''
    ).strip()
    if explicit_rc:
        return ('root_cause', explicit_rc, row['auth_mode'], row['final_effect'])

    pts = _string_list(
        raw_obj.get('vuln_keys')
        or raw_obj.get('point_ids')
        or raw_obj.get('referenced_points')
    )
    if pts:
        return ('points', tuple(sorted(set(pts))), row['auth_mode'], row['final_effect'])

    handler = str(raw_obj.get('root_handler') or row['entry_point']).strip()
    return (
        'entry_effect',
        row['family_id'],
        handler,
        row['owner_experts'],
        row['auth_mode'],
        row['final_effect'],
    )


def _build_chain_summary_md(
    row: dict[str, str],
    custom_summary: str,
    merged_variants: list[str],
) -> str:
    if custom_summary.strip():
        base = custom_summary.rstrip() + '\n'
    else:
        lines = [
            f"# Chain `{row['chain_id']}` Summary",
            '',
            f"- **Auth Mode**: `{row['auth_mode']}`",
            f"- **Status**: `{row['chain_status']}`",
            f"- **Entry Point**: `{row['entry_point']}`",
            f"- **Prerequisites**: {row['prerequisites'] or 'none'}",
            f"- **Final Effect**: `{row['final_effect']}`",
            f"- **Owner Experts**: `{row['owner_experts']}`",
            f"- **Evidence Refs**: `{row['evidence_refs']}`",
        ]
        if row['notes']:
            lines.extend(['', '## Verification Notes', '', row['notes']])
        base = '\n'.join(lines) + '\n'

    if merged_variants:
        extra = '\n## Equivalent Root-Cause Entry Variants (Deduplicated)\n\n' + '\n'.join(
            f'- {v}' for v in merged_variants
        ) + '\n'
        return base + extra
    return base


def _build_report_md(rows: list[dict[str, str]], dedup_count: int) -> str:
    if not rows:
        return (
            '# Attack Chain Analysis Report\n\n'
            'Conclusion: `no-chain` — zero dynamically verified chains were established '
            'from the active validated vulnerability denominator.\n'
        )

    complete_rows = [r for r in rows if r['chain_status'] == 'complete']
    lines = [
        '# Attack Chain Analysis Report',
        '',
        f'- **Total Indexed Chains**: {len(rows)}',
        f'- **Runtime-Verified Complete Chains**: {len(complete_rows)}',
        f'- **Deduplicated Equivalent Variants**: {dedup_count}',
        '',
        '## Chain Overview',
        '',
        '| Chain ID | Auth Mode | Status | Entry Point | Final Effect | Directory |',
        '|---|---|---|---|---|---|',
    ]
    for r in rows:
        dir_ptr = f"`chains/{r['chain_id']}/`" if r['chain_status'] == 'complete' else '-'
        lines.append(
            f"| `{r['chain_id']}` | `{r['auth_mode']}` | `{r['chain_status']}` | "
            f"`{r['entry_point']}` | `{r['final_effect']}` | {dir_ptr} |"
        )
    lines.append('')
    return '\n'.join(lines)


def _serialize_index_csv(rows: list[dict[str, str]]) -> str:
    buf = io.StringIO(newline='')
    writer = csv.DictWriter(
        buf, fieldnames=list(CHAIN_INDEX_COLUMNS), lineterminator='\n', extrasaction='raise'
    )
    writer.writeheader()
    writer.writerows(rows)
    return buf.getvalue()


def process_chains(jsonl_path: Path | None, out_dir: Path) -> dict[str, Any]:
    out_dir.mkdir(parents=True, exist_ok=True)
    chains_root = out_dir / 'chains'

    if jsonl_path is None or not jsonl_path.exists():
        _atomic_write_text(out_dir / 'chain_index.csv', _serialize_index_csv([]))
        _atomic_write_text(out_dir / 'attack_chain_report.md', _build_report_md([], 0))
        return {
            'ok': True,
            'conclusion': 'no-chain',
            'chain_count': 0,
            'complete_chain_count': 0,
            'deduplicated_variants': 0,
        }

    if not jsonl_path.is_file():
        raise ChainDeliveryError(f'--from-jsonl path is not a regular file: {jsonl_path}')

    raw_records: list[tuple[int, dict[str, Any]]] = []
    with jsonl_path.open(encoding='utf-8') as handle:
        for line_no, raw_line in enumerate(handle, 1):
            stripped = raw_line.strip()
            if not stripped:
                continue
            try:
                obj = json.loads(stripped)
            except json.JSONDecodeError as exc:
                raise ChainDeliveryError(f'{jsonl_path}:{line_no}: invalid JSON: {exc}') from exc
            if not isinstance(obj, dict):
                raise ChainDeliveryError(f'{jsonl_path}:{line_no}: record must be a JSON object')
            raw_records.append((line_no, obj))

    if not raw_records:
        _atomic_write_text(out_dir / 'chain_index.csv', _serialize_index_csv([]))
        _atomic_write_text(out_dir / 'attack_chain_report.md', _build_report_md([], 0))
        return {
            'ok': True,
            'conclusion': 'no-chain',
            'chain_count': 0,
            'complete_chain_count': 0,
            'deduplicated_variants': 0,
        }

    jsonl_base = jsonl_path.parent.resolve()
    kept_by_sig: dict[tuple[Any, ...], dict[str, Any]] = {}
    kept_order: list[tuple[Any, ...]] = []
    seen_chain_ids: dict[str, tuple[Any, ...]] = {}
    dedup_count = 0

    for line_no, obj in raw_records:
        locator = f'{jsonl_path}:{line_no}'
        chain_id = str(obj.get('chain_id') or '').strip()
        if not SAFE_CHAIN_ID_RE.fullmatch(chain_id):
            raise ChainDeliveryError(
                f'{locator}: chain_id {chain_id!r} must match ^[A-Za-z0-9][A-Za-z0-9_.-]{{0,127}}$'
            )

        chain_status = str(obj.get('chain_status') or 'complete').strip().lower()
        if chain_status not in VALID_CHAIN_STATUSES:
            raise ChainDeliveryError(
                f'{locator}: invalid chain_status {chain_status!r}; expected {sorted(VALID_CHAIN_STATUSES)}'
            )

        auth_mode = str(obj.get('auth_mode') or 'not_rce_unknown').strip()
        if auth_mode not in VALID_AUTH_MODES:
            raise ChainDeliveryError(
                f'{locator}: invalid auth_mode {auth_mode!r}; expected {sorted(VALID_AUTH_MODES)}'
            )

        final_effect = str(obj.get('final_effect') or '').strip()
        if final_effect.lower() == 'rce':
            final_effect = 'remote_code_execution'
        if not final_effect:
            raise ChainDeliveryError(f'{locator}: final_effect must be nonempty')
        if chain_status == 'complete' and auth_mode == 'unauth_rce' and not _is_rce_effect(final_effect):
            raise ChainDeliveryError(
                f'{locator}: complete unauth_rce chain {chain_id!r} must achieve remote_code_execution'
            )

        entry_point = str(obj.get('entry_point') or '').strip()
        if not entry_point:
            raise ChainDeliveryError(f'{locator}: entry_point must be nonempty')

        evidence_list = _string_list(obj.get('evidence_refs'))
        if not evidence_list:
            raise ChainDeliveryError(f'{locator}: evidence_refs must be nonempty')

        exploit_code = ''
        default_step_scripts: list[str] = []
        if chain_status == 'complete':
            exploit_code = _resolve_exploit_source(obj, chain_id, jsonl_base, out_dir, locator)
            default_step_scripts = [f'chains/{chain_id}/exploit.py']

        step_scripts = _string_list(obj.get('step_scripts')) or default_step_scripts
        family_id = str(obj.get('family_id') or ('rce' if _is_rce_effect(final_effect) else 'chain')).strip()
        vuln_keys = _string_list(
            obj.get('vuln_keys')
            or obj.get('point_ids')
            or obj.get('referenced_points')
        )
        notes_text = _format_cell(obj.get('notes'))
        if vuln_keys and not any(vk in notes_text for vk in vuln_keys):
            vk_tag = 'vuln_keys=' + ','.join(vuln_keys)
            notes_text = f'{notes_text}; {vk_tag}' if notes_text else vk_tag

        row: dict[str, str] = {
            'chain_id': chain_id,
            'family_id': family_id,
            'secondary_families': _format_cell(obj.get('secondary_families')),
            'auth_mode': auth_mode,
            'chain_status': chain_status,
            'entry_point': entry_point,
            'prerequisites': _format_cell(obj.get('prerequisites') or 'none'),
            'materials_collected': _format_cell(obj.get('materials_collected'), json_list=True),
            'material_usages': _format_cell(obj.get('material_usages'), json_list=True),
            'final_effect': final_effect,
            'owner_experts': _format_cell(obj.get('owner_experts') or 'chain_analyst'),
            'step_scripts': _format_cell(step_scripts, json_list=True),
            'evidence_refs': _format_cell(evidence_list, json_list=True),
            'runtime_binding_refs': _format_cell(obj.get('runtime_binding_refs'), json_list=True),
            'missing_capability': _format_cell(obj.get('missing_capability')),
            'missing_reason': _format_cell(obj.get('missing_reason')),
            'notes': notes_text,
        }

        sig = (
            seen_chain_ids[chain_id]
            if chain_id in seen_chain_ids
            else _root_cause_signature(obj, row)
        )
        if sig in kept_by_sig:
            dedup_count += 1
            kept_by_sig[sig]['variants'].append(
                f"`{chain_id}` via `{entry_point}` ({row['notes'] or 'same root cause'})"
            )
            continue

        seen_chain_ids[chain_id] = sig
        kept_order.append(sig)
        existing_summary_path = chains_root / chain_id / 'chain_summary.md'
        existing_summary = (
            existing_summary_path.read_text(encoding='utf-8')
            if existing_summary_path.is_file() else ''
        )
        custom_summary = str(obj.get('chain_summary') or obj.get('summary_md') or existing_summary)
        kept_by_sig[sig] = {
            'row': row,
            'vuln_keys': vuln_keys,
            'evidence_list': evidence_list,
            'step_scripts': step_scripts,
            'exploit_code': exploit_code,
            'custom_summary': custom_summary,
            'variants': [],
        }

    final_rows: list[dict[str, str]] = []
    chains_json_entries: list[dict[str, Any]] = []
    active_complete_ids: set[str] = set()

    for sig in kept_order:
        bundle = kept_by_sig[sig]
        row = bundle['row']
        final_rows.append(row)
        chains_json_entries.append({
            'chain_id': row['chain_id'],
            'family_id': row['family_id'],
            'auth_mode': row['auth_mode'],
            'chain_status': row['chain_status'],
            'entry_point': row['entry_point'],
            'final_effect': row['final_effect'],
            'vuln_keys': list(bundle['vuln_keys']),
            'referenced_points': list(bundle['vuln_keys']),
            'step_scripts': list(bundle['step_scripts']),
            'evidence_refs': list(bundle['evidence_list']),
            'notes': row['notes'],
        })
        if row['chain_status'] == 'complete':
            cid = row['chain_id']
            active_complete_ids.add(cid)
            cdir = chains_root / cid
            cdir.mkdir(parents=True, exist_ok=True)
            _atomic_write_text(cdir / 'exploit.py', bundle['exploit_code'])
            summary_md = _build_chain_summary_md(
                row,
                bundle['custom_summary'],
                bundle['variants'],
            )
            _atomic_write_text(cdir / 'chain_summary.md', summary_md)

    if chains_root.is_dir():
        for sub in chains_root.iterdir():
            if sub.is_dir() and sub.name not in active_complete_ids:
                shutil.rmtree(sub, ignore_errors=True)

    _atomic_write_text(out_dir / 'chain_index.csv', _serialize_index_csv(final_rows))
    _atomic_write_text(
        out_dir / 'chains.json',
        json.dumps({'schema': 'attack-chains/v1', 'chains': chains_json_entries}, ensure_ascii=False, indent=2) + '\n',
    )
    _atomic_write_text(
        out_dir / 'attack_chain_report.md',
        _build_report_md(final_rows, dedup_count),
    )

    return {
        'ok': True,
        'conclusion': 'chains_verified' if active_complete_ids else 'no_complete_chain',
        'chain_count': len(final_rows),
        'complete_chain_count': len(active_complete_ids),
        'deduplicated_variants': dedup_count,
    }


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--from-jsonl', type=Path, default=None,
                        help='Input JSONL of verified chains (missing/empty emits no-chain)')
    parser.add_argument('--out-dir', required=True, type=Path,
                        help='Session output directory (writes chain_index.csv, report, chains/*)')
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    try:
        outcome = process_chains(args.from_jsonl, args.out_dir.resolve())
        print(json.dumps(outcome, ensure_ascii=False, indent=2))
        return 0
    except (ChainDeliveryError, OSError) as exc:
        print(json.dumps({'ok': False, 'error': str(exc)}, ensure_ascii=False), file=sys.stderr)
        return 2


if __name__ == '__main__':
    raise SystemExit(main())
