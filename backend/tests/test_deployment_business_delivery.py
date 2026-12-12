"""Deployment authors send a compact business envelope, not a full research envelope."""

import json
import tempfile
from types import SimpleNamespace
from pathlib import Path
import unittest

from plumb.contracts.executor import SessionRequest, SessionResult, UsageRecord
from plumb.executor.structured_output import parse_object
from plumb.kernel.artifact_staging import can_stage_artifacts
from plumb.kernel.port_gate import declarative_output_contract
from plumb.kernel.delivery_submission import prepare_submission
from plumb.kernel.expert_policy import bind_exit_gate
from plumb.kernel.gates import gate_delivery
from plumb.kernel.ledger import BudgetLedger
from plumb.contracts.delivery import Delivery
from plumb.kernel.delivery_identity import schema_for_session
from plumb.kernel.format_recovery import claim_format_session, record_format_failure, repair_request
from plumb.kernel.gates import ACCEPTED
from plumb.kernel.records import Task, WorkOrder, Session
from plumb.kernel.store import KernelStore
from plumb.persistence.evidence_store import EvidenceStore
from plumb.persistence.repository import Repository


DEPLOYMENT_PATHS = ('deployment_result.json',)


class DeploymentBusinessDeliveryTest(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.store = KernelStore(Repository(self.root / 'store.db'))
        self.evidence = EvidenceStore(self.root / 'evidence')
        self.store.create_task(Task('task-1', 'product-a', 'deploy before research', 'authorized',
                                    'simulation', status='running'))
        self.work = WorkOrder(
            'wo-deploy', 'task-1', 'Deploy the product.', ('Service is host-verified as ready.',),
            'deployment_engineer', operation='research',
            research_stage='lab:environment:deployment',
            artifact_contract={'required_paths': list(DEPLOYMENT_PATHS)},
        )
        self.store.create_work_order(self.work)

    def _session(self):
        return Session(
            'sess-deploy', 'wo-deploy', 'task-1', 'expert',
            logical_delivery_id='sess-deploy', delivery_contract_version=3,
            acceptance_items=({'id': 'c1', 'text': 'Service is host-verified as ready.'},),
        )

    def _result(self):
        return SessionResult('task-1', {
            'work_order_id': 'wo-deploy',
            'status': 'complete',
            'goal_coverage': [{'criterion_id': 'c1', 'verdict': 'met',
                                'evidence_ref': ['obs-ready'], 'reason': 'Host readiness checks passed.'}],
            'artifact_refs': ['staged-artifact-1'],
        }, UsageRecord(complete=True), final_text='{\"status\":\"complete\"}')

    def test_deployment_author_uses_staging_and_a_compact_required_schema(self):
        session = self._session()
        schema = schema_for_session(self.work, session)
        self.assertEqual(schema['required'], ['work_order_id', 'status', 'goal_coverage', 'artifact_refs'])
        self.assertEqual(schema['properties']['artifacts']['maxItems'], 0)
        self.assertTrue(can_stage_artifacts(self.store, self.work, session))

    def test_missing_protocol_sections_do_not_fail_a_completed_business_delivery(self):
        prepared, diagnostics, problem = prepare_submission(self.evidence, self.work, self._session(), self._result())
        self.assertEqual(diagnostics, ())
        self.assertIsNone(problem)
        self.assertEqual(prepared.output['artifacts'], [])
        self.assertEqual(prepared.output['evidence_produced'], [])

    def test_machine_verified_deployment_result_accepts_the_compact_gate(self):
        self.evidence.put('task-1', 'obs-ready', b'readiness receipt', kind='host_observation')
        result = {
            'server_address': 'http://127.0.0.1:8080/',
            'username': 'admin', 'password': 'password',
            'has_installation_flow': True, 'installation_completed': True,
            'login_verified': True, 'login_page_is_install_state': False,
            'pages_after_login_accessible': True,
        }
        self.evidence.put('task-1', 'artifact-1', json.dumps(result).encode(),
                          kind='expert_artifact')
        artifacts = [{
            'relative_path': 'deployment_result.json',
            'media_type': 'application/json',
            'evidence_refs': ['obs-ready'],
            'artifact_ref': 'artifact-1',
        }]
        prepared, diagnostics, problem = prepare_submission(
            self.evidence, self.work, self._session(), self._result())
        self.assertEqual(diagnostics, ())
        self.assertIsNone(problem)
        outcome = gate_delivery(
            Delivery.from_dict(prepared.output), self.work.acceptance, self.evidence,
            'task-1', BudgetLedger(), expected_work_order_id='wo-deploy', work_order=self.work,
            artifacts=tuple(artifacts), static_checks=(),
        )
        self.assertEqual(outcome.disposition, ACCEPTED)
        self.assertFalse(any(row['semantic_review_required'] for row in outcome.checks))

    def test_lead_format_recovery_tolerates_a_prose_prefix_and_missing_colon(self):
        output = {
            'work_order_id': 'wo-deploy', 'status': 'complete',
            'goal_coverage': [], 'artifact_refs': ['staged-artifact-1'],
        }
        self.assertEqual(parse_object('Hmm\n' + json.dumps(output)), output)
        self.assertEqual(parse_object('{"work_order_id" "wo-deploy"}'),
                         {'work_order_id': 'wo-deploy'})

    def test_deployment_author_binds_a_business_contract_without_exit_gate(self):
        bound = bind_exit_gate(self.work, {
            'artifacts': {'required_paths': list(DEPLOYMENT_PATHS)},
            'exit_gate': {'id': 'gate-deployment_engineer', 'items': [{'id': 'g1'}]},
            'forbidden': ('self_declare_achieved',),
        })
        self.assertEqual(bound.expert_exit_gate, {})
        self.assertEqual(bound.artifact_contract['required_paths'], list(DEPLOYMENT_PATHS))

    def _create_recovery_author(self, session_id='sess-old', contract_version=3):
        SessionType = type(self._session())
        self.store.create_session(SessionType(
            session_id, 'wo-deploy', 'task-1', 'expert',
            delivery_contract_version=contract_version,
            acceptance_items=({'id': 'c1', 'text': 'Service is host-verified as ready.'},),
            logical_delivery_id=session_id, delivery_round=1, agent_id='agent-deploy',
        ))
        self.evidence.put('task-1', session_id + '-final',
                          b'Hmm{"work_order_id" "wo-deploy", "status":"complete"}',
                          kind='session_final_raw')
        self.store._repo.save('agents', 'agent-deploy', {
            'agent_id': 'agent-deploy', 'task_id': 'task-1', 'work_order_id': 'wo-deploy',
            'thread_id': 'thread-deploy', 'tool_contract': {
                'version': 3, 'dynamic_tools': (), 'documentation_search': False,
                'capability_request': None, 'network_access': True,
            }, 'status': 'running', 'active_session_id': session_id,
        }, 0)
        return session_id

    def _session_request(self):
        return SessionRequest('task-1', '/tmp/session', '/tmp/taskpack.json',
                              'prior prompt', output_schema={},
                              tool_profile='legacy', tool_contract_version=3,
                              network_access=True, documentation_search=False)

    def test_new_deployment_bad_json_opens_one_business_finalization(self):
        source_id = self._create_recovery_author()
        stored = self.store.load_session(source_id)
        state = record_format_failure(
            self.store, self.evidence, stored.record,
            SimpleNamespace(output=None, output_error='invalid JSON', stop_reason=None,
                             final_text='Hmm{"work_order_id" "wo-deploy", "status":"complete"}'),
            [{'path': '$', 'code': 'json_syntax', 'message': 'invalid JSON'}])
        self.assertEqual(state['mode'], 'substantive_finalization')
        self.assertEqual(state['recovery_cause'], 'unrecoverable_deployment_business_final')
        self.assertEqual(state['staged_artifacts'], [])
        claimed = claim_format_session(self.store, self.work, 'sess-finalization')
        self.assertEqual(claimed['repair_of_session_id'], source_id)
        retry_record = stored.record.__class__(
            'sess-finalization', 'wo-deploy', 'task-1', 'expert',
            logical_delivery_id=source_id, delivery_round=1, format_revision=1,
            repair_of_session_id=source_id, delivery_contract_version=3,
            acceptance_items=stored.record.acceptance_items)
        self.store.create_session(retry_record)
        request = repair_request(self.store, self.evidence, retry_record, self._session_request())
        self.assertEqual(request.thread_id, 'thread-deploy')
        self.assertIn('business keys work_order_id,status,goal_coverage,artifact_refs', request.prompt)
        self.assertIn('single fixed deployment_result.json file', request.prompt)

    def test_old_deployment_content_rejected_migrates_without_staged_files(self):
        source_id = self._create_recovery_author(contract_version=1)
        self.store.append_delivery('del-999', {
            'delivery_id': 'del-999', 'work_order_id': 'wo-deploy',
            'session_id': source_id, 'attempt': 1, 'disposition': 'blocked',
            'output': {}, 'raw_output': 'Hmm{}',
        })
        self.store._repo.save('delivery_formats', source_id, {
            'task_id': 'task-1', 'work_order_id': 'wo-deploy', 'role': 'expert',
            'logical_delivery_id': source_id, 'source_session_id': source_id,
            'delivery_round': 1, 'format_revision': 0, 'max_repairs': 2,
            'delivery_contract_version': 1,
            'acceptance_items': [{'id': 'c1', 'text': 'Service is host-verified as ready.'}],
            'state': 'content_rejected', 'current_session_id': None,
            'reason': ('protocol_content_unrecoverable: Original final text cannot be isolated '
                       'as JSON fields and values without discarding content; a new substantive '
                       'reply is required.'), 'diagnostics': [
                {'path': '$', 'code': 'json_syntax', 'message': 'invalid JSON'}],
        }, 0)
        claimed = claim_format_session(self.store, self.work, 'sess-finalization')
        self.assertEqual(claimed['format_revision'], 1)
        self.assertEqual(claimed['delivery_contract_version'], 3)
        state, _ = self.store._repo.load('delivery_formats', source_id)
        self.assertEqual(state['mode'], 'substantive_finalization')
        self.assertEqual(state['recovery_cause'], 'unrecoverable_deployment_business_final')
        self.assertEqual(state['state'], 'running')
        self.assertEqual(state['current_session_id'], 'sess-finalization')

    def test_deployment_profile_declares_the_single_fixed_file(self):
        text = (Path(__file__).resolve().parents[2] / 'backend/src/plumb/modules/knowledge/content/experts/deployment_engineer/AGENTS.md').read_text()
        self.assertEqual(declarative_output_contract('deployment_engineer')['required_paths'],
                         list(DEPLOYMENT_PATHS))
        self.assertIn('必填顶层键恰好为：`work_order_id,status,goal_coverage,artifact_refs`', text)


if __name__ == '__main__':
    unittest.main()
