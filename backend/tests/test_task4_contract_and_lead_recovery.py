"""Regression tests for task-4 dual global-blocking hotfix.

Layer 1: L0 machine-gated infra experts (api_extractor, extractor, code_restorer,
deployment_engineer) run with host-cleared work.expert_exit_gate == {}, which sets
exit_gate_item_ids.maxItems = 0 in schema_for_session, while AGENTS.md still documents
g1/g2/g3. Stale string exit_gate_item_ids on exempted L0 infra work orders must normalize
to [] cleanly (preserving raw bytes for audit) rather than triggering immediate
protocol_contract_mismatch rejection, and non-L0 empty exit-gate maxItems violations must
route to bounded format repair instead of unrepairable contract_rejected.

Layer 2: Lead SUBSTANTIVE_FINALIZATION recovery must pass store=store through
judge_lead_format -> lead_repair_content_problem -> repair_content_problem so valid
plan/v1 JSON submitted after a prose turn is accepted instead of rejected for failing to
preserve the prior prose text, and two-step Lead recovery must read correction_source_ref.
"""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

from plumb.contracts.delivery import Delivery
from plumb.contracts.executor import SessionRequest, SessionResult, UsageRecord
from plumb.contracts.io_registry import PortType
from plumb.kernel import IdSequencer
from plumb.kernel.research_contract import bind as bind_research_contract
from plumb.kernel.delivery_correction import artifact_diagnostics
from plumb.kernel.delivery_identity import schema_for_session
from plumb.kernel.delivery_submission import (
    collect_candidate,
    judge_final_delivery,
    prepare_submission,
    submission_outcome,
)
from plumb.kernel.expert_policy import bind_exit_gate
from plumb.kernel.format_recovery import (
    SUBSTANTIVE_FINALIZATION,
    archive_final,
    claim_format_session,
    format_state,
    record_format_failure,
    repair_content_problem,
    repair_request,
)
from plumb.kernel.gates import ACCEPTED
from plumb.kernel.ledger import BudgetLedger
from plumb.kernel.port_bus import list_packets
from plumb.kernel.port_publication import publish_delivery_ports_and_ledger
from plumb.kernel.records import Session, Task, WorkOrder
from plumb.kernel.session_prompt import _exit_directive
from plumb.kernel.store import KernelStore
from plumb.persistence.evidence_store import EvidenceStore
from plumb.persistence.repository import Repository
from plumb.workflow.conductor.lead_format import (
    judge_lead_format,
    latest_lead_format,
    lead_session_fields,
)
from plumb.workflow.conductor.lead_preservation import lead_repair_content_problem


class Task4ContractAndLeadRecoveryTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.store = KernelStore(Repository(self.tmp / 'plumb.db'))
        self.evidence = EvidenceStore(self.tmp / 'evidence')
        self.ids = IdSequencer()
        self.task = Task(
            'task-4', 'demo-prod', 'Extract interfaces and audit', 'authorized scope',
            'simulation_only',
        )
        self.store.create_task(self.task)
        self.store.save_budget('task-4', BudgetLedger().as_dict(), 0)
        bind_research_contract(self.store, self.task, now=1.0)
        self.evidence.put('task-4', 'obs-1', b'sharded 325 interfaces into 11 CSV shards', kind='host_observation')
        self.evidence.put('task-4', 'obs-rt-1', b'runtime container exited before live probe', kind='host_observation')

    def _api_extractor_work(self, work_order_id='wo-api-1'):
        fake_policy = {
            'artifacts': {'required_paths': []},
            'exit_gate': {
                'id': 'gate-api_extractor',
                'items': [
                    {'id': 'g1', 'assert': 'pointer', 'check_kind': 'schema'},
                    {'id': 'g2', 'assert': 'recall', 'check_kind': 'schema'},
                    {'id': 'g3', 'assert': 'open_gaps', 'check_kind': 'manual'},
                ],
            },
        }
        work = bind_exit_gate(
            WorkOrder(
                work_order_id, 'task-4', 'Extract complete interface inventory',
                ('Produce verified interface_location.json',),
                'api_extractor', operation='research', research_stage='dag:interface_extraction',
            ),
            fake_policy,
            store=self.store,
            evidence=self.evidence,
        )
        self.assertEqual(work.expert_exit_gate, {})
        self.store.create_work_order(work)
        return work

    def _stage_interface_location(self, work, session, *, artifact_ref='staged-loc-1'):
        payload = {
            'schema': 'interface-inventory/v1',
            'inventory_dir_abs': '/home/lab/out-sess/interfaces',
            'shard_count': 11,
            'interface_count': 325,
            'protocol_counts': {'http': 310, 'ws': 15},
            'sample_interface_id': 'iface-0001',
            'coverage_state': 'partial',
            'open_gaps': ['runtime container exited before live route probe'],
            'evidence_refs': ['obs-1'],
        }
        raw = json.dumps(payload, ensure_ascii=False).encode('utf-8')
        self.evidence.put('task-4', artifact_ref, raw, kind='staged_expert_artifact')
        self.store._repo.save('artifact_staging', f'{session.session_id}/call:0', {
            'task_id': 'task-4',
            'work_order_id': work.work_order_id,
            'session_id': session.session_id,
            'logical_delivery_id': session.logical_delivery_id,
            'artifact_ref': artifact_ref,
            'status': 'staged',
            'submission': {
                'relative_path': 'interface_location.json',
                'media_type': 'application/json',
                'evidence_refs': ['obs-1'],
                'content': raw.decode('utf-8'),
            },
            'simulation': True,
        }, 0)
        return artifact_ref

    # ---- Layer 1 tests ------------------------------------------------------

    def test_task4_api_extractor_stale_exit_gate_item_ids_accepted_and_publishes_route_registry(self):
        work = self._api_extractor_work('wo-api-task4')
        session = Session(
            'sess-api-1', work.work_order_id, 'task-4', 'expert',
            delivery_contract_version=3,
            acceptance_items=({'id': 'c1', 'text': 'Produce verified interface_location.json'},),
            logical_delivery_id='sess-api-1', delivery_round=1,
        )
        self.store.create_session(session)
        artifact_ref = self._stage_interface_location(work, session)

        raw_payload = {
            'work_order_id': work.work_order_id,
            'status': 'complete',
            'findings': ['Extracted 325 interfaces across 11 shards'],
            'goal_coverage': [{
                'criterion_id': 'c1',
                'verdict': 'met',
                'evidence_ref': ['obs-1'],
                'reason': 'interface_location.json verified with 325 interfaces and 11 shards.',
            }],
            'open_items': ['Container exited during runtime port check; static inventory complete.'],
            'evidence_produced': [],
            'material_dependencies': [],
            'exit_gate_coverage': [{
                'gate_id': 'gate-api_extractor',
                'item_id': 'g3',
                'verdict': 'met',
                'reason': 'Copied from AGENTS.md habit',
                'evidence_refs': ['obs-1'],
                'artifact_paths': ['out/interfaces/interfaces_0001.csv'],
            }],
            'artifacts': [],
            'artifact_refs': [artifact_ref],
            'external_input_requests': [],
            'runtime_prerequisite_gaps': [{
                'gap_id': 'gap-rt-container',
                'condition_kind': 'missing_listener',
                'target_instance_ref': 'obs-rt-1',
                'observed_state': 'Target container exited before live runtime probe.',
                'minimum_unlock_condition': 'Restart target container for optional live check',
                'suggested_owner_expert_id': 'deployment_engineer',
                'criterion_ids': [],
                'exit_gate_item_ids': ['g3'],
                'evidence_refs': ['obs-rt-1'],
            }],
            'host_control_waits': [],
        }
        raw_result = SessionResult(
            task_id='task-4',
            output=raw_payload,
            usage=UsageRecord(),
            final_text=json.dumps(raw_payload, ensure_ascii=False),
        )
        archive_final(self.evidence, session, raw_result)

        prepared, diagnostics, content_problem = prepare_submission(
            self.evidence, work, session, raw_result, store=self.store,
        )
        self.assertEqual(diagnostics, (), diagnostics)
        self.assertIsNone(content_problem)
        self.assertEqual(prepared.output['runtime_prerequisite_gaps'][0]['exit_gate_item_ids'], [])
        # Raw immutable final in EvidenceStore stays intact for audit.
        archived = json.loads(self.evidence.read_bytes('task-4', 'sess-api-1-final').decode('utf-8'))
        self.assertEqual(archived['runtime_prerequisite_gaps'][0]['exit_gate_item_ids'], ['g3'])

        out_dir = self.tmp / 'sess-out'
        out_dir.mkdir()
        artifacts, artifact_problem = collect_candidate(
            self.store, self.evidence, out_dir, work, session, prepared,
        )
        self.assertIsNone(artifact_problem)
        self.assertEqual(len(artifacts), 1)
        self.assertEqual(artifacts[0]['relative_path'], 'interface_location.json')
        # Unused exit_gate_coverage.artifact_paths must not trigger correction loops on L0 infra.
        self.assertEqual(
            artifact_diagnostics(self.store, session, prepared.output, artifacts, None, work=work),
            (),
        )

        delivery = Delivery.from_dict(prepared.output)
        outcome = submission_outcome(
            self.store, self.evidence, work, session, prepared, diagnostics, content_problem,
            artifacts, artifact_problem,
            lambda: judge_final_delivery(
                self.store, self.evidence, work, session.session_id, delivery, artifacts=artifacts,
            ),
            raw_output=raw_payload,
        )
        self.assertEqual(outcome.disposition, ACCEPTED, outcome.reason)
        self.assertFalse(outcome.protocol_rejected)
        self.assertEqual(len(outcome.advisory_runtime_gaps), 1)

        packets = publish_delivery_ports_and_ledger(
            self.store, self.evidence, self.ids, work, session.session_id, 'del-api-task4', list(artifacts),
        )
        self.assertEqual(len(packets), 1)
        self.assertEqual(packets[0]['port_type'], PortType.ROUTE_REGISTRY.value)
        self.assertEqual(packets[0]['summary_meta']['interface_count'], 325)
        self.assertEqual(packets[0]['summary_meta']['shard_count'], 11)
        self.assertTrue(any(p.port_type == PortType.ROUTE_REGISTRY.value for p in list_packets(self.store, 'task-4')))

    def test_task4_l0_schema_and_prompt_explain_empty_exit_gate_item_ids(self):
        work = self._api_extractor_work('wo-api-schema')
        session = Session(
            'sess-api-schema', work.work_order_id, 'task-4', 'expert',
            delivery_contract_version=3,
            acceptance_items=({'id': 'c1', 'text': 'Produce verified interface_location.json'},),
        )
        schema = schema_for_session(work, session, store=self.store)
        gap_exits = schema['properties']['runtime_prerequisite_gaps']['items']['properties']['exit_gate_item_ids']
        self.assertEqual(gap_exits['maxItems'], 0)
        self.assertIn('g1/g2/g3', gap_exits['description'])

        directive = _exit_directive(work)
        self.assertIn('Host L0 machine-gated note', directive)
        self.assertIn('exit_gate_item_ids: []', directive)

        # An expert WITH active expert_exit_gate keeps its normal enum & directive.
        active_work = WorkOrder(
            'wo-active-gate', 'task-4', 'Audit SQLi', ('Check SQLi',),
            'vuln_sql_injection', operation='research',
            expert_exit_gate={'id': 'gate-sqli', 'items': [{'id': 'g1', 'assert': 'checked', 'check_kind': 'manual'}]},
        )
        active_schema = schema_for_session(active_work, session, store=self.store)
        active_exits = active_schema['properties']['runtime_prerequisite_gaps']['items']['properties']['exit_gate_item_ids']
        self.assertEqual(active_exits['items']['enum'], ['g1'])
        self.assertNotIn('maxItems', active_exits)
        self.assertNotIn('Host L0 machine-gated note', _exit_directive(active_work))

    def test_non_l0_empty_exit_gate_refs_routes_to_format_repair_not_contract_rejected(self):
        work = WorkOrder(
            'wo-non-l0', 'task-4', 'Investigate custom surface', ('Assess endpoint',),
            'vuln_sql_injection', operation='research', research_stage='lab:1:static_analysis',
            expert_exit_gate={},
        )
        self.store.create_work_order(work)
        source = Session(
            'sess-nonl0-1', work.work_order_id, 'task-4', 'expert',
            delivery_contract_version=3,
            acceptance_items=({'id': 'c1', 'text': 'Assess endpoint'},),
            logical_delivery_id='sess-nonl0-1', delivery_round=1,
        )
        self.store.create_session(source)

        bad_payload = {
            'work_order_id': work.work_order_id,
            'status': 'partial',
            'findings': ['Need runtime seed'],
            'goal_coverage': [{
                'criterion_id': 'c1', 'verdict': 'unmet', 'evidence_ref': ['obs-1'],
                'reason': 'Missing runtime condition.',
            }],
            'open_items': ['Need DB seed'],
            'evidence_produced': [],
            'material_dependencies': [],
            'exit_gate_coverage': [],
            'artifacts': [],
            'artifact_refs': [],
            'external_input_requests': [],
            'runtime_prerequisite_gaps': [{
                'gap_id': 'gap-1',
                'condition_kind': 'missing_business_context',
                'target_instance_ref': 'obs-rt-1',
                'observed_state': 'Missing seed record in target database.',
                'minimum_unlock_condition': 'Seed test record',
                'suggested_owner_expert_id': 'deployment_engineer',
                'criterion_ids': ['c1'],
                'exit_gate_item_ids': ['g3'],
                'evidence_refs': ['obs-rt-1'],
            }],
            'host_control_waits': [],
        }
        bad_result = SessionResult(
            task_id='task-4',
            output=bad_payload,
            usage=UsageRecord(),
            final_text=json.dumps(bad_payload, ensure_ascii=False),
        )
        archive_final(self.evidence, source, bad_result)
        _prep, diagnostics, _cp = prepare_submission(self.evidence, work, source, bad_result, store=self.store)
        self.assertTrue(
            any(d['path'] == '$.runtime_prerequisite_gaps[0].exit_gate_item_ids' and d['code'] == 'maxItems'
                for d in diagnostics),
            diagnostics,
        )
        state = record_format_failure(self.store, self.evidence, source, bad_result, diagnostics)
        self.assertEqual(state['state'], 'pending', state)

        claimed = claim_format_session(self.store, work, 'sess-nonl0-2', evidence=self.evidence)
        repair_sess = Session(
            'sess-nonl0-2', work.work_order_id, 'task-4', 'expert',
            **claimed,
        )
        self.store.create_session(repair_sess)

        repaired_payload = json.loads(json.dumps(bad_payload))
        repaired_payload['runtime_prerequisite_gaps'][0]['exit_gate_item_ids'] = []
        repaired_result = SimpleNamespace(
            stop_reason=None, output=repaired_payload, output_error=None,
            final_text=json.dumps(repaired_payload, ensure_ascii=False), submission_provenance=None,
        )
        self.assertIsNone(
            repair_content_problem(self.evidence, repair_sess, repaired_result, store=self.store, allow_empty_artifacts=True)
        )

        # Tampering with substantive observed_state during repair is still strictly rejected.
        tampered_payload = json.loads(json.dumps(repaired_payload))
        tampered_payload['runtime_prerequisite_gaps'][0]['observed_state'] = 'Rewritten unrelated state'
        tampered_result = SimpleNamespace(
            stop_reason=None, output=tampered_payload, output_error=None,
            final_text=json.dumps(tampered_payload, ensure_ascii=False), submission_provenance=None,
        )
        self.assertIsNotNone(
            repair_content_problem(self.evidence, repair_sess, tampered_result, store=self.store, allow_empty_artifacts=True)
        )

    def test_l0_format_repair_with_stale_exit_gate_refs_preserves_cleanly(self):
        work = self._api_extractor_work('wo-api-repair')
        source = Session(
            'sess-api-r1', work.work_order_id, 'task-4', 'expert',
            delivery_contract_version=3,
            acceptance_items=({'id': 'c1', 'text': 'Produce verified interface_location.json'},),
            logical_delivery_id='sess-api-r1', delivery_round=1,
        )
        self.store.create_session(source)
        bad_payload = {
            'work_order_id': work.work_order_id,
            'status': 'complete',
            'findings': ['325 interfaces extracted'],
            'goal_coverage': [{
                'criterion_id': 'c1', 'verdict': 'passed', 'evidence_ref': ['obs-1'], 'reason': 'Done',
            }],
            'open_items': [],
            'evidence_produced': [],
            'material_dependencies': [],
            'exit_gate_coverage': [],
            'artifacts': [],
            'artifact_refs': [],
            'external_input_requests': [],
            'runtime_prerequisite_gaps': [{
                'gap_id': 'gap-1',
                'condition_kind': 'missing_listener',
                'target_instance_ref': 'obs-rt-1',
                'observed_state': 'Container exited.',
                'minimum_unlock_condition': 'Restart container',
                'suggested_owner_expert_id': 'deployment_engineer',
                'criterion_ids': [],
                'exit_gate_item_ids': ['g3'],
                'evidence_refs': ['obs-rt-1'],
            }],
            'host_control_waits': [],
        }
        bad_result = SessionResult(
            task_id='task-4',
            output=bad_payload,
            usage=UsageRecord(),
            final_text=json.dumps(bad_payload, ensure_ascii=False),
        )
        archive_final(self.evidence, source, bad_result)
        prepared, diagnostics, _ = prepare_submission(self.evidence, work, source, bad_result, store=self.store)
        self.assertEqual([d['path'] for d in diagnostics], ['$.goal_coverage[0].verdict'])
        state = record_format_failure(self.store, self.evidence, source, prepared, diagnostics)
        self.assertEqual(state['state'], 'pending')

        claimed = claim_format_session(self.store, work, 'sess-api-r2', evidence=self.evidence)
        repair_sess = Session('sess-api-r2', work.work_order_id, 'task-4', 'expert', **claimed)
        self.store.create_session(repair_sess)

        repaired_payload = json.loads(json.dumps(bad_payload))
        repaired_payload['goal_coverage'][0]['verdict'] = 'met'
        repaired_payload['runtime_prerequisite_gaps'][0]['exit_gate_item_ids'] = []
        repaired_result = SessionResult(
            task_id='task-4',
            output=repaired_payload,
            usage=UsageRecord(),
            final_text=json.dumps(repaired_payload, ensure_ascii=False),
        )
        self.assertIsNone(
            repair_content_problem(self.evidence, repair_sess, repaired_result, store=self.store, allow_empty_artifacts=True)
        )

    # ---- Layer 2 tests ------------------------------------------------------

    def _valid_lead_plan(self):
        return {
            'progress_narrative': 'Dispatch next static audit wave after interface extraction.',
            'next_work_orders': [],
            'stop_recommendation': False,
            'input_resolutions': [],
            'repair_resolutions': [],
            'gap_assignments': [],
            'materials_index': None,
            'environment_responsibilities': [],
            'runtime_gap_resolutions': [],
        }

    def test_task4_lead_prose_substantive_finalization_accepted_without_blocking(self):
        lead_contract = {
            'version': 4, 'semantics_version': 7, 'profile': 'structured',
            'dynamic_tools': [], 'documentation_search': False,
            'capability_request': None, 'network_access': False,
        }
        self.store._repo.save('agents', 'agent-lead-1', {
            'agent_id': 'agent-lead-1', 'task_id': 'task-4', 'role': 'lead',
            'lane': 'conductor', 'thread_id': 'thread-lead-orig',
            'tool_contract': lead_contract, 'status': 'idle', 'active_session_id': None,
        }, 0)

        lead1_fields = lead_session_fields(self.store, 'task-4', 'lead-1')
        lead1 = Session(
            'lead-1', lead1_fields['work_order_id'], 'task-4', 'lead',
            logical_delivery_id=lead1_fields['logical_delivery_id'],
            delivery_round=lead1_fields['delivery_round'],
            delivery_contract_version=lead1_fields['delivery_contract_version'],
            agent_id='agent-lead-1',
        )
        self.store.create_session(lead1)

        prose_text = '接口提取阶段被合同拒收，准备重新规划下一轮专家工单。'
        prose_result = SimpleNamespace(
            stop_reason=None, output=None,
            output_error='Codex returned invalid output JSON: found 0 candidates.',
            final_text=prose_text,
        )
        archive_final(self.evidence, lead1, prose_result)

        verdict1 = judge_lead_format(self.store, self.evidence, lead1, prose_result)
        self.assertIsNotNone(verdict1)
        self.assertTrue(verdict1['format_error'])
        self.assertEqual(verdict1['state'], 'pending')
        fmt = latest_lead_format(self.store, 'task-4')
        self.assertEqual(fmt['mode'], SUBSTANTIVE_FINALIZATION)
        self.assertEqual(fmt['recovery_cause'], 'prose_final')
        self.assertIn('plan/v1 JSON', fmt['reason'])

        # Lead Session 2 claims the pending substantive finalization slot.
        lead2_fields = lead_session_fields(self.store, 'task-4', 'lead-2')
        self.assertEqual(lead2_fields['repair_of_session_id'], 'lead-1')
        self.assertEqual(lead2_fields['logical_delivery_id'], 'lead-1')
        self.assertEqual(lead2_fields['format_revision'], 1)
        lead2 = Session(
            'lead-2', lead2_fields['work_order_id'], 'task-4', 'lead',
            logical_delivery_id=lead2_fields['logical_delivery_id'],
            delivery_round=lead2_fields['delivery_round'],
            format_revision=lead2_fields['format_revision'],
            repair_of_session_id=lead2_fields['repair_of_session_id'],
            delivery_contract_version=lead2_fields['delivery_contract_version'],
            acceptance_items=lead2_fields['acceptance_items'],
        )
        self.store.create_session(lead2)

        # (a) When Lead source thread IS resumable, repair_request resumes it with plan/v1 guidance.
        base_req = SessionRequest(
            'task-4', str(self.tmp), str(self.tmp / 'tp.json'),
            'LEAD_TASKPACK_PORT_PLANNER_VIEW', output_schema={'type': 'object'},
        )
        resumed = repair_request(self.store, self.evidence, lead2, base_req)
        self.assertEqual(resumed.thread_id, 'thread-lead-orig')
        self.assertIn('plan/v1 JSON', resumed.prompt)
        self.assertNotIn('partial or blocked Delivery', resumed.prompt)

        # (b) When Lead source thread is NOT resumable (e.g., rotated), fallback preserves base planning prompt.
        agent_row, agent_rev = self.store._repo.load('agents', 'agent-lead-1')
        self.store._repo.save('agents', 'agent-lead-1', {**agent_row, 'thread_id': None}, agent_rev)
        fallback = repair_request(self.store, self.evidence, lead2, base_req)
        self.assertIsNone(fallback.thread_id)
        self.assertIn('LEAD_TASKPACK_PORT_PLANNER_VIEW', fallback.prompt)
        self.assertIn('plan/v1 JSON', fallback.prompt)

        # Lead Session 2 submits valid plan/v1 JSON -> MUST be ACCEPTED (verdict is None), NOT content_rejected!
        plan = self._valid_lead_plan()
        plan_result = SimpleNamespace(
            stop_reason=None, output=plan, output_error=None,
            final_text=json.dumps(plan, ensure_ascii=False),
        )
        archive_final(self.evidence, lead2, plan_result)
        verdict2 = judge_lead_format(self.store, self.evidence, lead2, plan_result)
        self.assertIsNone(verdict2, verdict2)
        self.assertEqual(latest_lead_format(self.store, 'task-4')['state'], 'resolved')

        # Subsequent Lead round opens a clean fresh delivery_round.
        lead3_fields = lead_session_fields(self.store, 'task-4', 'lead-3')
        self.assertNotIn('repair_of_session_id', lead3_fields)
        self.assertEqual(lead3_fields['delivery_round'], 2)

    def test_lead_two_step_substantive_finalization_then_empty_field_repair_uses_correction_source_ref(self):
        lead1 = Session(
            'lead-a1', 'lead-a1', 'task-4', 'lead',
            logical_delivery_id='lead-a1', delivery_round=1, delivery_contract_version=4,
        )
        self.store.create_session(lead1)
        prose = SimpleNamespace(
            stop_reason=None, output=None,
            output_error='Codex returned invalid output JSON: found 0 candidates.',
            final_text='先汇总一下当前进展，随后输出计划。',
        )
        archive_final(self.evidence, lead1, prose)
        v1 = judge_lead_format(self.store, self.evidence, lead1, prose)
        self.assertEqual(v1['state'], 'pending')

        # Step 1 of recovery (lead-a2): returns substantive JSON dict omitting environment_responsibilities.
        f2 = lead_session_fields(self.store, 'task-4', 'lead-a2')
        lead2 = Session(session_id='lead-a2', task_id='task-4', role='lead', **f2)
        self.store.create_session(lead2)
        partial_plan = {
            'progress_narrative': 'Plan step 2 after prose.',
            'next_work_orders': [],
            'stop_recommendation': False,
            'input_resolutions': [],
            'repair_resolutions': [],
            'gap_assignments': [],
            'materials_index': None,
            'runtime_gap_resolutions': [],
            # environment_responsibilities omitted
        }
        res2 = SimpleNamespace(
            stop_reason=None, output=partial_plan, output_error=None,
            final_text=json.dumps(partial_plan, ensure_ascii=False),
        )
        archive_final(self.evidence, lead2, res2)
        st2 = record_format_failure(
            self.store, self.evidence, lead2, res2,
            [{'path': '$.environment_responsibilities', 'code': 'required'}],
        )
        self.assertIsNone(st2['mode'])
        self.assertEqual(st2['correction_source_ref'], 'lead-a2-final')
        self.assertEqual(st2['state'], 'pending')

        # Step 2 of recovery (lead-a3): spells out ONLY environment_responsibilities: [].
        f3 = lead_session_fields(self.store, 'task-4', 'lead-a3')
        lead3 = Session(session_id='lead-a3', task_id='task-4', role='lead', **f3)
        self.store.create_session(lead3)
        completed_plan = {**partial_plan, 'environment_responsibilities': []}
        res3 = SimpleNamespace(
            stop_reason=None, output=completed_plan, output_error=None,
            final_text=json.dumps(completed_plan, ensure_ascii=False),
        )
        archive_final(self.evidence, lead3, res3)
        self.assertIsNone(lead_repair_content_problem(self.evidence, lead3, res3, store=self.store))

        # Tampering with substantive progress_narrative relative to lead-a2-final is STILL rejected!
        tampered_plan = {**completed_plan, 'progress_narrative': 'Secretly changed narrative'}
        res3_bad = SimpleNamespace(
            stop_reason=None, output=tampered_plan, output_error=None,
            final_text=json.dumps(tampered_plan, ensure_ascii=False),
        )
        self.assertIsNotNone(lead_repair_content_problem(self.evidence, lead3, res3_bad, store=self.store))

        # Accepting the valid completed_plan via judge_lead_format resolves the format state.
        self.assertIsNone(judge_lead_format(self.store, self.evidence, lead3, res3))
        self.assertEqual(format_state(self.store, lead3)['state'], 'resolved')


if __name__ == '__main__':
    unittest.main()
