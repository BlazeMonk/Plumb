"""Comprehensive tests for Wave 2A Typed Port Blackboard, 67-Expert I/O Registry,
WorkspaceMounter, PortGate, VulnLedgerReducer, v2 Registry Withdrawal, and RCE Findings Closure.
"""

from __future__ import annotations

import ast
import csv
import hashlib
import io
import json
from pathlib import Path
import shutil
import tempfile
import unittest

from plumb.contracts.io_registry import (
    CHAIN_INDEX_COLUMNS,
    EXPERT_IO_REGISTRY,
    NETWORK_INTERFACES_COLUMNS,
    PLANE_GOVERNANCE_RETRO,
    PLANE_ORCHESTRATOR,
    PLANE_PLATFORM_OPS,
    PLANE_RESEARCH_DAG,
    PortType,
    REVIEW_MACHINE_ONLY,
    STATIC_MATRIX_COLUMNS,
    experts_in_planes,
    get_expert_contract,
    load_shipped_roster_ids,
    validate_registry_against_roster,
)
from plumb.kernel import statuses
from plumb.kernel.port_bus import (
    PACKET_ACCEPTED,
    PACKET_STALE,
    PACKET_SUPERSEDED,
    build_planner_view,
    list_packets,
    publish_packet,
    resolve_inputs_for_expert,
)
from plumb.kernel.port_gate import (
    declarative_output_contract,
    extract_packet_capabilities_and_meta,
    validate_expert_outputs,
)
from plumb.kernel.port_mounter import mount_port_inputs
from plumb.kernel.product_final_output import publish_final_product_outputs
from plumb.kernel.product_findings import publish_product_findings
from plumb.kernel.records import Session, Task, WorkOrder
from plumb.kernel.session_workspace import prepare_session_workspace, sync_product_notes
from plumb.kernel.store import KernelStore
from plumb.kernel.validated_vulnerability_registry import (
    build_validated_vulnerability_registry,
)
from plumb.kernel.vuln_ledger import (
    STATE_DYNAMIC_EXISTS,
    STATE_INDEPENDENTLY_CONFIRMED,
    STATE_REFUTED,
    STATE_STATIC_CANDIDATE,
    STATE_WITHDRAWN,
    VulnLedgerReducer,
)
from plumb.persistence.evidence_store import EvidenceStore
from plumb.persistence.repository import Repository


def _csv_bytes(columns, rows) -> bytes:
    buf = io.StringIO(newline='')
    writer = csv.DictWriter(buf, fieldnames=columns, lineterminator='\n')
    writer.writeheader()
    writer.writerows(rows)
    return buf.getvalue().encode('utf-8')


class TypedPortWiringTest(unittest.TestCase):
    def setUp(self):
        self.tmp_dir = Path(tempfile.mkdtemp(prefix='plumb_typed_port_test_'))
        self.evidence = EvidenceStore(self.tmp_dir / 'evidence')
        self.store = KernelStore(Repository(self.tmp_dir / 'plumb.db'))
        self.task = Task(
            'task-1',
            'product-x',
            'audit product-x',
            'authorized',
            'simulation',
            read_roots=(),
            status=statuses.RUNNING,
        )
        self.store.create_task(self.task)

    def tearDown(self):
        shutil.rmtree(self.tmp_dir, ignore_errors=True)

    def _put_artifact(self, task_id: str, ref: str, rel_path: str, payload: bytes | str) -> dict:
        raw = payload if isinstance(payload, bytes) else payload.encode('utf-8')
        self.evidence.put(task_id, ref, raw, kind='staged_artifact')
        return {
            'relative_path': rel_path,
            'artifact_ref': ref,
            'sha256': hashlib.sha256(raw).hexdigest(),
            'bytes': len(raw),
        }

    # ------------------------------------------------------------------
    # 1. 67-Expert Registry & Clean Layering Invariants
    # ------------------------------------------------------------------
    def test_all_67_shipped_experts_registered_with_clean_planes_and_review_policies(self):
        roster_ids = load_shipped_roster_ids()
        self.assertEqual(len(roster_ids), 51)
        validate_registry_against_roster(roster_ids)
        self.assertEqual(len(EXPERT_IO_REGISTRY), 51)

        self.assertEqual(len(experts_in_planes([PLANE_ORCHESTRATOR])), 1)
        self.assertEqual(len(experts_in_planes([PLANE_RESEARCH_DAG])), 48)
        self.assertEqual(len(experts_in_planes([PLANE_PLATFORM_OPS])), 2)
        self.assertEqual(len(experts_in_planes([PLANE_GOVERNANCE_RETRO])), 0)

        for expert_id, contract in EXPERT_IO_REGISTRY.items():
            if contract.review.tier != REVIEW_MACHINE_ONLY:
                reviewer_id = contract.review.reviewer_expert_id
                self.assertIn(reviewer_id, EXPERT_IO_REGISTRY)
                self.assertNotEqual(reviewer_id, expert_id)
                # Zero recursive review: reviewers themselves terminate at machine_only L0 gate
                self.assertEqual(
                    EXPERT_IO_REGISTRY[reviewer_id].review.tier,
                    REVIEW_MACHINE_ONLY,
                    f'Reviewer {reviewer_id} for {expert_id} must not recursively trigger review',
                )

    def test_contracts_and_kernel_modules_have_zero_workflow_or_service_imports(self):
        src_root = Path(__file__).resolve().parents[1] / 'src' / 'plumb'
        owned_modules = (
            src_root / 'contracts' / 'io_registry.py',
            src_root / 'kernel' / 'port_bus.py',
            src_root / 'kernel' / 'port_mounter.py',
            src_root / 'kernel' / 'port_gate.py',
            src_root / 'kernel' / 'vuln_ledger.py',
            src_root / 'kernel' / 'product_findings.py',
            src_root / 'kernel' / 'validated_vulnerability_registry.py',
            src_root / 'kernel' / 'session_workspace.py',
        )
        for mod_path in owned_modules:
            tree = ast.parse(mod_path.read_text(encoding='utf-8'), filename=str(mod_path))
            for node in ast.walk(tree):
                if isinstance(node, ast.Import):
                    for alias in node.names:
                        self.assertFalse(
                            alias.name.startswith(('plumb.workflow', 'plumb.service')),
                            f'{mod_path.name} imports forbidden layer {alias.name}',
                        )
                elif isinstance(node, ast.ImportFrom) and node.module:
                    self.assertFalse(
                        node.module.startswith(('plumb.workflow', 'plumb.service')),
                        f'{mod_path.name} imports from forbidden layer {node.module}',
                    )

    # ------------------------------------------------------------------
    # 2. Capability-Tagged Readiness, Supersession & <12 KiB Planner View
    # ------------------------------------------------------------------
    def test_partial_runtime_capabilities_unblock_unauth_while_holding_auth_experts(self):
        deploy_doc = json.dumps({
            'status': 'running',
            'target_ref': 'http://127.0.0.1:8080',
            'container_up': True,
            'http_reachable': True,
            'auth_ready': False,
        })
        env_art = self._put_artifact('task-1', 'ar-env-1', 'deployment_result.json', deploy_doc)
        caps, _meta = extract_packet_capabilities_and_meta(
            'deployment_engineer', 'runtime_env', [env_art], self.evidence, 'task-1',
        )
        self.assertEqual(caps, ('container_up', 'http_reachable'))

        pkt1 = publish_packet(
            self.store,
            task_id='task-1',
            port_type=PortType.RUNTIME_ENV_STATE,
            producer_expert_id='deployment_engineer',
            work_order_id='wo-deploy-1',
            artifacts=[env_art],
            capabilities=caps,
        )
        # surface_mapper requires only RuntimeEnvState[http_reachable]
        bound_surface, missing_surface = resolve_inputs_for_expert(
            self.store, 'task-1', 'surface_mapper',
        )
        self.assertEqual(missing_surface, [])
        self.assertIn('runtime_env', bound_surface)

        # Publish RouteRegistry + ValidatedVulnRegistry + AttackChainSet so auth_rce_expert only lacks auth_ready
        publish_packet(
            self.store,
            task_id='task-1',
            port_type=PortType.ROUTE_REGISTRY,
            producer_expert_id='api_extractor',
            work_order_id='wo-api',
            summary_meta={'interface_count': 12},
        )
        publish_packet(
            self.store,
            task_id='task-1',
            port_type=PortType.VALIDATED_VULN_REGISTRY,
            producer_expert_id='dynamic_prober',
            work_order_id='wo-dyn',
        )
        publish_packet(
            self.store,
            task_id='task-1',
            port_type=PortType.ATTACK_CHAIN_SET,
            producer_expert_id='chain_analyst',
            work_order_id='wo-chain-seed',
            summary_meta={'chain_count': 1},
        )
        _bound_auth, missing_auth = resolve_inputs_for_expert(
            self.store, 'task-1', 'auth_rce_expert',
        )
        self.assertEqual(len(missing_auth), 1)
        self.assertIn('auth_ready', missing_auth[0])

        # Unauthenticated identity harvester discovers admin session -> emits auth_ready
        publish_packet(
            self.store,
            task_id='task-1',
            port_type=PortType.HARVESTED_IDENTITY_SET,
            producer_expert_id='unauth_identity_harvester',
            work_order_id='wo-harvest',
            capabilities=('auth_ready',),
        )
        bound_auth_after, missing_auth_after = resolve_inputs_for_expert(
            self.store, 'task-1', 'auth_rce_expert',
        )
        self.assertEqual(missing_auth_after, [])
        self.assertIn('auth_ready', bound_auth_after['runtime_env'][0]['capabilities'])

        # Singleton port supersession: second RuntimeEnvState supersedes pkt1
        pkt2 = publish_packet(
            self.store,
            task_id='task-1',
            port_type=PortType.RUNTIME_ENV_STATE,
            producer_expert_id='deployment_engineer',
            work_order_id='wo-deploy-2',
            capabilities=('container_up', 'http_reachable', 'auth_ready'),
        )
        self.assertEqual(pkt2['generation'], 2)
        all_env = list_packets(
            self.store, 'task-1', port_type=PortType.RUNTIME_ENV_STATE, include_inactive=True,
        )
        by_id = {p.packet_id: p for p in all_env}
        self.assertEqual(by_id[pkt1['packet_id']].status, PACKET_SUPERSEDED)
        self.assertEqual(by_id[pkt1['packet_id']].superseded_by, pkt2['packet_id'])
        self.assertEqual(by_id[pkt2['packet_id']].status, PACKET_ACCEPTED)

        planner_view = build_planner_view(self.store, 'task-1')
        encoded = json.dumps(planner_view, ensure_ascii=False).encode('utf-8')
        self.assertLessEqual(len(encoded), 12288)
        ready_ids = {row['id'] for row in planner_view['experts'] if row.get('ok')}
        self.assertIn('auth_rce_expert', ready_ids)

    # ------------------------------------------------------------------
    # 3. Multi-vuln_* Fan-In Synthesis & B-Class Blind Specialist Isolation
    # ------------------------------------------------------------------
    def test_multi_vuln_fan_in_synthesizes_qualified_point_ids_and_blind_reviewer_strips_md(self):
        producers = (
            ('vuln_route_bypass', 'p1', 'prefix_confusion'),
            ('vuln_sqli', 'p1', 'sql_string'),
            ('vuln_deserialization', 'deser_9', 'unsafe_readobject'),
        )
        for idx, (expert_id, point_id, cls_state) in enumerate(producers, 1):
            point_doc = json.dumps({
                'point_id': point_id,
                'expert_class_state': cls_state,
                'auth_precondition': 'unauth',
                'entry_point': f'/api/v{idx}',
            })
            matrix_bytes = _csv_bytes(STATIC_MATRIX_COLUMNS, [{
                'coverage_id': f'cov-{idx}',
                'baseline_key': f'k-{idx}',
                'baseline_identifier': f'POST /api/v{idx}',
                'sub_item_id': '',
                'row_locator': f'Handler{idx}.java:42',
                'group_id': 'g1',
                'analysis_state': 'complete',
                'result': 'candidate',
                'trace_ref': 't1',
                'class_state': cls_state,
                'class_reason': 'direct taint flow',
                'evidence_refs': '["ev-1"]',
                'point_ids': json.dumps([point_id]),
                'gap_ids': '[]',
                'unresolved_reason': '',
                'makeup_owner': '',
                'next_step': 'dynamic_prober',
            }])
            arts = [
                self._put_artifact('task-1', f'ar-rep-{idx}', 'analysis_report.md', f'# Persuasive prose {idx}\n'),
                self._put_artifact('task-1', f'ar-mat-{idx}', 'coverage_matrix.csv', matrix_bytes),
                self._put_artifact('task-1', f'ar-rec-{idx}', 'reconciliation.json', '{"groups":[],"traces":[],"gaps":[]}'),
                self._put_artifact('task-1', f'ar-pt-{idx}', f'points/{point_id}/point.json', point_doc),
                self._put_artifact('task-1', f'ar-ptmd-{idx}', f'points/{point_id}/notes.md', '# Bias narrative\n'),
            ]
            publish_packet(
                self.store,
                task_id='task-1',
                port_type=PortType.STATIC_CANDIDATE_BUNDLE,
                producer_expert_id=expert_id,
                work_order_id=f'wo-{expert_id}',
                artifacts=arts,
                summary_meta={'candidate_count': 1, 'point_ids': [point_id]},
            )
        publish_packet(
            self.store,
            task_id='task-1',
            port_type=PortType.RUNTIME_ENV_STATE,
            producer_expert_id='deployment_engineer',
            work_order_id='wo-env',
            capabilities=('container_up', 'http_reachable'),
            artifacts=[self._put_artifact('task-1', 'ar-env', 'deployment_result.json', '{"http_reachable":true}')],
        )

        # Mount for dynamic_prober: receives all 3 bundles + synthesized fan-in index
        prober_session = self.tmp_dir / 'sess_prober'
        manifest = mount_port_inputs(self.store, self.evidence, 'task-1', 'dynamic_prober', prober_session)
        slot_info = manifest['slots']['static_candidates']
        self.assertEqual(slot_info['fan_in_point_count'], 3)

        fan_in_points = json.loads(
            (prober_session / 'inputs' / 'static_candidates' / '_fan_in_points.json').read_text(encoding='utf-8')
        )
        qualified_ids = [row['qualified_point_id'] for row in fan_in_points]
        self.assertEqual(len(set(qualified_ids)), 3)
        # Even though vuln_route_bypass and vuln_sqli both named their local point 'p1',
        # qualified_point_id keeps them 100% distinct!
        self.assertTrue(any(q.startswith('vuln_route_bypass:pkt-') and q.endswith(':p1') for q in qualified_ids))
        self.assertTrue(any(q.startswith('vuln_sqli:pkt-') and q.endswith(':p1') for q in qualified_ids))
        self.assertTrue(any(q.startswith('vuln_deserialization:pkt-') and q.endswith(':deser_9') for q in qualified_ids))

        # Mount for B-class blind specialist review_falsifier: zero .md files mounted!
        falsifier_session = self.tmp_dir / 'sess_falsifier'
        blind_manifest = mount_port_inputs(
            self.store, self.evidence, 'task-1', 'review_falsifier', falsifier_session,
        )
        self.assertTrue(blind_manifest['blind_input_isolation'])
        mounted_md = list((falsifier_session / 'inputs').rglob('*.md'))
        self.assertEqual(mounted_md, [])
        mounted_json = list((falsifier_session / 'inputs').rglob('point.json'))
        self.assertEqual(len(mounted_json), 3)

        # Mount for review_oracle: explicit include_globs allows handoff.md while excluding extra prose
        publish_packet(
            self.store,
            task_id='task-1',
            port_type=PortType.ORACLE_QUESTION_HANDOFF,
            producer_expert_id='conductor',
            work_order_id='wo-oracle-q',
            artifacts=[
                self._put_artifact('task-1', 'ar-q-md', 'handoff.md', '# Bounded technical question\n'),
                self._put_artifact('task-1', 'ar-q-csv', 'question_index.csv', 'question_id\nq1\n'),
                self._put_artifact('task-1', 'ar-q-leak', 'prior_conclusion.md', '# Spoiler\n'),
            ],
        )
        oracle_session = self.tmp_dir / 'sess_oracle'
        mount_port_inputs(self.store, self.evidence, 'task-1', 'review_oracle', oracle_session)
        self.assertTrue((oracle_session / 'inputs' / 'oracle_handoff' / 'handoff.md').is_file())
        self.assertTrue((oracle_session / 'inputs' / 'oracle_handoff' / 'question_index.csv').is_file())
        self.assertFalse((oracle_session / 'inputs' / 'oracle_handoff' / 'prior_conclusion.md').exists())

    # ------------------------------------------------------------------
    # 4. Session Workspace Symlinks & SharedProductNotes Sync
    # ------------------------------------------------------------------
    def test_session_workspace_symlinks_and_shared_product_notes_dedup_sync(self):
        profile_dir = self.tmp_dir / 'mounted_profile'
        profile_dir.mkdir()
        (profile_dir / 'AGENTS.md').write_text('# Expert\n', encoding='utf-8')
        (profile_dir / 'MANIFEST.json').write_text('{}\n', encoding='utf-8')
        notes_dir = self.tmp_dir / 'shared_notes'
        notes_dir.mkdir()
        pitfalls = notes_dir / 'pitfalls.md'
        constraints = notes_dir / 'constraints.md'
        pitfalls.write_text('- Known pitfall A\n', encoding='utf-8')
        constraints.write_text('- Read-only /opt/app\n', encoding='utf-8')

        entry = {
            'path': str(profile_dir),
            'product_notes': {'pitfalls': str(pitfalls), 'constraints': str(constraints)},
        }
        ws1 = prepare_session_workspace(
            entry, root=self.tmp_dir / 'sessions', product_id='prod-1', task_id='task-1', session_id='s1',
        )
        self.assertTrue((ws1 / 'out').is_symlink())
        self.assertEqual((ws1 / 'out').resolve(), (ws1 / 'out-s1').resolve())
        self.assertTrue((ws1 / 'work').is_symlink())
        self.assertEqual((ws1 / 'work').resolve(), (ws1 / 'work-s1').resolve())
        self.assertTrue((ws1 / 'inputs').is_dir())

        (ws1 / 'product_pitfalls.md').write_text(
            '- Known pitfall A\n- Spring gateway strips X-Forwarded-Prefix\n', encoding='utf-8',
        )
        added_1 = sync_product_notes(entry, ws1)
        self.assertEqual(added_1, {'pitfalls': 1, 'constraints': 0})
        # Calling sync again with identical lines adds zero duplicates
        added_2 = sync_product_notes(entry, ws1)
        self.assertEqual(added_2, {'pitfalls': 0, 'constraints': 0})
        lines = [ln for ln in pitfalls.read_text(encoding='utf-8').splitlines() if ln.strip()]
        self.assertEqual(lines, ['- Known pitfall A', '- Spring gateway strips X-Forwarded-Prefix'])

    # ------------------------------------------------------------------
    # 5. PortGate Declarative Contracts, Empty Denominators & Checker Scripts
    # ------------------------------------------------------------------
    def test_port_gate_validates_schemas_empty_denominators_and_pinned_checker_scripts(self):
        chain_contract = declarative_output_contract('chain_analyst')
        self.assertEqual(chain_contract['required_paths'], ['chain_index.csv', 'attack_chain_report.md'])
        self.assertEqual(chain_contract['csv_headers']['chain_index.csv'], list(CHAIN_INDEX_COLUMNS))

        # 0-chain delivery passes cleanly when allow_empty_denominator=True
        empty_chain_arts = [
            {'relative_path': 'attack_chain_report.md', 'content': '# No complete chains found\n'},
            {'relative_path': 'chain_index.csv', 'bytes_data': _csv_bytes(CHAIN_INDEX_COLUMNS, [])},
        ]
        self.assertEqual(
            validate_expert_outputs('chain_analyst', empty_chain_arts, self.evidence, 'task-1'),
            [],
        )

        # Bad CSV header is caught deterministically
        bad_chain_arts = [
            {'relative_path': 'attack_chain_report.md', 'content': '# Chains\n'},
            {'relative_path': 'chain_index.csv', 'content': 'wrong_col_1,wrong_col_2\na,b\n'},
        ]
        errs = validate_expert_outputs('chain_analyst', bad_chain_arts, self.evidence, 'task-1')
        self.assertEqual(len(errs), 1)
        self.assertIn('header mismatch', errs[0])

        # dynamic_prober accepts non-legacy source_expert_id (e.g. vuln_sqli, auth_auditor, binary_triage)
        dyn_v2_ok = json.dumps({
            'schema': 'dynamic-verifier/v2',
            'target_ref': 'http://127.0.0.1:8080',
            'environment_fingerprint': {'container': 'lab-1'},
            'message': 'reproduced 2 vulnerabilities across web and binary experts',
            'verified_vulnerabilities': [
                {
                    'source_expert_id': 'vuln_sqli',
                    'point_id': 'sqli_order_by',
                    'marker': 'ERR_SYNTAX_MARKER',
                    'evidence_refs': ['obs-1'],
                    'summary': 'Order-by injection reproduced.',
                },
                {
                    'source_expert_id': 'auth_auditor',
                    'point_id': 'jwt_alg_none',
                    'marker': 'ADMIN_200_MARKER',
                    'evidence_refs': ['obs-2'],
                    'summary': 'Unsigned JWT accepted on /admin.',
                },
            ],
        })
        self.assertEqual(
            validate_expert_outputs(
                'dynamic_prober',
                [{'relative_path': 'dynamic_verification_result.json', 'content': dyn_v2_ok}],
                self.evidence,
                'task-1',
            ),
            [],
        )

        # vuln_sqli static_audit_check.py catches invalid class_state
        bad_sqli_matrix = _csv_bytes(STATIC_MATRIX_COLUMNS, [{
            'coverage_id': 'c1', 'baseline_key': 'k1', 'baseline_identifier': 'GET /u',
            'sub_item_id': '', 'row_locator': 'U.java:10', 'group_id': 'g1',
            'analysis_state': 'complete', 'result': 'candidate', 'trace_ref': 't1',
            'class_state': 'NOT_A_VALID_SQLI_STATE', 'class_reason': 'bad',
            'evidence_refs': '["ev-1"]', 'point_ids': '["p1"]', 'gap_ids': '[]',
            'unresolved_reason': '', 'makeup_owner': '', 'next_step': 'dynamic_prober',
        }])
        # vuln_sqli FileRule catches missing json_required_keys on coverage_reconciliation.json
        missing_json_key_errs = validate_expert_outputs(
            'vuln_sqli',
            [
                {'relative_path': 'analysis_report.md', 'content': '# SQLi Audit\n'},
                {'relative_path': 'coverage_matrix.csv', 'bytes_data': bad_sqli_matrix},
                {'relative_path': 'coverage_reconciliation.json', 'content': '{"groups":[]}'},
                {'relative_path': 'points/p1/point.json', 'content': '{"point_id":"p1","expert_class_state":"sql_string"}'},
            ],
            self.evidence,
            'task-1',
        )
        self.assertTrue(any('missing required keys' in e for e in missing_json_key_errs), missing_json_key_errs)

        # vuln_sqli static_audit_check.py catches invalid class_state once JSON keys pass
        sqli_errs = validate_expert_outputs(
            'vuln_sqli',
            [
                {'relative_path': 'analysis_report.md', 'content': '# SQLi Audit\n'},
                {'relative_path': 'coverage_matrix.csv', 'bytes_data': bad_sqli_matrix},
                {'relative_path': 'coverage_reconciliation.json', 'content': json.dumps({
                    'schema': 'vuln-static-audit/v1',
                    'declared_summary': {},
                    'groups': [], 'traces': [], 'gaps': [],
                })},
                {'relative_path': 'points/p1/point.json', 'content': json.dumps({
                    'point_id': 'p1',
                    'expert_class_state': 'NOT_A_VALID_SQLI_STATE',
                    'entry_or_sink': 'U.java:10',
                })},
            ],
            self.evidence,
            'task-1',
        )
        self.assertTrue(any('expert.class_state_domain' in e for e in sqli_errs), sqli_errs)

        # api_extractor route_registry_check.py rejects invalid schema / unreconciled rows
        api_errs = validate_expert_outputs(
            'api_extractor',
            [
                {'relative_path': 'analysis_report.md', 'content': '# Routes\n'},
                {'relative_path': 'network_interfaces.csv', 'bytes_data': _csv_bytes(NETWORK_INTERFACES_COLUMNS, [])},
                {'relative_path': 'route_source_candidates.json', 'content': json.dumps({
                    'schema': 'api-route-source-inventory/v1',
                    'input_snapshot_ref': 'snap-1',
                    'adapter_versions': {'java': '1.0'},
                    'scanned_files': [], 'scan_gaps': [], 'candidates': [], 'dispositions': [],
                })},
                {'relative_path': 'route_registry_check.json', 'content': '{"ok":true}'},
                {'relative_path': 'route_registry.json', 'content': json.dumps({
                    'schema': 'wrong-schema/v0',
                    'runtimes': [], 'route_sources': [], 'interfaces': [],
                    'unresolved_nodes': [], 'release': {}, 'summary': {},
                })},
            ],
            self.evidence,
            'task-1',
        )
        self.assertTrue(any('registry.schema' in e for e in api_errs), api_errs)

        # poc_author syntax check rejects broken Python PoC
        poc_errs = validate_expert_outputs(
            'poc_author',
            [
                {'relative_path': 'analysis_report.md', 'content': '# PoC\n'},
                {'relative_path': 'poc_index.csv', 'content': 'poc_id,chain_id\np1,c1\n'},
                {'relative_path': 'poc/unauth_rce/c1/poc.py', 'content': 'def broken(:\n    pass\n'},
            ],
            self.evidence,
            'task-1',
        )
        self.assertEqual(len(poc_errs), 1)
        self.assertIn('syntax error', poc_errs[0])

    # ------------------------------------------------------------------
    # 6. VulnLedgerReducer + v2 Registry Withdrawal + Staleness Cascade
    # ------------------------------------------------------------------
    def test_vuln_ledger_and_v2_registry_withdrawal_cascade_staleness_downstream(self):
        # 1) Static candidates recorded
        VulnLedgerReducer.record_static_candidates(
            self.store,
            task_id='task-1',
            product_id='product-x',
            source_expert_id='vuln_sqli',
            point_ids=['sqli_1'],
            delivery_id='del-static-1',
        )
        VulnLedgerReducer.record_static_candidates(
            self.store,
            task_id='task-1',
            product_id='product-x',
            source_expert_id='vuln_code_exec',
            point_ids=['rce_1'],
            delivery_id='del-static-2',
        )
        self.assertEqual(
            VulnLedgerReducer.get_entry(self.store, 'task-1', 'vuln_sqli', 'sqli_1').state,
            STATE_STATIC_CANDIDATE,
        )

        # 2) Accepted dynamic_prober v2 delivery verifies both points
        wo_dyn = WorkOrder(
            'wo-dyn', 'task-1', 'verify points', ('complete',), 'dynamic_prober',
            operation='research', status=statuses.COMPLETED,
        )
        self.store.create_work_order(wo_dyn)
        v2_pos = json.dumps({
            'schema': 'dynamic-verifier/v2',
            'target_ref': 'http://127.0.0.1:8080',
            'environment_fingerprint': {'container': 'lab-x'},
            'message': 'reproduced both',
            'verified_vulnerabilities': [
                {
                    'source_expert_id': 'vuln_sqli',
                    'point_id': 'sqli_1',
                    'marker': 'SQLI_M',
                    'evidence_refs': ['obs-1'],
                    'summary': 'sqli confirmed',
                },
                {
                    'source_expert_id': 'vuln_code_exec',
                    'point_id': 'rce_1',
                    'marker': 'RCE_M',
                    'evidence_refs': ['obs-2'],
                    'summary': 'rce confirmed',
                },
            ],
        })
        art_pos = self._put_artifact('task-1', 'ar-v2-pos', 'dynamic_verification_result.json', v2_pos)
        self.store.append_delivery('del-10', {
            'delivery_id': 'del-10', 'session_id': 's-10', 'work_order_id': 'wo-dyn',
            'attempt': 0, 'disposition': 'accepted', 'reason': 'ok', 'output': {},
            'artifacts': [art_pos],
        })
        VulnLedgerReducer.ingest_delivery(
            self.store, self.evidence,
            task_id='task-1', product_id='product-x',
            expert_id='dynamic_prober', delivery_id='del-10', artifacts=[art_pos],
        )
        self.assertEqual(
            VulnLedgerReducer.get_entry(self.store, 'task-1', 'vuln_sqli', 'sqli_1').state,
            STATE_DYNAMIC_EXISTS,
        )

        # Downstream chain packet references vuln_sqli:sqli_1, and PoC packet references chain-sqli
        pkt_chain = publish_packet(
            self.store,
            task_id='task-1',
            port_type=PortType.ATTACK_CHAIN_SET,
            producer_expert_id='chain_analyst',
            work_order_id='wo-chain-sqli',
            summary_meta={
                'chain_count': 1,
                'chain_ids': ['chain-sqli'],
                'referenced_points': ['vuln_sqli:sqli_1'],
            },
        )
        pkt_poc = publish_packet(
            self.store,
            task_id='task-1',
            port_type=PortType.VERIFIED_EXPLOIT_SET,
            producer_expert_id='poc_author',
            work_order_id='wo-poc-sqli',
            summary_meta={'poc_count': 1, 'chain_ids': ['chain-sqli']},
        )

        # 3) Later dynamic_prober v2 re-test refutes sqli_1 via tested_points while keeping rce_1,
        # and review_attack_validator independently confirms rce_1!
        v2_retest = json.dumps({
            'schema': 'dynamic-verifier/v2',
            'target_ref': 'http://127.0.0.1:8080',
            'environment_fingerprint': {'container': 'lab-x'},
            'message': 'no dynamically reproduced audited vulnerability',
            'verified_vulnerabilities': [],
            'tested_points': [
                {'source_expert_id': 'vuln_sqli', 'point_id': 'sqli_1', 'verdict': 'not_reproduced'},
            ],
        })
        art_retest = self._put_artifact('task-1', 'ar-v2-retest', 'dynamic_verification_result.json', v2_retest)
        self.store.append_delivery('del-11', {
            'delivery_id': 'del-11', 'session_id': 's-11', 'work_order_id': 'wo-dyn',
            'attempt': 0, 'disposition': 'accepted', 'reason': 'ok', 'output': {},
            'artifacts': [art_retest],
        })
        ingest_res = VulnLedgerReducer.ingest_delivery(
            self.store, self.evidence,
            task_id='task-1', product_id='product-x',
            expert_id='dynamic_prober', delivery_id='del-11', artifacts=[art_retest],
        )
        # Both AttackChainSet and transitive VerifiedExploitSet packets are marked stale!
        self.assertEqual(
            set(ingest_res['stale_packet_ids']),
            {pkt_chain['packet_id'], pkt_poc['packet_id']},
        )
        self.assertEqual(
            VulnLedgerReducer.get_entry(self.store, 'task-1', 'vuln_sqli', 'sqli_1').state,
            STATE_WITHDRAWN,
        )

        # Specialist review_attack_validator confirms rce_1
        wo_val = WorkOrder(
            'wo-val', 'task-1', 'replay rce_1', ('complete',), 'review_attack_validator',
            operation='research', status=statuses.COMPLETED,
        )
        self.store.create_work_order(wo_val)
        val_csv = _csv_bytes(
            ('result_id', 'target_ref', 'lab_instance_ref', 'point_id', 'trigger_result',
             'replay_count', 'evidence_ref', 'control_ref', 'runlog_ref', 'status', 'followup', 'notes'),
            [{
                'result_id': 'rv-1', 'target_ref': 'http://127.0.0.1:8080', 'lab_instance_ref': 'lab-x',
                'point_id': 'vuln_code_exec:rce_1', 'trigger_result': 'yes_on_target',
                'replay_count': '3', 'evidence_ref': 'obs-val-1', 'control_ref': 'ctrl-1',
                'runlog_ref': 'replays/vuln_code_exec/rce_1/runlog.json',
                'status': 'achieved', 'followup': '', 'notes': 'clean replay passed',
            }],
        )
        art_val = self._put_artifact('task-1', 'ar-val-csv', 'trigger_verdicts.csv', val_csv)
        self.store.append_delivery('del-12', {
            'delivery_id': 'del-12', 'session_id': 's-12', 'work_order_id': 'wo-val',
            'attempt': 0, 'disposition': 'accepted', 'reason': 'ok', 'output': {},
            'artifacts': [art_val],
        })
        VulnLedgerReducer.ingest_delivery(
            self.store, self.evidence,
            task_id='task-1', product_id='product-x',
            expert_id='review_attack_validator', delivery_id='del-12', artifacts=[art_val],
        )
        self.assertEqual(
            VulnLedgerReducer.get_entry(self.store, 'task-1', 'vuln_code_exec', 'rce_1').state,
            STATE_INDEPENDENTLY_CONFIRMED,
        )

        reg_rows = build_validated_vulnerability_registry(
            self.store, self.evidence, product_id='product-x',
        )
        by_point = {r['point_id']: r for r in reg_rows}
        self.assertEqual(by_point['sqli_1']['row_state'], 'withdrawn')
        self.assertEqual(by_point['sqli_1']['withdrawn_by'], 'del-11')
        self.assertEqual(by_point['rce_1']['row_state'], 'active')
        self.assertEqual(by_point['rce_1']['validation_level'], 'independently_confirmed')

    # ------------------------------------------------------------------
    # 7. Top-Level chain_analyst Closure & Stale Chain Publication Block
    # ------------------------------------------------------------------
    def test_product_findings_publishes_top_level_chain_and_blocks_stale_withdrawn_chains(self):
        # Top-level chain_analyst delivery (NO families/rce/... files!)
        chain_csv = _csv_bytes(CHAIN_INDEX_COLUMNS, [{
            'chain_id': 'chain-rce-1',
            'family_id': 'rce',
            'secondary_families': '',
            'auth_mode': 'unauth_rce',
            'chain_status': 'complete',
            'entry_point': '/unauth/exec',
            'prerequisites': 'none',
            'materials_collected': '[]',
            'material_usages': '[]',
            'final_effect': 'remote_code_execution',
            'owner_experts': 'vuln_code_exec',
            'step_scripts': '[]',
            'evidence_refs': '["vuln_code_exec:rce_1"]',
            'runtime_binding_refs': '[]',
            'missing_capability': '',
            'missing_reason': '',
            'notes': 'uses vuln_code_exec:rce_1',
        }])
        chain_arts = [
            self._put_artifact('task-1', 'ar-top-chain-idx', 'chain_index.csv', chain_csv),
            self._put_artifact('task-1', 'ar-top-chain-rep', 'attack_chain_report.md', '# Top-level RCE Chain\n'),
        ]
        self.store.create_work_order(WorkOrder(
            'wo-chain', 'task-1', 'compose chains', ('complete',), 'chain_analyst',
            operation='research', status=statuses.COMPLETED,
        ))
        self.store.append_delivery('del-21', {
            'delivery_id': 'del-21', 'work_order_id': 'wo-chain', 'task_id': 'task-1',
            'session_id': 's-chain', 'attempt': 0, 'disposition': 'accepted',
            'reason': 'ok', 'output': {}, 'artifacts': chain_arts,
        })
        publish_packet(
            self.store,
            task_id='task-1',
            port_type=PortType.ATTACK_CHAIN_SET,
            producer_expert_id='chain_analyst',
            work_order_id='wo-chain',
            delivery_id='del-21',
            artifacts=chain_arts,
            summary_meta={
                'chain_count': 1,
                'chain_ids': ['chain-rce-1'],
                'referenced_points': ['vuln_code_exec:rce_1'],
            },
        )

        # poc_author consumes via PortBus (inputs=() on WorkOrder!)
        poc_script = b'import sys\nprint("RCE_OK")\n'
        poc_sha = hashlib.sha256(poc_script).hexdigest()
        replays = []
        for run_idx in range(1, 4):
            rec_ref = f'ar-srv-rec-{run_idx}'
            self.evidence.put('task-1', rec_ref, json.dumps({
                'run_id': f'run-{run_idx}',
                'chain_id': 'chain-rce-1',
                'poc_sha256': poc_sha,
                'success': True,
                'environment_fingerprint': 'lab-prod-x',
                'command_output': f'uid=0(root) run={run_idx}',
            }).encode('utf-8'), kind='observation')
            replays.append({
                'run_id': f'run-{run_idx}',
                'chain_id': 'chain-rce-1',
                'poc_sha256': poc_sha,
                'success': True,
                'environment_fingerprint': 'lab-prod-x',
                'server_evidence_ref': rec_ref,
            })
        poc_idx = _csv_bytes(
            ('poc_id', 'auth_mode', 'chain_id', 'status', 'stability_result', 'script_path', 'script_sha256'),
            [{
                'poc_id': 'poc-rce-1',
                'auth_mode': 'unauth_rce',
                'chain_id': 'chain-rce-1',
                'status': 'stable_artifact',
                'stability_result': '3_of_3',
                'script_path': 'poc/unauth_rce/chain-rce-1/poc.py',
                'script_sha256': poc_sha,
            }],
        )
        poc_ev = json.dumps({
            'poc_id': 'poc-rce-1',
            'chain_id': 'chain-rce-1',
            'auth_mode': 'unauth_rce',
            'poc_sha256': poc_sha,
            'stability_result': '3_of_3',
            'successful_replays': replays,
        }).encode('utf-8')
        poc_arts = [
            self._put_artifact('task-1', 'ar-poc-idx', 'poc_index.csv', poc_idx),
            self._put_artifact('task-1', 'ar-poc-md', 'analysis_report.md', '# PoC summary\n'),
            self._put_artifact('task-1', 'ar-poc-py', 'poc/unauth_rce/chain-rce-1/poc.py', poc_script),
            self._put_artifact('task-1', 'ar-poc-repro', 'poc/unauth_rce/chain-rce-1/repro.md', '# Repro\n'),
            self._put_artifact('task-1', 'ar-poc-ev', 'poc/unauth_rce/chain-rce-1/evidence.json', poc_ev),
        ]
        self.store.create_work_order(WorkOrder(
            'wo-poc', 'task-1', 'author poc', ('complete',), 'poc_author',
            operation='research', status=statuses.COMPLETED, depends_on=('wo-chain',),
        ))
        self.store.append_delivery('del-22', {
            'delivery_id': 'del-22', 'work_order_id': 'wo-poc', 'task_id': 'task-1',
            'session_id': 's-poc', 'attempt': 0, 'disposition': 'accepted',
            'reason': 'ok', 'output': {}, 'artifacts': poc_arts,
        })
        publish_packet(
            self.store,
            task_id='task-1',
            port_type=PortType.VERIFIED_EXPLOIT_SET,
            producer_expert_id='poc_author',
            work_order_id='wo-poc',
            delivery_id='del-22',
            artifacts=poc_arts,
            summary_meta={'poc_count': 1, 'chain_ids': ['chain-rce-1']},
        )

        # report_writer depends on BOTH ('wo-chain', 'wo-poc')!
        rep_json = json.dumps({
            'target': {'product_id': 'product-x'},
            'findings': [{
                'poc_id': 'poc-rce-1',
                'chain_id': 'chain-rce-1',
                'auth_mode': 'unauth_rce',
                'report_path': 'reports/unauth_rce/chain-rce-1/poc-rce-1/analysis_report.md',
            }],
        })
        rep_arts = [
            self._put_artifact('task-1', 'ar-rep-main', 'analysis_report.md', '# Product Report\n'),
            self._put_artifact('task-1', 'ar-rep-json', 'report.json', rep_json),
            self._put_artifact(
                'task-1',
                'ar-rep-finding',
                'reports/unauth_rce/chain-rce-1/poc-rce-1/analysis_report.md',
                '# Final Unauth RCE Advisory\n',
            ),
        ]
        self.store.create_work_order(WorkOrder(
            'wo-report', 'task-1', 'write report', ('complete',), 'report_writer',
            operation='research', status=statuses.COMPLETED,
            depends_on=('wo-chain', 'wo-poc'),
        ))
        self.store.append_delivery('del-23', {
            'delivery_id': 'del-23', 'work_order_id': 'wo-report', 'task_id': 'task-1',
            'session_id': 's-report', 'attempt': 0, 'disposition': 'accepted',
            'reason': 'ok', 'output': {}, 'artifacts': rep_arts,
        })

        published = publish_product_findings(store=self.store, evidence=self.evidence, task_id='task-1')
        self.assertEqual(published['finding_count'], 1, published)
        pkg_dir = Path(published['findings'][0]['directory_path'])
        for expected_name in (
            'poc.py', 'repro.md', 'evidence.json', 'analysis_report.md',
            'chain.json', 'manifest.json', 'final_analysis_report.md', 'report.json',
        ):
            self.assertTrue((pkg_dir / expected_name).is_file(), expected_name)
        synthesized_chain = json.loads((pkg_dir / 'chain.json').read_text(encoding='utf-8'))
        self.assertEqual(synthesized_chain['chain_id'], 'chain-rce-1')

        self.store.append_event('evt-ver-1', {
            'task_id': 'task-1', 'kind': 'artifact_import', 'simulation': True,
            'artifacts': ({'version': '2026.1.0'},),
        })
        final_out = publish_final_product_outputs(
            store=self.store, task_id='task-1', output_root=self.tmp_dir / 'public-out',
        )
        self.assertEqual(final_out['finding_count'], 1)

        # Now simulate Review Falsifier refuting vuln_code_exec:rce_1 BEFORE publication on task-2
        self.store.create_task(Task(
            'task-2', 'product-x', 'refuted run', 'authorized', 'simulation',
            read_roots=(), status=statuses.COMPLETED,
        ))
        for ref, rel, body in (
            ('ar2-c-idx', 'chain_index.csv', chain_csv),
            ('ar2-c-rep', 'attack_chain_report.md', b'# Chain\n'),
            ('ar2-p-idx', 'poc_index.csv', poc_idx),
            ('ar2-p-py', 'poc/unauth_rce/chain-rce-1/poc.py', poc_script),
            ('ar2-p-rep', 'poc/unauth_rce/chain-rce-1/repro.md', b'# Repro\n'),
            ('ar2-p-ev', 'poc/unauth_rce/chain-rce-1/evidence.json', poc_ev),
            ('ar2-r-main', 'analysis_report.md', b'# Report\n'),
            ('ar2-r-json', 'report.json', rep_json.encode('utf-8')),
            ('ar2-r-find', 'reports/unauth_rce/chain-rce-1/poc-rce-1/analysis_report.md', b'# Final\n'),
        ):
            self._put_artifact('task-2', ref, rel, body)
        for run_idx in range(1, 4):
            self.evidence.put(
                'task-2', f'ar-srv-rec-{run_idx}',
                self.evidence.read_bytes('task-1', f'ar-srv-rec-{run_idx}'),
                kind='observation',
            )

        c2_arts = [
            {'relative_path': 'chain_index.csv', 'artifact_ref': 'ar2-c-idx'},
            {'relative_path': 'attack_chain_report.md', 'artifact_ref': 'ar2-c-rep'},
        ]
        p2_arts = [
            {'relative_path': 'poc_index.csv', 'artifact_ref': 'ar2-p-idx'},
            {'relative_path': 'poc/unauth_rce/chain-rce-1/poc.py', 'artifact_ref': 'ar2-p-py'},
            {'relative_path': 'poc/unauth_rce/chain-rce-1/repro.md', 'artifact_ref': 'ar2-p-rep'},
            {'relative_path': 'poc/unauth_rce/chain-rce-1/evidence.json', 'artifact_ref': 'ar2-p-ev'},
        ]
        r2_arts = [
            {'relative_path': 'analysis_report.md', 'artifact_ref': 'ar2-r-main'},
            {'relative_path': 'report.json', 'artifact_ref': 'ar2-r-json'},
            {'relative_path': 'reports/unauth_rce/chain-rce-1/poc-rce-1/analysis_report.md', 'artifact_ref': 'ar2-r-find'},
        ]
        self.store.create_work_order(WorkOrder(
            'wo2-chain', 'task-2', 'chain', ('complete',), 'chain_analyst',
            operation='research', status=statuses.COMPLETED,
        ))
        self.store.append_delivery('del-31', {
            'delivery_id': 'del-31', 'work_order_id': 'wo2-chain', 'task_id': 'task-2',
            'session_id': 's2-c', 'attempt': 0, 'disposition': 'accepted', 'reason': 'ok',
            'output': {}, 'artifacts': c2_arts,
        })
        publish_packet(
            self.store, task_id='task-2', port_type=PortType.ATTACK_CHAIN_SET,
            producer_expert_id='chain_analyst', work_order_id='wo2-chain',
            artifacts=c2_arts, summary_meta={'chain_ids': ['chain-rce-1'], 'referenced_points': ['vuln_code_exec:rce_1']},
        )
        self.store.create_work_order(WorkOrder(
            'wo2-poc', 'task-2', 'poc', ('complete',), 'poc_author',
            operation='research', status=statuses.COMPLETED, depends_on=('wo2-chain',),
        ))
        self.store.append_delivery('del-32', {
            'delivery_id': 'del-32', 'work_order_id': 'wo2-poc', 'task_id': 'task-2',
            'session_id': 's2-p', 'attempt': 0, 'disposition': 'accepted', 'reason': 'ok',
            'output': {}, 'artifacts': p2_arts,
        })
        publish_packet(
            self.store, task_id='task-2', port_type=PortType.VERIFIED_EXPLOIT_SET,
            producer_expert_id='poc_author', work_order_id='wo2-poc',
            artifacts=p2_arts, summary_meta={'chain_ids': ['chain-rce-1']},
        )
        self.store.create_work_order(WorkOrder(
            'wo2-report', 'task-2', 'report', ('complete',), 'report_writer',
            operation='research', status=statuses.COMPLETED, depends_on=('wo2-chain', 'wo2-poc'),
        ))
        self.store.append_delivery('del-33', {
            'delivery_id': 'del-33', 'work_order_id': 'wo2-report', 'task_id': 'task-2',
            'session_id': 's2-r', 'attempt': 0, 'disposition': 'accepted', 'reason': 'ok',
            'output': {}, 'artifacts': r2_arts,
        })

        # review_falsifier refutes vuln_code_exec:rce_1 -> marks chain & PoC packets stale!
        entry_refuted, stales_2 = VulnLedgerReducer.record_specialist_review(
            self.store,
            task_id='task-2',
            product_id='product-x',
            reviewer_expert_id='review_falsifier',
            source_expert_id='vuln_code_exec',
            point_id='rce_1',
            verdict='refuted',
            delivery_id='del2-falsifier',
        )
        self.assertEqual(entry_refuted.state, STATE_REFUTED)
        self.assertEqual(len(stales_2), 2)

        blocked_pub = publish_product_findings(
            store=self.store, evidence=self.evidence, task_id='task-2',
        )
        self.assertEqual(blocked_pub['finding_count'], 0)
        self.assertEqual(len(blocked_pub['unpublished_rows']), 1)
        self.assertIn('withdrawn', blocked_pub['unpublished_rows'][0]['reason'])


if __name__ == '__main__':
    unittest.main()
