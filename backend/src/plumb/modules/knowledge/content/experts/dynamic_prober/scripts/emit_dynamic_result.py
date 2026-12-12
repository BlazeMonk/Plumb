#!/usr/bin/env python3
"""Deterministically validate reproduction scripts and emit dynamic-verifier/v2 JSON.

Reads ``verified_records.jsonl`` (allowing missing or empty JSONL files to emit an
empty ``verified_vulnerabilities=[]`` result with the canonical empty message),
verifies every ``repro_script_path`` exists on disk and is non-empty, normalizes
``exploitation_conditions`` as a string list, deduplicates by
``(source_expert_id, point_id)``, and atomically writes
``dynamic_verification_result.json``.
"""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path, PurePosixPath
import re
import sys
import tempfile
from typing import Any

SCHEMA = 'dynamic-verifier/v2'
EMPTY_MESSAGE = 'no dynamically reproduced audited vulnerability'
EXPERT_ID_RE = re.compile(r'^[a-z][a-z0-9_]{1,62}$')
NON_POSITIVE_VERDICT_MAP: dict[str, str] = {
    'condition_blocked': 'condition_blocked_vulnerabilities',
    'env_mismatch': 'condition_blocked_vulnerabilities',
    'insufficient_conditions': 'condition_blocked_vulnerabilities',
    'missing_condition': 'condition_blocked_vulnerabilities',
    'not_reproduced': 'not_reproduced_vulnerabilities',
    'unreproduced': 'not_reproduced_vulnerabilities',
    'refuted': 'refuted_vulnerabilities',
    'false_positive': 'refuted_vulnerabilities',
    'falsified': 'refuted_vulnerabilities',
    'untested': 'untested_vulnerabilities',
    'not_executed': 'untested_vulnerabilities',
    'skipped': 'untested_vulnerabilities',
}


class DynamicResultError(ValueError):
    """Raised when dynamic verification input records or arguments violate the v2 contract."""


def _atomic_write_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    text = json.dumps(payload, ensure_ascii=False, indent=2) + '\n'
    fd, tmp_name = tempfile.mkstemp(prefix=f'.{path.name}.tmp-', dir=path.parent)
    tmp_path = Path(tmp_name)
    try:
        with os.fdopen(fd, 'w', encoding='utf-8', newline='') as handle:
            handle.write(text)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(tmp_path, path)
    finally:
        tmp_path.unlink(missing_ok=True)


def _safe_id(val: Any) -> bool:
    return isinstance(val, str) and bool(val.strip()) and '/' not in val and '..' not in val


def _split_qualified_point(raw_source: Any, raw_point: Any) -> tuple[str, str]:
    src = str(raw_source or '').strip()
    pt = str(raw_point or '').strip()
    if ':' in pt:
        parts = [p.strip() for p in pt.split(':') if p.strip()]
        if len(parts) == 3 and parts[1].startswith('pkt-'):
            return (src or parts[0], parts[2])
        if len(parts) == 2:
            return (src or parts[0], parts[1])
    return (src, pt)


def _normalize_conditions(raw_conds: Any, locator: str) -> list[str]:
    if raw_conds is None or raw_conds == '':
        return []
    if isinstance(raw_conds, str):
        items = [raw_conds.strip()] if raw_conds.strip() else []
    elif isinstance(raw_conds, list):
        items = []
        for idx, elem in enumerate(raw_conds):
            if not isinstance(elem, str) or not elem.strip():
                raise DynamicResultError(
                    f'{locator}: exploitation_conditions[{idx}] must be a nonempty string'
                )
            items.append(elem.strip())
    else:
        raise DynamicResultError(
            f'{locator}: exploitation_conditions must be an array of strings'
        )
    return list(dict.fromkeys(items))


def _parse_fingerprint(fingerprint_json: str | None, instance_id: str | None) -> dict[str, Any] | str:
    fp: dict[str, Any] | str | None = None
    if fingerprint_json is not None and fingerprint_json.strip():
        raw = fingerprint_json.strip()
        try:
            parsed = json.loads(raw)
        except json.JSONDecodeError:
            parsed = raw
        if isinstance(parsed, dict):
            fp = dict(parsed)
        elif isinstance(parsed, str) and parsed.strip():
            fp = {'instance_id': parsed.strip()}
        else:
            raise DynamicResultError('--fingerprint-json must decode to a JSON object or nonempty string')

    if instance_id is not None and instance_id.strip():
        iid = instance_id.strip()
        if isinstance(fp, dict):
            fp.setdefault('instance_id', iid)
        else:
            fp = {'instance_id': iid}

    if not fp:
        raise DynamicResultError('supply --fingerprint-json and/or --instance-id')
    return fp


def _normalize_verified_record(raw_obj: Any, line_no: int, base_dir: Path) -> dict[str, Any]:
    locator = f'line {line_no}'
    if not isinstance(raw_obj, dict):
        raise DynamicResultError(f'{locator}: record must be a JSON object')

    verdict = str(raw_obj.get('verdict', 'exists') or 'exists').strip().lower()
    if verdict != 'exists':
        raise DynamicResultError(
            f'{locator}: verified_vulnerabilities only accepts verdict="exists", got {verdict!r}'
        )

    source, point = _split_qualified_point(
        raw_obj.get('source_expert_id'),
        raw_obj.get('point_id'),
    )
    if not EXPERT_ID_RE.fullmatch(source):
        raise DynamicResultError(
            f'{locator}: source_expert_id {source!r} must match ^[a-z][a-z0-9_]{{1,62}}$'
        )
    if not _safe_id(point):
        raise DynamicResultError(
            f'{locator}: point_id {point!r} must be a safe nonempty identifier'
        )

    raw_script = raw_obj.get('repro_script_path')
    if raw_script is None:
        raw_script = raw_obj.get('exploit_path')
    if not isinstance(raw_script, str) or not raw_script.strip():
        raise DynamicResultError(f'{locator}: repro_script_path must be a nonempty path string')
    if '\x00' in raw_script or '\\' in raw_script or '..' in PurePosixPath(raw_script.strip()).parts:
        raise DynamicResultError(
            f'{locator}: repro_script_path {raw_script!r} contains unsafe path characters/traversal'
        )
    script_candidate = Path(raw_script.strip())
    if not script_candidate.is_absolute():
        script_candidate = (base_dir / script_candidate).resolve()
    if not script_candidate.is_file():
        raise DynamicResultError(
            f'{locator}: repro_script_path does not exist on disk: {script_candidate}'
        )
    if script_candidate.stat().st_size <= 0:
        raise DynamicResultError(
            f'{locator}: repro_script_path is empty (0 bytes): {script_candidate}'
        )

    conditions = _normalize_conditions(raw_obj.get('exploitation_conditions'), locator)

    marker = raw_obj.get('marker')
    if not _safe_id(marker):
        raise DynamicResultError(
            f'{locator}: marker must be a nonempty safe string without "/" or ".."'
        )

    ev_refs_raw = raw_obj.get('evidence_refs')
    if isinstance(ev_refs_raw, str) and ev_refs_raw.strip():
        ev_refs_raw = [ev_refs_raw.strip()]
    if not isinstance(ev_refs_raw, list) or not ev_refs_raw:
        raise DynamicResultError(f'{locator}: evidence_refs must be a nonempty string array')
    ev_refs: list[str] = []
    for r_idx, ref in enumerate(ev_refs_raw):
        if not _safe_id(ref):
            raise DynamicResultError(
                f'{locator}: evidence_refs[{r_idx}] {ref!r} must be a safe nonempty ID'
            )
        if ref.strip() not in ev_refs:
            ev_refs.append(ref.strip())

    summary = raw_obj.get('summary') or raw_obj.get('notes')
    if not isinstance(summary, str) or not summary.strip():
        raise DynamicResultError(f'{locator}: summary must be a nonempty string')

    normalized: dict[str, Any] = {
        'source_expert_id': source,
        'point_id': point,
        'repro_script_path': str(script_candidate.resolve()),
        'exploitation_conditions': conditions,
        'marker': str(marker).strip(),
        'evidence_refs': ev_refs,
        'summary': summary.strip(),
    }
    if isinstance(raw_obj.get('unit_kind'), str) and raw_obj['unit_kind'].strip():
        normalized['unit_kind'] = raw_obj['unit_kind'].strip()
    return normalized


def load_and_dedup_records(jsonl_path: Path | None) -> list[dict[str, Any]]:
    if jsonl_path is None or not jsonl_path.exists():
        return []
    if not jsonl_path.is_file():
        raise DynamicResultError(f'--from-jsonl path is not a regular file: {jsonl_path}')

    base_dir = jsonl_path.parent.resolve()
    by_key: dict[tuple[str, str], dict[str, Any]] = {}
    order: list[tuple[str, str]] = []

    with jsonl_path.open(encoding='utf-8') as handle:
        for line_no, raw_line in enumerate(handle, 1):
            stripped = raw_line.strip()
            if not stripped:
                continue
            try:
                obj = json.loads(stripped)
            except json.JSONDecodeError as exc:
                raise DynamicResultError(f'{jsonl_path}:{line_no}: invalid JSON: {exc}') from exc
            item = _normalize_verified_record(obj, line_no, base_dir)
            key = (item['source_expert_id'], item['point_id'])
            if key not in by_key:
                order.append(key)
                by_key[key] = item
            else:
                merged_refs = list(dict.fromkeys([
                    *by_key[key]['evidence_refs'],
                    *item['evidence_refs'],
                ]))
                merged_conds = list(dict.fromkeys([
                    *by_key[key]['exploitation_conditions'],
                    *item['exploitation_conditions'],
                ]))
                by_key[key] = {
                    **item,
                    'evidence_refs': merged_refs,
                    'exploitation_conditions': merged_conds,
                }

    return [by_key[k] for k in order]


def load_non_positive_outcomes(
    jsonl_path: Path | None,
    verified_keys: set[tuple[str, str]],
) -> dict[str, list[dict[str, Any]]]:
    """Load optional structured non-positive verification outcomes separated by epistemic state."""
    buckets: dict[str, list[dict[str, Any]]] = {
        'condition_blocked_vulnerabilities': [],
        'not_reproduced_vulnerabilities': [],
        'refuted_vulnerabilities': [],
        'untested_vulnerabilities': [],
    }
    if jsonl_path is None or not jsonl_path.exists():
        return buckets
    if not jsonl_path.is_file():
        raise DynamicResultError(f'--outcomes-jsonl path is not a regular file: {jsonl_path}')

    seen_keys: set[tuple[str, str]] = set(verified_keys)
    with jsonl_path.open(encoding='utf-8') as handle:
        for line_no, raw_line in enumerate(handle, 1):
            stripped = raw_line.strip()
            if not stripped:
                continue
            locator = f'{jsonl_path}:{line_no}'
            try:
                obj = json.loads(stripped)
            except json.JSONDecodeError as exc:
                raise DynamicResultError(f'{locator}: invalid JSON: {exc}') from exc
            if not isinstance(obj, dict):
                raise DynamicResultError(f'{locator}: outcome record must be a JSON object')
            raw_verdict = str(obj.get('verdict') or obj.get('outcome') or '').strip().lower()
            bucket_key = NON_POSITIVE_VERDICT_MAP.get(raw_verdict)
            if not bucket_key:
                raise DynamicResultError(
                    f'{locator}: unsupported non-positive verdict {raw_verdict!r}; '
                    f'expected one of {sorted(NON_POSITIVE_VERDICT_MAP)}'
                )
            source, point = _split_qualified_point(obj.get('source_expert_id'), obj.get('point_id'))
            if not EXPERT_ID_RE.fullmatch(source):
                raise DynamicResultError(
                    f'{locator}: source_expert_id {source!r} must match ^[a-z][a-z0-9_]{{1,62}}$'
                )
            if not _safe_id(point):
                raise DynamicResultError(f'{locator}: point_id {point!r} must be a safe nonempty identifier')
            key = (source, point)
            if key in seen_keys:
                raise DynamicResultError(
                    f'{locator}: duplicate/conflicting outcome for {source}:{point}'
                )
            seen_keys.add(key)

            reason = str(obj.get('reason') or obj.get('blocking_condition') or obj.get('summary') or '').strip()
            if not reason:
                raise DynamicResultError(f'{locator}: non-positive outcome must include a nonempty reason')

            rec: dict[str, Any] = {
                'source_expert_id': source,
                'point_id': point,
                'reason': reason,
            }
            if bucket_key == 'condition_blocked_vulnerabilities':
                rec['blocking_condition'] = str(obj.get('blocking_condition') or reason).strip()
                req_env = str(obj.get('required_environment') or obj.get('required_condition') or '').strip()
                if req_env:
                    rec['required_environment'] = req_env
            ev_refs_raw = obj.get('evidence_refs')
            if isinstance(ev_refs_raw, str) and ev_refs_raw.strip():
                ev_refs_raw = [ev_refs_raw.strip()]
            ev_refs: list[str] = []
            if isinstance(ev_refs_raw, list):
                for ref in ev_refs_raw:
                    if not _safe_id(ref):
                        raise DynamicResultError(f'{locator}: invalid evidence_ref {ref!r}')
                    if ref.strip() not in ev_refs:
                        ev_refs.append(ref.strip())
            if bucket_key == 'refuted_vulnerabilities' and not ev_refs:
                raise DynamicResultError(
                    f'{locator}: refuted outcome requires nonempty evidence_refs proving falsification '
                    '(use condition_blocked or not_reproduced when evidence is inconclusive)'
                )
            if ev_refs:
                rec['evidence_refs'] = ev_refs
            buckets[bucket_key].append(rec)
    return buckets


def build_schema_hint() -> dict[str, Any]:
    """Return compact JSONL input schemas so dynamic_prober never needs to read script source."""
    return {
        'schema': SCHEMA,
        'cli_usage': (
            'python3 "$REMOTE_PATH" --from-jsonl "$PLUMB_SESSION_WORK/verified_records.jsonl" '
            '--outcomes-jsonl "$PLUMB_SESSION_WORK/non_positive_outcomes.jsonl" '
            '--out "$PLUMB_SESSION_OUT/dynamic_verification_result.json" '
            '--target-ref "<authorized_target>" --instance-id "<instance_id>"'
        ),
        'verified_records_jsonl_row': {
            'source_expert_id': 'vuln_code_exec',
            'point_id': '<point_id>',
            'repro_script_path': '/home/product/.../out/repro/<point_id>.py',
            'exploitation_conditions': ['requires_auth: none'],
            'marker': '<non-status observable marker>',
            'evidence_refs': ['host-observation-...'],
            'summary': '<baseline/candidate/negative and non-status proof>',
        },
        'non_positive_outcomes_jsonl_row': {
            'source_expert_id': 'free_auditor',
            'point_id': '<point_id>',
            'verdict': 'condition_blocked|not_reproduced|refuted|untested',
            'reason': '<concrete evidence-backed reason>',
            'blocking_condition': '<required when verdict==condition_blocked>',
            'required_environment': '<optional when verdict==condition_blocked>',
            'evidence_refs': ['host-observation-...'],
        },
        'allowed_non_positive_verdicts': sorted(NON_POSITIVE_VERDICT_MAP.keys()),
    }


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--print-schema', action='store_true',
                        help='Print compact JSONL input schemas and CLI usage, then exit 0')
    parser.add_argument('--from-jsonl', type=Path, default=None,
                        help='Input JSONL of verified vulnerability records (missing/empty allowed)')
    parser.add_argument('--outcomes-jsonl', type=Path, default=None,
                        help='Optional JSONL of structured non-positive outcomes (condition_blocked, not_reproduced, refuted, untested)')
    parser.add_argument('--out', type=Path, default=None,
                        help='Output path for dynamic_verification_result.json')
    parser.add_argument('--target-ref', type=str, default=None,
                        help='Authorized target reference URL/address')
    parser.add_argument('--fingerprint-json', type=str, default=None,
                        help='JSON object string identifying the authorized runtime instance')
    parser.add_argument('--instance-id', type=str, default=None,
                        help='Authorized instance ID shorthand when --fingerprint-json is omitted')
    parser.add_argument('--message', type=str, default=None,
                        help='Optional custom summary message when >=1 vulnerability is reproduced')
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    if args.print_schema:
        print(json.dumps(build_schema_hint(), ensure_ascii=False, indent=2))
        return 0
    if args.out is None or not (args.target_ref or '').strip():
        print(json.dumps({'ok': False, 'error': '--out and --target-ref are required unless --print-schema is set'},
                         ensure_ascii=False), file=sys.stderr)
        return 2
    try:
        target_ref = (args.target_ref or '').strip()
        if not target_ref:
            raise DynamicResultError('--target-ref must be a nonempty string')
        fingerprint = _parse_fingerprint(args.fingerprint_json, args.instance_id)
        verified = load_and_dedup_records(args.from_jsonl)
        verified_keys = {(item['source_expert_id'], item['point_id']) for item in verified}
        non_positive = load_non_positive_outcomes(args.outcomes_jsonl, verified_keys)

        if verified:
            if args.message and args.message.strip():
                message = args.message.strip()
            else:
                noun = 'vulnerability' if len(verified) == 1 else 'vulnerabilities'
                message = f'reproduced {len(verified)} audited {noun}'
        else:
            message = EMPTY_MESSAGE

        result_doc: dict[str, Any] = {
            'schema': SCHEMA,
            'target_ref': target_ref,
            'environment_fingerprint': fingerprint,
            'verified_vulnerabilities': verified,
            'message': message,
        }
        for bucket_key, rows in non_positive.items():
            if rows:
                result_doc[bucket_key] = rows
        out_path = args.out.resolve()
        _atomic_write_json(out_path, result_doc)

        summary_out: dict[str, Any] = {
            'ok': True,
            'out': str(out_path),
            'verified_count': len(verified),
            'message': message,
        }
        for bucket_key, rows in non_positive.items():
            if rows:
                summary_out[f'{bucket_key.removesuffix("_vulnerabilities")}_count'] = len(rows)
        print(json.dumps(summary_out, ensure_ascii=False, indent=2))
        return 0
    except (DynamicResultError, OSError) as exc:
        print(json.dumps({'ok': False, 'error': str(exc)}, ensure_ascii=False), file=sys.stderr)
        return 2


if __name__ == '__main__':
    raise SystemExit(main())
