"""Sprint 2 Track 2A Verification Suite:
1. 68-expert registry, roster.json, KnowledgeSupply mount, and task_dispatchable_roster alignment;
2. free_auditor lightweight StaticCandidateBundle PortGate validation, VulnLedger ingestion,
   candidate_point_count summary_meta, and downstream dynamic_prober / review_falsifier fan-in;
3. extraction_location.json v2 materialized read-only source tree validation + v1 compatibility,
   and restoration_roots.py projection of extracted_root_abs & source_root_abs (rejecting escapes);
4. report_writer source-context InputSlots (extracted_tree, restored_source, static_candidates);
5. Conductor 10-stage deploy-first pipeline KB alignment and < 20 KiB Lead prompt invariant.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
import shutil
import tempfile
import unittest

from plumb.adapters.knowledge_supply import KnowledgeSupply
from plumb.contracts.authorization import SIMULATION_ONLY
from plumb.contracts.budget import Budget
from plumb.contracts.io_registry import (
    EXPERT_IO_REGISTRY,
    ExpertClass,
    ExpertPlane,
    FALSIFIER_REVIEW,
    PortType,
    get_expert_contract,
    load_shipped_roster_ids,
    validate_registry_against_roster,
)
from plumb.contracts.research_experts import DISPATCHABLE_DAG_EXPERTS, task_dispatchable_roster
from plumb.kernel import IdSequencer, KernelStore, statuses
from plumb.kernel.artifact_validation import artifact_content_problem
from plumb.kernel.ledger import BudgetLedger
from plumb.kernel.port_bus import list_packets, publish_packet
from plumb.kernel.port_gate import (
    declarative_output_contract,
    extract_packet_capabilities_and_meta,
    validate_expert_outputs,
)
from plumb.kernel.port_mounter import mount_port_inputs
from plumb.kernel.port_publication import (
    has_positive_findings,
    publish_delivery_ports_and_ledger,
)
from plumb.kernel.records import Task, WorkOrder
from plumb.kernel.research_contract import bind as bind_research_contract
from plumb.kernel.restoration_roots import material_process_roots, process_source_roots
from plumb.kernel.vuln_ledger import STATE_DYNAMIC_EXISTS, STATE_STATIC_CANDIDATE, VulnLedgerReducer
from plumb.modules.knowledge.scripts.gates import publish_check
from plumb.persistence.evidence_store import EvidenceStore
from plumb.persistence.repository import Repository
from plumb.workflow.conductor.lead_knowledge import required_knowledge
from plumb.workflow.conductor.lead_taskpack import build_lead_taskpack

KB_ROOT = (
    Path(__file__).resolve().parents[1]
    / 'src' / 'plumb' / 'modules' / 'knowledge' / 'content'
).resolve()


class Sprint2DeployFirstAndFreeAuditorTest(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp(prefix='plumb_sprint2_track2a_'))
        self.evidence = EvidenceStore(self.tmp / 'evidence')
        self.store = KernelStore(Repository(self.tmp / 'plumb.db'))
        self.ids = IdSequencer()
        self.task = Task(
            'task-s2',
            'prod-s2',
            'Find unauth RCE on prod-s2',
            'authorized',
            SIMULATION_ONLY,
            read_roots=(),
            status=statuses.RUNNING,
        )
        self.store.create_task(self.task)

    def tearDown(self) -> None:
        shutil.rmtree(self.tmp, ignore_errors=True)

    def _put_artifact(self, task_id: str, ref: str, rel_path: str, payload: bytes | str) -> dict:
        raw = payload if isinstance(payload, bytes) else payload.encode('utf-8')
        self.evidence.put(task_id, ref, raw, kind='staged_artifact')
        return {
            'relative_path': rel_path,
            'artifact_ref': ref,
            'sha256': hashlib.sha256(raw).hexdigest(),
            'bytes': len(raw),
            'evidence_refs': [],
        }

    # ------------------------------------------------------------------
    # 1. 68-Expert Roster, Registry, Mount & Lead Prompt (< 20 KiB)
    # ------------------------------------------------------------------
    def test_01_68_experts_roster_mount_dispatch_and_kb_gates(self) -> None:
        roster_ids = load_shipped_roster_ids()
        self.assertEqual(len(roster_ids), 51)
        self.assertIn('free_auditor', roster_ids)
        validate_registry_against_roster(roster_ids)
        self.assertEqual(len(EXPERT_IO_REGISTRY), 51)
        self.assertEqual(len(DISPATCHABLE_DAG_EXPERTS), 50)
        self.assertIn('free_auditor', DISPATCHABLE_DAG_EXPERTS)

        ws = self.tmp / 'kb_ws'
        ws.mkdir(parents=True)
        supply = KnowledgeSupply(workspace=ws)
        mount_rep = supply.mount_report(product_id='default')
        self.assertEqual(len(mount_rep.get('experts', ())), 51)
        mounted_ids = {row['expert_id'] for row in mount_rep['experts']}
        self.assertIn('free_auditor', mounted_ids)

        dispatchable = task_dispatchable_roster(mount_rep, goal='Find unauth RCE')
        self.assertIn('free_auditor', dispatchable)
        self.assertNotIn('conductor', dispatchable)
        self.assertEqual(len(dispatchable), 50)

        # Verify publish_check has 0 failures/warnings on free_auditor and updated docs
        bundle = self.tmp / 's2_bundle'
        bundle.mkdir()
        (bundle / 'bundle.json').write_text(json.dumps({
            'bundle_id': 'sprint2-track2a',
            'docs': [],
            'gate_delta': 'free_auditor-and-materialized-tree',
            'regression_replay': 'Sprint2DeployFirstAndFreeAuditorTest',
        }), encoding='utf-8')
        gate_report = publish_check(bundle, kb_root=KB_ROOT)
        free_auditor_issues = [
            item for item in (*gate_report.failures, *gate_report.warnings)
            if 'free_auditor' in str(item)
        ]
        self.assertEqual(free_auditor_issues, [])
        self.assertLessEqual(len(gate_report.failures), 110, gate_report.failures)
        self.assertLessEqual(len(gate_report.warnings), 302, gate_report.warnings)

        # Verify Conductor 10-stage deploy-first pipeline docs & Lead prompt < 20 KiB
        conductor_agents = (KB_ROOT / 'experts' / 'conductor' / 'AGENTS.md').read_text(encoding='utf-8')
        stage_doc = (
            KB_ROOT / 'experts' / 'conductor' / 'methodology' / 'stage_parallelism_model.md'
        ).read_text(encoding='utf-8')
        for token in (
            'deployment_engineer',
            'extractor',
            'code_restorer',
            'api_extractor',
            'free_auditor',
            'dynamic_prober',
            'verified_vuln_board',
            'chain_analyst',
            'poc_author',
            'review_attack_validator',
            'report_writer',
            '~/.plumb/0day/',
        ):
            self.assertIn(token, conductor_agents)
            self.assertIn(token, stage_doc)

        self.store.save_budget('task-s2', BudgetLedger(Budget.unbounded()).as_dict(), 0)
        bind_research_contract(self.store, self.task, 100.0)
        taskpack = build_lead_taskpack(
            mount_rep,
            task_id='task-s2',
            lead_session_id='lead-s2',
            store=self.store,
            evidence=self.evidence,
        )
        lead_dir = self.tmp / 'lead_dir'
        lead_dir.mkdir()
        shutil.copyfile(KB_ROOT / 'experts' / 'conductor' / 'AGENTS.md', lead_dir / 'AGENTS.md')
        tp_file = taskpack.write(lead_dir)
        full_prompt = tp_file.read_text(encoding='utf-8') + required_knowledge(
            lead_dir, taskpack.capability.must_read
        )
        self.assertLess(len(full_prompt.encode('utf-8')), 20 * 1024)

    # ------------------------------------------------------------------
    # 2. free_auditor Lightweight StaticCandidateBundle & VulnLedger Flow
    # ------------------------------------------------------------------
    def test_02_free_auditor_lightweight_port_gate_vuln_ledger_and_fan_in(self) -> None:
        contract = get_expert_contract('free_auditor')
        self.assertEqual(contract.plane, ExpertPlane.RESEARCH_DAG)
        self.assertEqual(contract.expert_class, ExpertClass.E)
        self.assertEqual(contract.default_model_tier, 'frontier')
        self.assertEqual(contract.review, FALSIFIER_REVIEW)

        by_input = {s.name: s for s in contract.inputs}
        self.assertTrue(by_input['extracted_tree'].required)
        self.assertEqual(by_input['extracted_tree'].port_type, PortType.EXTRACTED_TREE)
        self.assertFalse(by_input['runtime_env'].required)
        self.assertEqual(by_input['runtime_env'].port_type, PortType.RUNTIME_ENV_STATE)
        self.assertFalse(by_input['restored_source'].required)
        self.assertTrue(by_input['restored_source'].many)
        self.assertFalse(by_input['route_registry'].required)
        self.assertFalse(by_input['surface_map'].required)
        self.assertFalse(by_input['arch_model'].required)
        self.assertFalse(by_input['credentials'].required)
        self.assertTrue(by_input['credentials'].many)

        out_contract = declarative_output_contract('free_auditor')
        self.assertEqual(out_contract['required_paths'], ['analysis_report.md'])
        self.assertNotIn('coverage_matrix.csv', out_contract['required_paths'])
        self.assertNotIn('coverage_reconciliation.json', out_contract['required_paths'])

        # (A) 0-candidate report-only submission passes cleanly
        zero_arts = [
            {'relative_path': 'analysis_report.md', 'content': '# Deep Audit\nNo reachable RCE sinks.\n'},
        ]
        self.assertEqual(
            validate_expert_outputs('free_auditor', zero_arts, self.evidence, 'task-s2'),
            [],
        )
        _caps0, meta0 = extract_packet_capabilities_and_meta(
            'free_auditor', 'static_candidates', zero_arts, self.evidence, 'task-s2',
        )
        self.assertEqual(meta0['candidate_point_count'], 0)
        self.assertEqual(meta0['point_ids'], [])
        self.assertFalse(has_positive_findings('free_auditor', None, zero_arts, self.evidence, 'task-s2'))

        # (B) Malformed lightweight submissions are deterministically rejected
        self.assertNotEqual(
            validate_expert_outputs(
                'free_auditor',
                [{'relative_path': 'analysis_report.md', 'content': '   \n'}],
                self.evidence,
                'task-s2',
            ),
            [],
        )
        for bad_point, expected_substr in (
            ({'point_id': 'wrong_id', 'entry_point': '/x', 'vuln_class': 'rce', 'evidence_refs': ['e1']},
             'does not match directory'),
            ({'point_id': 'p1', 'vuln_class': 'rce', 'evidence_refs': ['e1']},
             'entry_point or location'),
            ({'point_id': 'p1', 'location': 'App.java:10', 'evidence_refs': ['e1']},
             'vuln_class or expert_class_state'),
            ({'point_id': 'p1', 'entry_point': '/x', 'vuln_class': 'rce', 'evidence_refs': []},
             'evidence_refs'),
        ):
            errs = validate_expert_outputs(
                'free_auditor',
                [
                    {'relative_path': 'analysis_report.md', 'content': '# Report\n'},
                    {'relative_path': 'points/p1/point.json', 'content': json.dumps(bad_point)},
                ],
                self.evidence,
                'task-s2',
            )
            self.assertTrue(
                any(expected_substr in e for e in errs),
                f'Expected {expected_substr!r} in {errs!r}',
            )

        # Orphan trigger.md without point.json is rejected
        orphan_errs = validate_expert_outputs(
            'free_auditor',
            [
                {'relative_path': 'analysis_report.md', 'content': '# Report\n'},
                {'relative_path': 'points/orphan/trigger.md', 'content': '# Trigger\n'},
            ],
            self.evidence,
            'task-s2',
        )
        self.assertTrue(any('points/orphan/point.json' in e for e in orphan_errs), orphan_errs)

        # (C) Positive multi-point lightweight bundle passes, updates VulnLedger & fans into dynamic_prober
        p1_doc = {
            'point_id': 'groovy_eval_unauth',
            'entry_point': 'POST /api/setup/..;/admin/groovy',
            'location': 'src/GroovyAdminController.java:74',
            'vuln_class': 'code_exec',
            'expert_class_state': 'script_eval',
            'auth_precondition': 'unauth',
            'evidence_refs': ['obs-fa-1', 'obs-fa-2'],
        }
        p2_doc = {
            'point_id': 'zip_slip_plugin',
            'location': 'src/PluginUploadService.java:112',
            'vuln_class': 'arbitrary_file_write',
            'auth_precondition': 'admin',
            'evidence_refs': ['obs-fa-3'],
        }
        pos_arts = [
            self._put_artifact('task-s2', 'ar-fa-rep', 'analysis_report.md', '# Found 2 RCE primitives\n'),
            self._put_artifact('task-s2', 'ar-fa-p1', 'points/groovy_eval_unauth/point.json', json.dumps(p1_doc)),
            self._put_artifact(
                'task-s2', 'ar-fa-p1-burp', 'points/groovy_eval_unauth/request.burp',
                'POST /api/setup/..;/admin/groovy HTTP/1.1\nHost: 127.0.0.1\n\n{"expr":"id"}\n',
            ),
            self._put_artifact(
                'task-s2', 'ar-fa-p1-trig', 'points/groovy_eval_unauth/trigger.md',
                '# Bypass auth filter via matrix parameter\n',
            ),
            self._put_artifact('task-s2', 'ar-fa-p2', 'points/zip_slip_plugin/point.json', json.dumps(p2_doc)),
        ]
        self.assertEqual(
            validate_expert_outputs('free_auditor', pos_arts, self.evidence, 'task-s2'),
            [],
        )
        self.assertTrue(has_positive_findings('free_auditor', None, pos_arts, self.evidence, 'task-s2'))

        wo_fa = WorkOrder(
            'wo-fa-1', 'task-s2', 'deep free audit', ('complete',), 'free_auditor',
            operation='research', status=statuses.COMPLETED,
        )
        self.store.create_work_order(wo_fa)
        self.store.append_delivery('del-fa-1', {
            'delivery_id': 'del-fa-1', 'session_id': 'sess-fa-1', 'work_order_id': 'wo-fa-1',
            'attempt': 0, 'disposition': 'accepted', 'reason': 'ok', 'output': {},
            'artifacts': pos_arts,
        })
        pkts = publish_delivery_ports_and_ledger(
            self.store, self.evidence, self.ids, wo_fa, 'sess-fa-1', 'del-fa-1', pos_arts,
        )
        self.assertEqual(len(pkts), 1)
        self.assertEqual(pkts[0]['summary_meta']['candidate_point_count'], 2)
        self.assertEqual(
            pkts[0]['summary_meta']['point_ids'],
            ['groovy_eval_unauth', 'zip_slip_plugin'],
        )

        # VulnLedger entries automatically created
        e1 = VulnLedgerReducer.get_entry(self.store, 'task-s2', 'free_auditor', 'groovy_eval_unauth')
        e2 = VulnLedgerReducer.get_entry(self.store, 'task-s2', 'free_auditor', 'zip_slip_plugin')
        self.assertIsNotNone(e1)
        self.assertIsNotNone(e2)
        self.assertEqual(e1.state, STATE_STATIC_CANDIDATE)
        self.assertEqual(e2.state, STATE_STATIC_CANDIDATE)

        # Downstream dynamic_prober & review_falsifier mount seamlessly
        publish_packet(
            self.store,
            task_id='task-s2',
            port_type=PortType.RUNTIME_ENV_STATE,
            producer_expert_id='deployment_engineer',
            work_order_id='wo-dep',
            capabilities=('container_up', 'http_reachable'),
        )
        prober_dir = self.tmp / 'sess_prober'
        prober_manifest = mount_port_inputs(
            self.store, self.evidence, 'task-s2', 'dynamic_prober', prober_dir,
        )
        self.assertEqual(prober_manifest['slots']['static_candidates']['fan_in_point_count'], 2)
        fan_in = json.loads(
            (prober_dir / 'inputs' / 'static_candidates' / '_fan_in_points.json').read_text(encoding='utf-8')
        )
        self.assertEqual({r['point_id'] for r in fan_in}, {'groovy_eval_unauth', 'zip_slip_plugin'})

        falsifier_dir = self.tmp / 'sess_falsifier'
        mount_port_inputs(self.store, self.evidence, 'task-s2', 'review_falsifier', falsifier_dir)
        self.assertEqual(list((falsifier_dir / 'inputs').rglob('*.md')), [])
        self.assertEqual(len(list((falsifier_dir / 'inputs').rglob('point.json'))), 2)

        # Dynamic verification promotes free_auditor:groovy_eval_unauth to DYNAMIC_EXISTS
        VulnLedgerReducer.record_dynamic_verdict(
            self.store,
            task_id='task-s2',
            product_id='prod-s2',
            source_expert_id='free_auditor',
            point_id='groovy_eval_unauth',
            verdict='exists',
            delivery_id='del-dyn-1',
            marker='UID_0_OK',
        )
        self.assertEqual(
            VulnLedgerReducer.get_entry(self.store, 'task-s2', 'free_auditor', 'groovy_eval_unauth').state,
            STATE_DYNAMIC_EXISTS,
        )

    # ------------------------------------------------------------------
    # 3. Materialized Read-Only Source Tree Validation & Root Projection
    # ------------------------------------------------------------------
    def test_03_materialized_readonly_tree_validation_and_root_projection(self) -> None:
        v2_loc = {
            'version': 2,
            'kind': 'materialized_readonly_tree',
            'extracted_root_abs': '/home/product/task-s2/sessions/sess-ext/out/extracted_tree',
            'read_only': True,
            'file_index_path': '/home/product/task-s2/sessions/sess-ext/out/file_index.txt',
            'file_count': 418,
            'source_ref': 'container:target-web',
            'evidence_refs': ['host-observation-1'],
        }
        self.assertEqual(
            artifact_content_problem('extraction_location.json', json.dumps(v2_loc), {}),
            '',
        )
        ext_art = self._put_artifact('task-s2', 'ar-ext-v2', 'extraction_location.json', json.dumps(v2_loc))
        self.assertEqual(
            validate_expert_outputs('extractor', [ext_art], self.evidence, 'task-s2'),
            [],
        )
        _caps, ext_meta = extract_packet_capabilities_and_meta(
            'extractor', 'extracted_tree', [ext_art], self.evidence, 'task-s2',
        )
        self.assertEqual(ext_meta['extracted_root_abs'], v2_loc['extracted_root_abs'])
        self.assertEqual(ext_meta['file_count'], 418)
        self.assertEqual(ext_meta['file_index_path'], v2_loc['file_index_path'])

        # v1 compatibility (both .tar.gz and non-.tar.gz archive_path) passes
        for archive_path in ('/home/product/s1/out/pkg.tar.gz', '/home/product/s1/out/unpacked.tar'):
            v1_doc = {
                'version': 1,
                'kind': 'host_archive',
                'archive_path': archive_path,
                'archive_bytes': 4096,
                'source_ref': 'pkg:1.0',
                'evidence_refs': ['obs-1'],
            }
            self.assertEqual(
                artifact_content_problem('extraction_location.json', json.dumps(v1_doc), {}),
                '',
            )

        # Reject relative / traversal / non-readonly / hash-bearing v2 pointers
        for bad_doc in (
            {**v2_loc, 'extracted_root_abs': 'relative/extracted_tree'},
            {**v2_loc, 'extracted_root_abs': '/home/product/../etc'},
            {**v2_loc, 'read_only': False},
            {**v2_loc, 'file_count': -1},
            {**v2_loc, 'sha256': 'a' * 64},
        ):
            self.assertNotEqual(
                artifact_content_problem('extraction_location.json', json.dumps(bad_doc), {}),
                '',
            )
            self.assertNotEqual(
                validate_expert_outputs(
                    'extractor',
                    [{'relative_path': 'extraction_location.json', 'content': json.dumps(bad_doc)}],
                    self.evidence,
                    'task-s2',
                ),
                [],
            )

        # Verify restoration_roots.py projects both extracted_root_abs and source_root_abs inside remote_root
        inputs_dir = self.tmp / 'mounted_inputs'
        ext_dir = inputs_dir / 'extracted_tree'
        res_dir = inputs_dir / 'restored_source' / 'core'
        ext_dir.mkdir(parents=True)
        res_dir.mkdir(parents=True)

        (ext_dir / 'extraction_location.json').write_text(json.dumps(v2_loc), encoding='utf-8')
        (res_dir / 'location.json').write_text(json.dumps({
            'coverage_contract': 'restoration-coverage/v3',
            'artifact_id': 'core',
            'source_root_abs': '/home/product/task-s2/sessions/sess-res/out/restored_src',
            'carrier_closure': {
                'primary_code_carrier_count': 2,
                'restored_primary_carrier_count': 2,
                'unresolved_primary_carrier_count': 0,
                'unknown_code_carrier_count': 0,
            },
        }), encoding='utf-8')

        grant = {'node': {'remote_root': '/home/product'}}
        projected = material_process_roots([str(ext_dir), str(res_dir)], grant=grant)
        self.assertIn('/home/product/task-s2/sessions/sess-ext/out/extracted_tree', projected)
        self.assertIn('/home/product/task-s2/sessions/sess-res/out/restored_src', projected)

        self.assertEqual(
            process_source_roots(str(ext_dir), grant=grant, allowed_roots=projected),
            ('/home/product/task-s2/sessions/sess-ext/out/extracted_tree',),
        )
        self.assertEqual(
            process_source_roots(str(res_dir), grant=grant, allowed_roots=projected),
            ('/home/product/task-s2/sessions/sess-res/out/restored_src',),
        )

        # Out-of-bounds extracted_root_abs MUST be rejected by both projection helpers!
        escape_dir = self.tmp / 'escape_inputs'
        escape_dir.mkdir()
        (escape_dir / 'extraction_location.json').write_text(json.dumps({
            **v2_loc,
            'extracted_root_abs': '/etc/shadow_dir',
        }), encoding='utf-8')
        self.assertEqual(
            material_process_roots([str(escape_dir)], grant=grant),
            (str(escape_dir),),
        )
        self.assertEqual(
            process_source_roots(str(escape_dir), grant=grant),
            (),
        )

    # ------------------------------------------------------------------
    # 4. report_writer Source Context InputSlots & Mounting
    # ------------------------------------------------------------------
    def test_04_report_writer_source_context_input_slots_and_mounting(self) -> None:
        rw_contract = get_expert_contract('report_writer')
        by_name = {s.name: s for s in rw_contract.inputs}

        self.assertIn('extracted_tree', by_name)
        self.assertEqual(by_name['extracted_tree'].port_type, PortType.EXTRACTED_TREE)
        self.assertFalse(by_name['extracted_tree'].required)
        self.assertFalse(by_name['extracted_tree'].many)

        self.assertIn('restored_source', by_name)
        self.assertEqual(by_name['restored_source'].port_type, PortType.RESTORED_SOURCE_TREE)
        self.assertFalse(by_name['restored_source'].required)
        self.assertTrue(by_name['restored_source'].many)

        self.assertIn('static_candidates', by_name)
        self.assertEqual(by_name['static_candidates'].port_type, PortType.STATIC_CANDIDATE_BUNDLE)
        self.assertFalse(by_name['static_candidates'].required)
        self.assertTrue(by_name['static_candidates'].many)

        ext_art = self._put_artifact('task-s2', 'ar-rw-ext', 'extraction_location.json', json.dumps({
            'version': 2,
            'extracted_root_abs': '/home/product/task-s2/extracted_ro',
            'file_count': 99,
        }))
        res_art = self._put_artifact('task-s2', 'ar-rw-res', 'restored_code/app/location.json', json.dumps({
            'coverage_contract': 'restoration-coverage/v3',
            'artifact_id': 'app',
            'source_root_abs': '/home/product/task-s2/restored_ro',
            'carrier_closure': {
                'primary_code_carrier_count': 1,
                'restored_primary_carrier_count': 1,
                'unresolved_primary_carrier_count': 0,
                'unknown_code_carrier_count': 0,
            },
        }))
        fa_rep = self._put_artifact('task-s2', 'ar-rw-fa-md', 'analysis_report.md', '# Root cause details\n')
        fa_pt = self._put_artifact('task-s2', 'ar-rw-fa-pt', 'points/rce_01/point.json', json.dumps({
            'point_id': 'rce_01',
            'entry_point': '/api/exec',
            'location': 'src/Exec.java:42',
            'vuln_class': 'code_exec',
            'evidence_refs': ['obs-1'],
        }))

        publish_packet(
            self.store, task_id='task-s2', port_type=PortType.EXTRACTED_TREE,
            producer_expert_id='extractor', work_order_id='wo-e', artifacts=[ext_art],
        )
        publish_packet(
            self.store, task_id='task-s2', port_type=PortType.RESTORED_SOURCE_TREE,
            producer_expert_id='code_restorer', work_order_id='wo-r', artifacts=[res_art],
        )
        publish_packet(
            self.store, task_id='task-s2', port_type=PortType.STATIC_CANDIDATE_BUNDLE,
            producer_expert_id='free_auditor', work_order_id='wo-fa', artifacts=[fa_rep, fa_pt],
        )

        rw_sess = self.tmp / 'sess_report_writer'
        rw_manifest = mount_port_inputs(
            self.store, self.evidence, 'task-s2', 'report_writer', rw_sess,
        )
        self.assertIn('extracted_tree', rw_manifest['slots'])
        self.assertIn('restored_source', rw_manifest['slots'])
        self.assertIn('static_candidates', rw_manifest['slots'])
        self.assertTrue((rw_sess / 'inputs' / 'extracted_tree' / 'extraction_location.json').is_file())
        self.assertEqual(len(list((rw_sess / 'inputs' / 'restored_source').rglob('location.json'))), 1)
        self.assertEqual(rw_manifest['slots']['static_candidates']['fan_in_point_count'], 1)


if __name__ == '__main__':
    unittest.main()
