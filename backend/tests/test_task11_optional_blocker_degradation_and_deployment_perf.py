"""Synthetic end-to-end regression suite for Task-11 blocking root causes and deployment speedups."""

from __future__ import annotations

import json
import sys
import tempfile
import time
from pathlib import Path
from types import SimpleNamespace
from unittest import TestCase, mock

from report_closure_test_support import seed_exact_report_review, seed_report_author

from plumb.adapters import lab_runner, lab_ssh
from plumb.contracts.delivery import Delivery
from plumb.contracts.deployment_policy import is_deployment_execution_work
from plumb.contracts.executor import CapabilityRequest, FeatureSet, SessionRequest
from plumb.contracts.host_tools import capability_brief
from plumb.contracts.io_registry import PortType
from plumb.contracts.lab_verify import probe_capabilities, readiness_help
from plumb.contracts.plan import ProposedWorkOrder
from plumb.contracts.prerequisite import COLLECTION as PREREQ_COLLECTION, preparation_tool_availability
from plumb.executor.app_server import AppServerPolicy
from plumb.executor.native_goal_runtime import NativeGoalRuntime
from plumb.kernel import statuses
from plumb.kernel.admission import demand_write_needed, record_demand
from plumb.kernel.external_input import (
    SCOPE_CONTROLLER_CONFIG_OPTIONAL,
    SCOPE_EXTERNAL_HUMAN_INPUT,
    SCOPE_MIXED_HARD_EXTERNAL_INPUT,
    classify_external_input_scope,
    pending_requests,
    recheck_context,
    record_request,
    work_external_input_scope,
)
from plumb.kernel.format_recovery import _deployment_business_author
from plumb.kernel.gates import GateOutcome, PARTIAL
from plumb.kernel.ids import IdSequencer
from plumb.kernel.lab_admission import needs_node
from plumb.kernel.port_bus import build_planner_view, publish_packet, resolve_inputs_for_expert
from plumb.kernel.port_gate import extract_packet_capabilities_and_meta
from plumb.kernel.port_mounter import mount_port_inputs
from plumb.kernel.records import Session, Task, WorkOrder
from plumb.kernel.session_context import _port_manifest_context
from plumb.kernel.session_prompt import _deployment_business_directive
from plumb.kernel.session_requests import EXPERT_ROLE_BUDGET_DEFAULTS
from plumb.kernel.store import KernelStore, Stored
from plumb.kernel.work_replacement import rebind_consumers, replacement_problem, replacement_work
from plumb.persistence.evidence_store import EvidenceStore
from plumb.persistence.repository import Repository
from plumb.service.lab_effects import RUNTIME_OBSERVATION, SHARED_OR_UNKNOWN, effect_for_operation
from plumb.service.prerequisite_inline import schedule_inline_recovery
from plumb.service.prerequisites import PrerequisiteService
from plumb.workflow.conductor.goal import build_convergence_audit, no_action
from plumb.workflow.conductor.impact import freeze_turn, record_claim_basis, work_basis
from plumb.workflow.conductor.impact_tools import _check_submission
from plumb.workflow.conductor.loop import ConductorLoop, PlanRoundResult
from plumb.workflow.dag_engine import (
    _build_dag_report,
    _maybe_materialize_constrained_report,
    register_dag_research,
)


class _FakeNativeGoalTransport:
    def __init__(self):
        self.sent_calls = []
        self.written = []
        self.raw = []

    def publish(self, event):
        self.raw.append(event)

    def write(self, message):
        self.written.append(message)

    def call(self, method, params, wait=None):
        self.sent_calls.append((method, params, wait))
        if method == 'turn/start':
            return {'turn': {'id': f'turn-fin-{len(self.sent_calls)}'}}
        return {}


class Task11BlockingAndDeploymentPerfTest(TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.repo = Repository(self.root / 'store.db')
        self.store = KernelStore(self.repo)
        self.evidence = EvidenceStore(self.root / 'evidence')
        self.ids = IdSequencer()

    def tearDown(self):
        self.temp.cleanup()

    def _seed_task11_baseline(self, task_id: str = 'task-11', *, goal_criteria=('Verify target attack surface',), with_external_input: bool = True):
        wo_dep_id = f'{task_id}-wo-dep'
        wo_ext_id = f'{task_id}-wo-ext'
        wo_cr_id = f'{task_id}-wo-cr'
        prereq_id = f'{task_id}-prereq-64'
        obs_id = f'{task_id}-obs-prereq64'
        del_id = self.ids.mint('del')
        task = Task(
            task_id, 'prod-11', 'Find and verify security issues on target app',
            'authorized', 'simulation_only', status=statuses.RUNNING,
            goal_criteria=goal_criteria,
        )
        self.store.create_task(task)
        self.repo.save('task_capabilities', task_id, {
            'task_id': task_id,
            'node': {'node_id': 'lab', 'host': '10.0.0.10', 'port': 22},
            'configured_preparation_tools': [],
        }, 0)
        self.repo.save('lab_authorizations', task_id, {
            'task_id': task_id,
            'node': {'node_id': 'lab', 'host': '10.0.0.10', 'port': 22},
        }, 0)
        # Deployment accepted (del-112)
        wo_dep = WorkOrder(wo_dep_id, task_id, 'Deploy target', ('ready',), 'deployment_engineer',
                           status=statuses.COMPLETED, research_stage='lab:environment:deployment')
        self.store.create_work_order(wo_dep)
        publish_packet(
            self.store, task_id=task_id, port_type=PortType.RUNTIME_ENV_STATE,
            producer_expert_id='deployment_engineer', work_order_id=wo_dep_id,
            delivery_id=f'{task_id}-del-112', session_id=f'{task_id}-sess-dep-2', artifacts=[],
            capabilities=('http_reachable', 'auth_ready'),
            summary_meta={'server_address': 'http://127.0.0.1:8080/'},
        )
        # Extraction accepted (del-113)
        wo_ext = WorkOrder(wo_ext_id, task_id, 'Extract code', ('extracted',), 'extractor',
                           status=statuses.COMPLETED, research_stage='dag:auto_extract')
        self.store.create_work_order(wo_ext)
        ext_bytes = json.dumps({
            'extracted_root_abs': '/home/product/app/extracted',
            'file_count': 420,
            'extension_counts': {'.jar': 35, '.xml': 18, '.jsp': 12},
            'detected_stacks': ['java', 'jar'],
            'source_ref': 'container:app',
            'evidence_refs': ['obs-ext-1'],
        }).encode('utf-8')
        self.evidence.put(task_id, f'{task_id}-art-ext-113', ext_bytes, kind='artifact')
        publish_packet(
            self.store, task_id=task_id, port_type=PortType.EXTRACTED_TREE,
            producer_expert_id='extractor', work_order_id=wo_ext_id,
            delivery_id=f'{task_id}-del-113', session_id=f'{task_id}-sess-ext-1',
            artifacts=[{'relative_path': 'extraction_location.json', 'artifact_ref': f'{task_id}-art-ext-113', 'bytes': len(ext_bytes)}],
            summary_meta={'detected_stacks': ['java', 'jar'], 'extracted_root_abs': '/home/product/app/extracted'},
        )
        # code_restorer hits prereq-64 (capability_missing / controller_config / optional)
        wo_cr = WorkOrder(wo_cr_id, task_id, 'Restore JVM bytecode', ('Deliver restored source.',),
                          'code_restorer', status=statuses.WAITING, waiting_for='external_input',
                          wait_reason='等待外部输入：缺少管理员配置的 CFR 0.152',
                          research_stage='lab:static', attempts=1)
        self.store.create_work_order(wo_cr)
        self.repo.save(PREREQ_COLLECTION, prereq_id, {
            'request_id': prereq_id,
            'task_id': task_id,
            'consumer_work_order_id': wo_cr_id,
            'producer_work_order_id': '',
            'shared_operation_id': f'{task_id}-lab-prereq64',
            'action_kind': 'cfr_batch',
            'status': 'blocked',
            'blocker_code': 'capability_missing',
            'blocker_scope': 'controller_config',
            'repairable_by_expert': False,
            'optional_for_degraded_progress': True,
            'resume_condition': '管理员在 preparation_tools.cfr 配置受信任且已安装的固定版本 0.152 后显式重建请求。',
            'result_refs': [obs_id],
            'operation_ids': [],
        }, 0)
        self.repo.save('host_tool_calls', f'{task_id}-call-prereq-64', {
            'call_id': f'{task_id}-call-prereq-64',
            'task_id': task_id,
            'name': 'plumb_prerequisite_request',
            'status': 'finished',
            'result': {'request_id': prereq_id, 'host_observation_id': obs_id, 'status': 'blocked'},
        }, 0)
        # del-114 partial with saved unaccepted partial artifact + external_input_requested
        self.evidence.put(task_id, f'{task_id}-art-partial-114', b'{"partial": true}', kind='artifact')
        self.store.append_delivery(del_id, {
            'delivery_id': del_id,
            'task_id': task_id,
            'work_order_id': wo_cr_id,
            'session_id': f'{task_id}-sess-cr-1',
            'attempt': 1,
            'disposition': 'partial',
            'reason': '等待外部输入：缺少管理员配置的 CFR 0.152',
            'artifacts': [{'relative_path': 'restored_code/app/location.json', 'artifact_ref': f'{task_id}-art-partial-114'}],
            'output': {'status': 'partial', 'open_items': ['CFR 0.152 unconfigured on controller']},
        })
        ext_reqs = ({
            'criterion_ids': ['Deliver restored source.'],
            'exit_gate_item_ids': [],
            'reason': '宿主控制面未配置 CFR 0.152',
            'required_input': '管理员在 preparation_tools.cfr 配置 0.152',
            'evidence_refs': [obs_id],
        },)
        if with_external_input:
            record_request(
                self.store, self.ids, wo_cr, f'{task_id}-sess-cr-1', del_id,
                GateOutcome(PARTIAL, '等待外部输入：缺少管理员配置的 CFR 0.152', external_input_requests=ext_reqs),
            )
        return wo_dep, wo_ext, wo_cr

    # ------------------------------------------------------------------
    # 1. Upfront capability projection & PrerequisiteService._reply
    # ------------------------------------------------------------------
    def test_01_upfront_capability_projection_and_optional_controller_reply(self):
        avail_empty = preparation_tool_availability([])
        self.assertEqual(avail_empty['cfr']['status'], 'unavailable_controller_config')
        self.assertEqual(avail_empty['cfr_batch']['blocker_scope'], 'controller_config')
        self.assertTrue(avail_empty['ilspy']['optional_for_degraded_progress'])
        self.assertFalse(avail_empty['cfr']['repairable_by_expert'])

        avail_cfr = preparation_tool_availability(['cfr'])
        self.assertEqual(avail_cfr['cfr']['status'], 'available')
        self.assertEqual(avail_cfr['cfr_batch']['status'], 'available')
        self.assertEqual(avail_cfr['ilspy']['status'], 'unavailable_controller_config')

        self._seed_task11_baseline('task-cap')
        brief = '\n'.join(capability_brief(self.store, 'task-cap'))
        self.assertIn('preparation_tool_availability', brief)
        self.assertIn('unavailable_controller_config', brief)
        self.assertIn('Do NOT dispatch env_doctor', brief)

        opt_reply = PrerequisiteService._reply({
            'request_id': 'prereq-64', 'status': 'blocked', 'action_kind': 'cfr_batch',
            'blocker_code': 'capability_missing', 'blocker_scope': 'controller_config',
            'repairable_by_expert': False, 'optional_for_degraded_progress': True,
            'execution_mode': 'host', 'operation_ids': [], 'producer_work_order_id': '',
            'result_refs': [],
        })
        self.assertEqual(opt_reply['next_action'], 'fallback_or_degraded_handoff')
        self.assertEqual(opt_reply['blocker_responsibility'], 'controller_config')
        self.assertIn('parallel_restore.py', opt_reply['guidance'])

        hard_reply = PrerequisiteService._reply({
            'request_id': 'prereq-99', 'status': 'blocked', 'action_kind': 'archive_extract',
            'blocker_code': 'archive_corrupt', 'execution_mode': 'host',
            'operation_ids': [], 'producer_work_order_id': '', 'result_refs': [],
        })
        self.assertEqual(hard_reply['next_action'], 'report_dependency')

    # ------------------------------------------------------------------
    # 2. Scope separation & fail-closed mixed wait guard
    # ------------------------------------------------------------------
    def test_02_external_input_scope_separation_and_mixed_wait_fail_closed(self):
        self._seed_task11_baseline('task-scope')
        pure_scope = work_external_input_scope(self.store, 'task-scope', 'task-scope-wo-cr')
        self.assertEqual(pure_scope['dependency_scope'], SCOPE_CONTROLLER_CONFIG_OPTIONAL)
        self.assertEqual(pure_scope['linked_prerequisite_ids'], ['task-scope-prereq-64'])
        # Wait is preserved honestly — NEVER silently cleared!
        self.assertEqual(self.store.load_work_order('task-scope-wo-cr').record.status, statuses.WAITING)
        self.assertIn('task-scope-wo-cr', pending_requests(self.store, 'task-scope'))

        # Mixed wait (1 optional controller_config ref + 1 genuine credential observation) MUST fail closed!
        mixed_scope = classify_external_input_scope(self.store, 'task-scope', [
            {'evidence_refs': ['task-scope-obs-prereq64'], 'reason': 'missing cfr'},
            {'evidence_refs': ['host-obs-admin-cred-401'], 'reason': 'missing admin password'},
        ], work_order_id='task-scope-wo-cr')
        self.assertEqual(mixed_scope['dependency_scope'], SCOPE_MIXED_HARD_EXTERNAL_INPUT)
        self.assertFalse(mixed_scope['optional_controller_config_only'])

        human_scope = classify_external_input_scope(self.store, 'task-scope', [
            {'evidence_refs': ['host-obs-admin-cred-401'], 'reason': 'missing admin password'},
        ], work_order_id='task-scope-wo-cr')
        self.assertEqual(human_scope['dependency_scope'], SCOPE_EXTERNAL_HUMAN_INPUT)
        self.assertFalse(human_scope['optional_controller_config_only'])

    # ------------------------------------------------------------------
    # 3. PortBus degradation, code_restorer exclusion, session_context & port_gate honesty
    # ------------------------------------------------------------------
    def test_03_port_bus_degrades_optional_waiting_restorer_and_port_gate_honesty(self):
        self._seed_task11_baseline('task-11')
        # Downstream experts unlock onto EXTRACTED_TREE even though wo-cr is WAITING(external_input)!
        bound, missing = resolve_inputs_for_expert(self.store, 'task-11', 'api_extractor')
        self.assertEqual(missing, [])
        self.assertIn('extracted_tree', bound)

        view = build_planner_view(self.store, 'task-11')
        self.assertEqual(view['spine_next'], ['api_extractor'])
        self.assertNotIn('code_restorer', view['ready_experts'])
        self.assertTrue(any(g['type'] == 'code_restoration_degraded' for g in view['coverage_gaps']))
        cr_row = next(r for r in view['experts'] if r['id'] == 'code_restorer')
        self.assertFalse(cr_row['ok'])
        self.assertTrue(cr_row.get('degraded'))

        # PortMounter mounts degraded_optional_slots AND _port_manifest_context projects it!
        sess_dir = self.root / 'sess-api'
        sess_dir.mkdir()
        manifest = mount_port_inputs(self.store, self.evidence, 'task-11', 'api_extractor', sess_dir)
        self.assertIn('restored_source', manifest.get('degraded_optional_slots', {}))
        prompt_ctx = _port_manifest_context(sess_dir)
        self.assertIn('Degraded optional Port slots', prompt_ctx)
        self.assertIn('restored_source', prompt_ctx)

        # Mixed external wait MUST NOT trigger PortBus degradation!
        self._seed_task11_baseline('task-mixed')
        wo_cr_mixed = self.store.load_work_order('task-mixed-wo-cr').record
        record_request(
            self.store, self.ids, wo_cr_mixed, 'sess-cr-2', 'del-mixed',
            GateOutcome(PARTIAL, 'mixed wait', external_input_requests=(
                {'criterion_ids': ['Deliver restored source.'], 'exit_gate_item_ids': [],
                 'reason': 'cfr + cred', 'required_input': 'cfr + target key',
                 'evidence_refs': ['task-mixed-obs-prereq64', 'host-obs-missing-key']},
            )),
        )
        _bm, missing_mixed = resolve_inputs_for_expert(self.store, 'task-mixed', 'api_extractor')
        self.assertTrue(any('restored_source_required' in m for m in missing_mixed))

        # port_gate honesty: 0 restored primary carriers (javap only) MUST NOT emit source_readable!
        javap_only_loc = {
            'coverage_contract': 'restoration-coverage/v3',
            'artifact_id': 'app',
            'source_root_abs': '/home/product/restored/src',
            'carrier_closure': {
                'primary_code_carrier_count': 5,
                'restored_primary_carrier_count': 0,
                'unresolved_primary_carrier_count': 5,
                'unknown_code_carrier_count': 0,
                'disassembled_carrier_count': 3,
            },
        }
        caps_zero, meta_zero = extract_packet_capabilities_and_meta(
            'code_restorer', 'restored_source',
            [{'relative_path': 'restored_code/app/location.json', 'content': json.dumps(javap_only_loc)}],
            self.evidence, 'task-11',
        )
        self.assertNotIn('source_readable', caps_zero)
        self.assertIn('disassembly_available', caps_zero)
        self.assertEqual(meta_zero.get('restoration_completeness'), 'none')
        self.assertTrue(meta_zero.get('degraded'))

        partial_loc = {
            **javap_only_loc,
            'carrier_closure': {
                'primary_code_carrier_count': 5,
                'restored_primary_carrier_count': 3,
                'unresolved_primary_carrier_count': 2,
                'unknown_code_carrier_count': 0,
            },
        }
        caps_part, meta_part = extract_packet_capabilities_and_meta(
            'code_restorer', 'restored_source',
            [{'relative_path': 'restored_code/app/location.json', 'content': json.dumps(partial_loc)}],
            self.evidence, 'task-11',
        )
        self.assertIn('source_readable', caps_part)
        self.assertIn('partial_source_readable', caps_part)
        self.assertEqual(meta_part.get('restoration_completeness'), 'partial')

    # ------------------------------------------------------------------
    # 4. Waiting reuse / replacement / symmetric /continue recovery
    # ------------------------------------------------------------------
    def test_04_waiting_reuse_replacement_and_continue_symmetric_reopen(self):
        # (A) Replacement allowed ONLY for controller_config_optional waiting WO, rejected for human wait
        self._seed_task11_baseline('task-rep')
        wo_cr = self.store.load_work_order('task-rep-wo-cr').record
        prop = ProposedWorkOrder(
            goal=wo_cr.goal, profile_id=wo_cr.expert_id, priority=0,
            acceptance=wo_cr.acceptance, targets=wo_cr.targets, operation=wo_cr.operation,
            purpose='static', replacement_of='task-rep-wo-cr',
            replacement_reason='Switch to parallel_restore.py fallback without controller CFR.',
        )
        self.assertEqual(replacement_problem(self.store, 'task-rep', prop), '')
        repl = replacement_work(
            self.store,
            WorkOrder('task-rep-wo-cr-2', 'task-rep', prop.goal, prop.acceptance, prop.profile_id,
                      targets=prop.targets, operation=prop.operation, research_stage='lab:static'),
            prop,
        )
        self.store.create_work_order(repl)
        rebind_consumers(self.store, self.ids, repl, prop)
        self.assertEqual(self.store.load_work_order('task-rep-wo-cr').record.status, statuses.CANCELLED)
        self.assertNotIn('task-rep-wo-cr', pending_requests(self.store, 'task-rep'))

        # Human external wait replacement MUST remain rejected!
        wo_human = WorkOrder('wo-hum', 'task-rep', 'Login check', ('Verify login.',), 'dynamic_prober',
                             status=statuses.WAITING, waiting_for='external_input',
                             wait_reason='Need MFA OTP', attempts=1, research_stage='lab:dynamic')
        self.store.create_work_order(wo_human)
        record_request(
            self.store, self.ids, wo_human, 'sess-hum-1', 'del-hum-1',
            GateOutcome(PARTIAL, 'Need MFA OTP', external_input_requests=(
                {'criterion_ids': ['Verify login.'], 'exit_gate_item_ids': [],
                 'reason': 'MFA required', 'required_input': 'OTP code', 'evidence_refs': ['obs-mfa']},
            )),
        )
        prop_hum = ProposedWorkOrder(
            goal=wo_human.goal, profile_id=wo_human.expert_id, priority=0,
            acceptance=wo_human.acceptance, targets=wo_human.targets, operation=wo_human.operation,
            purpose='dynamic', replacement_of='wo-hum', replacement_reason='try anyway',
        )
        self.assertIn('Replacement requires blocked work', replacement_problem(self.store, 'task-rep', prop_hum))

        # (B) Reuse records truthful non-accepting metadata without clearing WAITING
        self._seed_task11_baseline('task-reuse')
        conductor = ConductorLoop(
            store=self.store, executor=None, kernel_loop=None, ids=self.ids, mount=None, product_id='prod-11',
        )
        wo_cr_r = self.store.load_work_order('task-reuse-wo-cr').record
        reused_id = conductor._reuse(
            self.store, 'task-reuse',
            ProposedWorkOrder(wo_cr_r.goal, wo_cr_r.expert_id, 0, work_order_id='task-reuse-wo-cr'),
        )
        self.assertEqual(reused_id, 'task-reuse-wo-cr')
        dec = self.store.list_decisions('task-reuse')[-1]
        self.assertEqual(dec['action_kind'], 'reuse_existing_work')
        self.assertFalse(dec['state_changed'])
        self.assertEqual(dec['delivery_acceptance_effect'], 'none')
        self.assertEqual(dec['target_work_status'], statuses.WAITING)
        self.assertEqual(dec['target_waiting_for'], 'external_input')
        self.assertEqual(self.store.load_work_order('task-reuse-wo-cr').record.status, statuses.WAITING)

        # (C) /continue with plumb.json cfr configured symmetrically reopens controller_config_optional wait
        svc = PrerequisiteService(
            self.store, self.ids, self.evidence, lab=None,
            trusted_tools=lambda _n: {'cfr': {'path': '/opt/plumb/preparation-tools/cfr-0.152/cfr-0.152.jar', 'version': '0.152'}},
        )
        schedule_inline_recovery(svc, self.store, 'task-reuse')
        reopened = self.store.load_work_order('task-reuse-wo-cr').record
        self.assertEqual(reopened.status, statuses.PENDING)
        self.assertEqual(reopened.waiting_for, '')
        self.assertNotIn('task-reuse-wo-cr', pending_requests(self.store, 'task-reuse'))
        ctx_text = recheck_context(self.store, reopened)
        self.assertIn('Controller configuration update basis', ctx_text)
        self.assertIn('task-reuse-prereq-64', ctx_text)

    # ------------------------------------------------------------------
    # 5. Convergence audit, no_action narrative non-pollution & docs/13 constrained report
    # ------------------------------------------------------------------
    def test_05_convergence_audit_no_narrative_pollution_and_constrained_report(self):
        self._seed_task11_baseline('task-audit')
        # Record a plan event observing current results so results_observed() passes
        from plumb.workflow.conductor.plan_results import work_results

        self.store.append_event(self.ids.mint('evt'), {
            'kind': 'plan', 'task_id': 'task-audit', 'lead_session_id': 'lead-166',
            'work_results': work_results(self.store, 'task-audit'),
            'stop_recommendation': False, 'rejected': False,
            'simulation': True,
        })
        misleading_plan = PlanRoundResult(
            lead_session_id='lead-166',
            reused=('task-audit-wo-cr',),
            narrative='已接受的源码恢复单 task-audit-wo-cr 将继续执行并完成全量反编译。',
        )
        audit = build_convergence_audit(self.store, 'task-audit', plan=misleading_plan)
        self.assertIn('api_extractor', audit['independently_executable_branches'])
        self.assertTrue(audit['degraded_fallback_eligible'])
        self.assertFalse(audit['exhaustion_proven'])

        # First no_action round with only optional controller_config wait & ready branches MUST route, NOT block!
        no_action(self.store, self.ids, 'task-audit', misleading_plan, dispatch_current=lambda _tx: True)
        self.assertEqual(self.store.load_task('task-audit').record.status, statuses.RUNNING)
        no_act_ev = self.store.list_events('task-audit', kinds=('goal_no_action',))[-1]
        self.assertIn('api_extractor', no_act_ev['reason'])
        self.assertNotIn('已接受的源码恢复单', no_act_ev['reason'])

        # Second identical no_action round blocks with factual reason & structured audit, NEVER copying narrative!
        no_action(self.store, self.ids, 'task-audit', misleading_plan, dispatch_current=lambda _tx: True)
        self.assertEqual(self.store.load_task('task-audit').record.status, statuses.BLOCKED)
        block_dec = [d for d in self.store.list_decisions('task-audit') if d.get('disposition') == 'blocked'][-1]
        self.assertNotIn('已接受的源码恢复单', block_dec['reason'])
        self.assertEqual(block_dec.get('lead_narrative'), misleading_plan.narrative)
        self.assertIn('convergence_audit', block_dec)
        self.assertIn('api_extractor', block_dec['convergence_audit']['independently_executable_branches'])

        # Constrained report aligns with docs/13 & separates partial artifacts / optional prereqs / reuse
        dag_report = _build_dag_report(self.store, 'task-audit')
        self.assertEqual(dag_report['closure_contract']['report_kind'], 'host_constrained_snapshot')
        self.assertEqual(dag_report['closure_contract']['acceptance_effect'], 'none')
        self.assertEqual(dag_report['closure_contract']['formal_report_review_status'], 'absent')
        cr_deliv = next(d for d in dag_report['expert_deliveries'] if d['work_order_id'] == 'task-audit-wo-cr')
        self.assertEqual(cr_deliv['partial_artifact_usability'], 'archived_unaccepted')
        self.assertFalse(cr_deliv['semantic_accepted'])
        self.assertEqual(cr_deliv['archived_artifact_count'], 1)

        with self.store.transaction() as tx:
            c_info = _maybe_materialize_constrained_report(tx, self.ids, 'task-audit', dag_report)
        self.assertIsNotNone(c_info)
        self.assertEqual(c_info['report_kind'], 'host_constrained_snapshot')
        self.assertEqual(c_info['acceptance_effect'], 'none')
        self.assertTrue(any('preparation_tools.cfr' in row['resume_condition']
                            for row in c_info['optional_controller_config_gaps']))
        self.assertFalse(any('已接受的源码恢复单' in rc for rc in c_info['resume_conditions']))
        md_text = Path(c_info['report_path']).read_text(encoding='utf-8')
        self.assertIn('host_constrained_snapshot', md_text)
        self.assertIn('acceptance_effect=none', md_text)
        self.assertIn('semantic_accepted=false', md_text)
        self.assertNotIn('已接受的源码恢复单', md_text)

    # ------------------------------------------------------------------
    # 6. lead162 frozen impact candidate race fix
    # ------------------------------------------------------------------
    def test_06_frozen_impact_candidate_survives_concurrent_claim_but_rejects_tampering(self):
        from plumb.kernel.research_contract import bind as bind_research_contract

        task_id = 'task-imp'
        task_imp = Task(task_id, 'prod', 'goal', 'authorized', 'simulation_only', status=statuses.RUNNING)
        self.store.create_task(task_imp)
        self.store.append_decision(self.ids.mint('dec'), {
            'by': 'operator', 'task_id': task_id, 'disposition': 'approved',
        })
        bind_research_contract(self.store, task_imp, 90.0)
        wo = WorkOrder('wo-ext', task_id, 'Extract code', ('extracted',), 'extractor', status=statuses.PENDING)
        self.store.create_work_order(wo)
        lead_sess = Session(
            'lead-162', None, task_id, 'lead', status=statuses.SESSION_RUNNING,
            lease_owner='owner-1', lease_expires_at=9999999999.0,
            thread_id='th-162', turn_id='tu-162', format_revision=1,
        )
        self.store.create_session(lead_sess)
        turn = freeze_turn(self.store, self.ids, lead_sess, now=100.0, interval_s=30.0)

        # Concurrently claim wo-ext: mutates attempts + binds expert_exit_gate/artifact_contract
        stored_wo = self.store.load_work_order('wo-ext')
        claimed_wo = WorkOrder(
            'wo-ext', task_id, 'Extract code', ('extracted',), 'extractor',
            status=statuses.RUNNING, attempts=1,
            expert_exit_gate={'id': 'gate-extractor', 'items': []},
            artifact_contract={'required_paths': ['extraction_location.json']},
        )
        self.store.save_work_order(Stored(claimed_wo, stored_wo.revision))
        ext_sess = Session('sess-ext-1', 'wo-ext', task_id, 'expert', status=statuses.SESSION_RUNNING)
        record_claim_basis(self.store, self.ids, wo, claimed_wo, ext_sess)

        # Impact submission MUST succeed on recorded claim transition!
        _check_submission(
            self.store, lead_sess, turn,
            {'planning_turn_id': turn['id'],
             'classifications': [{'work_order_id': 'wo-ext', 'disposition': 'unaffected', 'reason': 'ok'}]},
            now=101.0,
        )

        # Actual contract tampering (mutated goal) MUST still fail closed!
        stored_claimed = self.store.load_work_order('wo-ext')
        tampered = WorkOrder(
            'wo-ext', task_id, 'TAMPERED GOAL', ('extracted',), 'extractor',
            status=statuses.RUNNING, attempts=1,
            expert_exit_gate={'id': 'gate-extractor', 'items': []},
            artifact_contract={'required_paths': ['extraction_location.json']},
        )
        self.store.save_work_order(Stored(tampered, stored_claimed.revision))
        with self.assertRaises(ValueError):
            _check_submission(
                self.store, lead_sess, turn,
                {'planning_turn_id': turn['id'],
                 'classifications': [{'work_order_id': 'wo-ext', 'disposition': 'unaffected', 'reason': 'ok'}]},
                now=101.0,
            )

    # ------------------------------------------------------------------
    # 7. parallel_restore.py canonical glob discovery
    # ------------------------------------------------------------------
    def test_07_parallel_restore_discovers_canonical_preparation_tool_globs(self):
        import os

        script_dir = (
            Path(__file__).resolve().parents[1]
            / 'src/plumb/modules/knowledge/content/experts/code_restorer/scripts'
        )
        sys.path.insert(0, str(script_dir))
        try:
            import parallel_restore

            tool_root = self.root / 'prep_tools'
            cfr_dir = tool_root / 'cfr-0.152'
            cfr_dir.mkdir(parents=True, exist_ok=True)
            cfr_old = cfr_dir / 'cfr-0.99.jar'
            cfr_new = cfr_dir / 'cfr-0.152.jar'
            cfr_sources = cfr_dir / 'cfr-0.152-sources.jar'
            cfr_javadoc = cfr_dir / 'cfr-0.152-javadoc.jar'
            for p in (cfr_old, cfr_new, cfr_sources, cfr_javadoc):
                p.write_bytes(b'PK\x03\x04')

            ilspy_dir = tool_root / 'ilspycmd-9.1.0.7988-current'
            ilspy_dir.mkdir(parents=True, exist_ok=True)
            ilspy_bin = ilspy_dir / 'ilspycmd'
            ilspy_bin.write_text('#!/bin/sh\nexit 0\n', encoding='utf-8')
            os.chmod(ilspy_bin, 0o755)
            non_exec = ilspy_dir / 'ilspycmd_nonexec'
            non_exec.write_text('#!/bin/sh\n', encoding='utf-8')
            os.chmod(non_exec, 0o644)

            def fake_glob(self_path, pattern):
                if pattern == 'opt/plumb/preparation-tools/cfr*/cfr*.jar':
                    return [cfr_old, cfr_new, cfr_sources, cfr_javadoc]
                if pattern == 'opt/plumb/preparation-tools/ilspy*/ilspycmd':
                    return [non_exec, ilspy_bin]
                return []

            with mock.patch.object(parallel_restore.shutil, 'which', side_effect=lambda cmd: '/usr/bin/java' if cmd == 'java' else None), \
                    mock.patch.object(Path, 'glob', fake_glob):
                tools = parallel_restore._auto_discover_tools(cfr_jar=None, ilspy_bin=None, enabled=True)
            self.assertEqual(tools['cfr_jar'], cfr_new)
            self.assertEqual(tools['ilspy_bin'], ilspy_bin)
            self.assertIn('auto_discovered:', tools['provenance']['cfr_jar'])
            self.assertIn('auto_discovered:', tools['provenance']['ilspy_bin'])
        finally:
            if str(script_dir) in sys.path:
                sys.path.remove(str(script_dir))

    # ------------------------------------------------------------------
    # 8. Deployment latency & single-session convergence fixes
    # ------------------------------------------------------------------
    def test_08_t0_deployment_stage_business_contract_and_kb_alignment(self):
        task_id = 'task-dep0'
        self.store.create_task(Task(task_id, 'prod', 'Deploy and audit', 'authorized', 'simulation_only', status=statuses.RUNNING))
        res = register_dag_research(
            store=self.store, ids=self.ids, task_id=task_id,
            has_deployment=True, bootstrap=True,
        )
        wo_dep = self.store.load_work_order(res['bootstrapped_work_orders'][0]).record
        self.assertEqual(wo_dep.expert_id, 'deployment_engineer')
        self.assertEqual(wo_dep.research_stage, 'lab:environment:deployment')
        self.assertTrue(is_deployment_execution_work(wo_dep))
        self.assertIn('Deployment business handoff', _deployment_business_directive(wo_dep))
        self.assertTrue(needs_node(self.store, wo_dep))

        # Legacy dag:1:bootstrap ALSO matches, while bare '' stays False (preserving legacy tests)
        wo_dag = WorkOrder('wo-d', task_id, 'Deploy', ('ok',), 'deployment_engineer',
                           operation='research', research_stage='dag:1:bootstrap')
        self.store.create_work_order(wo_dag)
        self.assertTrue(is_deployment_execution_work(wo_dag))
        self.assertIn('Deployment business handoff', _deployment_business_directive(wo_dag))
        sess_dag = Session('sess-d', 'wo-d', task_id, 'expert')
        self.assertTrue(_deployment_business_author(self.store, sess_dag))

        wo_empty = WorkOrder('wo-e', task_id, 'Deploy', ('ok',), 'deployment_engineer',
                             operation='research', research_stage='')
        self.assertFalse(is_deployment_execution_work(wo_empty))

        # Budget & probe capability alignment
        dep_budget = EXPERT_ROLE_BUDGET_DEFAULTS['deployment_engineer']
        self.assertGreaterEqual(dep_budget['max_lab_ops'], 180)
        self.assertGreaterEqual(dep_budget['max_tool_calls'], 260)
        self.assertIn('bridge', probe_capabilities()['endpoint_ownership']['docker_network_modes'])
        self.assertIn('bridge', readiness_help())

        kb_root = Path(__file__).resolve().parents[1] / 'src/plumb/modules/knowledge/content/experts/deployment_engineer'
        agents_text = (kb_root / 'AGENTS.md').read_text(encoding='utf-8')
        # Trimmed must_read_extra to <= 2 docs
        must_read_block = agents_text.split('must_read_extra:', 1)[1].split('reading_order_hint:', 1)[0]
        self.assertLessEqual(must_read_block.count('- "'), 2)
        misjudgments = (kb_root / 'pitfalls/known_misjudgments.md').read_text(encoding='utf-8')
        self.assertNotIn('五份文件必须逐份通过 staging', misjudgments)

    def test_09_ssh_pool_reuses_transport_and_recovers_broken_channel(self):
        pool = lab_ssh.SSHConnectionPool(idle_ttl_s=60.0, max_channels_per_conn=4)
        node = SimpleNamespace(
            host='10.0.0.5', port=22, user='root', python='python3', proxy=None,
            auth=SimpleNamespace(password='secret', identity_file=None),
        )
        connects = []

        class _FakeTransport:
            def __init__(self):
                self.active = True
                self.keepalive = None

            def is_active(self):
                return self.active

            def set_keepalive(self, seconds):
                self.keepalive = seconds

        class _FakeClient:
            def __init__(self, idx):
                self.idx = idx
                self.transport = _FakeTransport()
                self.closed = False

            def get_transport(self):
                return self.transport

            def close(self):
                self.closed = True
                self.transport.active = False

        def fake_connect_path(self_lab, target_node):
            client = _FakeClient(len(connects) + 1)
            connects.append(client)
            return client, ()

        with mock.patch.object(lab_ssh.SSHLab, '_connect_path', fake_connect_path):
            with lab_ssh.pooled_ssh_transport(node, pool=pool) as t1:
                c1 = t1.client
                self.assertEqual(c1.transport.keepalive, lab_ssh.SSH_POOL_KEEPALIVE_SECONDS)
            # Second acquisition reuses the SAME client without a second handshake!
            with lab_ssh.pooled_ssh_transport(node, pool=pool) as t2:
                self.assertIs(t2.client, c1)
                self.assertFalse(c1.closed)
            self.assertEqual(len(connects), 1)

            # Dead transport triggers clean eviction and fresh reconnect!
            c1.transport.active = False
            with lab_ssh.pooled_ssh_transport(node, pool=pool) as t3:
                self.assertIsNot(t3.client, c1)
                self.assertTrue(c1.closed)
            self.assertEqual(len(connects), 2)
        pool.close_all()
        self.assertTrue(connects[-1].closed)

    def test_10_readonly_curl_demand_dedup_runner_fsync_and_stagnation_progress(self):
        # (A) Read-only curl GET/HEAD probes classify as RUNTIME_OBSERVATION; mutating/file-io curl stays SHARED_OR_UNKNOWN
        self.assertEqual(effect_for_operation('run', {'command': 'curl -sI http://127.0.0.1:8080/'}).classification, RUNTIME_OBSERVATION)
        self.assertEqual(
            effect_for_operation('run', {'command': "curl -sS -o /dev/null -w '%{http_code}' http://127.0.0.1:8080/login"}).classification,
            RUNTIME_OBSERVATION,
        )
        self.assertEqual(
            effect_for_operation('run', {'command': "curl -s -b 'sid=abc123' http://127.0.0.1:8080/me"}).classification,
            RUNTIME_OBSERVATION,
        )
        # Mutating / file-writing / file-reading curl bypasses MUST fail closed to SHARED_OR_UNKNOWN!
        self.assertEqual(effect_for_operation('run', {'command': 'curl -X POST http://127.0.0.1:8080/api'}).classification, SHARED_OR_UNKNOWN)
        self.assertEqual(effect_for_operation('run', {'command': 'curl -d a=1 http://127.0.0.1:8080/api'}).classification, SHARED_OR_UNKNOWN)
        self.assertEqual(effect_for_operation('run', {'command': 'curl -o /tmp/out.html http://127.0.0.1:8080/'}).classification, SHARED_OR_UNKNOWN)
        self.assertEqual(effect_for_operation('run', {'command': 'curl -H @/etc/passwd http://127.0.0.1:8080/'}).classification, SHARED_OR_UNKNOWN)
        self.assertEqual(effect_for_operation('run', {'command': 'curl file:///etc/passwd'}).classification, SHARED_OR_UNKNOWN)
        self.assertEqual(effect_for_operation('run', {'command': "curl -s -w '%output{/tmp/pwn}x' http://127.0.0.1:8080/"}).classification, SHARED_OR_UNKNOWN)
        self.assertEqual(effect_for_operation('run', {'command': "curl -s -w '%header{set-cookie}' http://127.0.0.1:8080/"}).classification, SHARED_OR_UNKNOWN)
        self.assertEqual(effect_for_operation('run', {'command': 'curl -s -b /etc/passwd http://127.0.0.1:8080/'}).classification, SHARED_OR_UNKNOWN)

        # (B) record_demand deduplicates rapid unchanged writes within 5s window
        task_id = 'task-dem'
        self.store.create_task(Task(task_id, 'prod', 'g', 'authorized', 'simulation_only', status=statuses.RUNNING))
        record_demand(self.store, task_id, 'prov', 100.0, waiting=True, role='expert')
        rev1 = self.repo.load('scheduling_demands', task_id)[1]
        self.assertFalse(demand_write_needed(self.store, task_id, 'prov', 101.0, waiting=True, role='expert'))
        record_demand(self.store, task_id, 'prov', 101.0, waiting=True, role='expert')
        self.assertEqual(self.repo.load('scheduling_demands', task_id)[1], rev1)
        # State flip or >=5s jump writes immediately
        self.assertTrue(demand_write_needed(self.store, task_id, 'prov', 106.0, waiting=True, role='expert'))
        record_demand(self.store, task_id, 'prov', 106.0, waiting=True, role='expert')
        self.assertEqual(self.repo.load('scheduling_demands', task_id)[1], rev1 + 1)

        # (C) lab_runner durable=False keeps file fsync (1 call, preventing 0-byte crash receipt)
        # while skipping dir fsync; durable=True fsyncs both file and parent dir (2 calls)
        rpath = str(self.root / 'receipts' / 'op1.json')
        with mock.patch.object(lab_runner.os, 'fsync') as fsync_mock, mock.patch.object(lab_runner, 'emit'):
            lab_runner.receipt({'receipt_path': rpath}, {'event': 'started'}, durable=False)
            self.assertEqual(fsync_mock.call_count, 1)
            fsync_mock.reset_mock()
            lab_runner.receipt({'receipt_path': rpath}, {'event': 'finished'}, durable=True)
            self.assertEqual(fsync_mock.call_count, 2)

        # (D) NativeGoalRuntime: distinct progressing boot errors do NOT falsely trip stagnation,
        # while identical repeated errors still trigger host_stagnation_finalization!
        cap = CapabilityRequest(
            transport='app-server',
            features=FeatureSet(required=('native_goal',), parameters=(('native_goal_objective', 'Deploy'),)),
        )
        req = SessionRequest(
            task_id='task-st', session_dir=str(self.root), taskpack_path=str(self.root / 'tp.json'),
            prompt='deploy', output_schema={'type': 'object'}, scope='authorized', role='expert',
            tool_profile='structured', allowed_read_roots=(str(self.root),), capability_request=cap,
            max_stagnation_turns=3,
        )
        rt = NativeGoalRuntime(_FakeNativeGoalTransport(), req, 'gpt-test', AppServerPolicy(1.0, 1.0, 2))
        rt.state.thread_id = 'th-st'
        rt.goal_control.created = True
        for idx, err_msg in enumerate(('Connection refused', 'HTTP 503 starting', 'HTTP 502 warming', 'HTTP 302 login'), 1):
            tid = f'turn-prog-{idx}'
            rt.state.ensure_turn(tid)
            rt.state.tools[tid].add(f'c-{idx}')
            rt._observe_tool_outcome(tid, 'plumb_lab_run', {'command': f'curl #{idx}'}, {'status': 'failed', 'error': err_msg}, False)
            rt.state.notification({'method': 'turn/completed', 'params': {'threadId': 'th-st', 'turnId': tid, 'turn': {'id': tid, 'status': 'completed', 'error': None, 'items': []}}})
            self.assertIsNone(rt._research_reason())

        # Now repeat the SAME error twice -> stagnation reaches 3 -> triggers finalization!
        for idx in (5, 6):
            tid = f'turn-rep-{idx}'
            rt.state.ensure_turn(tid)
            rt.state.tools[tid].add(f'c-{idx}')
            rt._observe_tool_outcome(tid, 'plumb_lab_run', {'command': 'curl same'}, {'status': 'failed', 'error': 'HTTP 302 login'}, False)
            rt.state.notification({'method': 'turn/completed', 'params': {'threadId': 'th-st', 'turnId': tid, 'turn': {'id': tid, 'status': 'completed', 'error': None, 'items': []}}})
        self.assertEqual(rt._research_reason(), 'host_stagnation_finalization')

    # ------------------------------------------------------------------
    # 11. F2 supporting source_refs, explicit non-controller scope, and persisted fallback gate
    # ------------------------------------------------------------------
    def test_11_f2_supporting_source_ref_and_hard_ref_fail_closed(self):
        task_id = 'task-f2'
        _dep, _ext, wo_cr_rec = self._seed_task11_baseline(task_id, with_external_input=False)
        wo_cr = wo_cr_rec.work_order_id
        prereq_id = f'{task_id}-prereq-64'
        obs_id = f'{task_id}-obs-prereq64'
        # Update prereq to declare source_refs=['ev-carrier-jar']
        row, rev = self.repo.load(PREREQ_COLLECTION, prereq_id)
        self.repo.save(PREREQ_COLLECTION, prereq_id, {**row, 'source_refs': ['ev-carrier-jar']}, rev)

        # (a) Request citing BOTH prereq obs AND its supporting source_ref -> controller_config_optional!
        res_supporting = classify_external_input_scope(
            self.store, task_id,
            [{'criterion_ids': ['c1'], 'exit_gate_item_ids': [], 'reason': 'No CFR',
              'required_input': 'Configure cfr', 'evidence_refs': [obs_id, 'ev-carrier-jar']}],
            work_order_id=wo_cr,
        )
        self.assertEqual(res_supporting['dependency_scope'], SCOPE_CONTROLLER_CONFIG_OPTIONAL)
        self.assertTrue(res_supporting['optional_controller_config_only'])

        # (b) Request citing prereq obs + UNRELATED credential ref -> fails closed to mixed_hard_external_input!
        res_unrelated = classify_external_input_scope(
            self.store, task_id,
            [{'criterion_ids': ['c1'], 'exit_gate_item_ids': [], 'reason': 'No CFR + need creds',
              'required_input': 'CFR + admin creds', 'evidence_refs': [obs_id, 'ev-admin-creds']}],
            work_order_id=wo_cr,
        )
        self.assertEqual(res_unrelated['dependency_scope'], SCOPE_MIXED_HARD_EXTERNAL_INPUT)
        self.assertFalse(res_unrelated['optional_controller_config_only'])

        # (c) Explicit non-controller blocker_scope NEVER overridden even when action_kind == 'cfr_batch'!
        row2, rev2 = self.repo.load(PREREQ_COLLECTION, prereq_id)
        self.repo.save(PREREQ_COLLECTION, prereq_id, {**row2, 'blocker_scope': 'external_human'}, rev2)
        res_non_ctrl = classify_external_input_scope(
            self.store, task_id,
            [{'criterion_ids': ['c1'], 'exit_gate_item_ids': [], 'reason': 'Human blocker',
              'required_input': 'Human action', 'evidence_refs': [obs_id]}],
            work_order_id=wo_cr,
        )
        self.assertEqual(res_non_ctrl['dependency_scope'], SCOPE_EXTERNAL_HUMAN_INPUT)
        self.assertFalse(res_non_ctrl['optional_controller_config_only'])

        # (d) Persisted fallback MUST fail closed if linked prereq was NOT provisioned/satisfied!
        self.store.append_event(self.ids.mint('evt'), {
            'kind': 'external_input_requested', 'task_id': task_id,
            'work_order_id': wo_cr, 'session_id': 'sess-cr', 'attempt': 1,
            'request_id': 'del-fake',
            'requests': [{'criterion_ids': ['c1'], 'exit_gate_item_ids': [], 'reason': 'x',
                          'required_input': 'y', 'evidence_refs': [obs_id]}],
            'reason': 'waiting', 'simulation': True,
            'dependency_scope': SCOPE_CONTROLLER_CONFIG_OPTIONAL,
            'linked_prerequisite_ids': [prereq_id],
        })
        # Since prereq has blocker_scope='external_human' (not provisioned controller_config), fallback MUST fail closed!
        self.assertEqual(
            work_external_input_scope(self.store, task_id, wo_cr)['dependency_scope'],
            SCOPE_EXTERNAL_HUMAN_INPUT,
        )

    # ------------------------------------------------------------------
    # 12. Non-goal DAG _block_idle 1-turn re-route + zombie-loop elimination
    # ------------------------------------------------------------------
    def test_12_non_goal_dag_block_idle_one_turn_reroute_and_zombie_loop_elimination(self):
        from plumb.workflow.conductor.convergence import is_converged
        from plumb.workflow.dag_engine import settle_terminal_task_status

        task_id = 'task-dag-reroute'
        _dep, _ext, wo_cr_rec = self._seed_task11_baseline(task_id, goal_criteria=(), with_external_input=True)
        wo_cr = wo_cr_rec.work_order_id

        # build_convergence_audit MUST NOT include PLANE_PLATFORM_OPS experts (env_doctor/env_restorer)
        audit = build_convergence_audit(self.store, task_id)
        self.assertNotIn('env_doctor', audit['independently_executable_branches'])
        self.assertNotIn('env_restorer', audit['independently_executable_branches'])
        self.assertNotIn('ops_fleet_engineer', audit['independently_executable_branches'])
        self.assertIn('api_extractor', audit['independently_executable_branches'])

        # Construct lightweight ConductorLoop stub to exercise _block_idle directly
        fake_kernel = SimpleNamespace(_clock=SimpleNamespace(now=lambda: 100.0), _evidence=self.evidence)
        conductor = ConductorLoop.__new__(ConductorLoop)
        conductor._store = self.store
        conductor._ids = self.ids
        conductor._kernel = fake_kernel
        conductor._supervision_interval_s = 30.0
        conductor._reroute_plan_needed = set()

        plan_noop = PlanRoundResult(
            lead_session_id='lead-1', reused=(wo_cr,), narrative='已接受的源码恢复单',
        )
        snap = conductor._planning_input_snapshot(self.store, task_id)
        # 1st _block_idle: MUST NOT block; records goal_no_action re-route and arms _reroute_plan_needed!
        blocked_first = conductor._block_idle(task_id, snap, '', plan=plan_noop)
        self.assertFalse(blocked_first)
        self.assertEqual(self.store.load_task(task_id).record.status, statuses.RUNNING)
        self.assertIn(task_id, conductor._reroute_plan_needed)

        # 2nd _block_idle on unchanged basis: bounded 1-turn re-route exhausted -> cleanly blocks with factual audit!
        blocked_second = conductor._block_idle(task_id, snap, '', plan=plan_noop)
        self.assertTrue(blocked_second)
        self.assertEqual(self.store.load_task(task_id).record.status, statuses.BLOCKED)
        block_dec = [d for d in self.store.list_decisions(task_id) if d.get('disposition') == 'blocked'][-1]
        self.assertNotIn('已接受的源码恢复单', block_dec['reason'])
        self.assertEqual(block_dec.get('lead_narrative'), '已接受的源码恢复单')
        self.assertIn('api_extractor', block_dec['convergence_audit']['independently_executable_branches'])

        # A current author bundle still needs its exact review before optional waiting can close.
        task_z = 'task-zombie-check'
        self._seed_task11_baseline(task_z, goal_criteria=(), with_external_input=True)
        author = seed_report_author(self.store, self.evidence, self.ids, task_z)
        # (a) Without Lead stop_recommendation -> settle_terminal_task_status MUST NOT stay RUNNING!
        st_no_stop = settle_terminal_task_status(self.store, self.ids, task_z)
        self.assertEqual(st_no_stop, statuses.BLOCKED)

        # (b) Lead stop cannot accept an unreviewed author bundle.
        from plumb.workflow.conductor.plan_results import work_results

        trow = self.store.load_task(task_z)
        self.store.save_task(Stored(trow.record.with_status(statuses.RUNNING), trow.revision))
        self.store.append_event(self.ids.mint('evt'), {
            'kind': 'plan', 'task_id': task_z, 'session_id': 'lead-stop',
            'stop_recommendation': True, 'rejected': False,
            'work_results': work_results(self.store, task_z),
        })
        self.assertFalse(is_converged(self.store, task_z))
        seed_exact_report_review(self.store, self.ids, author)
        self.store.append_event(self.ids.mint('evt'), {
            'kind': 'plan', 'task_id': task_z, 'session_id': 'lead-reviewed-stop',
            'stop_recommendation': True, 'rejected': False,
            'work_results': work_results(self.store, task_z),
        })
        self.assertTrue(is_converged(self.store, task_z))
        st_converged = settle_terminal_task_status(self.store, self.ids, task_z)
        self.assertEqual(st_converged, statuses.COMPLETED)
        comp_ev = self.store.list_events(task_z, kinds=('task_completed',))[-1]
        self.assertTrue(comp_ev['degraded_closure'])

    # ------------------------------------------------------------------
    # 13. Multi-component RESTORED_SOURCE_TREE aggregation + lead_knowledge & lead_context projections
    # ------------------------------------------------------------------
    def test_13_multi_component_restored_source_tree_and_lead_knowledge_degraded_projection(self):
        from plumb.contracts.io_registry import get_expert_contract
        from plumb.workflow.conductor.lead_context import work_state_line
        from plumb.workflow.conductor.lead_knowledge import role_lines

        slot = get_expert_contract('code_restorer').outputs[0]
        task_pg = 'task-pg-multi'
        self.store.create_task(Task(task_pg, 'prod', 'g', 'authorized', 'simulation_only', status=statuses.RUNNING))

        # Multi-component location.json with top-level disassembled_carrier_count & 0 restored
        loc_a = json.dumps({
            'coverage_contract': 'restoration-coverage/v3',
            'source_root_abs': '/work/a/src',
            'disassembled_carrier_count': 2,
            'carrier_closure': {
                'primary_code_carrier_count': 3,
                'restored_primary_carrier_count': 0,
                'unresolved_primary_carrier_count': 3,
                'unknown_code_carrier_count': 0,
            },
        }).encode()
        loc_b = json.dumps({
            'coverage_contract': 'restoration-coverage/v3',
            'source_root_abs': '/work/b/src',
            'disassembled_carrier_count': 1,
            'carrier_closure': {
                'primary_code_carrier_count': 2,
                'restored_primary_carrier_count': 0,
                'unresolved_primary_carrier_count': 2,
                'unknown_code_carrier_count': 0,
            },
        }).encode()
        self.evidence.put(task_pg, 'art-loc-a', loc_a, kind='artifact')
        self.evidence.put(task_pg, 'art-loc-b', loc_b, kind='artifact')
        caps, meta = extract_packet_capabilities_and_meta(
            'code_restorer', 'restored_source',
            [
                {'relative_path': 'restored_code/a/location.json', 'artifact_ref': 'art-loc-a'},
                {'relative_path': 'restored_code/b/location.json', 'artifact_ref': 'art-loc-b'},
            ],
            self.evidence,
            task_pg,
        )
        self.assertNotIn('source_readable', caps)
        self.assertIn('disassembly_available', caps)
        self.assertEqual(meta['carrier_closure']['primary_code_carrier_count'], 5)
        self.assertEqual(meta['disassembled_carrier_count'], 3)
        self.assertEqual(meta['restoration_completeness'], 'none')
        self.assertEqual(len(meta['source_roots']), 2)

        # primary == 0, unknown > 0, restored == 0 -> MUST NOT claim source_readable!
        loc_unk = json.dumps({
            'coverage_contract': 'restoration-coverage/v3',
            'source_root_abs': '/work/u/src',
            'carrier_closure': {
                'primary_code_carrier_count': 0,
                'restored_primary_carrier_count': 0,
                'unresolved_primary_carrier_count': 0,
                'unknown_code_carrier_count': 4,
            },
        }).encode()
        self.evidence.put(task_pg, 'art-loc-u', loc_unk, kind='artifact')
        caps_u, meta_u = extract_packet_capabilities_and_meta(
            'code_restorer', 'restored_source',
            [{'relative_path': 'restored_code/u/location.json', 'artifact_ref': 'art-loc-u'}],
            self.evidence,
            task_pg,
        )
        self.assertNotIn('source_readable', caps_u)
        self.assertEqual(meta_u['restoration_completeness'], 'none')

        # lead_knowledge: degraded code_restorer appears in degraded_experts, NOT waiting_by_missing_ports['unknown']!
        task_id = 'task-lk'
        _dep, _ext, wo_cr_rec = self._seed_task11_baseline(task_id, with_external_input=True)
        wo_cr = wo_cr_rec.work_order_id
        lines = role_lines(None, ('code_restorer', 'api_extractor', 'free_auditor'), store=self.store, task_id=task_id)
        view_doc = json.loads(lines[0].split('port_planner_view: ', 1)[1])
        self.assertNotIn('code_restorer', view_doc.get('waiting_by_missing_ports', {}).get('unknown', []))
        self.assertTrue(any(d['id'] == 'code_restorer' for d in view_doc.get('degraded_experts', [])))

        # lead_context: controller_config_optional waiting WO emits explicit lead_action!
        ws_line = work_state_line(self.store, task_id)
        ws_rows = json.loads(ws_line.split('current_work: ', 1)[1])
        cr_row = next(r for r in ws_rows if r['work_order_id'] == wo_cr)
        self.assertEqual(cr_row['lead_action'], 'dispatch_ready_branches_or_replace_for_fallback_do_not_reuse')

    # ------------------------------------------------------------------
    # 14. /continue reopens leaf successor after replacement + multi-claim impact chain
    # ------------------------------------------------------------------
    def test_14_continue_reopens_leaf_successor_after_replacement_and_multi_claim_impact_chain(self):
        from plumb.kernel.research_contract import bind as bind_research_contract
        from plumb.workflow.conductor.impact import contract_matches_frozen

        # (A) Replacement chain wo-cr-1 -> wo-cr-2: /continue reopens leaf wo-cr-2 when cfr is provisioned!
        task_id = 'task-rep-leaf'
        _dep, _ext, wo_cr1_rec = self._seed_task11_baseline(task_id, with_external_input=False)
        wo_cr1 = wo_cr1_rec.work_order_id
        prereq_id = f'{task_id}-prereq-64'
        obs_id = f'{task_id}-obs-prereq64'
        wo_cr2 = WorkOrder(
            'wo-cr-2', task_id, 'Fallback code restoration', ('c1',), 'code_restorer',
            status=statuses.WAITING, waiting_for='external_input',
            wait_reason='waiting cfr', replacement_of=wo_cr1, replacement_reason='fallback',
        )
        self.store.create_work_order(wo_cr2)
        self.store.append_event(self.ids.mint('evt'), {
            'kind': 'external_input_requested', 'task_id': task_id,
            'work_order_id': 'wo-cr-2', 'session_id': 'sess-cr2', 'attempt': 1,
            'request_id': 'del-cr2',
            'requests': [{'criterion_ids': ['c1'], 'exit_gate_item_ids': [], 'reason': 'No CFR',
                          'required_input': 'Configure cfr', 'evidence_refs': [obs_id]}],
            'reason': 'waiting cfr', 'simulation': True,
            'dependency_scope': SCOPE_CONTROLLER_CONFIG_OPTIONAL,
            'linked_prerequisite_ids': [prereq_id],
        })
        prow, prev = self.repo.load(PREREQ_COLLECTION, prereq_id)
        self.repo.save(PREREQ_COLLECTION, prereq_id, {**prow, 'consumer_work_order_id': ''}, prev)
        fake_svc = PrerequisiteService(
            self.store, self.ids, self.evidence, lab=None,
            trusted_tools=lambda _n: {'cfr': {'path': '/opt/cfr-0.152.jar', 'version': '0.152'}},
        )
        with self.store.transaction() as tx:
            schedule_inline_recovery(fake_svc, tx, task_id)
        self.assertEqual(self.store.load_work_order('wo-cr-2').record.status, statuses.PENDING)

        # (B) Multi-claim 2-hop impact chain (C0 -> C1 -> C2) including COMPLETED status!
        task_m = 'task-multiclaim'
        t_m = Task(task_m, 'prod', 'goal', 'authorized', 'simulation_only', status=statuses.RUNNING)
        self.store.create_task(t_m)
        bind_research_contract(self.store, t_m, 90.0)
        self.store.append_decision(self.ids.mint('dec'), {'by': 'operator', 'task_id': task_m, 'disposition': 'approved'})
        w0 = WorkOrder('wo-m', task_m, 'Extract', ('ok',), 'extractor', status=statuses.PENDING)
        self.store.create_work_order(w0)
        lead = Session('lead-m', None, task_m, 'lead', status=statuses.SESSION_RUNNING,
                       lease_owner='o1', lease_expires_at=9999999999.0,
                       thread_id='tm', turn_id='tum', format_revision=1)
        self.store.create_session(lead)
        turn = freeze_turn(self.store, self.ids, lead, now=100.0, interval_s=30.0)
        # Claim 1 (C0 -> C1)
        w1 = WorkOrder('wo-m', task_m, 'Extract', ('ok',), 'extractor', status=statuses.RUNNING, attempts=1,
                       expert_exit_gate={'id': 'g1', 'items': []})
        s1 = Session('s-1', 'wo-m', task_m, 'expert', status=statuses.SESSION_RUNNING)
        record_claim_basis(self.store, self.ids, w0, w1, s1)
        # Claim 2 (C1 -> C2), then finishes as COMPLETED!
        w2 = WorkOrder('wo-m', task_m, 'Extract', ('ok',), 'extractor', status=statuses.COMPLETED, attempts=2,
                       expert_exit_gate={'id': 'g1', 'items': []}, artifact_contract={'v': 2})
        loaded = self.store.load_work_order('wo-m')
        self.store.save_work_order(Stored(w2, loaded.revision))
        s2 = Session('s-2', 'wo-m', task_m, 'expert', status=statuses.SESSION_RUNNING)
        record_claim_basis(self.store, self.ids, w1, w2, s2)
        # Must pass _check_submission even when COMPLETED after 2 claims!
        _check_submission(
            self.store, lead, turn,
            {'planning_turn_id': turn['id'],
             'classifications': [{'work_order_id': 'wo-m', 'disposition': 'unaffected', 'reason': 'done'}]},
            now=101.0,
        )
        # Tampered middle chain MUST return False!
        tampered_w = WorkOrder('wo-m', task_m, 'TAMPERED', ('ok',), 'extractor', status=statuses.COMPLETED, attempts=2)
        self.assertFalse(contract_matches_frozen(self.store, task_m, 'wo-m', work_basis(tampered_w), turn['candidates']['wo-m']))

    # ------------------------------------------------------------------
    # 15. SSH pool force_fresh + non-transport exception preservation + exact 2x stagnation ceiling
    # ------------------------------------------------------------------
    def test_15_ssh_pool_force_fresh_non_transport_exception_and_stagnation_exact_2x_ceiling(self):
        pool = lab_ssh.SSHConnectionPool(idle_ttl_s=60.0, max_channels_per_conn=4)
        node = SimpleNamespace(
            host='10.0.0.9', port=22, user='root', python='python3', proxy=None,
            auth=SimpleNamespace(password='secret', identity_file=None),
        )
        connects = []

        class _T:
            def __init__(self):
                self.active = True
            def is_active(self):
                return self.active
            def set_keepalive(self, _s):
                pass

        class _C:
            def __init__(self, idx):
                self.idx = idx
                self.t = _T()
                self.closed = False
            def get_transport(self):
                return self.t
            def close(self):
                self.closed = True
                self.t.active = False

        def fake_connect(_self, _node):
            c = _C(len(connects) + 1)
            connects.append(c)
            return c, ()

        with mock.patch.object(lab_ssh.SSHLab, '_connect_path', fake_connect):
            # Non-transport exception (ValueError) MUST NOT evict healthy pooled client!
            with self.assertRaises(ValueError):
                with lab_ssh.pooled_ssh_transport(node, pool=pool) as t1:
                    c1 = t1.client
                    raise ValueError('caller json error')
            self.assertFalse(c1.closed)
            with lab_ssh.pooled_ssh_transport(node, pool=pool) as t2:
                self.assertIs(t2.client, c1)
            self.assertEqual(len(connects), 1)

            # force_fresh=True bypasses idle entry and opens a brand-new connection!
            key_f, fresh_entry, reused_f = pool.acquire(node, lambda n: fake_connect(None, n), force_fresh=True)
            self.assertFalse(reused_f)
            self.assertIsNot(fresh_entry.client, c1)
            self.assertEqual(len(connects), 2)
            pool.release(key_f, fresh_entry)

            # Transport exception (OSError) DOES evict broken client!
            with self.assertRaises(OSError):
                with lab_ssh.pooled_ssh_transport(node, pool=pool) as t3:
                    broken_c = t3.client
                    raise OSError('ssh broken pipe')
            self.assertTrue(broken_c.closed)
        pool.close_all()

        # NativeGoalRuntime exact 2x ceiling: max_stagnation_turns=3 -> triggers on 6th distinct all-failed turn!
        cap = CapabilityRequest(
            transport='app-server',
            features=FeatureSet(required=('native_goal',), parameters=(('native_goal_objective', 'Deploy'),)),
        )
        req = SessionRequest(
            task_id='task-2x', session_dir=str(self.root), taskpack_path=str(self.root / 'tp2.json'),
            prompt='deploy', output_schema={'type': 'object'}, scope='authorized', role='expert',
            tool_profile='structured', allowed_read_roots=(str(self.root),), capability_request=cap,
            max_stagnation_turns=3,
        )
        rt = NativeGoalRuntime(_FakeNativeGoalTransport(), req, 'gpt-test', AppServerPolicy(1.0, 1.0, 2))
        rt.state.thread_id = 'th-2x'
        rt.goal_control.created = True
        for idx in range(1, 6):
            tid = f't-{idx}'
            rt.state.ensure_turn(tid)
            rt.state.tools[tid].add(f'c-{idx}')
            rt._observe_tool_outcome(tid, 'plumb_lab_run', {'command': f'cmd-{idx}'}, {'status': 'failed', 'error': f'err-{idx}'}, False)
            rt.state.notification({'method': 'turn/completed', 'params': {'threadId': 'th-2x', 'turnId': tid, 'turn': {'id': tid, 'status': 'completed', 'error': None, 'items': []}}})
            self.assertIsNone(rt._research_reason(), f'Should not trigger before 2x ceiling (turn {idx})')
        # Turn 6 == 2 * 3 -> MUST trigger host_stagnation_finalization immediately!
        rt.state.ensure_turn('t-6')
        rt.state.tools['t-6'].add('c-6')
        rt._observe_tool_outcome('t-6', 'plumb_lab_run', {'command': 'cmd-6'}, {'status': 'failed', 'error': 'err-6'}, False)
        rt.state.notification({'method': 'turn/completed', 'params': {'threadId': 'th-2x', 'turnId': 't-6', 'turn': {'id': 't-6', 'status': 'completed', 'error': None, 'items': []}}})
        self.assertEqual(rt._research_reason(), 'host_stagnation_finalization')

    # ------------------------------------------------------------------
    # 16. KB mount() actually trims deployment_engineer must_read + formal_report_review_status
    # ------------------------------------------------------------------
    def test_16_deployment_engineer_mount_trims_must_read_and_report_review_status(self):
        from plumb.adapters.knowledge_supply import KnowledgeSupply

        ws = self.root / 'kb_mount'
        ws.mkdir(parents=True, exist_ok=True)
        mounted = KnowledgeSupply(workspace=ws).mount_report(product_id='default')
        dep_entry = next(e for e in mounted['experts'] if e['expert_id'] == 'deployment_engineer')
        manifest_doc = json.loads((Path(dep_entry['path']) / 'MANIFEST.json').read_text(encoding='utf-8'))
        must_read = [
            (item['doc_id'] if isinstance(item, dict) else str(item))
            for item in manifest_doc.get('must_read', ())
        ]
        expert_must_read = [d for d in must_read if d.startswith('experts/deployment_engineer/')]
        self.assertEqual(
            expert_must_read,
            [
                'experts/deployment_engineer/facts/deployment_execution_contract',
                'experts/deployment_engineer/methodology/launch_lifecycle',
            ],
        )
        for trimmed in (
            'experts/deployment_engineer/methodology/deployment_configuration_recovery',
            'experts/deployment_engineer/facts/target_deployment_profile',
            'experts/deployment_engineer/methodology/user_login_acceptance',
            'experts/deployment_engineer/methodology/redirect_acceptance',
            'experts/deployment_engineer/methodology/complete_bootstrap_profile',
        ):
            self.assertNotIn(trimmed, must_read)

        # _build_dag_report distinguishes author_accepted_unreviewed vs independently_reviewed!
        task_id = 'task-rw-rev'
        self.store.create_task(Task(task_id, 'prod', 'goal', 'authorized', 'simulation_only', status=statuses.RUNNING))
        author = seed_report_author(self.store, self.evidence, self.ids, task_id)
        rpt_unrev = _build_dag_report(self.store, task_id)
        self.assertEqual(rpt_unrev['closure_contract']['formal_report_review_status'], 'author_accepted_unreviewed')
        self.assertEqual(rpt_unrev['closure_contract']['report_kind'], 'formal_report_unreviewed')
        self.assertEqual(rpt_unrev['closure_contract']['formal_report_binding']['source_delivery_id'],
                         author['delivery_id'])
        self.assertEqual(rpt_unrev['closure_contract']['formal_report_binding']['packet_id'],
                         author['packet']['packet_id'])

        seed_exact_report_review(self.store, self.ids, author)
        rpt_rev = _build_dag_report(self.store, task_id)
        self.assertEqual(rpt_rev['closure_contract']['formal_report_review_status'], 'independently_reviewed')
        self.assertEqual(rpt_rev['closure_contract']['report_kind'], 'formal_reviewed_report')
        self.assertEqual(rpt_rev['closure_contract']['acceptance_effect'], 'accepted_formal_report')

    # ------------------------------------------------------------------
    # 17. Generic planner view ready vs waiting separation + solo WAITING reuse gate
    # ------------------------------------------------------------------
    def test_17_generic_planner_view_ready_vs_waiting_and_solo_waiting_reuse_rejection(self):
        from plumb.workflow.conductor.gate import ACCEPTED, REJECTED, ProposalVerdict
        from plumb.workflow.conductor.lead_context import work_state_line
        from plumb.workflow.conductor.lead_knowledge import role_lines
        from plumb.workflow.conductor.work_reuse import gate_reuse

        # (A) Human external_input wait on code_restorer: NOT in ready_experts/spine_next,
        # shown in waiting_experts, and api_extractor remains honestly gated (no false bypass).
        task_hum = 'task-gen-hum'
        _dep, _ext, wo_cr_rec = self._seed_task11_baseline(task_hum, with_external_input=False)
        wo_cr = wo_cr_rec.work_order_id
        self.evidence.put(task_hum, 'obs-lic-1', b'{"error": "license required"}', kind='observation')
        record_request(
            self.store, self.ids, wo_cr_rec, f'{task_hum}-sess-cr-1', self.ids.mint('del'),
            GateOutcome(PARTIAL, '需要官方商业许可密钥', external_input_requests=({
                'criterion_ids': ['Deliver restored source.'],
                'exit_gate_item_ids': [],
                'reason': 'Target encrypted bundle requires vendor license key',
                'required_input': 'Provide commercial license key',
                'evidence_refs': ['obs-lic-1'],
            },)),
        )
        view_hum = build_planner_view(self.store, task_hum)
        self.assertNotIn('code_restorer', view_hum['ready_experts'])
        self.assertNotIn('code_restorer', view_hum['spine_next'])
        self.assertNotIn('api_extractor', view_hum['ready_experts'])
        self.assertTrue(any(w['id'] == 'code_restorer' for w in view_hum.get('waiting_experts', [])))

        role_doc = json.loads(
            role_lines(None, ('code_restorer', 'api_extractor'), store=self.store, task_id=task_hum)[0]
            .split('port_planner_view: ', 1)[1]
        )
        self.assertNotIn('code_restorer', role_doc['ready_experts'])
        self.assertNotIn('code_restorer', role_doc.get('waiting_by_missing_ports', {}).get('unknown', []))
        self.assertTrue(any(w['id'] == 'code_restorer' for w in role_doc.get('waiting_experts', [])))

        ws_rows = json.loads(work_state_line(self.store, task_hum).split('current_work: ', 1)[1])
        cr_row = next(r for r in ws_rows if r['work_order_id'] == wo_cr)
        self.assertEqual(cr_row['lead_action'], 'await_external_input_do_not_reuse_dispatch_other_branches')

        # (B) Non-code_restorer expert (vuln_code_exec) WAITING(external_input) during Stage 5:
        # MUST drop out of ready_experts & recommended_rce_specialists while sibling vuln_* stay ready!
        task_s5 = 'task-gen-s5'
        self._seed_task11_baseline(task_s5, with_external_input=True)
        publish_packet(
            self.store, task_id=task_s5, port_type=PortType.ROUTE_REGISTRY,
            producer_expert_id='api_extractor', work_order_id='wo-api',
            delivery_id=self.ids.mint('del'), session_id='s-api', artifacts=[],
            summary_meta={'interface_count': 4},
        )
        wo_vce = WorkOrder(
            'wo-vce', task_s5, 'Audit code exec', ('c1',), 'vuln_code_exec',
            status=statuses.WAITING, waiting_for='external_input',
            wait_reason='Need signed feature token', research_stage='lab:static', attempts=1,
        )
        self.store.create_work_order(wo_vce)
        self.evidence.put(task_s5, 'obs-tok-1', b'{"need": "token"}', kind='observation')
        record_request(
            self.store, self.ids, wo_vce, 's-vce', self.ids.mint('del'),
            GateOutcome(PARTIAL, 'Need signed feature token', external_input_requests=({
                'criterion_ids': ['c1'], 'exit_gate_item_ids': [],
                'reason': 'Need feature token', 'required_input': 'Feature token',
                'evidence_refs': ['obs-tok-1'],
            },)),
        )
        view_s5 = build_planner_view(self.store, task_s5)
        self.assertNotIn('vuln_code_exec', view_s5['ready_experts'])
        self.assertNotIn('vuln_code_exec', view_s5['recommended_rce_specialists'])
        self.assertTrue(any(w['id'] == 'vuln_code_exec' for w in view_s5.get('waiting_experts', [])))
        self.assertIn('vuln_route_bypass', view_s5['ready_experts'])

        # (C) gate_reuse rejects standalone no-op reuse of WAITING(external_input) (both scopes),
        # while allowing reuse when resolving_work_ids includes it OR new work is co-dispatched!
        prop_reuse_vce = ProposedWorkOrder(
            wo_vce.goal, wo_vce.expert_id, wo_vce.priority, acceptance=wo_vce.acceptance,
            targets=wo_vce.targets, operation=wo_vce.operation, purpose='static',
            work_order_id=wo_vce.work_order_id,
        )
        solo_verdicts = gate_reuse(self.store, task_s5, [ProposalVerdict(prop_reuse_vce, ACCEPTED, 'ok')])
        self.assertEqual(solo_verdicts[0].disposition, REJECTED)
        self.assertIn('WAITING(external_input)', solo_verdicts[0].reason)

        resolved_verdicts = gate_reuse(
            self.store, task_s5, [ProposalVerdict(prop_reuse_vce, ACCEPTED, 'ok')],
            resolving_work_ids=frozenset({wo_vce.work_order_id}),
        )
        self.assertEqual(resolved_verdicts[0].disposition, ACCEPTED)

        prop_new = ProposedWorkOrder('Audit routes', 'vuln_route_bypass', 1, acceptance=('c2',))
        co_verdicts = gate_reuse(
            self.store, task_s5,
            [ProposalVerdict(prop_reuse_vce, ACCEPTED, 'ok'), ProposalVerdict(prop_new, ACCEPTED, 'ok')],
        )
        self.assertEqual(co_verdicts[0].disposition, ACCEPTED)
        self.assertEqual(co_verdicts[1].disposition, ACCEPTED)

    # ------------------------------------------------------------------
    # 18. No-prereq unconfigured controller tool fallback + strict fail-closed guards
    # ------------------------------------------------------------------
    def test_18_no_prereq_unconfigured_tool_fallback_and_strict_human_fail_closed(self):
        task_id = 'task-noprer'
        _dep, _ext, wo_cr_rec = self._seed_task11_baseline(task_id, with_external_input=False)
        wo_cr = wo_cr_rec.work_order_id
        # Delete the seeded prereq row so ZERO prerequisite_requests exist (simulating expert skipping
        # plumb_prerequisite_request after seeing upfront preparation_tool_availability=[]!).
        prereq_id = f'{task_id}-prereq-64'
        row, rev = self.repo.load(PREREQ_COLLECTION, prereq_id)
        self.repo.save(PREREQ_COLLECTION, prereq_id, {**row, 'superseded_by': 'removed'}, rev)
        self.evidence.put(task_id, 'obs-scan-1', b'{"jars": 12}', kind='observation')

        # (a) code_restorer asks ONLY for unconfigured preparation_tools.cfr -> controller_config_optional!
        cfr_reqs = ({
            'criterion_ids': ['Deliver restored source.'],
            'exit_gate_item_ids': [],
            'reason': '宿主控制面未配置 CFR 0.152，无法反编译全部主 JAR',
            'required_input': '管理员在本地 plumb.json 配置 preparation_tools.cfr',
            'evidence_refs': ['obs-scan-1'],
        },)
        scoped = classify_external_input_scope(self.store, task_id, cfr_reqs, work_order_id=wo_cr)
        self.assertEqual(scoped['dependency_scope'], SCOPE_CONTROLLER_CONFIG_OPTIONAL)
        self.assertTrue(scoped['inferred_from_unconfigured_tools'])
        self.assertEqual(scoped['missing_controller_tools'], ['cfr'])

        # Record the wait -> PortBus degrades cleanly onto EXTRACTED_TREE!
        record_request(
            self.store, self.ids, wo_cr_rec, f'{task_id}-sess-cr', self.ids.mint('del'),
            GateOutcome(PARTIAL, '缺少控制面 CFR 0.152', external_input_requests=cfr_reqs),
        )
        view = build_planner_view(self.store, task_id)
        self.assertIn('api_extractor', view['spine_next'])
        self.assertNotIn('code_restorer', view['ready_experts'])

        # /continue after configuring cfr in plumb.json symmetrically reopens wo_cr even with 0 prereq rows!
        svc = PrerequisiteService(
            self.store, self.ids, self.evidence, lab=None,
            trusted_tools=lambda _n: {'cfr': {'path': '/opt/cfr-0.152.jar', 'version': '0.152'}},
        )
        with self.store.transaction() as tx:
            schedule_inline_recovery(svc, tx, task_id)
        self.assertEqual(self.store.load_work_order(wo_cr).record.status, statuses.PENDING)
        self.assertIn('Controller configuration update basis', recheck_context(self.store, self.store.load_work_order(wo_cr).record))

        # (b) Fail-closed checks:
        # 1. Mixed human credential/license token in same request -> FAILS CLOSED!
        cap_row, cap_rev = self.repo.load('task_capabilities', task_id)
        self.repo.save('task_capabilities', task_id, {**cap_row, 'configured_preparation_tools': []}, cap_rev)
        mixed_text_reqs = ({
            'criterion_ids': ['Deliver restored source.'], 'exit_gate_item_ids': [],
            'reason': '缺少 CFR 0.152 以及商业加密包密码',
            'required_input': '配置 preparation_tools.cfr 并提供管理员密码',
            'evidence_refs': ['obs-scan-1'],
        },)
        self.assertEqual(
            classify_external_input_scope(self.store, task_id, mixed_text_reqs, work_order_id=wo_cr)['dependency_scope'],
            SCOPE_EXTERNAL_HUMAN_INPUT,
        )
        # 2. Tool IS already configured on host -> FAILS CLOSED!
        cap_row2, cap_rev2 = self.repo.load('task_capabilities', task_id)
        self.repo.save('task_capabilities', task_id, {**cap_row2, 'configured_preparation_tools': ['cfr']}, cap_rev2)
        self.assertEqual(
            classify_external_input_scope(self.store, task_id, cfr_reqs, work_order_id=wo_cr)['dependency_scope'],
            SCOPE_EXTERNAL_HUMAN_INPUT,
        )
        # 3. Non-code_restorer expert (dynamic_prober) -> FAILS CLOSED even when tools=[]!
        cap_row3, cap_rev3 = self.repo.load('task_capabilities', task_id)
        self.repo.save('task_capabilities', task_id, {**cap_row3, 'configured_preparation_tools': []}, cap_rev3)
        wo_dp = WorkOrder('wo-dp-np', task_id, 'Probe', ('c1',), 'dynamic_prober', status=statuses.WAITING)
        self.store.create_work_order(wo_dp)
        self.assertEqual(
            classify_external_input_scope(self.store, task_id, cfr_reqs, work_order_id='wo-dp-np')['dependency_scope'],
            SCOPE_EXTERNAL_HUMAN_INPUT,
        )

    # ------------------------------------------------------------------
    # 19. Conductor KB & TaskPack degraded routing / contract alignment
    # ------------------------------------------------------------------
    def test_19_conductor_kb_and_taskpack_contract_alignment(self):
        from plumb.adapters.knowledge_supply import KnowledgeSupply
        from plumb.contracts.budget import Budget
        from plumb.kernel.ledger import BudgetLedger
        from plumb.workflow.conductor.lead_taskpack import build_lead_taskpack

        kb_conductor = Path(__file__).resolve().parents[1] / 'src/plumb/modules/knowledge/content/experts/conductor'
        agents_md = (kb_conductor / 'AGENTS.md').read_text(encoding='utf-8')
        stage_md = (kb_conductor / 'methodology/stage_parallelism_model.md').read_text(encoding='utf-8')
        pitfalls_md = (kb_conductor / 'pitfalls/known_misjudgments.md').read_text(encoding='utf-8')
        self.assertIn('code_restoration_degraded', agents_md)
        self.assertIn('waiting_experts', agents_md)
        self.assertIn('code_restoration_degraded', stage_md)
        self.assertIn('waiting_experts', pitfalls_md)

        task_id = 'task-tp-align'
        self._seed_task11_baseline(task_id, with_external_input=True)
        self.store.save_budget(task_id, BudgetLedger(Budget.unbounded()).as_dict(), 0)
        ws = self.root / 'kb_cond_ws'
        ws.mkdir(parents=True, exist_ok=True)
        mount_rep = KnowledgeSupply(workspace=ws).mount_report(product_id='prod-11')
        pack = build_lead_taskpack(
            mount_rep, task_id=task_id, lead_session_id='lead-tp-1',
            store=self.store, evidence=self.evidence,
        )
        joined = '\n'.join(pack.inputs)
        self.assertIn('expert_exit_contracts:', joined)
        self.assertIn('code_restoration_degraded', joined)
        self.assertIn('preparation_tool_availability', joined)

    # ------------------------------------------------------------------
    # 20. Full E2E ConductorLoop._drive_convergence() + real prepare_lead() TaskPack + convergence
    # ------------------------------------------------------------------
    def test_20_full_conductor_loop_e2e_prepare_lead_taskpack_reroute_and_convergence(self):
        import csv
        import io
        from plumb.adapters.knowledge_supply import KnowledgeSupply
        from plumb.contracts.budget import Budget
        from plumb.contracts.executor import SessionResult, UsageRecord
        from plumb.contracts.io_registry import NETWORK_INTERFACES_COLUMNS
        from plumb.kernel.ledger import BudgetLedger
        from plumb.service.facade import build_service
        from plumb.workflow.conductor.convergence import is_converged

        ws = self.root / 'e2e_ws'
        ws.mkdir(parents=True, exist_ok=True)
        supply = KnowledgeSupply(workspace=ws)

        task_id = 'task-e2e-11'
        wo_cr_id = f'{task_id}-wo-cr'
        seen_taskpacks: list[dict] = []
        seen_lead_prompts: list[str] = []
        executed_experts: list[str] = []
        reviewed_reports: list[dict] = []
        lead_turn = {'n': 0}

        class _E2EScriptedExecutor:
            def __init__(self, holder):
                self._holder = holder

            def _review_report(self, request, work, session, evidence):
                directory = Path(request.session_dir)
                index = json.loads((directory / 'inputs' / '_index.json').read_text())
                originals = {row['evidence_id']: (directory / row['path']).read_bytes() for row in index}
                assert set(work.inputs) <= originals.keys()
                for ref in work.inputs:
                    assert originals[ref] == evidence.read_bytes(task_id, ref)
                submitted = list(work.exit_review_artifact_refs)
                assert submitted and all(ref in originals for ref in submitted)
                assert any(b'Completed with code_restoration_degraded noted.' in originals[ref]
                           for ref in submitted)
                assert not is_converged(self._holder['service']._store, task_id)
                reviewed_reports.append({'work_order_id': work.work_order_id,
                    'source_work_order_id': work.exit_review_for, 'source_delivery_id': work.exit_review_delivery,
                    'source_attempt': work.exit_review_attempt, 'read_refs': sorted(originals)})
                gate = work.expert_exit_gate or {}
                return SessionResult(task_id, {
                    'work_order_id': work.work_order_id, 'status': 'complete', 'findings': [],
                    'goal_coverage': [{'criterion_id': item['id'], 'verdict': 'met',
                        'evidence_ref': submitted, 'reason': 'Assigned report records the degraded coverage.'}
                        for item in session.acceptance_items],
                    'exit_gate_coverage': [{'gate_id': gate['id'], 'item_id': item['id'], 'verdict': 'met',
                        'reason': 'Collected report and assigned originals checked.',
                        'evidence_refs': submitted, 'artifact_paths': []} for item in gate.get('items', ())],
                    'open_items': [], 'evidence_produced': [], 'material_dependencies': [],
                    'artifacts': [], 'artifact_refs': [],
                }, UsageRecord(input_tokens=300, output_tokens=150, cost_usd=0.01, complete=True))

            def run(self, request):
                pack = json.loads(Path(request.taskpack_path).read_text(encoding='utf-8'))
                if request.role == 'lead':
                    lead_turn['n'] += 1
                    seen_taskpacks.append(pack)
                    seen_lead_prompts.append(request.prompt)
                    store = self._holder['service']._store
                    orders = [
                        r.record for r in store.list_work_orders(task_id)
                        if not r.record.exit_review_for
                    ]
                    done = {w.expert_id for w in orders if w.status == statuses.COMPLETED}
                    if lead_turn['n'] == 1:
                        # Reproduce Lead166: try standalone no-op reuse of WAITING(external_input) code_restorer!
                        return SessionResult(
                            task_id=task_id,
                            output={
                                'next_work_orders': [{'work_order_id': wo_cr_id}],
                                'stop_recommendation': False,
                                'progress_narrative': '已接受的源码恢复单',
                            },
                            usage=UsageRecord(input_tokens=400, output_tokens=100, cost_usd=0.01, complete=True),
                        )
                    if 'api_extractor' not in done:
                        return SessionResult(
                            task_id=task_id,
                            output={
                                'next_work_orders': [{
                                    'profile_id': 'api_extractor',
                                    'goal': 'Extract route registry from EXTRACTED_TREE under degraded code restoration.',
                                    'acceptance': ['Deliver route_registry.json and network_interfaces.csv.'],
                                    'priority': 1,
                                }],
                                'stop_recommendation': False,
                                'progress_narrative': 'Bypassing degraded code_restorer onto api_extractor.',
                            },
                            usage=UsageRecord(input_tokens=400, output_tokens=100, cost_usd=0.01, complete=True),
                        )
                    if 'free_auditor' not in done:
                        return SessionResult(
                            task_id=task_id,
                            output={
                                'next_work_orders': [{
                                    'profile_id': 'free_auditor',
                                    'goal': 'Audit extracted routes and configs for candidates.',
                                    'acceptance': ['Deliver static candidate audit bundle.'],
                                    'priority': 1,
                                }],
                                'stop_recommendation': False,
                                'progress_narrative': 'Dispatching free_auditor on degraded tree.',
                            },
                            usage=UsageRecord(input_tokens=400, output_tokens=100, cost_usd=0.01, complete=True),
                        )
                    if 'report_writer' not in done:
                        return SessionResult(
                            task_id=task_id,
                            output={
                                'next_work_orders': [{
                                    'profile_id': 'report_writer',
                                    'goal': 'Write final report documenting degraded restoration coverage.',
                                    'acceptance': ['Deliver formal report bundle.'],
                                    'priority': 1,
                                }],
                                'stop_recommendation': False,
                                'progress_narrative': 'Dispatching report_writer for degraded closure.',
                            },
                            usage=UsageRecord(input_tokens=400, output_tokens=100, cost_usd=0.01, complete=True),
                        )
                    return SessionResult(
                        task_id=task_id,
                        output={
                            'next_work_orders': [],
                            'stop_recommendation': True,
                            'progress_narrative': 'Degraded pipeline converged with formal report.',
                        },
                        usage=UsageRecord(input_tokens=200, output_tokens=50, cost_usd=0.005, complete=True),
                    )

                # Specialist execution inside real KernelLoop (using real delivery/v3 stage_artifact!)
                from plumb.kernel.artifact_staging import default_media_type, stage_artifact

                store = self._holder['service']._store
                evidence = self._holder['service']._evidence
                ids = self._holder['service']._ids
                session_dir = Path(request.session_dir)
                session = store.load_session(session_dir.name).record
                work = store.load_work_order(session.work_order_id).record
                expert_id = work.expert_id
                executed_experts.append(expert_id)
                if work.exit_review_for:
                    assert expert_id == 'report_compliance'
                    return self._review_report(request, work, session, evidence)
                obs_id = f'obs-{session.session_id}'
                evidence.put(task_id, obs_id, json.dumps({'expert': expert_id, 'ok': True}).encode(), kind='host_observation')

                if expert_id == 'api_extractor':
                    assert (session_dir / 'inputs' / 'extracted_tree' / 'extraction_location.json').is_file()
                    registry_doc = {
                        'schema': 'api-route-registry/v2',
                        'runtimes': [{
                            'runtime_id': 'rt-main', 'framework_family': 'servlet',
                            'language': 'java', 'evidence_refs': [obs_id],
                        }],
                        'route_sources': [{
                            'route_source_id': 'rs-1', 'runtime_id': 'rt-main', 'source_ref': 'WEB-INF/web.xml',
                            'route_kind': 'servlet', 'mechanism': 'xml', 'closure_status': 'expanded',
                            'parent_route_source_id': None, 'emitted_interface_ids': ['IF-1'],
                        }],
                        'interfaces': [{
                            'interface_id': 'IF-1', 'route_source_ids': ['rs-1'],
                            'transport': 'http', 'application_protocol': 'http', 'bind_evidence_ref': obs_id,
                        }],
                        'unresolved_nodes': [],
                        'release': {
                            'stage': 'interface_inventory_baseline', 'delivery_state': 'complete',
                            'coverage_state': 'complete', 'allowed_uses': ['static_route_analysis'],
                            'limitations': ['code_restoration_degraded'], 'gap_ids': [],
                        },
                        'summary': {
                            'interface_count': 1, 'protocol_counts': {'http': 1},
                            'expanded_route_source_count': 1, 'excluded_route_source_count': 0,
                            'unresolved_route_source_count': 0, 'duplicate_route_source_count': 0,
                            'coverage_state': 'complete', 'final_state': 'complete',
                        },
                    }
                    candidates_doc = {
                        'schema': 'api-route-source-inventory/v1',
                        'input_snapshot_ref': {'scanned_file_count': 1},
                        'adapter_versions': {'java': '1.0'},
                        'scanned_files': ['WEB-INF/web.xml'],
                        'scan_gaps': [], 'candidates': [], 'dispositions': [],
                    }
                    csv_buf = io.StringIO(newline='')
                    writer = csv.DictWriter(csv_buf, fieldnames=list(NETWORK_INTERFACES_COLUMNS), lineterminator='\n')
                    writer.writeheader()
                    writer.writerow({
                        'interface_id': 'IF-1',
                        'product_component': 'web-app',
                        'protocol': 'http',
                        'listen_or_entry_path': '/health',
                        'bind_scope': '0.0.0.0:8080',
                        'ingress_or_gateway': 'direct',
                        'auth_boundary': 'public',
                        'evidence_ref': obs_id,
                        'source_path': 'WEB-INF/web.xml',
                        'notes': 'health endpoint',
                    })
                    files = [
                        ('network_interfaces.csv', csv_buf.getvalue()),
                        ('route_source_candidates.json', json.dumps(candidates_doc)),
                        ('route_registry.json', json.dumps(registry_doc)),
                        ('route_registry_check.json', json.dumps({'ok': True})),
                        ('analysis_report.md',
                         '# Route Registry\nAPI_EXTRACTOR_STATS interface_count=1 protocols=http=1 unresolved_route_count=0\nAPI_EXTRACTOR_GAP_COUNT open=0\n'),
                    ]
                elif expert_id == 'free_auditor':
                    files = [
                        ('analysis_report.md', '# Free Audit\nNo high-risk candidates found in extracted config/JSP.\n'),
                    ]
                elif expert_id == 'report_writer':
                    files = [
                        ('analysis_report.md', '# Final Security Report\nCompleted with code_restoration_degraded noted.\n'),
                        ('coverage_limits.csv', 'scope_id\ncode_restoration_degraded\n'),
                        ('report.json', json.dumps({
                            'target': {'product_id': 'prod-11'},
                            'sections': [], 'claims': [], 'open_items': ['code_restoration_degraded'],
                            'stop_reasons': [], 'coverage_refs': [], 'findings': [],
                        })),
                    ]
                else:
                    raise AssertionError(f'Unexpected expert in E2E degraded flow: {expert_id}')

                staged_refs: list[str] = []
                for idx, (rel_path, content) in enumerate(files, 1):
                    receipt = stage_artifact(
                        store, evidence, ids, session,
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
                return SessionResult(
                    task_id=task_id,
                    output={
                        'work_order_id': work.work_order_id,
                        'status': 'complete',
                        'findings': [],
                        'goal_coverage': goal_coverage,
                        'open_items': [],
                        'evidence_produced': [],
                        'material_dependencies': [],
                        'exit_gate_coverage': exit_coverage,
                        'artifacts': [],
                        'artifact_refs': staged_refs,
                    },
                    usage=UsageRecord(input_tokens=300, output_tokens=150, cost_usd=0.01, complete=True),
                )

        holder: dict = {}
        executor = _E2EScriptedExecutor(holder)
        service = build_service(
            db_path=self.root / 'e2e.db',
            evidence_root=self.root / 'e2e_evidence',
            executor=executor,
            product_id='prod-11',
            mount=supply,
        )
        holder['service'] = service
        self.addCleanup(service.shutdown_worker)

        store, evidence, ids = service._store, service._evidence, service._ids
        repo = store._repo
        # Seed exact Task-11 state (non-goal DAG, approved, deployed, extracted, code_restorer WAITING/external_input)
        task = Task(task_id, 'prod-11', 'Audit target app under missing controller CFR',
                    'authorized', 'simulation_only', status=statuses.RUNNING, goal_criteria=())
        store.create_task(task)
        supply.begin_task(product_id='prod-11', task_id=task_id)
        store.save_budget(task_id, BudgetLedger(Budget.unbounded()).as_dict(), 0)
        store.append_decision(ids.mint('dec'), {'by': 'operator', 'task_id': task_id, 'disposition': 'approved'})
        repo.save('task_capabilities', task_id, {
            'task_id': task_id,
            'node': {'node_id': 'lab', 'host': '10.0.0.10', 'port': 22},
            'configured_preparation_tools': [],
        }, 0)
        repo.save('lab_authorizations', task_id, {
            'task_id': task_id,
            'node': {'node_id': 'lab', 'host': '10.0.0.10', 'port': 22},
        }, 0)
        # Deployment accepted
        wo_dep = WorkOrder(f'{task_id}-wo-dep', task_id, 'Deploy target', ('ready',), 'deployment_engineer',
                           status=statuses.COMPLETED, research_stage='lab:environment:deployment')
        store.create_work_order(wo_dep)
        publish_packet(
            store, task_id=task_id, port_type=PortType.RUNTIME_ENV_STATE,
            producer_expert_id='deployment_engineer', work_order_id=wo_dep.work_order_id,
            delivery_id=ids.mint('del'), session_id='s-dep', artifacts=[],
            capabilities=('http_reachable', 'auth_ready'),
            summary_meta={'server_address': 'http://127.0.0.1:8080/'},
        )
        # Extraction accepted (Java stack)
        wo_ext = WorkOrder(f'{task_id}-wo-ext', task_id, 'Extract code', ('extracted',), 'extractor',
                           status=statuses.COMPLETED, research_stage='dag:auto_extract')
        store.create_work_order(wo_ext)
        ext_root = self.root / 'e2e_extracted'
        (ext_root / 'WEB-INF').mkdir(parents=True, exist_ok=True)
        (ext_root / 'WEB-INF' / 'web.xml').write_text('<web-app/>', encoding='utf-8')
        ext_bytes = json.dumps({
            'extracted_root_abs': str(ext_root),
            'file_count': 20,
            'extension_counts': {'.jar': 5, '.xml': 2},
            'detected_stacks': ['java', 'jar'],
            'source_ref': 'container:app',
            'evidence_refs': ['obs-ext-1'],
        }).encode('utf-8')
        evidence.put(task_id, 'art-e2e-ext', ext_bytes, kind='artifact')
        publish_packet(
            store, task_id=task_id, port_type=PortType.EXTRACTED_TREE,
            producer_expert_id='extractor', work_order_id=wo_ext.work_order_id,
            delivery_id=ids.mint('del'), session_id='s-ext',
            artifacts=[{'relative_path': 'extraction_location.json', 'artifact_ref': 'art-e2e-ext', 'bytes': len(ext_bytes)}],
            summary_meta={'detected_stacks': ['java', 'jar'], 'extracted_root_abs': str(ext_root)},
        )
        # code_restorer hits prereq-64 -> partial + WAITING(external_input, controller_config_optional)
        wo_cr = WorkOrder(wo_cr_id, task_id, 'Restore JVM bytecode', ('Deliver restored source.',),
                          'code_restorer', status=statuses.WAITING, waiting_for='external_input',
                          wait_reason='等待外部输入：缺少管理员配置的 CFR 0.152',
                          research_stage='lab:static', attempts=1)
        store.create_work_order(wo_cr)
        obs_p64 = 'obs-e2e-prereq64'
        prereq_id = 'prereq-e2e-64'
        evidence.put(task_id, obs_p64, b'{"blocker_code": "capability_missing"}', kind='observation')
        repo.save(PREREQ_COLLECTION, prereq_id, {
            'request_id': prereq_id, 'task_id': task_id,
            'consumer_work_order_id': wo_cr_id, 'producer_work_order_id': '',
            'shared_operation_id': 'lab-e2e-p64', 'action_kind': 'cfr_batch',
            'status': 'blocked', 'blocker_code': 'capability_missing',
            'blocker_scope': 'controller_config', 'repairable_by_expert': False,
            'optional_for_degraded_progress': True,
            'resume_condition': '管理员在 preparation_tools.cfr 配置 CFR 0.152 后执行 /continue。',
            'result_refs': [obs_p64], 'operation_ids': [],
        }, 0)
        del_cr = ids.mint('del')
        store.append_delivery(del_cr, {
            'delivery_id': del_cr, 'task_id': task_id, 'work_order_id': wo_cr_id,
            'session_id': 's-cr-1', 'attempt': 1, 'disposition': 'partial',
            'reason': '等待外部输入：缺少管理员配置的 CFR 0.152', 'artifacts': [],
            'output': {'status': 'partial', 'open_items': ['CFR 0.152 unconfigured']},
        })
        record_request(
            store, ids, wo_cr, 's-cr-1', del_cr,
            GateOutcome(PARTIAL, '等待外部输入：缺少管理员配置的 CFR 0.152', external_input_requests=({
                'criterion_ids': ['Deliver restored source.'], 'exit_gate_item_ids': [],
                'reason': '宿主控制面未配置 CFR 0.152',
                'required_input': '管理员在 preparation_tools.cfr 配置 0.152',
                'evidence_refs': [obs_p64],
            },)),
        )

        # Drive REAL ConductorLoop.run_to_convergence() (real prepare_lead -> real gate_reuse ->
        # real plan_correction -> real KernelLoop specialist dispatch -> real terminal settlement)!
        from unittest.mock import patch
        with patch('plumb.kernel.product_final_output.final_output_root', return_value=self.root / 'e2e_final'):
            converged = service._conductor.run_to_convergence(task_id)

        # 1. Verify Lead Turn 1 actual on-disk TaskPack!
        self.assertGreaterEqual(len(seen_taskpacks), 2)
        tp1_inputs = seen_taskpacks[0]['inputs']
        view1_line = next(ln for ln in tp1_inputs if ln.startswith('port_planner_view: '))
        view1 = json.loads(view1_line.removeprefix('port_planner_view: '))
        self.assertEqual(view1['spine_next'], ['api_extractor'])
        self.assertNotIn('code_restorer', view1['ready_experts'])
        self.assertTrue(any(d['id'] == 'code_restorer' for d in view1.get('degraded_experts', [])))
        self.assertTrue(any(g.get('type') == 'code_restoration_degraded' for g in view1.get('coverage_gaps', [])))
        self.assertTrue(any(ln.startswith('expert_exit_contracts: ') for ln in tp1_inputs))
        self.assertTrue(any('preparation_tool_availability' in ln for ln in tp1_inputs))

        # 2. Verify Turn 1 solo reuse of WAITING(external_input) was REJECTED & triggered correction prompt on Turn 2!
        self.assertIn('WAITING(external_input)', seen_lead_prompts[1])
        self.assertIn('controller_config_optional', seen_lead_prompts[1])

        # 3. Verify downstream degraded pipeline ran to completion and converged cleanly!
        self.assertEqual(executed_experts, ['api_extractor', 'free_auditor', 'report_writer', 'report_compliance'])
        self.assertEqual(len(reviewed_reports), 1)
        reviewed = reviewed_reports[0]
        settlement = next(row for row in store.list_events(task_id, kinds=('expert_exit_review_settled',))
                          if row['review_work_order_id'] == reviewed['work_order_id'])
        self.assertTrue(settlement['accepted'])
        self.assertEqual(settlement['source_delivery_id'], reviewed['source_delivery_id'])
        self.assertEqual(settlement['attempt'], reviewed['source_attempt'])
        binding = _build_dag_report(store, task_id)['closure_contract']['formal_report_binding']
        self.assertTrue(binding['reviewed'])
        self.assertEqual(binding['source_delivery_id'], reviewed['source_delivery_id'])
        self.assertTrue(converged)
        self.assertTrue(is_converged(store, task_id))
        self.assertEqual(store.load_task(task_id).record.status, statuses.COMPLETED)
        # code_restorer remains truthfully WAITING(external_input) — never falsely marked accepted!
        wo_cr_final = store.load_work_order(wo_cr_id).record
        self.assertEqual(wo_cr_final.status, statuses.WAITING)
        self.assertEqual(wo_cr_final.waiting_for, 'external_input')
        comp_ev = store.list_events(task_id, kinds=('task_completed',))[-1]
        self.assertTrue(comp_ev['degraded_closure'])
        self.assertEqual(comp_ev['optional_waiting_work_order_ids'], [wo_cr_id])
