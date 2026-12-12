"""End-to-end Wave 2B Dynamic DAG Convergence verification suite.

Covers:
1. T=0 deterministic fast-start bootstrap + multi-wave Dynamic DAG execution
   (extractor -> parallel deployment_engineer + api_extractor + cred_config_hunter
    -> parallel vuln_route_bypass + vuln_sqli fan-out
    -> blind specialist review_falsifier fan-in + dynamic_prober
    -> specialist review_attack_validator -> chain_analyst -> poc_author
    -> report_writer -> published verified RCE findings!).
2. Live user chat / operator notes arriving mid-flight NEVER trigger action_refusal
   on running experts (and review_only plans never deadlock has_unplanned_notes).
3. Upstream blocked WorkOrder replacement automatically rebinds WAITING/PENDING
   downstream consumers across all stages (including lab:* stages) even when
   rebind_dependents is omitted.
4. Task.status cleanly reaches COMPLETED / BLOCKED, PersistentScheduler never
   livelocks, LeaseManager.reap(task_id=...) isolates tasks, and CLI `continue`
   recovers + drives convergence.
5. The unloaded Lead prompt stays compact (< 20 KiB) with all 67 shipped experts;
   live waves retain one complete read-only material catalog as evidence accumulates.
"""

from __future__ import annotations

import csv
import hashlib
import io
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

from plumb.adapters.knowledge_supply import KnowledgeSupply
from plumb.cli.main import main as cli_main
from plumb.contracts.authorization import Authorization, SIMULATION_ONLY
from plumb.contracts.budget import Budget
from plumb.contracts.executor import SessionResult, UsageRecord
from plumb.contracts.io_registry import (
    CHAIN_INDEX_COLUMNS,
    NETWORK_INTERFACES_COLUMNS,
    PortType,
    STATIC_MATRIX_COLUMNS,
    load_shipped_roster_ids,
)
from plumb.contracts.plan import Plan
from plumb.contracts.research_experts import DISPATCHABLE_DAG_EXPERTS
from plumb.kernel import IdSequencer, KernelStore, LeaseManager, ManualClock, statuses
from plumb.kernel.artifact_staging import default_media_type, stage_artifact
from plumb.kernel.port_bus import list_packets, publish_packet
from plumb.kernel.records import Session, Task, WorkOrder
from plumb.kernel.research_contract import bind as bind_research_contract
from plumb.kernel.scheduling import refresh_dependencies
from plumb.kernel.store import Stored
from plumb.kernel.vuln_ledger import STATE_INDEPENDENTLY_CONFIRMED, VulnLedgerReducer
from plumb.kernel.work_replacement import rebind_consumers, replacement_work
from plumb.persistence.evidence_store import EvidenceStore
from plumb.persistence.repository import Repository
from plumb.service.facade import build_service
from plumb.workflow.conductor.impact import action_guard, action_refusal, record_claim_basis
from plumb.workflow.conductor.lead_context import has_unplanned_notes
from plumb.workflow.conductor.lead_knowledge import required_knowledge
from plumb.workflow.conductor.lead_taskpack import build_lead_taskpack


KB_CONTENT_ROOT = Path(__file__).resolve().parents[1] / 'src' / 'plumb' / 'modules' / 'knowledge' / 'content'
ROUTE_PREPARE_SCRIPT = KB_CONTENT_ROOT / 'experts' / 'vuln_route_bypass' / 'scripts' / 'prepare_static_delivery.py'


def _csv_text(columns, rows) -> str:
    buf = io.StringIO(newline='')
    writer = csv.DictWriter(buf, fieldnames=columns, lineterminator='\n')
    writer.writeheader()
    writer.writerows(rows)
    return buf.getvalue()


def _report_lifecycle_reply(request, store, evidence, ids):
    directory = Path(request.taskpack_path).parent
    session = store.load_session(directory.name).record
    work = store.load_work_order(session.work_order_id).record
    for row in json.loads((directory / 'inputs' / '_index.json').read_text()):
        (directory / row['path']).read_bytes()
    refs = list(work.exit_review_artifact_refs or work.inputs)
    artifacts = []
    if not work.exit_review_for:
        for index, (path, content) in enumerate(_limited_report_files(store, work), 1):
            receipt = stage_artifact(store, evidence, ids, session, {
                'relative_path': path, 'media_type': default_media_type(path) or 'text/plain',
                'content': content, 'evidence_refs': refs}, f'report-stage-{index}')
            artifacts.append(receipt['artifact_ref'])
    gate = work.expert_exit_gate or {}
    output = {'work_order_id': work.work_order_id, 'status': 'complete',
        'goal_coverage': [{'criterion_id': item['id'], 'verdict': 'met',
            'reason': 'Assigned originals and the exact report were read.', 'evidence_ref': refs}
            for item in session.acceptance_items],
        'exit_gate_coverage': [{'gate_id': gate['id'], 'item_id': item['id'], 'verdict': 'met',
            'reason': 'The declared report contract matches the assigned evidence.',
            'evidence_refs': refs, 'artifact_paths': []} for item in gate.get('items', ())],
        'artifacts': [], 'artifact_refs': artifacts, 'findings': [], 'evidence_produced': [],
        'open_items': [], 'material_dependencies': [], 'prerequisite_requests': [],
        'external_input_requests': [], 'runtime_prerequisite_gaps': [], 'host_control_waits': []}
    output = {key: value for key, value in output.items() if key in request.output_schema['properties']}
    return SessionResult(request.task_id, output, UsageRecord(input_tokens=30, output_tokens=30, complete=True))


def _limited_report_files(store, work):
    return [('analysis_report.md', '# Simulation report\nNo positive findings; recorded limitations remain.\n'),
            ('coverage_limits.csv', 'scope_id,scope_type,covered_scope,method_source,result,evidence_ref,'
                                   'limit_reason,disposition,next_action,status\n'),
            ('report.json', json.dumps({'target': {'product_id': store.load_task(work.task_id).record.product_id},
                'sections': [], 'claims': [], 'open_items': [], 'stop_reasons': [], 'coverage_refs': [],
                'findings': []}))]


class _ShippedMount:
    """Mount real shipped 67-expert KB profiles directly from source tree."""

    def __init__(self, workspace: Path):
        self._workspace = workspace
        self._mount_root = workspace / 'mounted_profiles'
        self._mount_root.mkdir(parents=True, exist_ok=True)
        self._experts = []
        for src in sorted(
            p for p in (KB_CONTENT_ROOT / 'experts').iterdir()
            if p.is_dir() and (p / 'AGENTS.md').is_file()
        ):
            dest = self._mount_root / src.name
            if not dest.exists():
                dest.mkdir(parents=True, exist_ok=True)
                (dest / 'AGENTS.md').symlink_to(src / 'AGENTS.md')
                (dest / 'MANIFEST.json').write_text(
                    json.dumps({'expert_id': src.name, 'must_read': []}, ensure_ascii=False) + '\n',
                    encoding='utf-8',
                )
            self._experts.append((src.name, dest))

    def __call__(self, *, product_id: str):
        return self.mount_report(product_id=product_id)

    def mount_report(self, *, product_id: str, task_id: str | None = None) -> dict:
        notes_dir = self._workspace / 'notes' / product_id
        notes_dir.mkdir(parents=True, exist_ok=True)
        pitfalls = notes_dir / 'pitfalls.md'
        constraints = notes_dir / 'constraints.md'
        if not pitfalls.exists():
            pitfalls.write_text('', encoding='utf-8')
        if not constraints.exists():
            constraints.write_text('', encoding='utf-8')
        return {
            'product_id': product_id,
            'kb_root': str(KB_CONTENT_ROOT),
            'experts': [
                {
                    'expert_id': name,
                    'path': str(dest),
                    'product_notes': {
                        'pitfalls': str(pitfalls),
                        'constraints': str(constraints),
                    },
                }
                for name, dest in self._experts
            ],
        }


class _DynamicDagControlledExecutor:
    """Deterministic executor driving Lead waves and 12 real specialist deliveries."""

    def __init__(self, store_getter, evidence_getter, ids_getter):
        self._store = store_getter
        self._evidence = evidence_getter
        self._ids = ids_getter
        self.lead_prompts: list[str] = []
        self.lead_packet_snapshots: list[list[dict]] = []
        self.executed_experts: list[str] = []
        self.falsifier_saw_md: list[str] = []
        self.falsifier_fan_in_ids: list[str] = []

    def run(self, request):
        pack = json.loads(Path(request.taskpack_path).read_text(encoding='utf-8'))
        if request.role == 'lead':
            self.lead_prompts.append(request.prompt)
            self.lead_packet_snapshots.append([packet.as_dict() for packet in
                list_packets(self._store(), request.task_id, include_inactive=True)])
            return SessionResult(
                task_id=request.task_id,
                output=self._plan_next_wave(request.task_id),
                usage=UsageRecord(input_tokens=800, output_tokens=200, cost_usd=0.01, complete=True),
            )
        return self._run_specialist(request, pack)

    def _plan_next_wave(self, task_id: str) -> dict:
        store = self._store()
        orders = [
            row.record for row in store.list_work_orders(task_id)
            if not row.record.exit_review_for
        ]
        if any(w.status in (statuses.PENDING, statuses.RUNNING, statuses.WAITING) for w in orders):
            return {
                'progress_narrative': 'Active DAG wave in progress; retaining current work.',
                'stop_recommendation': False,
                'next_work_orders': [],
            }
        done = {w.expert_id for w in orders if w.status == statuses.COMPLETED}
        # Notice: Lead plans use clean `expert_id` alias and omit all legacy boilerplate!
        if 'api_extractor' not in done:
            return {
                'progress_narrative': 'Wave 1: ExtractedTree ready from T=0 bootstrap; fan out recon + deploy.',
                'stop_recommendation': False,
                'next_work_orders': [
                    {
                        'expert_id': 'deployment_engineer',
                        'goal': 'Start target web service and stage deployment_result.json.',
                        'acceptance': ['Deliver valid deployment_result.json.'],
                        'priority': 1,
                    },
                    {
                        'expert_id': 'api_extractor',
                        'goal': 'Build route registry from ExtractedTree.',
                        'acceptance': ['Deliver reconciled route_registry.json and network_interfaces.csv.'],
                        'priority': 1,
                    },
                    {
                        'expert_id': 'cred_config_hunter',
                        'goal': 'Extract hardcoded credentials and signing keys.',
                        'acceptance': ['Deliver hardcoded_credentials.csv and analysis_report.md.'],
                        'priority': 1,
                    },
                ],
            }
        if 'vuln_route_bypass' not in done:
            return {
                'progress_narrative': 'Wave 2: Fan out vuln_route_bypass and vuln_sqli in parallel.',
                'stop_recommendation': False,
                'next_work_orders': [
                    {
                        'expert_id': 'vuln_route_bypass',
                        'goal': 'Audit route normalization bypass methods.',
                        'acceptance': ['Deliver route bypass static candidate bundle.'],
                        'priority': 1,
                    },
                    {
                        'expert_id': 'vuln_sqli',
                        'goal': 'Audit SQL injection sinks across exposed routes.',
                        'acceptance': ['Deliver SQLi static candidate bundle.'],
                        'priority': 1,
                    },
                ],
            }
        if 'dynamic_prober' not in done:
            return {
                'progress_narrative': 'Wave 3: Fan in static candidates into blind review_falsifier and dynamic_prober.',
                'stop_recommendation': False,
                'next_work_orders': [
                    {
                        'expert_id': 'review_falsifier',
                        'goal': 'Blind-audit static candidate point bundles.',
                        'acceptance': ['Deliver falsification verdicts.csv and counter_evidence.csv.'],
                        'priority': 1,
                    },
                    {
                        'expert_id': 'dynamic_prober',
                        'goal': 'Dynamically verify static candidates against live runtime.',
                        'acceptance': ['Deliver dynamic_verification_result.json.'],
                        'priority': 1,
                    },
                ],
            }
        if 'review_attack_validator' not in done:
            return {
                'progress_narrative': 'Wave 4: Replay-validate reproduced vulnerabilities via review_attack_validator.',
                'stop_recommendation': False,
                'next_work_orders': [
                    {
                        'expert_id': 'review_attack_validator',
                        'goal': 'Independently replay dynamic verification proofs.',
                        'acceptance': ['Deliver trigger_verdicts.csv and trigger_report.md.'],
                        'priority': 1,
                    },
                ],
            }
        if 'chain_analyst' not in done:
            return {
                'progress_narrative': 'Wave 5: Compose unauth RCE chain from ValidatedVulnRegistry.',
                'stop_recommendation': False,
                'next_work_orders': [
                    {
                        'expert_id': 'chain_analyst',
                        'goal': 'Synthesize unauth RCE attack chain from validated vulnerabilities.',
                        'acceptance': ['Deliver chain_index.csv and attack_chain_report.md.'],
                        'priority': 1,
                    },
                ],
            }
        if 'poc_author' not in done:
            return {
                'progress_narrative': 'Wave 6: Author deterministic 3/3 unauth RCE PoC.',
                'stop_recommendation': False,
                'next_work_orders': [
                    {
                        'expert_id': 'poc_author',
                        'goal': 'Build standalone reproducible poc.py for chain-rce-1.',
                        'acceptance': ['Deliver poc_index.csv and 3/3 verified poc.py.'],
                        'priority': 1,
                    },
                ],
            }
        if 'report_writer' not in done:
            return {
                'progress_narrative': 'Wave 7: Generate final security report for verified RCE.',
                'stop_recommendation': False,
                'next_work_orders': [
                    {
                        'expert_id': 'report_writer',
                        'goal': 'Compile final verified RCE report package.',
                        'acceptance': ['Deliver report.json and per-finding analysis_report.md.'],
                        'priority': 1,
                    },
                ],
            }
        return {
            'progress_narrative': 'All DAG waves complete; verified unauth RCE chain and PoC published.',
            'stop_recommendation': True,
            'next_work_orders': [],
        }

    def _run_specialist(self, request, pack: dict) -> SessionResult:
        store = self._store()
        evidence = self._evidence()
        ids = self._ids()
        session_dir = Path(request.taskpack_path).parent
        session_id = session_dir.name
        session = store.load_session(session_id).record
        work = store.load_work_order(session.work_order_id).record
        expert_id = work.expert_id
        self.executed_experts.append(expert_id)
        if work.exit_review_for and expert_id == 'report_compliance':
            return _report_lifecycle_reply(request, store, evidence, ids)

        obs_id = f'obs-{session_id}'
        evidence.put(request.task_id, obs_id, f'host observation for {expert_id}'.encode('utf-8'), kind='host_observation')

        files = self._specialist_files(expert_id, request.task_id, session_dir, obs_id)
        staged_refs: list[str] = []
        for idx, (rel_path, content) in enumerate(files, 1):
            receipt = stage_artifact(
                store,
                evidence,
                ids,
                session,
                {
                    'relative_path': rel_path,
                    'media_type': default_media_type(rel_path) or 'text/plain',
                    'content': content,
                    'evidence_refs': [obs_id],
                },
                call_id=f'stage-{idx}',
            )
            assert receipt['staging_status'] == 'staged', f'{expert_id} staging failed: {receipt}'
            staged_refs.append(receipt['artifact_ref'])

        gate_items = (work.expert_exit_gate or {}).get('items', ())
        gate_id = (work.expert_exit_gate or {}).get('id', f'gate-{expert_id}')
        exit_coverage = [
            {
                'gate_id': gate_id,
                'item_id': item['id'],
                'verdict': 'met',
                'reason': f'{expert_id} satisfied {item["id"]}',
                'evidence_refs': [obs_id, *staged_refs[:1]],
                'artifact_paths': [files[0][0]] if files else [],
            }
            for item in gate_items
        ]
        goal_coverage = [
            {
                'criterion_id': item['id'],
                'verdict': 'met',
                'evidence_ref': [obs_id, *staged_refs[:1]],
                'reason': f'{expert_id} completed {item["id"]}',
            }
            for item in session.acceptance_items
        ]
        output = {
            'work_order_id': work.work_order_id,
            'status': 'complete',
            'findings': [],
            'goal_coverage': goal_coverage,
            'open_items': [],
            'evidence_produced': [],
            'material_dependencies': [],
            'prerequisite_requests': [],
            'exit_gate_coverage': exit_coverage,
            'artifacts': [],
            'artifact_refs': staged_refs,
            'external_input_requests': [],
            'runtime_prerequisite_gaps': [],
            'host_control_waits': [],
        }
        allowed_keys = set((request.output_schema or {}).get('properties', output))
        output = {k: v for k, v in output.items() if k in allowed_keys}
        return SessionResult(
            task_id=request.task_id,
            output=output,
            usage=UsageRecord(input_tokens=500, output_tokens=150, cost_usd=0.005, complete=True),
        )

    def _specialist_files(self, expert_id: str, task_id: str, session_dir: Path, obs_id: str) -> list[tuple[str, str]]:
        if expert_id == 'extractor':
            # Verify T=0 seeded ProductPackageSet was mounted into inputs/product_packages/
            mounted_pkgs = list((session_dir / 'inputs' / 'product_packages').rglob('*'))
            assert mounted_pkgs, 'extractor expected mounted product_packages from PortBus'
            (session_dir / 'product_pitfalls.md').write_text(
                '- Gateway strips semicolon path params before auth check\n', encoding='utf-8',
            )
            archive_file = (session_dir / 'work' / 'extracted_tree.tar.gz').resolve()
            archive_file.write_bytes(b'gzip-placeholder-bytes')
            return [
                ('extraction_location.json', json.dumps({
                    'version': 1,
                    'kind': 'host_archive',
                    'archive_path': str(archive_file),
                    'archive_bytes': archive_file.stat().st_size,
                    'source_ref': f'task-target:{task_id}',
                    'evidence_refs': [obs_id],
                })),
                ('analysis_report.md', '# Extraction complete\n'),
            ]

        if expert_id == 'deployment_engineer':
            # Verify relaxed partial/unauth deployment_result.json passes validation!
            return [
                ('deployment_result.json', json.dumps({
                    'server_address': 'http://127.0.0.1:18080',
                    'username': '',
                    'password': '',
                    'has_installation_flow': False,
                    'installation_completed': True,
                    'login_verified': False,
                    'login_page_is_install_state': False,
                    'pages_after_login_accessible': False,
                    'status': 'ready',
                    'capabilities': ['container_up', 'http_reachable'],
                })),
            ]

        if expert_id == 'api_extractor':
            assert (session_dir / 'inputs' / 'extracted_tree' / 'extraction_location.json').is_file()
            csv_body = _csv_text(NETWORK_INTERFACES_COLUMNS, [{
                'interface_id': 'IF-EXEC',
                'product_component': 'admin-api',
                'protocol': 'http',
                'listen_or_entry_path': '/admin/script/exec',
                'bind_scope': '0.0.0.0:18080',
                'ingress_or_gateway': 'direct',
                'auth_boundary': 'filter',
                'evidence_ref': obs_id,
                'source_path': 'src/AdminExec.java',
                'notes': 'script execution endpoint',
            }])
            registry_doc = {
                'schema': 'api-route-registry/v2',
                'runtimes': [{
                    'runtime_id': 'rt-main',
                    'framework_family': 'spring-web',
                    'language': 'java',
                    'evidence_refs': [obs_id],
                }],
                'route_sources': [{
                    'route_source_id': 'rs-admin',
                    'runtime_id': 'rt-main',
                    'source_ref': 'src/AdminExec.java',
                    'route_kind': 'controller',
                    'mechanism': 'annotation',
                    'closure_status': 'expanded',
                    'parent_route_source_id': None,
                    'emitted_interface_ids': ['IF-EXEC'],
                }],
                'interfaces': [{
                    'interface_id': 'IF-EXEC',
                    'route_source_ids': ['rs-admin'],
                    'transport': 'http',
                    'application_protocol': 'http',
                    'bind_evidence_ref': obs_id,
                }],
                'unresolved_nodes': [],
                'release': {
                    'stage': 'interface_inventory_baseline',
                    'delivery_state': 'complete',
                    'coverage_state': 'complete',
                    'allowed_uses': ['static_route_analysis'],
                    'limitations': [],
                    'gap_ids': [],
                },
                'summary': {
                    'interface_count': 1,
                    'protocol_counts': {'http': 1},
                    'expanded_route_source_count': 1,
                    'excluded_route_source_count': 0,
                    'unresolved_route_source_count': 0,
                    'duplicate_route_source_count': 0,
                    'coverage_state': 'complete',
                    'final_state': 'complete',
                },
            }
            candidates_doc = {
                'schema': 'api-route-source-inventory/v1',
                'input_snapshot_ref': {'scanned_file_count': 1},
                'adapter_versions': {'java': '1.0'},
                'scanned_files': ['src/AdminExec.java'],
                'scan_gaps': [],
                'candidates': [],
                'dispositions': [],
            }
            report_md = (
                '# Route Registry\n'
                'API_EXTRACTOR_STATS interface_count=1 protocols=http=1 unresolved_route_count=0\n'
                'API_EXTRACTOR_GAP_COUNT open=0\n'
            )
            return [
                ('network_interfaces.csv', csv_body),
                ('route_source_candidates.json', json.dumps(candidates_doc)),
                ('route_registry.json', json.dumps(registry_doc)),
                ('route_registry_check.json', json.dumps({'ok': True})),
                ('analysis_report.md', report_md),
            ]

        if expert_id == 'cred_config_hunter':
            return [
                ('hardcoded_credentials.csv', 'cred_id,kind,principal,secret_preview,evidence_ref\nc1,token,ops,sk-demo,' + obs_id + '\n'),
                ('analysis_report.md', '# Credentials\n'),
            ]

        if expert_id == 'vuln_route_bypass':
            work_tmp = session_dir / f'work-{session_dir.name}' / 'prep_route'
            work_tmp.mkdir(parents=True, exist_ok=True)
            rows = []
            for idx in range(1, 13):
                pid = 'route-mf01-relative-path' if idx == 1 else ''
                reason = (
                    'gateway checks raw URI while servlet normalizes ../ segment'
                    if idx == 1 else 'not present in current routing stack'
                )
                rows.append({
                    'coverage_id': f'mf{idx:02d}',
                    'baseline_key': 'route_method_surface',
                    'baseline_identifier': 'route-access-dispatch-methods',
                    'sub_item_id': f'mf{idx:02d}',
                    'row_locator': f'AdminFilter.java:{idx}',
                    'group_id': f'group-mf{idx:02d}',
                    'analysis_state': 'analyzed',
                    'result': 'candidate' if idx == 1 else 'refuted',
                    'trace_ref': f'trace-mf{idx:02d}',
                    'class_state': 'path_normalization',
                    'class_reason': reason,
                    'evidence_refs': json.dumps([obs_id]),
                    'point_ids': json.dumps([pid] if pid else []),
                    'gap_ids': '[]',
                    'unresolved_reason': '',
                    'makeup_owner': 'vuln_route_bypass',
                    'next_step': 'dynamic_prober',
                })
            (work_tmp / 'coverage_matrix.csv').write_text(_csv_text(STATIC_MATRIX_COLUMNS, rows), encoding='utf-8')
            groups = [{
                'group_id': f'group-mf{idx:02d}',
                'member_coverage_ids': [f'mf{idx:02d}'],
                'trace_ref': f'trace-mf{idx:02d}',
                'equivalence_conditions': ['shared filter chain'],
                'member_bindings': {f'mf{idx:02d}': f'mf{idx:02d}'},
                'exceptions': [],
            } for idx in range(1, 13)]
            (work_tmp / 'coverage_reconciliation.json').write_text(json.dumps({
                'schema': 'vuln-static-audit/v1',
                'traces': [{
                    'trace_id': f'trace-mf{idx:02d}',
                    'kind': 'reverse_trace',
                    'stop_state': 'entry',
                    'hops': [{'location': 'AdminFilter.java:10', 'action': 'uri check'}],
                    'entry_refs': [{'key': 'route_method_surface', 'identifier': 'route-access-dispatch-methods'}],
                    'gap_ids': [],
                } for idx in range(1, 13)],
                'groups': groups,
                'gaps': [],
                'declared_summary': {'candidate_point_count': 1},
            }), encoding='utf-8')
            pt_dir = work_tmp / 'points' / 'route-mf01-relative-path'
            pt_dir.mkdir(parents=True, exist_ok=True)
            (pt_dir / 'point.json').write_text(json.dumps({
                'point_id': 'route-mf01-relative-path',
                'expert_id': 'vuln_route_bypass',
                'coverage_ids': ['mf01'],
                'expert_class_state': 'path_normalization',
                'baselines': [{'key': 'route_method_surface', 'identifier': 'route-access-dispatch-methods'}],
                'trace_ref': 'trace-mf01',
                'auth_precondition': 'anonymous',
                'blocking_controls': [],
                'blocking_control_coverage': 'covered',
                'evidence_refs': [obs_id],
                'coverage_status': 'complete',
                'state': 'candidate',
                'route_bypass_method': {
                    'method_id': 'route-mf01-relative-path',
                    'method_family': 'mf01-relative-segment-normalization',
                    'access_plane_semantics': 'AdminFilter checks raw requestURI prefix /admin/',
                    'dispatch_plane_semantics': 'Servlet dispatcher normalizes /public/..;/admin/ to /admin/',
                    'request_transformation': 'dot-dot semicolon matrix parameter segment collapse',
                    'crossed_scope': 'anonymous /public/* -> protected /admin/script/exec',
                    'scope_crossing': {
                        'access_plane_scope': 'public_unauthenticated',
                        'protected_dispatch_scope': 'admin_protected',
                        'candidate_request_shape': 'POST /public/..;/admin/script/exec',
                        'candidate_access_result_without_credentials': 'admitted_by_filter',
                        'direct_control_request_shape': 'POST /admin/script/exec',
                        'direct_control_access_result_without_credentials': 'rejected_403_by_filter',
                        'dispatch_target': 'AdminExec.exec',
                        'scope_delta': 'bypasses AdminFilter prefix check without credentials',
                    },
                    'derivation_rule': 'prepend /public/..; before any /admin/* servlet path',
                    'representative_witness': 'POST /public/..;/admin/script/exec',
                    'negative_control': 'POST /admin/script/exec -> 403',
                    'downstream_controls': [],
                    'access_plane_evidence_refs': [obs_id],
                    'dispatch_plane_evidence_refs': [obs_id],
                    'transformation_evidence_refs': [obs_id],
                    'representative_witness_refs': [obs_id],
                },
            }), encoding='utf-8')
            (work_tmp / 'analysis_report.md').write_text(
                '# Route bypass audit\n\n```json static-audit-summary\n'
                + json.dumps({
                    'schema': 'vuln-static-audit/v1',
                    'vulnerability_found': 'yes',
                    'vulnerability_count': 1,
                    'route_bypass_method_catalog': {
                        'status': 'complete',
                        'method_family_count': 12,
                        'candidate_method_count': 1,
                        'candidate_method_ids': ['route-mf01-relative-path'],
                        'representative_witness_count': 1,
                        'gate_applicability_exclusions': [
                            {'gate_id': 'g6', 'state': 'applicable', 'evidence_refs': [obs_id]},
                            {'gate_id': 'g7', 'state': 'applicable', 'evidence_refs': [obs_id]},
                        ],
                        'self_check': {
                            'no_request_sent': True,
                            'confirmed_claim_present': False,
                            'cross_class_verdict_present': False,
                            'candidate_support_complete': True,
                            'gate_exclusions_registered': True,
                            'interface_denominator_used': False,
                            'trace_paths_verified': True,
                        },
                        'evidence_source_check': {
                            'status': 'complete',
                            'source_types': ['restored_or_extracted_material', 'configuration'],
                            'source_inventory': [
                                {
                                    'plane': 'both',
                                    'source_ref': 'AdminFilter.java',
                                    'scope': 'servlet filter + mapping',
                                    'source_type': 'restored_or_extracted_material',
                                },
                                {
                                    'plane': 'both',
                                    'source_ref': 'web.xml',
                                    'scope': 'filter-mapping and servlet-mapping',
                                    'source_type': 'configuration',
                                },
                            ],
                            'source_union_complete': True,
                            'runtime_read_only_collection_attempted': False,
                            'runtime_environment_available': False,
                            'unresolved_gap_reopened': False,
                        },
                    },
                })
                + '\n```\n',
                encoding='utf-8',
            )
            subprocess.run(
                [sys.executable, str(ROUTE_PREPARE_SCRIPT), '--root', str(work_tmp), '--write'],
                check=True, capture_output=True, text=True,
            )
            return [
                ('analysis_report.md', (work_tmp / 'analysis_report.md').read_text(encoding='utf-8')),
                ('coverage_matrix.csv', (work_tmp / 'coverage_matrix.csv').read_text(encoding='utf-8')),
                ('coverage_reconciliation.json', (work_tmp / 'coverage_reconciliation.json').read_text(encoding='utf-8')),
                ('points/route-mf01-relative-path/point.json', (pt_dir / 'point.json').read_text(encoding='utf-8')),
            ]

        if expert_id == 'vuln_sqli':
            mat = _csv_text(STATIC_MATRIX_COLUMNS, [{
                'coverage_id': 'sqli-cov-1',
                'baseline_key': 'interfaces',
                'baseline_identifier': 'IF-EXEC',
                'sub_item_id': '',
                'row_locator': 'AdminExec.java:44',
                'group_id': 'g-sqli-1',
                'analysis_state': 'analyzed',
                'result': 'candidate',
                'trace_ref': 't-sqli-1',
                'class_state': 'sql_string',
                'class_reason': 'string concatenation into COPY PROGRAM query',
                'evidence_refs': json.dumps([obs_id]),
                'point_ids': '["sqli-rce-1"]',
                'gap_ids': '[]',
                'unresolved_reason': '',
                'makeup_owner': '',
                'next_step': 'dynamic_prober',
            }])
            summary = {
                'schema': 'vuln-static-audit/v1',
                'vulnerability_found': 'yes',
                'vulnerability_count': 1,
                'confirmed_vulnerability_count': 0,
                'full_analysis_status': 'complete',
                'interface_analysis_status': '1/1',
                'interface_denominator': 1,
                'interface_closed_count': 1,
                'non_interface_surface_analysis_status': '0/0',
                'top_gaps': [],
            }
            return [
                ('analysis_report.md', f'# SQLi Audit\n\n```json static-audit-summary\n{json.dumps(summary)}\n```\n'),
                ('coverage_matrix.csv', mat),
                ('coverage_reconciliation.json', json.dumps({
                    'schema': 'vuln-static-audit/v1',
                    'traces': [{
                        'trace_id': 't-sqli-1',
                        'kind': 'reverse_trace',
                        'stop_state': 'entry',
                        'hops': [{'location': 'AdminExec.java:44', 'action': 'concat SQL'}],
                        'entry_refs': [{'key': 'interfaces', 'identifier': 'IF-EXEC'}],
                        'gap_ids': [],
                    }],
                    'groups': [{
                        'group_id': 'g-sqli-1',
                        'member_coverage_ids': ['sqli-cov-1'],
                        'trace_ref': 't-sqli-1',
                        'equivalence_conditions': ['single endpoint'],
                        'member_bindings': {'sqli-cov-1': 'IF-EXEC'},
                        'exceptions': [],
                    }],
                    'gaps': [],
                    'declared_summary': {
                        'baseline_identity_count': 1,
                        'matrix_identity_count': 1,
                        'missing_identity_count': 0,
                        'synthetic_identity_count': 0,
                        'analyzed_identity_count': 1,
                        'closed_identity_count': 1,
                        'unresolved_row_count': 0,
                        'candidate_point_count': 1,
                    },
                })),
                ('points/sqli-rce-1/point.json', json.dumps({
                    'point_id': 'sqli-rce-1',
                    'expert_id': 'vuln_sqli',
                    'coverage_ids': ['sqli-cov-1'],
                    'expert_class_state': 'sql_string',
                    'baselines': [{'key': 'interfaces', 'identifier': 'IF-EXEC'}],
                    'trace_ref': 't-sqli-1',
                    'auth_precondition': 'anonymous',
                    'blocking_controls': [],
                    'blocking_control_coverage': 'covered',
                    'evidence_refs': [obs_id],
                    'coverage_status': 'complete',
                    'state': 'candidate',
                    'entry_point': '/public/..;/admin/script/exec',
                })),
            ]

        if expert_id == 'review_falsifier':
            # Assert B-class blind isolation physically excluded all .md files!
            self.falsifier_saw_md = [str(p) for p in (session_dir / 'inputs').rglob('*.md')]
            fan_in = json.loads(
                (session_dir / 'inputs' / 'static_candidates' / '_fan_in_points.json').read_text(encoding='utf-8')
            )
            self.falsifier_fan_in_ids = [row['qualified_point_id'] for row in fan_in]
            verdicts_csv = (
                'point_id,source_expert_id,verdict,reason,evidence_refs\n'
                f'route-mf01-relative-path,vuln_route_bypass,upheld,filter mismatch confirmed,{obs_id}\n'
                f'sqli-rce-1,vuln_sqli,upheld,unparameterized SQL sink confirmed,{obs_id}\n'
            )
            return [
                ('analysis_report.md', '# Blind Falsification Review\n'),
                ('verdicts.csv', verdicts_csv),
                ('counter_evidence.csv', 'point_id,counter_evidence_ref,notes\n'),
            ]

        if expert_id == 'dynamic_prober':
            assert (session_dir / 'inputs' / 'runtime_env' / 'deployment_result.json').is_file()
            assert (session_dir / 'inputs' / 'static_candidates' / '_fan_in_points.json').is_file()
            dyn_doc = {
                'schema': 'dynamic-verifier/v2',
                'target_ref': 'http://127.0.0.1:18080',
                'environment_fingerprint': {'instance_id': 'local-18080'},
                'message': 'reproduced unauth route bypass + SQLi command execution',
                'verified_vulnerabilities': [
                    {
                        'source_expert_id': 'vuln_route_bypass',
                        'point_id': 'route-mf01-relative-path',
                        'marker': 'BYPASS_ADMIN_200',
                        'evidence_refs': [obs_id],
                        'summary': 'Unauth /public/..;/admin/script/exec reached AdminExec.',
                    },
                    {
                        'source_expert_id': 'vuln_sqli',
                        'point_id': 'sqli-rce-1',
                        'marker': 'RCE_UID_0_MARKER',
                        'evidence_refs': [obs_id],
                        'summary': 'SQLi COPY FROM PROGRAM executed id marker.',
                    },
                ],
            }
            return [('dynamic_verification_result.json', json.dumps(dyn_doc))]

        if expert_id == 'review_attack_validator':
            verdicts_csv = (
                'source_expert_id,point_id,trigger_result,marker,evidence_ref\n'
                f'vuln_route_bypass,route-mf01-relative-path,yes_on_target,BYPASS_ADMIN_200,{obs_id}\n'
                f'vuln_sqli,sqli-rce-1,yes_on_target,RCE_UID_0_MARKER,{obs_id}\n'
            )
            return [
                ('trigger_report.md', '# Independent Sandbox Replay Validation\n'),
                ('trigger_verdicts.csv', verdicts_csv),
            ]

        if expert_id == 'chain_analyst':
            # Must receive auto-synthesized ValidatedVulnRegistry on PortBus!
            assert (session_dir / 'inputs' / 'validated_vulns' / 'validated_vulnerability_registry.csv').is_file()
            chain_csv = _csv_text(CHAIN_INDEX_COLUMNS, [{
                'chain_id': 'chain-rce-1',
                'family_id': 'rce',
                'secondary_families': 'route_bypass,sqli',
                'auth_mode': 'unauth_rce',
                'chain_status': 'complete',
                'entry_point': '/public/..;/admin/script/exec',
                'prerequisites': 'http_reachable',
                'materials_collected': 'none',
                'material_usages': 'none',
                'final_effect': 'remote_code_execution',
                'owner_experts': 'vuln_route_bypass,vuln_sqli',
                'step_scripts': '',
                'evidence_refs': obs_id,
                'runtime_binding_refs': obs_id,
                'missing_capability': '',
                'missing_reason': '',
                'notes': 'Unauthenticated path-normalization bypass chained into SQLi RCE',
            }])
            return [
                ('chain_index.csv', chain_csv),
                ('attack_chain_report.md', '# Unauth RCE Chain chain-rce-1\n'),
                ('families/rce/chain-rce-1/chain.md', '# Chain chain-rce-1 details\n'),
                ('families/rce/chain-rce-1/chain.json', json.dumps({
                    'chain_id': 'chain-rce-1',
                    'referenced_points': ['vuln_route_bypass:route-mf01-relative-path', 'vuln_sqli:sqli-rce-1'],
                })),
            ]

        if expert_id == 'poc_author':
            script = 'import sys\nprint("RCE_UID_0_MARKER")\n'
            digest = hashlib.sha256(script.encode('utf-8')).hexdigest()
            evidence = self._evidence()
            replays = []
            for run_idx in range(1, 4):
                srv_ref = f'srv-replay-{run_idx}'
                evidence.put(task_id, srv_ref, json.dumps({
                    'run_id': f'run-{run_idx}',
                    'chain_id': 'chain-rce-1',
                    'poc_sha256': digest,
                    'success': True,
                    'environment_fingerprint': 'clean-env-1',
                    'command_output': 'uid=0(root)',
                }).encode('utf-8'), kind='staged_artifact')
                replays.append({
                    'run_id': f'run-{run_idx}',
                    'chain_id': 'chain-rce-1',
                    'poc_sha256': digest,
                    'success': True,
                    'environment_fingerprint': 'clean-env-1',
                    'server_evidence_ref': srv_ref,
                })
            poc_csv = _csv_text(
                ('poc_id', 'auth_mode', 'chain_id', 'status', 'stability_result', 'script_path', 'script_sha256'),
                [{
                    'poc_id': 'poc-rce-1',
                    'auth_mode': 'unauth_rce',
                    'chain_id': 'chain-rce-1',
                    'status': 'stable_artifact',
                    'stability_result': '3_of_3',
                    'script_path': 'poc/unauth_rce/chain-rce-1/poc.py',
                    'script_sha256': digest,
                }],
            )
            return [
                ('analysis_report.md', '# PoC Verification Report\n'),
                ('poc_index.csv', poc_csv),
                ('poc/unauth_rce/chain-rce-1/poc.py', script),
                ('poc/unauth_rce/chain-rce-1/repro.md', '# Reproduction steps\n'),
                ('poc/unauth_rce/chain-rce-1/evidence.json', json.dumps({
                    'poc_id': 'poc-rce-1',
                    'chain_id': 'chain-rce-1',
                    'auth_mode': 'unauth_rce',
                    'poc_sha256': digest,
                    'stability_result': '3_of_3',
                    'successful_replays': replays,
                })),
            ]

        if expert_id == 'report_writer':
            rel_report = 'reports/unauth_rce/chain-rce-1/poc-rce-1/analysis_report.md'
            return [
                ('analysis_report.md', '# Executive Security Assessment\n'),
                ('coverage_limits.csv', 'scope_id\nfull-scope\n'),
                (rel_report, '# Verified Unauthenticated RCE in AdminExec\n'),
                ('report.json', json.dumps({
                    'target': {'product_id': 'acme-gateway'},
                    'sections': [],
                    'claims': [],
                    'open_items': [],
                    'stop_reasons': [],
                    'coverage_refs': [],
                    'findings': [{
                        'poc_id': 'poc-rce-1',
                        'chain_id': 'chain-rce-1',
                        'auth_mode': 'unauth_rce',
                        'report_path': rel_report,
                    }],
                })),
            ]

        raise AssertionError(f'Unexpected expert_id in test DAG: {expert_id}')


class DynamicDagConvergenceTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix='plumb_dag_conv_'))
        self.output_home = self.tmp / 'home'
        self.output_home.mkdir(parents=True, exist_ok=True)

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    # ------------------------------------------------------------------
    # 1. T=0 Bootstrap + Multi-Wave Dynamic DAG Execution -> RCE Finding
    # ------------------------------------------------------------------
    def test_t0_bootstrap_and_multi_wave_dynamic_dag_to_verified_rce_finding(self):
        pkg_dir = self.tmp / 'pkg_src'
        pkg_dir.mkdir()
        (pkg_dir / 'AdminExec.java').write_text(
            'public class AdminExec { void exec(String q) {} }\n', encoding='utf-8',
        )

        holder: dict = {}
        executor = _DynamicDagControlledExecutor(
            store_getter=lambda: holder['service']._store,
            evidence_getter=lambda: holder['service']._evidence,
            ids_getter=lambda: holder['service']._ids,
        )
        service = build_service(
            db_path=self.tmp / 'plumb.db',
            evidence_root=self.tmp / 'evidence',
            executor=executor,
            product_id='acme-gateway',
            mount=_ShippedMount(self.tmp),
        )
        holder['service'] = service
        self.addCleanup(service.shutdown_worker)

        started = service.start_research(
            scope='acme-gateway-1.0',
            goal='Discover and prove unauthenticated RCE chains.',
            read_roots=(str(pkg_dir),),
            artifacts=[{'path': str(pkg_dir), 'artifact_type': 'source', 'version': '1.0.0'}],
            regime='C',  # API compat: 'C' seamlessly routes onto unified Dynamic DAG!
            max_cycles=2,
        )
        task_id = started['task_id']
        self.assertEqual(started['research_regime'], 'DAG')

        # Verify T=0 Fast-Start Bootstrap BEFORE any Lead LLM turn!
        self.assertEqual(len(executor.lead_prompts), 0)
        initial_orders = [row.record for row in service._store.list_work_orders(task_id)]
        self.assertEqual([w.expert_id for w in initial_orders], ['extractor'])
        initial_pkts = list_packets(service._store, task_id, port_type=PortType.PRODUCT_PACKAGE_SET)
        self.assertEqual(len(initial_pkts), 1)

        # Drive full multi-wave Dynamic DAG to convergence!
        from unittest.mock import patch
        with patch('plumb.kernel.product_final_output.final_output_root', return_value=self.output_home / 'out'):
            report = service.run_research(task_id)

        self.assertTrue(report['converged'])
        self.assertEqual(report['status'], statuses.COMPLETED)
        self.assertEqual(service.status(task_id)['status'], statuses.COMPLETED)

        # Verify extractor ran at Wave 0 BEFORE Lead Turn 1!
        self.assertEqual(executor.executed_experts[0], 'extractor')
        self.assertEqual(
            set(executor.executed_experts),
            {
                'extractor',
                'deployment_engineer',
                'api_extractor',
                'cred_config_hunter',
                'vuln_route_bypass',
                'vuln_sqli',
                'review_falsifier',
                'dynamic_prober',
                'review_attack_validator',
                'chain_analyst',
                'poc_author',
                'report_writer',
                'report_compliance',
            },
        )
        # Report closure has one exact independent audit; other PortBus policies are unchanged.
        all_orders = [row.record for row in service._store.list_work_orders(task_id)]
        reviews = [w for w in all_orders if w.exit_review_for]
        self.assertEqual(len(reviews), 1)
        self.assertEqual(reviews[0].expert_id, 'report_compliance')
        from plumb.kernel.report_closure import report_state

        closure = report_state(service._store, task_id)
        self.assertTrue(closure['reviewed'])
        self.assertEqual(reviews[0].exit_review_delivery, closure['source_delivery_id'])

        # Verify B-class blind isolation on review_falsifier + multi-expert fan-in!
        self.assertEqual(executor.falsifier_saw_md, [])
        self.assertEqual(len(executor.falsifier_fan_in_ids), 2)
        self.assertTrue(any('vuln_route_bypass:' in q for q in executor.falsifier_fan_in_ids))
        self.assertTrue(any('vuln_sqli:' in q for q in executor.falsifier_fan_in_ids))

        # Verify SharedProductNotes atomic sync from extractor session!
        pitfalls_path = self.tmp / 'notes' / 'acme-gateway' / 'pitfalls.md'
        self.assertIn('Gateway strips semicolon path params', pitfalls_path.read_text(encoding='utf-8'))

        # Verify VulnLedger reached INDEPENDENTLY_CONFIRMED!
        sqli_entry = VulnLedgerReducer.get_entry(service._store, task_id, 'vuln_sqli', 'sqli-rce-1')
        self.assertIsNotNone(sqli_entry)
        self.assertEqual(sqli_entry.state, STATE_INDEPENDENTLY_CONFIRMED)

        # Verify product_findings & final_output published verified RCE!
        dag_state = report['product_research']
        self.assertEqual(dag_state['published_findings']['finding_count'], 1)
        self.assertEqual(dag_state['final_output']['status'], 'published')
        self.assertEqual(dag_state['final_output']['finding_count'], 1)
        published_dir = Path(dag_state['final_output']['result']['findings'][0]['directory_path'])
        self.assertTrue((published_dir / 'poc.py').is_file())
        self.assertTrue((published_dir / 'analysis.md').is_file())

        # Live v6 prompts grow with their source catalog; never truncate required identities
        # to satisfy the unloaded 67-expert performance baseline tested separately below.
        for prompt_text, packets in zip(executor.lead_prompts, executor.lead_packet_snapshots, strict=True):
            self._assert_complete_material_navigation(prompt_text, packets, task_id)

    def _assert_complete_material_navigation(self, prompt, packets, task_id):
        lines = [line for line in prompt.splitlines() if line.startswith('planning_choices: ')]
        self.assertEqual(len(lines), 1)
        self.assertEqual(prompt.count('"authority": "accepted-ports/v1"'), 1)
        choices = json.loads(lines[0].removeprefix('planning_choices: '))
        self.assertEqual((choices['version'], choices['material_mode']), (6, 'portbus'))
        catalog = choices['materials']
        self.assertEqual(catalog['task_id'], task_id)
        self.assertEqual(catalog['product_id'], 'acme-gateway')
        self.assertTrue(catalog['read_only'])
        self.assertEqual([row['packet_id'] for row in catalog['packets']],
                         [row['packet_id'] for row in packets])
        for row, packet in zip(catalog['packets'], packets, strict=True):
            for key in ('port_type', 'producer_expert_id', 'epoch', 'generation', 'status'):
                self.assertEqual(row[key], packet[key])
            self.assertEqual(row['current'], packet['status'] == 'accepted')
            self.assertEqual(row['current_epoch'], packet['epoch'] == catalog['epoch'])
            self.assertEqual(row['source'], {key: packet[key] for key in
                                           ('task_id', 'work_order_id', 'session_id', 'delivery_id')})
            self.assertEqual(row['artifacts'], [{key: artifact[key] for key in
                ('artifact_ref', 'relative_path')} for artifact in packet['artifacts']])

    # ------------------------------------------------------------------
    # 2. Live Chat / Notes Never Trigger action_refusal on Running Experts
    # ------------------------------------------------------------------
    def test_live_chat_or_operator_note_never_triggers_action_refusal_and_review_only_never_deadlocks(self):
        repo = Repository(self.tmp / 'impact.db')
        store = KernelStore(repo)
        clock = ManualClock(1000.0)
        ids = IdSequencer()

        task = Task('task-live', 'prod', 'audit', 'authorized', SIMULATION_ONLY, status=statuses.RUNNING)
        store.create_task(task)
        bind_research_contract(store, task, clock.now())
        store.append_decision(ids.mint('op'), {
            'by': 'operator', 'task_id': 'task-live', 'disposition': 'approved',
        })

        before_work = WorkOrder('wo-1', 'task-live', 'audit target', ('c1',), 'vuln_sqli', operation='research')
        store.create_work_order(before_work)
        running_work = before_work.with_status(statuses.RUNNING)
        store.save_work_order(Stored(running_work, 1))
        sess = Session(
            'sess-1', 'wo-1', 'task-live', 'expert',
            status=statuses.SESSION_RUNNING,
            lease_owner='worker-1',
            lease_expires_at=clock.now() + 300.0,
        )
        store.create_session(sess)
        record_claim_basis(store, ids, before_work, running_work, sess)

        # Inject a live operator note AND a queued user chat message mid-flight!
        store.append_decision(ids.mint('op'), {
            'by': 'operator', 'task_id': 'task-live', 'disposition': 'note',
            'note': 'Also check PostgreSQL COPY PROGRAM sink!',
        })
        store._repo.save('conversation_messages', 'msg-1', {
            'message_id': 'msg-1', 'conversation_id': 'conv-1', 'task_id': 'task-live',
            'role': 'user', 'text': 'Any progress?', 'status': 'pending',
        }, 0)

        # In-flight expert MUST NOT have its tool calls refused!
        self.assertIsNone(action_refusal(store, running_work, 'sess-1', now=clock.now()))
        self.assertTrue(action_guard(store, running_work, 'sess-1', now=clock.now()))

        # Only explicit operator pause/stop refuses tool execution:
        store.append_decision(ids.mint('op'), {
            'by': 'operator', 'task_id': 'task-live', 'disposition': 'paused',
        })
        refusal = action_refusal(store, running_work, 'sess-1', now=clock.now())
        self.assertIsNotNone(refusal)
        self.assertEqual(refusal['code'], 'task_control_pending')

        # Also verify review_only plan events do NOT suppress has_unplanned_notes!
        store.append_event(ids.mint('evt'), {
            'kind': 'plan', 'task_id': 'task-live', 'session_id': 'lead-ro',
            'review_only': True, 'operator_note_count': 1, 'stop_recommendation': False,
        })
        self.assertTrue(has_unplanned_notes(store, 'task-live'))
        store.append_event(ids.mint('evt'), {
            'kind': 'plan', 'task_id': 'task-live', 'session_id': 'lead-real',
            'review_only': False, 'operator_note_count': 1, 'stop_recommendation': False,
        })
        self.assertFalse(has_unplanned_notes(store, 'task-live'))

    # ------------------------------------------------------------------
    # 3. Upstream Blocked Replacement Auto-Rebinds Waiting Consumers
    # ------------------------------------------------------------------
    def test_blocked_upstream_replacement_auto_rebinds_waiting_and_pending_consumers_in_all_stages(self):
        store = KernelStore(Repository(self.tmp / 'rebind.db'))
        ids = IdSequencer()
        store.create_task(Task('task-r', 'prod', 'goal', 'scope', SIMULATION_ONLY, status=statuses.RUNNING))

        blocked_src = WorkOrder(
            'wo-deploy-1', 'task-r', 'deploy v1', ('ready',), 'deployment_engineer',
            status=statuses.BLOCKED, operation='research', research_stage='lab:environment:deployment',
        )
        consumer_waiting_lab = WorkOrder(
            'wo-prober-1', 'task-r', 'probe target', ('probed',), 'dynamic_prober',
            status=statuses.WAITING, waiting_for='dependencies',
            depends_on=('wo-deploy-1',), operation='research', research_stage='lab:dynamic',
        )
        consumer_pending_dag = WorkOrder(
            'wo-chain-1', 'task-r', 'chain', ('chained',), 'chain_analyst',
            status=statuses.PENDING, depends_on=('wo-deploy-1',), operation='research',
        )
        for w in (blocked_src, consumer_waiting_lab, consumer_pending_dag):
            store.create_work_order(w)

        # Notice: rebind_dependents is omitted and expert_id alias is used!
        proposal = Plan.from_dict({
            'next_work_orders': [{
                'goal': 'deploy v2 with fixed port',
                'expert_id': 'deployment_engineer',
                'priority': 1,
                'acceptance': ['ready'],
                'replacement_of': 'wo-deploy-1',
                'replacement_reason': 'Retry deployment with corrected port',
            }],
            'stop_recommendation': False,
            'progress_narrative': 'Replace blocked deployment.',
        }).next_work_orders[0]
        new_work = replacement_work(
            store,
            WorkOrder(
                'wo-deploy-2', 'task-r', proposal.goal, proposal.acceptance,
                proposal.profile_id, status=statuses.PENDING, operation='research',
                research_stage='lab:environment:deployment',
            ),
            proposal,
        )
        store.create_work_order(new_work)
        rebind_consumers(store, ids, new_work, proposal)

        # Both consumers (including lab:dynamic!) are automatically rebound to wo-deploy-2!
        self.assertEqual(store.load_work_order('wo-prober-1').record.depends_on, ('wo-deploy-2',))
        self.assertEqual(store.load_work_order('wo-chain-1').record.depends_on, ('wo-deploy-2',))

        # Completing wo-deploy-2 with an accepted delivery + ready lab state unblocks wo-prober-1 -> PENDING!
        store._repo.save('lab_environments', 'task-r', {
            'task_id': 'task-r', 'status': 'ready', 'generation': 1, 'evidence_ids': [], 'blockers': [],
            'deployment_policy': {'version': 3},
        }, 0)
        dep2 = store.load_work_order('wo-deploy-2')
        store.save_work_order(Stored(dep2.record.with_status(statuses.COMPLETED), dep2.revision))
        store.append_delivery('del-2', {
            'delivery_id': 'del-2', 'work_order_id': 'wo-deploy-2', 'session_id': 's-dep-2',
            'attempt': 0, 'disposition': 'accepted', 'reason': 'ready', 'output': {}, 'artifacts': [],
        })
        refresh_dependencies(store, 'task-r')
        self.assertEqual(store.load_work_order('wo-prober-1').record.status, statuses.PENDING)
        self.assertEqual(store.load_work_order('wo-chain-1').record.status, statuses.PENDING)

    # ------------------------------------------------------------------
    # 4. Terminal Task.status, Zero Scheduler Livelock, Lease Isolation & CLI continue
    # ------------------------------------------------------------------
    def test_terminal_status_scheduler_no_livelock_lease_isolation_and_cli_continue(self):
        # 4a. LeaseManager.reap(task_id=...) never mutates sibling tasks!
        lease_store = KernelStore(Repository(self.tmp / 'lease.db'))
        clock = ManualClock(100.0)
        leases = LeaseManager(lease_store, clock, ttl_s=10.0)
        lease_store.create_task(Task('task-a', 'prod', 'g1', 's', SIMULATION_ONLY, status=statuses.RUNNING))
        lease_store.create_task(Task('task-b', 'prod', 'g2', 's', SIMULATION_ONLY, status=statuses.RUNNING))
        lease_store.create_session(Session('sess-a', '', 'task-a', 'expert', status=statuses.SESSION_RUNNING))
        lease_store.create_session(Session('sess-b', '', 'task-b', 'expert', status=statuses.SESSION_RUNNING))
        leases.grant(lease_store.load_session('sess-a'), 'worker-a')
        leases.grant(lease_store.load_session('sess-b'), 'worker-b')
        clock.advance(25.0)

        leases.reap(task_id='task-a')
        self.assertEqual(lease_store.load_task('task-a').record.status, statuses.CANCELLING)
        self.assertEqual(lease_store.load_session('sess-b').record.status, statuses.SESSION_RUNNING)
        self.assertEqual(lease_store.load_task('task-b').record.status, statuses.RUNNING)

        # 4b. PersistentScheduler settles COMPLETED without 2Hz re-queue livelock,
        # and CLI `plumb continue <task_id>` recovers + drives convergence!
        class _StopExecutor:
            def run(self, request):
                if request.role == 'expert':
                    return _report_lifecycle_reply(request, svc._store, svc._evidence, svc._ids)
                return SessionResult(
                    task_id=request.task_id,
                    output={
                        'progress_narrative': 'Immediate convergence.',
                        'stop_recommendation': True,
                        'next_work_orders': [],
                    },
                    usage=UsageRecord(input_tokens=100, output_tokens=30, cost_usd=0.001, complete=True),
                )

        svc = build_service(
            db_path=self.tmp / 'sched.db',
            evidence_root=self.tmp / 'sched_ev',
            executor=_StopExecutor(),
            product_id='prod-sched',
            mount=_ShippedMount(self.tmp),
        )
        self.addCleanup(svc.shutdown_worker)

        pkg = self.tmp / 'tiny_pkg'
        pkg.mkdir()
        (pkg / 'README.txt').write_text('tiny\n', encoding='utf-8')
        started = svc.start_research(
            scope='prod-sched',
            goal='Quick check',
            read_roots=(str(pkg),),
            artifacts=[{'path': str(pkg), 'artifact_type': 'source', 'version': '1.0'}],
            bootstrap=False,
        )
        t_id = started['task_id']
        svc._record_control(t_id, 'approved')
        svc.enqueue(t_id)
        tick1 = svc.scheduler_tick()
        self.assertEqual(tick1['status'], 'completed')
        self.assertEqual(svc.status(t_id)['status'], statuses.COMPLETED)
        # Second tick MUST be idle — zero 2Hz livelock!
        self.assertEqual(svc.scheduler_tick()['status'], 'idle')

        # Create a paused adaptive task and verify CLI `continue` recovers AND runs to COMPLETED!
        t2 = svc.start(scope='prod-sched', goal='Paused task to continue')['task_id']
        svc.pause(t2)
        self.assertEqual(svc.status(t2)['status'], statuses.PAUSED)

        out_buf = io.StringIO()
        rc = cli_main(
            ['continue', t2],
            service_factory=lambda _args: svc,
            out=out_buf,
        )
        self.assertEqual(rc, 0)
        cli_payload = json.loads(out_buf.getvalue())
        self.assertTrue(cli_payload['ok'])
        self.assertTrue(cli_payload['data']['converged'])
        self.assertEqual(svc.status(t2)['status'], statuses.COMPLETED)

    # ------------------------------------------------------------------
    # 5. Compact Lead Prompt (< 20 KiB) with All 67 Shipped Experts Mounted
    # ------------------------------------------------------------------
    def test_compact_lead_prompt_under_20_kib_with_all_67_experts_mounted(self):
        self.assertEqual(len(load_shipped_roster_ids()), 51)
        self.assertEqual(len(DISPATCHABLE_DAG_EXPERTS), 50)

        store = KernelStore(Repository(self.tmp / 'prompt.db'))
        evidence = EvidenceStore(self.tmp / 'prompt_ev')
        clock = ManualClock(500.0)
        from plumb.kernel.ledger import BudgetLedger
        task = Task('task-p', 'prod-p', 'Find unauth RCE chains', 'authorized', SIMULATION_ONLY, status=statuses.RUNNING)
        store.create_task(task)
        store.save_budget(task.task_id, BudgetLedger(Budget.unbounded()).as_dict(), 0)
        bind_research_contract(store, task, clock.now())

        publish_packet(
            store,
            task_id='task-p',
            port_type=PortType.EXTRACTED_TREE,
            producer_expert_id='extractor',
            work_order_id='wo-1',
            capabilities=['tree_ready'],
            summary_meta={'file_count': 42},
        )
        publish_packet(
            store,
            task_id='task-p',
            port_type=PortType.RUNTIME_ENV_STATE,
            producer_expert_id='deployment_engineer',
            work_order_id='wo-2',
            capabilities=['container_up', 'http_reachable'],
            summary_meta={'server_address': 'http://127.0.0.1:8080'},
        )

        mount_report = _ShippedMount(self.tmp).mount_report(product_id='prod-p', task_id='task-p')
        self.assertEqual(len(mount_report['experts']), 51)

        taskpack = build_lead_taskpack(
            mount_report,
            task_id='task-p',
            lead_session_id='lead-1',
            store=store,
            evidence=evidence,
        )
        lead_dir = self.tmp / 'lead_session_dir'
        lead_dir.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(KB_CONTENT_ROOT / 'experts' / 'conductor' / 'AGENTS.md', lead_dir / 'AGENTS.md')
        path = taskpack.write(lead_dir)
        prompt = path.read_text(encoding='utf-8') + required_knowledge(lead_dir, taskpack.capability.must_read)
        prompt_bytes = len(prompt.encode('utf-8'))
        taskpack_bytes = len(json.dumps(taskpack.as_dict(), ensure_ascii=False).encode('utf-8'))

        # Down from 572 KB to < 20 KiB (including conductor/AGENTS.md, and taskpack < 15 KiB)!
        self.assertLess(taskpack_bytes, 15 * 1024, f'Lead taskpack too large: {taskpack_bytes} bytes')
        self.assertLess(prompt_bytes, 20 * 1024, f'Lead prompt too large: {prompt_bytes} bytes')
        expected_roster_line = 'dispatchable_profile_ids: ' + json.dumps(
            list(DISPATCHABLE_DAG_EXPERTS), ensure_ascii=False,
        )
        self.assertIn(expected_roster_line, taskpack.inputs)

    # ------------------------------------------------------------------
    # 6. Epoch Exhaustion Loop, 3-Tier Specialist Review & Clean Layering
    # ------------------------------------------------------------------
    def test_epoch_exhaustion_loop_3tier_specialist_review_and_clean_layering(self):
        import ast
        from plumb.contracts.delivery import Delivery
        from plumb.kernel.exit_review import _review_order, settle_exit_reviews
        from plumb.kernel.gates import ACCEPTED, GateOutcome, REVIEW_REQUIRED, gate_delivery
        from plumb.modules.knowledge.scripts import gates as kb_gates
        from plumb.workflow.dag_engine import current_dag_epoch

        # 6a. Epoch Exhaustion Loop: Lead recommends stop prematurely at Epoch 1 while
        # newly harvested credentials sit on PortBus -> engine advances to Epoch 2!
        epoch_calls = {'lead': 0}

        class _EpochExecutor:
            def run(self_exec, request):
                if request.role == 'expert':
                    from plumb.kernel.port_publication import current_dag_epoch

                    self.assertEqual(current_dag_epoch(svc._store, request.task_id), 2)
                    return _report_lifecycle_reply(request, svc._store, svc._evidence, svc._ids)
                epoch_calls['lead'] += 1
                if epoch_calls['lead'] == 1:
                    # Simulate harvested credentials arriving on PortBus before premature stop
                    publish_packet(
                        svc._store,
                        task_id=request.task_id,
                        port_type=PortType.CREDENTIAL_INVENTORY,
                        producer_expert_id='cred_config_hunter',
                        work_order_id='wo-cred-seed',
                        capabilities=['auth_ready'],
                        summary_meta={'credential_count': 2},
                        epoch=1,
                    )
                    return SessionResult(
                        task_id=request.task_id,
                        output={
                            'progress_narrative': 'Premature stop at Epoch 1.',
                            'stop_recommendation': True,
                            'next_work_orders': [],
                        },
                        usage=UsageRecord(input_tokens=100, output_tokens=30, cost_usd=0.001, complete=True),
                    )
                return SessionResult(
                    task_id=request.task_id,
                    output={
                        'progress_narrative': 'Epoch 2 exhausted authenticated surface; stopping.',
                        'stop_recommendation': True,
                        'next_work_orders': [],
                    },
                    usage=UsageRecord(input_tokens=100, output_tokens=30, cost_usd=0.001, complete=True),
                )

        svc = build_service(
            db_path=self.tmp / 'epoch.db',
            evidence_root=self.tmp / 'epoch_ev',
            executor=_EpochExecutor(),
            product_id='prod-epoch',
            mount=_ShippedMount(self.tmp),
        )
        self.addCleanup(svc.shutdown_worker)

        pkg = self.tmp / 'epoch_pkg'
        pkg.mkdir()
        (pkg / 'app.py').write_text('x = 1\n', encoding='utf-8')
        st = svc.start_research(
            scope='prod-epoch',
            goal='Exhaust epochs',
            read_roots=(str(pkg),),
            artifacts=[{'path': str(pkg), 'artifact_type': 'source', 'version': '1.0'}],
            max_cycles=2,
            bootstrap=False,
        )
        tid = st['task_id']
        svc.run_research(tid)
        self.assertEqual(current_dag_epoch(svc._store, tid), 2)
        self.assertEqual(epoch_calls['lead'], 2)
        self.assertEqual(svc.status(tid)['status'], statuses.COMPLETED)

        # 6b. 3-Tier Specialist Review: 0-finding delivery fast-passes ACCEPTED;
        # triggered review routes to specialist (never self-cloning); reviewer protocol failure degrades cleanly!
        ev = EvidenceStore(self.tmp / 'rev_ev')
        ev.put('t-rev', 'obs-0', b'clean scan', kind='host_observation')
        zero_work = WorkOrder(
            'wo-sqli-0', 't-rev', 'audit sqli', ('c1',), 'vuln_sqli',
            operation='research', inputs=('obs-0',),
            expert_exit_gate={
                'id': 'gate-sqli',
                'items': ({'id': 'g1', 'assert': 'check sqli', 'check_kind': 'manual'},),
            },
        )
        zero_mat = _csv_text(STATIC_MATRIX_COLUMNS, [])
        ev.put('t-rev', 'ar-m0', zero_mat.encode('utf-8'), kind='expert_artifact')
        ev.put('t-rev', 'ar-r0', b'# Clean SQLi Audit\n', kind='expert_artifact')
        ev.put('t-rev', 'ar-c0', json.dumps({
            'schema': 'vuln-static-audit/v1',
            'traces': [], 'groups': [], 'gaps': [], 'declared_summary': {},
        }).encode('utf-8'), kind='expert_artifact')
        zero_deliv = Delivery.from_dict({
            'work_order_id': 'wo-sqli-0',
            'status': 'complete',
            'findings': [],
            'goal_coverage': [{'criterion_id': 'c1', 'verdict': 'met', 'evidence_ref': ['obs-0'], 'reason': '0 sinks'}],
            'open_items': [],
            'evidence_produced': [],
            'material_dependencies': [],
            'exit_gate_coverage': [{
                'gate_id': 'gate-sqli', 'item_id': 'g1', 'verdict': 'met',
                'reason': '0 candidates', 'evidence_refs': ['obs-0'], 'artifact_paths': [],
            }],
            'artifacts': [],
            'artifact_refs': [],
            'external_input_requests': [],
            'runtime_prerequisite_gaps': [],
        })
        zero_outcome = gate_delivery(
            zero_deliv, zero_work.acceptance, ev, 't-rev', object(),
            expected_work_order_id='wo-sqli-0', work_order=zero_work,
            artifacts=(
                {'relative_path': 'analysis_report.md', 'artifact_ref': 'ar-r0', 'evidence_refs': ['obs-0']},
                {'relative_path': 'coverage_matrix.csv', 'artifact_ref': 'ar-m0', 'evidence_refs': ['obs-0']},
                {'relative_path': 'coverage_reconciliation.json', 'artifact_ref': 'ar-c0', 'evidence_refs': ['obs-0']},
            ),
        )
        self.assertEqual(zero_outcome.disposition, ACCEPTED)

        rev_order = _review_order(
            IdSequencer(), zero_work, 's-1', 'del-1', {'goal_coverage': []}, [],
        )
        self.assertEqual(rev_order.expert_id, 'review_falsifier')
        self.assertNotEqual(rev_order.expert_id, zero_work.expert_id)

        # Unrecoverable reviewer protocol failure degrades author to COMPLETED instead of permanent block
        r_store = KernelStore(Repository(self.tmp / 'rev_deg.db'))
        r_store.create_task(Task('t-deg', 'p', 'g', 's', SIMULATION_ONLY, status=statuses.RUNNING))
        author_wo = WorkOrder(
            'wo-auth-1', 't-deg', 'audit', ('c1',), 'vuln_sqli',
            status=statuses.WAITING, waiting_for='exit_gate_review', attempts=1,
        )
        reviewer_wo = WorkOrder(
            'wo-rev-1', 't-deg', 'review', ('c1',), 'review_falsifier',
            status=statuses.BLOCKED, exit_review_for='wo-auth-1',
            exit_review_attempt=1, exit_review_delivery='del-1', attempts=3,
        )
        r_store.create_work_order(author_wo)
        r_store.create_work_order(reviewer_wo)
        r_store.append_delivery('del-1', {
            'delivery_id': 'del-1', 'work_order_id': 'wo-auth-1', 'session_id': 's-a1',
            'attempt': 1, 'disposition': REVIEW_REQUIRED, 'reason': 'pending review',
            'output': {'goal_coverage': []}, 'artifacts': [],
        })
        r_ids = IdSequencer()
        r_ids.seed('del', 1)
        settle_exit_reviews(r_store, r_ids, 't-deg', max_attempts=3, evidence=ev)
        self.assertEqual(r_store.load_work_order('wo-auth-1').record.status, statuses.COMPLETED)

        # 6c. Zero upward imports in contracts/ & persistence/, and 0 conductor AGENTS.md gate errors!
        src_plumb = Path(__file__).resolve().parents[1] / 'src' / 'plumb'
        for layer in ('contracts', 'persistence'):
            for py_path in sorted((src_plumb / layer).rglob('*.py')):
                tree = ast.parse(py_path.read_text(encoding='utf-8'), filename=str(py_path))
                for node in ast.walk(tree):
                    if isinstance(node, ast.ImportFrom) and node.module and node.module.startswith('plumb.'):
                        target_layer = node.module.split('.')[1]
                        self.assertNotIn(
                            target_layer,
                            {'kernel', 'workflow', 'service', 'api', 'cli', 'executor'},
                            f'Upward import in {py_path}:{node.lineno} -> {node.module}',
                        )

        bundle_dir = self.tmp / 'kb_bundle_check'
        bundle_dir.mkdir(exist_ok=True)
        (bundle_dir / 'bundle.json').write_text(
            json.dumps({'bundle_id': 'check', 'docs': [], 'regression_replay': 'unit'}),
            encoding='utf-8',
        )
        gate_res = kb_gates.publish_check(bundle_dir, kb_root=KB_CONTENT_ROOT)
        conductor_errs = [f for f in gate_res.failures if f.get('doc_id') == 'experts/conductor/AGENTS']
        self.assertEqual(conductor_errs, [])

    def test_session_and_budget_from_dict_ignore_legacy_sqlite_fields(self):
        from plumb.kernel.ledger import BudgetLedger

        legacy_session = {
            'session_id': 'sess-legacy-1',
            'work_order_id': '',
            'task_id': 'task-legacy',
            'role': 'lead',
            'status': statuses.SESSION_FINISHED,
            'planning_contract_version': 4,
            'delivery_contract_version': 3,
            'legacy_unused_flag': True,
        }
        restored = Session.from_dict(legacy_session)
        self.assertEqual(restored.session_id, 'sess-legacy-1')
        self.assertEqual(restored.delivery_contract_version, 3)

        legacy_budget = {
            'unlimited': True,
            'spent': {'rounds': 2, 'tokens': 100, 'wall_clock_s': 1.5, 'cost_usd': 0.01},
            'planning_contract_version': 4,
        }
        restored_budget = BudgetLedger.from_dict(legacy_budget)
        self.assertTrue(restored_budget.unlimited)
        self.assertEqual(restored_budget.spent['rounds'], 2)

    def test_require_capability_accepts_all_real_lead_and_expert_tool_specs(self):
        from plumb.contracts import SessionRequest
        from plumb.contracts.dialogue import dialogue_tool
        from plumb.contracts.host_tools import tool_specs
        from plumb.executor.lead_tools import specifications as lead_specs
        from plumb.executor.tool_profiles import require_capability
        from plumb.kernel.artifact_staging import artifact_batch_submit_spec, artifact_submit_spec

        lead_req = SessionRequest(
            'sess-lead-cap', str(self.tmp), 'plan', 'task-cap',
            role='lead', tool_profile='lead', dynamic_tools=lead_specs(),
            call_tool=lambda n, a, c: {},
        )
        lead_receipt = require_capability(lead_req, 'codex', 'gpt-5', None, 'app-server')
        self.assertEqual(lead_receipt['status'], 'verified')
        self.assertEqual(len(lead_receipt['host_tools']), 5)

        grant = {
            'node': {'host': '127.0.0.1', 'allow_setup': True},
            'services': ['fofa'],
            'environment_workflow': True,
            'documentation_search': True,
            'deployment_policy': {'version': 2},
        }
        expert_req = SessionRequest(
            'sess-exp-cap', str(self.tmp), 'audit', 'task-cap',
            role='expert', tool_profile='structured',
            dynamic_tools=(*tool_specs(grant), artifact_submit_spec(), artifact_batch_submit_spec()),
            call_tool=lambda n, a, c: {},
        )
        expert_receipt = require_capability(expert_req, 'codex', 'gpt-5', None, 'app-server')
        self.assertEqual(expert_receipt['status'], 'verified')

        dialogue_req = SessionRequest(
            'sess-dlg-cap', str(self.tmp), 'chat', 'task-cap',
            role='lead', tool_profile='dialogue', output_format='text',
            dynamic_tools=(dialogue_tool(),), call_tool=lambda n, a, c: {},
        )
        dialogue_receipt = require_capability(dialogue_req, 'codex', 'gpt-5', None, 'app-server')
        self.assertEqual(dialogue_receipt['status'], 'verified')


if __name__ == '__main__':
    unittest.main()
