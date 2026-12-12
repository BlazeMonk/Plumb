"""Materialize resolved Typed Port packets into deterministic ``inputs/<slot_name>/`` trees.

Handles single-instance ports, multi-producer fan-in synthesis (``_fan_in_points.json`` and
``_fan_in_index.csv`` with ``qualified_point_id``), delta micro-batch filtering
(``_unverified_delta_points.json`` + read-only ``_verified_context.json`` for ``dynamic_prober``),
and physical exclusion of narrative ``.md`` files for B-class blind specialist reviewers.
"""

from __future__ import annotations

import csv
import fnmatch
import hashlib
import io
import json
from pathlib import Path, PurePosixPath

from plumb.contracts.io_registry import InputSlot, PortType, get_expert_contract
from plumb.kernel.port_bus import VULN_LEDGER, list_packets, resolve_inputs_for_expert

FAN_IN_CSV_COLUMNS = (
    'qualified_point_id',
    'source_expert_id',
    'packet_id',
    'point_id',
    'class_state',
    'auth_precondition',
    'entry_or_locator',
    'point_json_path',
)

_VERIFIED_POSITIVE_STATES = frozenset({
    'DYNAMIC_EXISTS',
    'INDEPENDENTLY_CONFIRMED',
    'EXPORTED_0DAY',
})


def _safe_relpath(raw: str) -> PurePosixPath:
    rel = PurePosixPath(str(raw or '').strip())
    if not str(rel) or rel.is_absolute() or '..' in rel.parts or rel.parts[0] == '.':
        raise ValueError(f'Unsafe artifact relative_path in PortPacket: {raw!r}')
    return rel


def _is_path_allowed(rel_posix: str, slot: InputSlot, blind_isolation: bool) -> bool:
    name = PurePosixPath(rel_posix).name
    if slot.include_globs:
        return any(
            fnmatch.fnmatch(rel_posix, pat) or fnmatch.fnmatch(name, pat)
            for pat in slot.include_globs
        )
    if blind_isolation and rel_posix.lower().endswith('.md'):
        return False
    for pat in slot.exclude_globs:
        if fnmatch.fnmatch(rel_posix, pat) or fnmatch.fnmatch(name, pat):
            return False
    return True


def _session_work(store, session_dir):
    if store is None or not hasattr(store, 'load_session'):
        return None
    session = store.load_session(Path(session_dir).name)
    if session is None or not session.record.work_order_id:
        return None
    work = store.load_work_order(session.record.work_order_id)
    return work.record if work else None


def _resolve_session_port_bindings(store, session_dir, explicit):
    if explicit is not None:
        return dict(explicit)
    work = _session_work(store, session_dir)
    return dict(work.port_bindings) if work else {}


def _mount_inputs(store, task_id, expert_id, session_dir, bindings, bound_slots):
    from plumb.kernel.session_material_inputs import mounted_session_snapshot

    if bound_slots is not None and mounted_session_snapshot(store, session_dir, bound_slots):
        return bound_slots
    work = _session_work(store, session_dir)
    if bound_slots is not None:
        bindings = {**bindings, **{name: [packet['packet_id'] for packet in packets]
                                  for name, packets in bound_slots.items()}}
    current, missing = resolve_inputs_for_expert(
        store, task_id, expert_id, bindings,
        provisional_claims_only=True,
        work_order_id=work.work_order_id if work else None)
    if missing and (bindings or work):
        raise ValueError('PortBus selected inputs are unavailable: ' + '; '.join(missing))
    if bound_slots is None:
        return current
    selected_names = set(bindings) - {'unverified_vuln_keys', 'packet_ids',
                                      'batch_keys_digest', 'independent_reason'}
    if 'unverified_vuln_keys' in bindings or 'packet_ids' in bindings:
        selected_names.add('static_candidates')
    if _packet_identity(bound_slots, selected_names) != _packet_identity(current, selected_names):
        raise ValueError('PortBus selected inputs changed before mounting; the work must be replanned.')
    return bound_slots


def _packet_identity(slots, names):
    return {name: tuple(row['packet_id'] for row in slots.get(name, ())) for name in names}


def mount_port_inputs(
    store,
    evidence,
    task_id: str,
    expert_id: str,
    session_dir: Path,
    bound_slots: dict[str, list[dict]] | None = None,
    *,
    port_bindings: dict | None = None,
) -> dict:
    """Materialize ``bound_slots`` into ``session_dir / 'inputs'`` and write ``_port_manifest.json``."""
    contract = get_expert_contract(expert_id)
    effective_bindings = _resolve_session_port_bindings(store, session_dir, port_bindings)
    bound_slots = _mount_inputs(
        store, task_id, expert_id, session_dir, effective_bindings, bound_slots)

    inputs_root = Path(session_dir).resolve() / 'inputs'
    inputs_root.mkdir(parents=True, exist_ok=True)

    slot_by_name = {slot.name: slot for slot in contract.inputs}
    manifest_slots: dict[str, dict] = {}

    for slot_name, packets in sorted(bound_slots.items()):
        slot = slot_by_name.get(slot_name)
        if slot is None or not packets:
            continue
        slot_dir = inputs_root / slot.name
        slot_dir.mkdir(parents=True, exist_ok=True)

        if slot.cardinality == 'one':
            pkt = packets[-1]
            mounted_files, excluded_files = _materialize_packet_files(
                evidence, task_id, pkt, slot_dir, slot, contract.blind_input_isolation,
            )
            meta = _packet_meta(slot, pkt, mounted_files, excluded_files)
            (slot_dir / '_meta.json').write_text(
                json.dumps(meta, ensure_ascii=False, indent=2) + '\n', encoding='utf-8',
            )
            manifest_slots[slot.name] = {
                'port_type': slot.port_type.value,
                'cardinality': 'one',
                'packets': [meta],
            }
        else:
            packet_metas = []
            for pkt in packets:
                subdir_name = f"{pkt['producer_expert_id']}__{pkt['packet_id']}"
                sub_dir = slot_dir / subdir_name
                sub_dir.mkdir(parents=True, exist_ok=True)
                mounted_files, excluded_files = _materialize_packet_files(
                    evidence, task_id, pkt, sub_dir, slot, contract.blind_input_isolation,
                )
                meta = _packet_meta(slot, pkt, mounted_files, excluded_files, subdir=subdir_name)
                (sub_dir / '_meta.json').write_text(
                    json.dumps(meta, ensure_ascii=False, indent=2) + '\n', encoding='utf-8',
                )
                packet_metas.append(meta)

            slot_summary: dict = {
                'port_type': slot.port_type.value,
                'cardinality': 'many',
                'packets': packet_metas,
            }
            if slot.synthesize_fan_in_index or slot.port_type == PortType.STATIC_CANDIDATE_BUNDLE:
                fan_in = _synthesize_fan_in_index(slot_dir, slot.name, packets)
                slot_summary['fan_in_point_count'] = len(fan_in)
                slot_summary['fan_in_points_path'] = f'inputs/{slot.name}/_fan_in_points.json'
                slot_summary['fan_in_index_csv'] = f'inputs/{slot.name}/_fan_in_index.csv'
                if expert_id == 'dynamic_prober' and slot.port_type == PortType.STATIC_CANDIDATE_BUNDLE:
                    delta_points = _synthesize_unverified_delta_points(
                        store, task_id, slot_dir, fan_in, effective_bindings,
                    )
                    if not delta_points and _session_work(store, session_dir) is not None:
                        raise ValueError('PortBus mounted static_candidates has 0 verifiable candidate points.')
                    slot_summary['unverified_delta_point_count'] = len(delta_points)
                    slot_summary['unverified_delta_points_path'] = (
                        f'inputs/{slot.name}/_unverified_delta_points.json'
                    )
            manifest_slots[slot.name] = slot_summary

    verified_ctx_info = None
    if expert_id == 'dynamic_prober':
        verified_ctx_info = _mount_prober_verified_context(store, evidence, task_id, inputs_root)

    degraded_optional_slots: dict[str, dict] = {}
    if any(s.name == 'restored_source' for s in contract.inputs) and 'restored_source' not in manifest_slots:
        from plumb.kernel.port_bus import (
            _code_restoration_degradation_state,
            list_packets,
            task_detected_stacks,
        )

        active_pkts = list_packets(store, task_id)
        _still_waiting, deg_meta = _code_restoration_degradation_state(
            store, task_id, active_pkts, task_detected_stacks(store, task_id),
        )
        if deg_meta is not None:
            degraded_optional_slots['restored_source'] = deg_meta

    port_manifest = {
        'schema': 'port_input_manifest/v1',
        'task_id': task_id,
        'consumer_expert_id': expert_id,
        'blind_input_isolation': contract.blind_input_isolation,
        'slots': manifest_slots,
        **({'degraded_optional_slots': degraded_optional_slots} if degraded_optional_slots else {}),
        **({'verified_context': verified_ctx_info} if verified_ctx_info is not None else {}),
    }
    (inputs_root / '_port_manifest.json').write_text(
        json.dumps(port_manifest, ensure_ascii=False, indent=2) + '\n', encoding='utf-8',
    )
    return port_manifest


def _synthesize_unverified_delta_points(
    store,
    task_id: str,
    slot_dir: Path,
    fan_in: list[dict],
    bindings: dict,
) -> list[dict]:
    """Filter ``fan_in`` to strictly unverified delta points for ``dynamic_prober``."""
    from plumb.kernel.port_selection import select_candidate_points

    ledger_rows = [row for _identifier, row, _revision in
                   store._repo.list_collection(VULN_LEDGER, task_id=task_id)]
    delta, problems = select_candidate_points(
        fan_in, ledger_rows, bindings.get('unverified_vuln_keys'))
    if problems:
        raise ValueError('PortBus mounted candidate selection is invalid: ' + '; '.join(problems))

    (slot_dir / '_unverified_delta_points.json').write_text(
        json.dumps(delta, ensure_ascii=False, indent=2) + '\n', encoding='utf-8',
    )
    return delta


def _mount_prober_verified_context(
    store,
    evidence,
    task_id: str,
    inputs_root: Path,
) -> dict | None:
    """Mount read-only ``_verified_context.json`` (and registry CSV) when verified vulns exist."""
    if store is None or not hasattr(store, '_repo'):
        return None

    verified_rows: list[dict] = []
    condition_blocked_rows: list[dict] = []
    for _rec_id, row, _rev in store._repo.list_collection(VULN_LEDGER, task_id=task_id):
        if not isinstance(row, dict):
            continue
        state = str(row.get('state', ''))
        vk = str(
            row.get('vuln_key')
            or f"{row.get('source_expert_id', '')}:{row.get('point_id', '')}"
        )
        if state == 'CONDITION_BLOCKED':
            condition_blocked_rows.append({
                'vuln_key': vk,
                'source_expert_id': str(row.get('source_expert_id', '')),
                'point_id': str(row.get('point_id', '')),
                'state': state,
                'blocking_condition': str(row.get('blocking_condition', '') or ''),
                'required_environment': str(row.get('required_environment', '') or ''),
                'previous_target_ref': str(row.get('target_ref', '') or ''),
            })
            continue
        if state not in _VERIFIED_POSITIVE_STATES:
            continue
        verified_rows.append({
            'vuln_key': vk,
            'source_expert_id': str(row.get('source_expert_id', '')),
            'point_id': str(row.get('point_id', '')),
            'state': state,
            'verification_level': str(row.get('verification_level', 'dynamic_prober') or 'dynamic_prober'),
            'auth_mode': str(row.get('auth_mode', '') or ''),
            'exploitation_conditions': list(row.get('exploitation_conditions') or ()),
            'repro_script_path': str(row.get('repro_script_path', '') or ''),
            'marker': str(row.get('marker', '') or ''),
            'summary': str(row.get('summary', '') or ''),
            'related_vulns': list(row.get('related_vulns') or ()),
        })
    verified_rows.sort(key=lambda item: item['vuln_key'])
    condition_blocked_rows.sort(key=lambda item: item['vuln_key'])

    reg_packets = list_packets(store, task_id, port_type=PortType.VALIDATED_VULN_REGISTRY)
    reg_csv_rel = ''
    if reg_packets and evidence is not None:
        latest_reg = reg_packets[-1]
        if verified_rows or int((latest_reg.summary_meta or {}).get('exists_count', 0)) > 0:
            reg_dir = inputs_root / 'validated_vulns'
            reg_dir.mkdir(parents=True, exist_ok=True)
            for art in latest_reg.artifacts:
                rel = _safe_relpath(art['relative_path'])
                pkt_tid = latest_reg.task_id or task_id
                try:
                    raw_bytes = evidence.read_bytes(pkt_tid, art['artifact_ref'])
                except Exception:
                    continue
                dest = reg_dir / Path(*rel.parts)
                dest.parent.mkdir(parents=True, exist_ok=True)
                dest.write_bytes(raw_bytes)
                reg_csv_rel = f'inputs/validated_vulns/{rel.as_posix()}'

    if not verified_rows and not condition_blocked_rows and not reg_csv_rel:
        return None

    context_doc = {
        'schema': 'verified_vuln_context/v1',
        'task_id': task_id,
        'read_only': True,
        'verified_count': len(verified_rows),
        'validated_vulnerability_registry_path': reg_csv_rel,
        'verified_vulnerabilities': verified_rows,
    }
    if condition_blocked_rows:
        context_doc['condition_blocked_count'] = len(condition_blocked_rows)
        context_doc['condition_blocked_vulnerabilities'] = condition_blocked_rows
    serialized = json.dumps(context_doc, ensure_ascii=False, indent=2) + '\n'
    (inputs_root / '_verified_context.json').write_text(serialized, encoding='utf-8')
    cand_dir = inputs_root / 'static_candidates'
    if cand_dir.is_dir():
        (cand_dir / '_verified_context.json').write_text(serialized, encoding='utf-8')

    return {
        'context_path': 'inputs/_verified_context.json',
        'verified_count': len(verified_rows),
        **({'registry_csv_path': reg_csv_rel} if reg_csv_rel else {}),
    }


def _materialize_packet_files(
    evidence,
    task_id: str,
    pkt: dict,
    dest_dir: Path,
    slot: InputSlot,
    blind_isolation: bool,
) -> tuple[list[dict], list[str]]:
    mounted: list[dict] = []
    excluded: list[str] = []
    pkt_task_id = pkt.get('task_id') or task_id

    for row in pkt.get('artifacts', ()):
        rel = _safe_relpath(row['relative_path'])
        rel_str = rel.as_posix()
        if not _is_path_allowed(rel_str, slot, blind_isolation):
            excluded.append(rel_str)
            continue
        raw_bytes = evidence.read_bytes(pkt_task_id, row['artifact_ref'])
        target_path = dest_dir / Path(*rel.parts)
        target_path.parent.mkdir(parents=True, exist_ok=True)
        target_path.write_bytes(raw_bytes)
        digest = row.get('sha256') or hashlib.sha256(raw_bytes).hexdigest()
        mounted.append({
            'relative_path': rel_str,
            'artifact_ref': row['artifact_ref'],
            'bytes': len(raw_bytes),
            'sha256': digest,
            'dense_ledger': len(raw_bytes) > 1048576,
        })
    return mounted, excluded


def _packet_meta(
    slot: InputSlot,
    pkt: dict,
    mounted_files: list[dict],
    excluded_files: list[str],
    *,
    subdir: str = '',
) -> dict:
    prefix = f'inputs/{slot.name}/{subdir}' if subdir else f'inputs/{slot.name}'
    return {
        'slot_name': slot.name,
        'port_type': pkt['port_type'],
        'packet_id': pkt['packet_id'],
        'producer_expert_id': pkt['producer_expert_id'],
        'work_order_id': pkt.get('work_order_id', ''),
        'delivery_id': pkt.get('delivery_id', ''),
        'generation': pkt.get('generation', 1),
        'capabilities': list(pkt.get('capabilities') or ()),
        'summary_meta': dict(pkt.get('summary_meta') or {}),
        'mount_prefix': prefix,
        'files': mounted_files,
        'excluded_blind_files': excluded_files,
    }


def _synthesize_fan_in_index(slot_dir: Path, slot_name: str, packets: list[dict]) -> list[dict]:
    """Build unified ``_fan_in_points.json`` & ``_fan_in_index.csv`` across all upstream bundles."""
    synthesized: list[dict] = []
    seen_qualified: set[str] = set()

    for pkt in packets:
        producer = pkt['producer_expert_id']
        pkt_id = pkt['packet_id']
        subdir_name = f'{producer}__{pkt_id}'
        sub_dir = slot_dir / subdir_name
        points_dir = sub_dir / 'points'

        if points_dir.is_dir():
            for point_json in sorted(points_dir.glob('*/point.json')):
                point_id = point_json.parent.name
                try:
                    payload = json.loads(point_json.read_text(encoding='utf-8'))
                except (OSError, UnicodeError, json.JSONDecodeError):
                    payload = {}
                if isinstance(payload, dict) and str(payload.get('coverage_status') or '').strip().lower() in (
                    'refuted', 'not_applicable',
                ):
                    continue
                point_id = str(payload.get('point_id') or point_id)
                qualified = f'{producer}:{pkt_id}:{point_id}'
                if qualified in seen_qualified:
                    continue
                seen_qualified.add(qualified)
                rel_json = f'inputs/{slot_name}/{subdir_name}/points/{point_json.parent.name}/point.json'
                entry = (
                    payload.get('entry_point')
                    or payload.get('entry_or_symbol')
                    or payload.get('location')
                    or ''
                )
                if isinstance(entry, dict):
                    entry = entry.get('path') or entry.get('location') or json.dumps(entry, ensure_ascii=False)
                synthesized.append({
                    'qualified_point_id': qualified,
                    'source_expert_id': producer,
                    'packet_id': pkt_id,
                    'point_id': point_id,
                    'class_state': str(payload.get('expert_class_state', '')),
                    'auth_precondition': str(payload.get('auth_precondition', 'unknown')),
                    'entry_or_locator': str(entry),
                    'point_json_path': rel_json,
                })

        matrix_file = sub_dir / 'coverage_matrix.csv'
        if matrix_file.is_file():
            try:
                with matrix_file.open(encoding='utf-8', newline='') as handle:
                    for row in csv.DictReader(handle):
                        if row.get('result') != 'candidate':
                            continue
                        raw_pids = row.get('point_ids', '[]')
                        try:
                            pids = json.loads(raw_pids) if raw_pids.strip().startswith('[') else [raw_pids]
                        except json.JSONDecodeError:
                            pids = [raw_pids]
                        for pid in pids:
                            pid_str = str(pid or '').strip()
                            if not pid_str:
                                continue
                            qualified = f'{producer}:{pkt_id}:{pid_str}'
                            if qualified in seen_qualified:
                                continue
                            seen_qualified.add(qualified)
                            synthesized.append({
                                'qualified_point_id': qualified,
                                'source_expert_id': producer,
                                'packet_id': pkt_id,
                                'point_id': pid_str,
                                'class_state': str(row.get('class_state', '')),
                                'auth_precondition': 'unknown',
                                'entry_or_locator': str(row.get('row_locator') or row.get('baseline_identifier') or ''),
                                'point_json_path': f'inputs/{slot_name}/{subdir_name}/points/{pid_str}/point.json',
                            })
            except (OSError, UnicodeError, csv.Error):
                pass

    (slot_dir / '_fan_in_points.json').write_text(
        json.dumps(synthesized, ensure_ascii=False, indent=2) + '\n', encoding='utf-8',
    )
    buf = io.StringIO(newline='')
    writer = csv.DictWriter(buf, fieldnames=FAN_IN_CSV_COLUMNS, lineterminator='\n')
    writer.writeheader()
    writer.writerows(synthesized)
    (slot_dir / '_fan_in_index.csv').write_text(buf.getvalue(), encoding='utf-8')
    return synthesized
