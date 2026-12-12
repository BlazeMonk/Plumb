"""Sprint 3 (Track 3D) regression suite:
- host_calls protocol self-correction limits >= 10 + field diff guidance
- runtime_failures bounded 1x auto-retry + thread retirement on repeated_invalid_tool_arguments
- lossless internal-whitespace normalization of evidence_refs (artifact_staging + delivery_identity)
- L0 infra exit_gate_coverage exemption (extractor, code_restorer, api_extractor)
- research expert unknown exit_gate item_id -> format_repair (format_invalid=True, 0 attempt_failures)
- flexible not_applicable exit_gate verdicts & status='candidate' compatibility alias
- advisory runtime_prerequisite_gaps on completed main-line deliveries (incl. dag:* / product:*)
- partial-usable accepted_with_gaps publication (code_restorer & api_extractor) + zero-restoration guard
- port_gate automatic detected_stacks + 'source_readable' capability + relaxed interface_location.json & auth_auditor empty CSVs
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
import shutil
import tempfile
from types import SimpleNamespace
import unittest

from plumb.contracts.delivery import Delivery
from plumb.contracts.executor import SessionResult, UsageRecord
from plumb.contracts.io_registry import FileRule, OutputSlot, PortType
from plumb.contracts.tool_errors import ToolArgumentError
from plumb.executor.base import ExecutorError
from plumb.executor.host_calls import (
    EMPTY_ARTIFACT_FAILURE_LIMIT,
    MAX_PROTOCOL_FAILURES,
    SAME_ARGUMENT_FAILURE_LIMIT,
    _call_tool,
    _check_repeated_failure,
    answer_tool,
)
from plumb.kernel import IdSequencer, KernelStore, statuses
from plumb.kernel.agents import AGENTS, attempt_failures, bind_runtime, prepare_agent
from plumb.kernel.artifact_staging import (
    normalize_submit_args,
    stage_artifact,
    stage_artifact_batch,
    staged_submissions,
)
from plumb.kernel.assigned_inputs import (
    is_inventory_handoff_extraction,
    restoration_completion_problem,
)
from plumb.kernel.delivery_identity import (
    normalize_delivery_output,
    normalize_reference_id,
    schema_for_session,
)
from plumb.kernel.delivery_record import append_delivery
from plumb.kernel.delivery_submission import prepare_submission, protocol_outcome
from plumb.kernel.expert_policy import bind_exit_gate
from plumb.kernel.format_recovery import record_format_failure, repair_content_problem
from plumb.kernel.gates import ACCEPTED, BLOCKED, PARTIAL, REVIEW_REQUIRED, GateOutcome, gate_delivery
from plumb.kernel.ledger import BudgetLedger
from plumb.kernel.port_bus import list_packets, resolve_inputs_for_expert
from plumb.kernel.port_gate import (
    _validate_slot_rules,
    extract_packet_capabilities_and_meta,
    validate_expert_outputs,
)
from plumb.kernel.port_publication import publish_delivery_ports_and_ledger
from plumb.kernel.records import Session, Task, WorkOrder
from plumb.kernel.runtime_failures import (
    MAX_EXPERT_TOOL_ARGUMENT_RETRIES,
    execution_failures,
    record_failure,
    retry_wait_reason,
    settle_failed_session,
)
from plumb.kernel.runtime_prerequisites import gap_request_outcome, runtime_gaps_allowed
from plumb.kernel.store import Stored
from plumb.persistence.evidence_store import EvidenceStore
from plumb.persistence.repository import Repository


class _ToolState:
    def __init__(self, thread_id='th-1', turn_id='turn-1'):
        self.thread_id = thread_id
        self.turn_id = turn_id
        self.completed = None
        self.turns = {}
        self.invalid_tool_calls = {}
        self.invalid_tool_call_counts = {}
        self.invalid_tool_call_ids = set()
        self.successful_tool_call_ids = set()
        self.successful_tool_calls = {}
        self.published = []
        self.publisher = SimpleNamespace(emit=lambda *a, **kw: self.published.append((a, kw)))


class _FakeTransport:
    def __init__(self):
        self.messages = []

    def write(self, payload):
        self.messages.append(payload)


class Sprint3GatesAndPartialUsableTest(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp(prefix='plumb_sprint3_3d_'))
        self.evidence = EvidenceStore(self.tmp / 'evidence')
        self.store = KernelStore(Repository(self.tmp / 'plumb.db'))
        self.ids = IdSequencer()
        self.task = Task(
            'task-s3',
            'prod-s3',
            'audit prod-s3',
            'authorized',
            'simulation_only',
            status=statuses.RUNNING,
        )
        self.store.create_task(self.task)
        self.store.append_event(self.ids.mint('evt'), {
            'kind': 'dag_task_registered',
            'task_id': 'task-s3',
            'regime': 'DAG',
            'simulation': True,
        })

    def tearDown(self) -> None:
        shutil.rmtree(self.tmp, ignore_errors=True)

    def _put_artifact(self, ref: str, rel_path: str, payload: bytes | str, *, evidence_refs=()) -> dict:
        raw = payload if isinstance(payload, bytes) else payload.encode('utf-8')
        self.evidence.put('task-s3', ref, raw, kind='staged_artifact')
        return {
            'relative_path': rel_path,
            'artifact_ref': ref,
            'media_type': 'application/json' if rel_path.endswith('.json') else 'text/plain',
            'sha256': hashlib.sha256(raw).hexdigest(),
            'bytes': len(raw),
            'evidence_refs': list(evidence_refs),
        }

    # ------------------------------------------------------------------
    # 1. host_calls: protocol limit >= 10 + field diff guidance
    # ------------------------------------------------------------------
    def test_01_host_calls_allows_at_least_10_self_corrections_with_field_diff_guidance(self) -> None:
        self.assertGreaterEqual(MAX_PROTOCOL_FAILURES, 12)
        self.assertGreaterEqual(SAME_ARGUMENT_FAILURE_LIMIT, 10)
        self.assertGreaterEqual(EMPTY_ARTIFACT_FAILURE_LIMIT, 10)

        tool_spec = {
            'name': 'plumb_artifact_submit',
            'inputSchema': {
                'type': 'object',
                'required': ['relative_path', 'media_type', 'evidence_refs'],
                'properties': {
                    'relative_path': {'type': 'string'},
                    'media_type': {'type': 'string'},
                    'content': {'type': 'string'},
                    'source': {'type': 'object'},
                    'evidence_refs': {'type': 'array'},
                },
            },
        }

        def failing_call_tool(tool, arguments, call_id):
            raise ToolArgumentError(
                "Host tool fields: missing ['media_type', 'evidence_refs']; extra ['bad_key'].",
                field='$',
                missing=['media_type', 'evidence_refs'],
                extra=['bad_key'],
            )

        request = SimpleNamespace(
            role='expert',
            tool_profile='legacy',
            dynamic_tools=(tool_spec,),
            call_tool=failing_call_tool,
            tool_result_projection=None,
        )
        state = _ToolState()
        transport = _FakeTransport()
        runtime = SimpleNamespace(
            request=request,
            state=state,
            transport=transport,
            _cancelled=lambda: False,
        )

        # 2 consecutive identical invalid calls MUST NOT kill the session (and up to 9 must succeed)
        for i in range(1, SAME_ARGUMENT_FAILURE_LIMIT):
            msg = {
                'id': i,
                'params': {
                    'tool': 'plumb_artifact_submit',
                    'callId': f'call-same-{i}',
                    'threadId': 'th-1',
                    'turnId': 'turn-1',
                    'arguments': {'relative_path': 'report.md', 'bad_key': 'x'},
                },
            }
            answer_tool(runtime, msg)
        self.assertEqual(len(transport.messages), SAME_ARGUMENT_FAILURE_LIMIT - 1)
        body = json.loads(transport.messages[-1]['result']['contentItems'][0]['text'])
        self.assertEqual(body['validation']['missing'], ['media_type', 'evidence_refs'])
        self.assertEqual(body['validation']['extra'], ['bad_key'])
        self.assertEqual(
            body['validation']['allowed_fields'],
            ['content', 'evidence_refs', 'media_type', 'relative_path', 'source'],
        )
        self.assertIn("missing=['media_type', 'evidence_refs']", body['guidance'])
        self.assertIn("extra=['bad_key']", body['guidance'])
        self.assertIn("allowed_fields=['content', 'evidence_refs', 'media_type', 'relative_path', 'source']", body['guidance'])

        # The 10th identical invalid call raises ExecutorError
        with self.assertRaisesRegex(ExecutorError, 'Repeated invalid arguments'):
            answer_tool(runtime, {
                'id': 99,
                'params': {
                    'tool': 'plumb_artifact_submit',
                    'callId': 'call-same-10',
                    'threadId': 'th-1',
                    'turnId': 'turn-1',
                    'arguments': {'relative_path': 'report.md', 'bad_key': 'x'},
                },
            })

        # Distinct invalid arguments get >= 10 (11) in-session self-corrections before MAX_PROTOCOL_FAILURES (12)
        state2 = _ToolState()
        output, success = _call_tool(
            request,
            {'tool': 'plumb_artifact_submit', 'callId': 'c0', 'arguments': {'bad_key': 0}},
        )
        self.assertFalse(success)
        for i in range(1, MAX_PROTOCOL_FAILURES):
            _check_repeated_failure(
                state2,
                {'tool': 'plumb_artifact_submit', 'callId': f'diff-{i}', 'arguments': {'bad_key': i}},
                output,
                False,
            )
        with self.assertRaisesRegex(ExecutorError, 'Repeated invalid arguments'):
            _check_repeated_failure(
                state2,
                {'tool': 'plumb_artifact_submit', 'callId': 'diff-12', 'arguments': {'bad_key': 12}},
                output,
                False,
            )

        # Custom failure_limit override works cleanly for unit testing
        state_override = _ToolState()
        _check_repeated_failure(
            state_override,
            {'tool': 'plumb_artifact_submit', 'callId': 'ov-1', 'arguments': {'x': 1}},
            output,
            False,
            failure_limit=2,
        )
        with self.assertRaisesRegex(ExecutorError, 'Repeated invalid arguments'):
            _check_repeated_failure(
                state_override,
                {'tool': 'plumb_artifact_submit', 'callId': 'ov-2', 'arguments': {'x': 1}},
                output,
                False,
                failure_limit=2,
            )

    # ------------------------------------------------------------------
    # 2. runtime_failures: 1x bounded auto-retry + thread retirement
    # ------------------------------------------------------------------
    def test_02_runtime_failures_bounded_auto_retry_on_repeated_invalid_tool_arguments(self) -> None:
        self.assertEqual(MAX_EXPERT_TOOL_ARGUMENT_RETRIES, 1)
        self.store.create_work_order(WorkOrder(
            'wo-tool-err', 'task-s3', 'extract routes', ('deliver inventory',),
            'api_extractor', status=statuses.RUNNING, attempts=1, operation='research',
        ))

        def fail_args(sess_id: str, thread_id: str, now: float, *, cleanup_confirmed: bool = True):
            sess = Session(sess_id, 'wo-tool-err', 'task-s3', 'expert', status=statuses.SESSION_RUNNING)
            self.store.create_session(sess)
            agent = prepare_agent(self.store, self.ids, sess_id, 'api_extractor')
            bind_runtime(self.store, sess_id, {'thread_id': thread_id, 'turn_id': f'turn-{sess_id}'})
            err = ExecutorError(
                'Repeated invalid arguments for plumb_artifact_submit: missing required keys',
                cleanup_confirmed=cleanup_confirmed,
                diagnostics={
                    'phase': 'turn/stream',
                    'error_kind': 'repeated_invalid_tool_arguments',
                    'code': 'invalid_tool_arguments',
                    'tool': 'plumb_artifact_submit',
                    'validation': {
                        'missing': ['media_type', 'evidence_refs'],
                        'extra': ['path'],
                        'allowed_fields': ['content', 'evidence_refs', 'media_type', 'relative_path', 'source'],
                    },
                    'guidance': 'Remove unexpected keys ["path"] and supply required keys.',
                    'turn_start_attempted': True,
                },
            )
            loaded = self.store.load_session(sess_id)
            failure = record_failure(self.store, loaded.record, err, now)
            settle_failed_session(self.store, loaded, err, failure)
            return failure, agent['agent_id']

        # First failure -> auto-retried once with clean retired thread and error summary
        f1, agent_id = fail_args('sess-ta-1', 'thread-ta-1', 100.0)
        self.assertTrue(f1['retryable_tool_arguments'])
        self.assertEqual(f1['tool_argument_failures'], 1)
        self.assertEqual(f1['retry_at'], 102.0)
        self.assertIn('plumb_artifact_submit', f1['last_tool_error_summary'])
        self.assertIn('media_type', f1['last_tool_error_summary'])

        wo = self.store.load_work_order('wo-tool-err').record
        self.assertEqual((wo.status, wo.waiting_for), (statuses.PENDING, 'startup_retry'))
        self.assertIn('上次工具参数报错摘要', wo.wait_reason)
        self.assertIn('media_type', wo.wait_reason)

        wait_msg = retry_wait_reason(self.store, 'task-s3', wo, 101.0)
        self.assertIsNotNone(wait_msg)
        self.assertIn('工具参数校验连续失败', wait_msg)

        agent_row = self.store._repo.load(AGENTS, agent_id)[0]
        self.assertIsNone(agent_row['thread_id'])
        self.assertEqual(agent_row['prior_threads'][-1]['thread_id'], 'thread-ta-1')
        self.assertEqual(agent_row['prior_threads'][-1]['reason'], 'repeated_invalid_tool_arguments')
        self.assertIn('plumb_artifact_submit', agent_row['prior_threads'][-1]['last_tool_error_summary'])

        # Second failure -> exhausted -> BLOCKED
        stored_wo = self.store.load_work_order('wo-tool-err')
        self.store.save_work_order(Stored(
            stored_wo.record.with_status(statuses.RUNNING).with_attempt(),
            stored_wo.revision,
        ))
        f2, _ = fail_args('sess-ta-2', 'thread-ta-2', 110.0)
        self.assertEqual(f2['tool_argument_failures'], 2)
        self.assertIsNone(f2['retry_at'])
        self.assertEqual(self.store.load_work_order('wo-tool-err').record.status, statuses.BLOCKED)
        self.assertEqual(execution_failures(self.store, 'task-s3', now=115.0)[-1]['retry_state'], 'exhausted')

    # ------------------------------------------------------------------
    # 3. evidence_refs lossless internal-whitespace normalization
    # ------------------------------------------------------------------
    def test_03_evidence_refs_whitespace_normalized_without_forging_nonexistent_ids(self) -> None:
        self.evidence.put('task-s3', 'host-observation-42', b'real observation bytes', kind='host_observation')
        self.evidence.put('task-s3', 'staged-artifact-7', b'{"ok":true}', kind='staged_expert_artifact')

        # Direct helper checks
        self.assertEqual(
            normalize_reference_id(' host-observation- 42 ', evidence=self.evidence, task_id='task-s3'),
            'host-observation-42',
        )
        # Nonexistent ID stays unfabricated when evidence store is passed
        self.assertEqual(
            normalize_reference_id('host-observation- 999', evidence=self.evidence, task_id='task-s3'),
            'host-observation- 999',
        )
        # Unsafe characters are never compacted
        self.assertEqual(
            normalize_reference_id('../etc/ passwd', evidence=self.evidence, task_id='task-s3'),
            '../etc/ passwd',
        )

        # Artifact staging normalizes real IDs and preserves nonexistent IDs for strict rejection
        wo = WorkOrder(
            'wo-stage', 'task-s3', 'stage artifact', ('deliver note',),
            'extractor', status=statuses.RUNNING, operation='research',
            artifact_contract={'required_paths': []},
        )
        self.store.create_work_order(wo)
        sess = Session(
            'sess-stage', 'wo-stage', 'task-s3', 'expert',
            status=statuses.SESSION_RUNNING,
            logical_delivery_id='sess-stage',
            delivery_contract_version=3,
            acceptance_items=({'id': 'c1', 'text': 'deliver note'},),
        )
        self.store.create_session(sess)

        staged = stage_artifact(
            self.store, self.evidence, self.ids, sess,
            {
                'relative_path': 'notes.txt',
                'media_type': 'text/plain',
                'content': 'verified',
                'evidence_refs': ['host-observation- 42'],
            },
            call_id='call-stage-1',
        )
        self.assertEqual(staged['status'], 'succeeded')
        subs = staged_submissions(self.store, self.evidence, sess, [staged['artifact_ref']])
        self.assertEqual(subs[0]['evidence_refs'], ['host-observation-42'])

        # Batch staging also normalizes evidence_refs
        batch_res = stage_artifact_batch(
            self.store, self.evidence, self.ids, sess,
            {
                'source': {'kind': 'lab_file', 'source_ref': 'sess-stage', 'path': 'out/artifact_batch_plan.json'},
                'evidence_refs': [' host-observation-\t42 '],
            },
            call_id='call-batch-1',
            prepared=[{
                'path': 'out/a.txt',
                'relative_path': 'a.txt',
                'media_type': 'text/plain',
                'data': b'hello',
            }],
        )
        self.assertEqual(batch_res['status'], 'succeeded')
        batch_subs = staged_submissions(self.store, self.evidence, sess, batch_res['artifact_refs'])
        self.assertEqual(batch_subs[0]['evidence_refs'], ['host-observation-42'])

        # normalize_submit_args without evidence still never causes fake IDs to pass gate_delivery
        norm_args = normalize_submit_args({
            'relative_path': 'x.txt',
            'media_type': 'text/plain',
            'content': 'x',
            'evidence_refs': ['host-observation- 42', 'fake-obs- 999'],
        })
        self.assertEqual(norm_args['evidence_refs'], ['host-observation-42', 'fake-obs-999'])

        # Delivery normalization + gate_delivery: real ID passes, forged ID is strictly BLOCKED!
        good_output = {
            'work_order_id': 'wo-stage',
            'status': 'complete',
            'findings': ['checked'],
            'goal_coverage': [{
                'criterion_id': 'c1',
                'verdict': 'met',
                'evidence_ref': ['host-observation- 42'],
                'reason': 'observed directly',
            }],
            'open_items': [],
            'evidence_produced': [],
            'material_dependencies': [],
            'exit_gate_coverage': [],
            'artifacts': [],
            'artifact_refs': ['staged-artifact- 7'],
            'external_input_requests': [],
            'runtime_prerequisite_gaps': [],
            'host_control_waits': [],
        }
        normalized_good = normalize_delivery_output(good_output, wo, sess, evidence=self.evidence)
        self.assertEqual(normalized_good['goal_coverage'][0]['evidence_ref'], ['host-observation-42'])
        self.assertEqual(normalized_good['artifact_refs'], ['staged-artifact-7'])
        # Raw output remains untouched
        self.assertEqual(good_output['goal_coverage'][0]['evidence_ref'], ['host-observation- 42'])

        outcome_good = gate_delivery(
            Delivery.from_dict(normalized_good), wo.acceptance, self.evidence,
            'task-s3', BudgetLedger(), expected_work_order_id='wo-stage', work_order=wo,
            store=self.store,
        )
        self.assertEqual(outcome_good.disposition, ACCEPTED)

        forged_output = {
            **good_output,
            'goal_coverage': [{
                'criterion_id': 'c1',
                'verdict': 'met',
                'evidence_ref': ['host-observation- 999'],
                'reason': 'fabricated',
            }],
        }
        normalized_forged = normalize_delivery_output(forged_output, wo, sess)
        outcome_forged = gate_delivery(
            Delivery.from_dict(normalized_forged), wo.acceptance, self.evidence,
            'task-s3', BudgetLedger(), expected_work_order_id='wo-stage', work_order=wo,
            store=self.store,
        )
        self.assertEqual(outcome_forged.disposition, BLOCKED)
        self.assertIn('does not exist', outcome_forged.reason)

    # ------------------------------------------------------------------
    # 4. L0 infra exit_gate exemption + partial-usable publication + zero-restoration guard
    # ------------------------------------------------------------------
    def test_04_infra_experts_exempt_from_manual_exit_gate_and_partial_usable_publishes(self) -> None:
        fake_policy = {
            'artifacts': {'required_paths': []},
            'exit_gate': {
                'id': 'gate-legacy-10',
                'items': [{'id': f'g{i}', 'assert': f'rule {i}', 'check_kind': 'manual'} for i in range(1, 11)],
            },
            'forbidden': ('self_declare_achieved',),
        }
        for expert_id, stage in (
            ('extractor', 'dag:extract'),
            ('code_restorer', 'dag:code_restorer'),
            ('api_extractor', 'dag:interface_extraction'),
        ):
            wo = WorkOrder(
                f'wo-{expert_id}', 'task-s3', f'run {expert_id}', ('complete handoff',),
                expert_id, operation='research', research_stage=stage,
            )
            bound = bind_exit_gate(wo, fake_policy, store=self.store, evidence=self.evidence)
            self.assertEqual(bound.expert_exit_gate, {}, f'{expert_id} must be exempt from manual exit_gate')

        self.evidence.put('task-s3', 'obs-cr-1', b'decompiled 8 of 10 jars', kind='host_observation')

        # (A) code_restorer with restored_primary=8, unresolved=2 + legacy bogus g1/g4 exit_gate_coverage -> ACCEPTED_WITH_GAPS!
        wo_cr = bind_exit_gate(
            WorkOrder(
                'wo-cr-partial', 'task-s3', 'restore jars', ('restore business source',),
                'code_restorer', operation='research', research_stage='dag:code_restorer',
            ),
            {'artifacts': {'required_paths': ['restored_code/*/location.json']}, 'exit_gate': fake_policy['exit_gate']},
            store=self.store,
            evidence=self.evidence,
        )
        self.store.create_work_order(wo_cr)
        partial_loc = {
            'coverage_contract': 'restoration-coverage/v3',
            'artifact_id': 'core-app',
            'source_root_abs': '/home/product/out/restored_code/core-app/src',
            'detected_stacks': ['java'],
            'carrier_closure': {
                'primary_code_carrier_count': 10,
                'restored_primary_carrier_count': 8,
                'unresolved_primary_carrier_count': 2,
                'unknown_code_carrier_count': 0,
            },
        }
        cr_art = self._put_artifact(
            'ar-cr-partial', 'restored_code/core-app/location.json',
            json.dumps(partial_loc), evidence_refs=['obs-cr-1'],
        )
        cr_delivery = Delivery.from_dict({
            'work_order_id': 'wo-cr-partial',
            'status': 'complete',
            'findings': ['Restored 8/10 primary jars'],
            'goal_coverage': [{
                'criterion_id': 'restore business source',
                'verdict': 'met',
                'evidence_ref': ['obs-cr-1'],
                'reason': '8 primary carriers restored under source_root_abs; 2 obfuscated jars logged.',
            }],
            'open_items': ['2 obfuscated third-party native wrappers left unresolved'],
            'evidence_produced': [],
            'material_dependencies': [],
            # Even if the model wrote stale g1/g4 exit_gate_coverage rows, L0 gate ignores them!
            'exit_gate_coverage': [{
                'gate_id': 'gate-code_restorer',
                'item_id': 'g1',
                'verdict': 'met',
                'reason': 'legacy habit',
                'evidence_refs': ['obs-cr-1'],
                'artifact_paths': [],
            }],
            'artifacts': [],
            'artifact_refs': [],
            'external_input_requests': [],
            'runtime_prerequisite_gaps': [],
        })
        outcome_cr = gate_delivery(
            cr_delivery, wo_cr.acceptance, self.evidence, 'task-s3', BudgetLedger(),
            expected_work_order_id='wo-cr-partial', work_order=wo_cr,
            artifacts=(cr_art,), store=self.store,
        )
        self.assertEqual(outcome_cr.disposition, ACCEPTED, outcome_cr.reason)
        self.assertTrue(outcome_cr.accepted_with_gaps)
        self.assertIn('accepted_with_gaps', outcome_cr.reason)

        pkts_cr = publish_delivery_ports_and_ledger(
            self.store, self.evidence, self.ids, wo_cr, 'sess-cr-1', 'del-cr-1', [cr_art],
        )
        self.assertEqual(len(pkts_cr), 1)
        self.assertEqual(pkts_cr[0]['port_type'], PortType.RESTORED_SOURCE_TREE.value)
        self.assertIn('source_readable', pkts_cr[0]['capabilities'])
        self.assertEqual(pkts_cr[0]['summary_meta']['detected_stacks'], ['java'])

        # (B) code_restorer with ZERO restoration (restored_primary=0, unresolved=5) MUST stay PARTIAL!
        zero_loc = {
            **partial_loc,
            'carrier_closure': {
                'primary_code_carrier_count': 5,
                'restored_primary_carrier_count': 0,
                'unresolved_primary_carrier_count': 5,
                'unknown_code_carrier_count': 0,
            },
        }
        cr_zero_art = self._put_artifact(
            'ar-cr-zero', 'restored_code/core-app/location.json',
            json.dumps(zero_loc), evidence_refs=['obs-cr-1'],
        )
        self.assertIsNotNone(
            restoration_completion_problem(cr_delivery, wo_cr, (cr_zero_art,), self.evidence, 'task-s3')
        )
        outcome_zero = gate_delivery(
            cr_delivery, wo_cr.acceptance, self.evidence, 'task-s3', BudgetLedger(),
            expected_work_order_id='wo-cr-partial', work_order=wo_cr,
            artifacts=(cr_zero_art,), store=self.store,
        )
        self.assertEqual(outcome_zero.disposition, PARTIAL)

        # (C) api_extractor in dag:* with coverage_state='partial' + open_gaps + extra metadata keys -> ACCEPTED_WITH_GAPS!
        wo_api = bind_exit_gate(
            WorkOrder(
                'wo-api-dag', 'task-s3', 'extract APIs', ('produce interface inventory',),
                'api_extractor', operation='research', research_stage='dag:interface_extraction',
            ),
            {'artifacts': {'required_paths': []}, 'exit_gate': fake_policy['exit_gate']},
            store=self.store,
            evidence=self.evidence,
        )
        self.assertTrue(is_inventory_handoff_extraction(wo_api))
        self.store.create_work_order(wo_api)
        api_loc = {
            'schema': 'interface-inventory/v1',
            'inventory_dir_abs': '/home/product/sess-api/out/interfaces',
            'shard_count': 1,
            'interface_count': 45,
            'protocol_counts': {'http': 40, 'ws': 5},
            'sample_interface_id': 'api_0001',
            'coverage_state': 'partial',
            'open_gaps': [
                'OSGi dynamic servlet registrations pending runtime dump',
                {'gap_id': 'g-rpc', 'reason': 'reflection-registered RPC endpoints'},
            ],
            'evidence_refs': ['obs-cr-1'],
            # Harmless extra metadata keys allowed!
            'notes': 'generated from restored tree',
            'version': 1,
            'generated_at': '2026-12-03T08:00:00Z',
            'detected_stacks': ['java'],
        }
        api_art = self._put_artifact(
            'ar-api-dag', 'interface_location.json',
            json.dumps(api_loc), evidence_refs=['obs-cr-1'],
        )
        api_delivery = Delivery.from_dict({
            'work_order_id': 'wo-api-dag',
            'status': 'partial',
            'findings': ['Extracted 45 interfaces across 1 shard'],
            'goal_coverage': [{
                'criterion_id': 'produce interface inventory',
                'verdict': 'met',
                'evidence_ref': ['obs-cr-1'],
                'reason': 'Core interfaces sharded; remaining dynamic registrations listed in open_gaps.',
            }],
            'open_items': ['OSGi dynamic routes unexpanded'],
            'evidence_produced': [],
            'material_dependencies': [],
            'exit_gate_coverage': [],
            'artifacts': [],
            'artifact_refs': [],
            'external_input_requests': [],
            'runtime_prerequisite_gaps': [],
        })
        outcome_api = gate_delivery(
            api_delivery, wo_api.acceptance, self.evidence, 'task-s3', BudgetLedger(),
            expected_work_order_id='wo-api-dag', work_order=wo_api,
            artifacts=(api_art,), store=self.store,
        )
        self.assertEqual(outcome_api.disposition, ACCEPTED, outcome_api.reason)
        self.assertTrue(outcome_api.accepted_with_gaps)
        pkts_api = publish_delivery_ports_and_ledger(
            self.store, self.evidence, self.ids, wo_api, 'sess-api-1', 'del-api-1', [api_art],
        )
        self.assertEqual(len(pkts_api), 1)
        self.assertEqual(pkts_api[0]['port_type'], PortType.ROUTE_REGISTRY.value)
        self.assertEqual(pkts_api[0]['summary_meta']['detected_stacks'], ['java'])
        self.assertTrue(any(p.port_type == PortType.ROUTE_REGISTRY.value for p in list_packets(self.store, 'task-s3')))

    # ------------------------------------------------------------------
    # 5. Research expert: unknown exit_gate item_id -> format_repair, not_applicable, status='candidate'
    # ------------------------------------------------------------------
    def test_05_research_expert_exit_gate_format_repair_not_applicable_and_candidate_status(self) -> None:
        self.evidence.put('task-s3', 'obs-res-1', b'checked codebase, no .NET or IP allowlist', kind='host_observation')
        gate = {
            'id': 'gate-research',
            'items': (
                {'id': 'g2', 'assert': 'Verify .NET binary assemblies if present.', 'check_kind': 'schema'},
                {'id': 'g3', 'assert': 'Verify IP allowlist / server session store controls.', 'check_kind': 'evidence_ref'},
                {'id': 'g4', 'assert': 'Always-mandatory item.', 'check_kind': 'schema', 'applicability': 'always'},
            ),
        }
        wo = WorkOrder(
            'wo-res', 'task-s3', 'audit target', ('audit complete',),
            'vuln_sqli', operation='research', research_stage='dag:static',
            expert_exit_gate=gate, attempts=1,
        )
        self.store.create_work_order(wo)
        sess = Session(
            'sess-res-1', 'wo-res', 'task-s3', 'expert',
            logical_delivery_id='sess-res-1', delivery_round=1,
            delivery_contract_version=3,
            acceptance_items=({'id': 'c1', 'text': 'audit complete'},),
        )
        self.store.create_session(sess)

        # (A) Unknown/misspelled exit_gate item_id ('g99') -> format_repair (format_invalid=True, 0 attempt_failures!)
        bad_id_output = {
            'work_order_id': 'wo-res',
            'status': 'complete',
            'findings': [],
            'goal_coverage': [{
                'criterion_id': 'c1', 'verdict': 'met',
                'evidence_ref': ['obs-res-1'], 'reason': 'done',
            }],
            'open_items': [],
            'evidence_produced': [],
            'material_dependencies': [],
            'exit_gate_coverage': [
                {'gate_id': 'gate-research', 'item_id': 'g99', 'verdict': 'met',
                 'reason': 'typo item id', 'evidence_refs': ['obs-res-1'], 'artifact_paths': []},
            ],
            'artifacts': [],
            'artifact_refs': [],
            'external_input_requests': [],
            'runtime_prerequisite_gaps': [],
            'host_control_waits': [],
        }
        self.evidence.put('task-s3', 'sess-res-1-final', json.dumps(bad_id_output).encode(), kind='session_final_raw')
        res = SessionResult('task-s3', bad_id_output, UsageRecord(complete=True))
        res_prep, diagnostics, problem = prepare_submission(self.evidence, wo, sess, res, store=self.store)
        self.assertTrue(any(d['path'] == '$.exit_gate_coverage[0].item_id' for d in diagnostics), diagnostics)
        # Even when combined with another structural diagnostic so correction_outcome skips, record_format_failure stays 'pending'!
        combined_diags = (*diagnostics, {'path': '$.notes', 'code': 'unknown_field'})
        fmt_state = record_format_failure(self.store, self.evidence, sess, res_prep, combined_diags)
        self.assertEqual(fmt_state['state'], 'pending')

        # Direct gate_delivery with unknown item_id also marks format_state='pending' (so format_invalid=True, 0 attempt_failures)
        direct_bad_delivery = Delivery.from_dict({
            **bad_id_output,
            'goal_coverage': [{
                'criterion_id': 'audit complete', 'verdict': 'met',
                'evidence_ref': ['obs-res-1'], 'reason': 'done',
            }],
        })
        outcome_bad_id = gate_delivery(
            direct_bad_delivery, wo.acceptance, self.evidence, 'task-s3', BudgetLedger(),
            expected_work_order_id='wo-res', work_order=wo, store=self.store,
        )
        self.assertEqual(outcome_bad_id.disposition, BLOCKED)
        self.assertEqual(outcome_bad_id.format_state, 'pending')
        append_delivery(
            self.store, self.evidence, self.ids.mint('del'), wo, sess, outcome_bad_id, res,
            artifacts=(), raw_output=bad_id_output, paused=False, interrupted=False,
        )
        self.assertEqual(attempt_failures(self.store, wo), 0)

        # Format repair fixing only the diagnosed item_id passes repair_content_problem
        repair_sess = Session(
            'sess-res-repair', 'wo-res', 'task-s3', 'expert',
            logical_delivery_id='sess-res-1', delivery_round=1, format_revision=1,
            repair_of_session_id='sess-res-1', delivery_contract_version=3,
            acceptance_items=sess.acceptance_items,
        )
        repaired_output = {
            **bad_id_output,
            'exit_gate_coverage': [{**bad_id_output['exit_gate_coverage'][0], 'item_id': 'g2'}],
        }
        self.assertIsNone(
            repair_content_problem(
                self.evidence, repair_sess,
                SimpleNamespace(output=repaired_output, output_error=None, submission_provenance=None),
                store=self.store, allow_empty_artifacts=True,
            )
        )
        # Tampering with verdict during item_id repair is still strictly rejected!
        tampered = {
            **repaired_output,
            'exit_gate_coverage': [{**repaired_output['exit_gate_coverage'][0], 'verdict': 'unmet'}],
        }
        self.assertIsNotNone(
            repair_content_problem(
                self.evidence, repair_sess,
                SimpleNamespace(output=tampered, output_error=None, submission_provenance=None),
                store=self.store, allow_empty_artifacts=True,
            )
        )

        # (B) not_applicable on undeclared schema/evidence_ref clauses passes with reason + evidence; 'always' still blocked
        na_output = {
            **bad_id_output,
            'status': 'candidate',  # Also verify 'candidate' status alias!
            'exit_gate_coverage': [
                {'gate_id': 'gate-research', 'item_id': 'g2', 'verdict': 'not_applicable',
                 'reason': 'Target has no .NET assemblies.', 'evidence_refs': ['obs-res-1'], 'artifact_paths': []},
                {'gate_id': 'gate-research', 'item_id': 'g3', 'verdict': 'not_applicable',
                 'reason': 'Target has no IP allowlist or server-side session store.',
                 'evidence_refs': ['obs-res-1'], 'artifact_paths': []},
                {'gate_id': 'gate-research', 'item_id': 'g4', 'verdict': 'met',
                 'reason': 'Mandatory check satisfied.', 'evidence_refs': ['obs-res-1'], 'artifact_paths': []},
            ],
        }
        normalized_na = normalize_delivery_output(na_output, wo, sess, evidence=self.evidence)
        self.assertEqual(normalized_na['status'], 'complete')
        self.assertEqual(na_output['status'], 'candidate')  # Raw preserved!
        outcome_na = gate_delivery(
            Delivery.from_dict(normalized_na), wo.acceptance, self.evidence, 'task-s3', BudgetLedger(),
            expected_work_order_id='wo-res', work_order=wo, store=self.store,
        )
        self.assertEqual(outcome_na.disposition, ACCEPTED, outcome_na.reason)

        # Explicit applicability='always' still rejects not_applicable
        bad_always = {
            **normalized_na,
            'exit_gate_coverage': [
                normalized_na['exit_gate_coverage'][0],
                normalized_na['exit_gate_coverage'][1],
                {**normalized_na['exit_gate_coverage'][2], 'verdict': 'not_applicable'},
            ],
        }
        outcome_always = gate_delivery(
            Delivery.from_dict(bad_always), wo.acceptance, self.evidence, 'task-s3', BudgetLedger(),
            expected_work_order_id='wo-res', work_order=wo, store=self.store,
        )
        self.assertEqual(outcome_always.disposition, PARTIAL)

        # not_applicable without evidence is still rejected
        no_ev_na = {
            **normalized_na,
            'exit_gate_coverage': [
                {**normalized_na['exit_gate_coverage'][0], 'evidence_refs': []},
                normalized_na['exit_gate_coverage'][1],
                normalized_na['exit_gate_coverage'][2],
            ],
        }
        outcome_no_ev = gate_delivery(
            Delivery.from_dict(no_ev_na), wo.acceptance, self.evidence, 'task-s3', BudgetLedger(),
            expected_work_order_id='wo-res', work_order=wo, store=self.store,
        )
        self.assertEqual(outcome_no_ev.disposition, PARTIAL)

        # status='candidate' never bypasses missing required L0 artifact checks
        wo_req = WorkOrder(
            'wo-req-cand', 'task-s3', 'extract', ('extract done',),
            'extractor', operation='research', research_stage='dag:extract',
            artifact_contract={'required_paths': ['extraction_location.json']},
        )
        cand_missing_art = Delivery.from_dict({
            'work_order_id': 'wo-req-cand',
            'status': 'candidate',
            'goal_coverage': [{
                'criterion_id': 'extract done', 'verdict': 'met',
                'evidence_ref': ['obs-res-1'], 'reason': 'done',
            }],
        })
        outcome_cand_missing = gate_delivery(
            cand_missing_art, wo_req.acceptance, self.evidence, 'task-s3', BudgetLedger(),
            expected_work_order_id='wo-req-cand', work_order=wo_req, artifacts=(), store=self.store,
        )
        self.assertEqual(outcome_cand_missing.disposition, PARTIAL)

    # ------------------------------------------------------------------
    # 6. Decouple complete delivery from advisory runtime_prerequisite_gaps
    # ------------------------------------------------------------------
    def test_06_complete_delivery_with_runtime_prerequisite_gaps_is_advisory_not_blocked(self) -> None:
        self.evidence.put('task-s3', 'obs-rt-1', b'main endpoints tested; port 9443 listener optional', kind='host_observation')
        gap = {
            'gap_id': 'optional-9443-listener',
            'condition_kind': 'missing_listener',
            'target_instance_ref': 'target@127.0.0.1:9443',
            'observed_state': 'secondary admin listener disabled',
            'criterion_ids': [],
            'exit_gate_item_ids': [],
            'evidence_refs': ['obs-rt-1'],
            'suggested_owner_expert_id': 'deployment_engineer',
            'minimum_unlock_condition': 'enable secondary 9443 listener if deep admin probes needed',
        }

        for stage in ('dag:dynamic_probe', 'product:surface_mapping', 'lab:verify'):
            wo = WorkOrder(
                f'wo-adv-{stage}', 'task-s3', 'probe primary endpoints', ('verify primary surface',),
                'surface_mapper', operation='research', research_stage=stage,
            )
            self.assertTrue(runtime_gaps_allowed(wo), stage)
            sess = Session(
                f'sess-adv-{stage}', wo.work_order_id, 'task-s3', 'expert',
                delivery_contract_version=3,
                acceptance_items=({'id': 'c1', 'text': 'verify primary surface'},),
            )
            schema = schema_for_session(wo, sess)
            self.assertNotIn('maxItems', schema['properties']['runtime_prerequisite_gaps'])

            delivery = Delivery.from_dict({
                'work_order_id': wo.work_order_id,
                'status': 'complete',
                'findings': ['Primary HTTP surface verified'],
                'goal_coverage': [{
                    'criterion_id': 'verify primary surface',
                    'verdict': 'met',
                    'evidence_ref': ['obs-rt-1'],
                    'reason': 'Primary endpoints mapped completely.',
                }],
                'open_items': ['Optional 9443 admin listener not enabled'],
                'evidence_produced': [],
                'material_dependencies': [],
                'exit_gate_coverage': [],
                'artifacts': [],
                'artifact_refs': [],
                'external_input_requests': [],
                'runtime_prerequisite_gaps': [gap],
            })
            outcome = gate_delivery(
                delivery, wo.acceptance, self.evidence, 'task-s3', BudgetLedger(),
                expected_work_order_id=wo.work_order_id, work_order=wo, store=self.store,
            )
            self.assertEqual(outcome.disposition, ACCEPTED, f'{stage}: {outcome.reason}')
            # Non-blocking: runtime_prerequisite_gaps stays empty so loop completes work instead of WAITING!
            self.assertEqual(outcome.runtime_prerequisite_gaps, ())
            self.assertEqual(len(outcome.advisory_runtime_gaps), 1)
            self.assertEqual(outcome.advisory_runtime_gaps[0]['gap_id'], 'optional-9443-listener')
            self.assertTrue(any(c.get('advisory') for c in outcome.checks))

        # Independent review work still forbidden from requesting runtime prerequisite gaps
        wo_review = WorkOrder(
            'wo-rev-gap', 'task-s3', 'audit', ('check',),
            'surface_mapper', operation='research', exit_review_for='wo-adv-dag:dynamic_probe',
        )
        self.assertFalse(runtime_gaps_allowed(wo_review))
        blocked_rev = gap_request_outcome(
            Delivery.from_dict({
                'work_order_id': 'wo-rev-gap', 'status': 'partial',
                'goal_coverage': [{'criterion_id': 'check', 'verdict': 'unmet', 'evidence_ref': ['obs-rt-1'], 'reason': 'x'}],
                'runtime_prerequisite_gaps': [gap],
            }),
            wo_review, self.evidence, 'task-s3', GateOutcome(PARTIAL, 'unmet'),
        )
        self.assertEqual(blocked_rev.disposition, BLOCKED)

    # ------------------------------------------------------------------
    # 7. port_gate: detected_stacks, 'source_readable', relaxed interface_location.json, auth_auditor empty CSVs
    # ------------------------------------------------------------------
    def test_07_port_gate_detected_stacks_source_readable_and_relaxed_gates(self) -> None:
        # (A) ExtractedTree with Java JARs -> detected_stacks=['jar', 'java'], NO 'source_readable'
        jar_dir = self.tmp / 'extracted_java'
        (jar_dir / 'WEB-INF' / 'lib').mkdir(parents=True)
        (jar_dir / 'WEB-INF' / 'lib' / 'app-core.jar').write_bytes(b'PK\x03\x04jar')
        (jar_dir / 'WEB-INF' / 'Main.class').write_bytes(b'\xca\xfe\xba\xbe')
        jar_loc = {
            'version': 2,
            'kind': 'materialized_readonly_tree',
            'extracted_root_abs': str(jar_dir),
            'read_only': True,
            'file_count': 2,
            'evidence_refs': ['obs-1'],
        }
        caps_jar, meta_jar = extract_packet_capabilities_and_meta(
            'extractor', 'extracted_tree',
            [{'relative_path': 'extraction_location.json', 'content': json.dumps(jar_loc)}],
            self.evidence, 'task-s3',
        )
        self.assertEqual(meta_jar['detected_stacks'], ['jar', 'java'])
        self.assertNotIn('source_readable', caps_jar)

        # (B) ExtractedTree with pure Python source -> detected_stacks=['python'], HAS 'source_readable'
        py_dir = self.tmp / 'extracted_python'
        py_dir.mkdir(parents=True)
        (py_dir / 'app.py').write_text('print("ok")\n', encoding='utf-8')
        py_loc = {
            'version': 2,
            'kind': 'materialized_readonly_tree',
            'extracted_root_abs': str(py_dir),
            'read_only': True,
            'file_count': 1,
            'evidence_refs': ['obs-2'],
        }
        caps_py, meta_py = extract_packet_capabilities_and_meta(
            'extractor', 'extracted_tree',
            [{'relative_path': 'extraction_location.json', 'content': json.dumps(py_loc)}],
            self.evidence, 'task-s3',
        )
        self.assertEqual(meta_py['detected_stacks'], ['python'])
        self.assertIn('source_readable', caps_py)

        # (C) Polyglot text-only stacks (php, go, js/ts, cs) emit 'source_readable'; native .so/.elf does not
        poly_loc = {
            'version': 2,
            'extracted_root_abs': '/home/product/poly',
            'files': ['web/index.php', 'cmd/server.go', 'ui/app.ts', 'api/Auth.cs'],
            'evidence_refs': ['obs-3'],
        }
        caps_poly, meta_poly = extract_packet_capabilities_and_meta(
            'extractor', 'extracted_tree',
            [{'relative_path': 'extraction_location.json', 'content': json.dumps(poly_loc)}],
            self.evidence, 'task-s3',
        )
        for stack in ('php', 'go', 'node', 'dotnet'):
            self.assertIn(stack, meta_poly['detected_stacks'])
        self.assertIn('source_readable', caps_poly)

        native_loc = {
            'version': 2,
            'extracted_root_abs': '/home/product/native',
            'files': ['app/main.py', 'lib/libcrypto.so.1.1'],
            'evidence_refs': ['obs-4'],
        }
        caps_native, meta_native = extract_packet_capabilities_and_meta(
            'extractor', 'extracted_tree',
            [{'relative_path': 'extraction_location.json', 'content': json.dumps(native_loc)}],
            self.evidence, 'task-s3',
        )
        self.assertIn('elf', meta_native['detected_stacks'])
        self.assertIn('native', meta_native['detected_stacks'])
        self.assertIn('python', meta_native['detected_stacks'])
        self.assertNotIn('source_readable', caps_native)

        # (D) RestoredSourceTree ALWAYS emits 'source_readable'
        res_loc = {
            'coverage_contract': 'restoration-coverage/v3',
            'artifact_id': 'app',
            'source_root_abs': '/home/product/restored/src',
            'carrier_closure': {
                'primary_code_carrier_count': 4,
                'restored_primary_carrier_count': 4,
                'unresolved_primary_carrier_count': 0,
                'unknown_code_carrier_count': 0,
            },
        }
        caps_res, _meta_res = extract_packet_capabilities_and_meta(
            'code_restorer', 'restored_source',
            [{'relative_path': 'restored_code/app/location.json', 'content': json.dumps(res_loc)}],
            self.evidence, 'task-s3',
        )
        self.assertIn('source_readable', caps_res)

        # (D2) deployment_result.json explicit detected_stacks populates summary_meta without leaking source_readable
        dep_doc = {
            'server_address': 'http://127.0.0.1:8080/',
            'username': '', 'password': '',
            'has_installation_flow': False, 'installation_completed': True,
            'login_verified': False, 'login_page_is_install_state': False,
            'pages_after_login_accessible': False,
            'detected_stacks': ['java', 'jar'],
        }
        caps_dep, meta_dep = extract_packet_capabilities_and_meta(
            'deployment_engineer', 'runtime_env',
            [{'relative_path': 'deployment_result.json', 'content': json.dumps(dep_doc)}],
            self.evidence, 'task-s3',
        )
        self.assertEqual(meta_dep['detected_stacks'], ['jar', 'java'])
        self.assertNotIn('source_readable', caps_dep)
        self.assertIn('http_reachable', caps_dep)

        # (E) interface_location.json: allows harmless extra metadata, compact open_gaps objects, relaxed shard_count;
        # still rejects forbidden large arrays ('shards', 'interfaces', 'candidates')
        relaxed_if = {
            'schema': 'interface-inventory/v1',
            'inventory_dir_abs': '/home/product/out/interfaces',
            'shard_count': 2,
            'interface_count': 90,  # > 2 * 30, well within reasonable capacity
            'protocol_counts': {'http': 80, 'grpc': 10},
            'sample_interface_id': 'api_0001',
            'coverage_state': 'partial',
            'open_gaps': [{'gap_id': 'g1', 'reason': 'dynamic plugin routes'}],
            'evidence_refs': ['obs-1'],
            'notes': 'extra harmless metadata',
            'version': '1.0',
            'generated_at': '2026-12-03T08:00:00Z',
        }
        self.assertEqual(
            validate_expert_outputs(
                'api_extractor',
                [{'relative_path': 'interface_location.json', 'content': json.dumps(relaxed_if)}],
                self.evidence, 'task-s3',
            ),
            [],
        )
        for forbidden_key in ('shards', 'interfaces', 'candidates'):
            bad = {**relaxed_if, forbidden_key: []}
            errs = validate_expert_outputs(
                'api_extractor',
                [{'relative_path': 'interface_location.json', 'content': json.dumps(bad)}],
                self.evidence, 'task-s3',
            )
            self.assertTrue(any('forbids embedded large arrays' in e for e in errs), errs)

        # (F) auth_auditor with header-only (0 data rows) CSVs passes L0 validation cleanly!
        auth_arts = [
            {'relative_path': 'analysis_report.md', 'content': '# Hardening Audit\nNo blocking controls detected.\n'},
            {'relative_path': 'hardening_controls.csv', 'content': 'control_id,control_type,notes\n'},
            {'relative_path': 'bypass_plan_index.csv', 'content': 'plan_id,control_id,status\n'},
            {'relative_path': 'public_sources.csv', 'content': 'source_id,url,notes\n'},
        ]
        self.assertEqual(
            validate_expert_outputs('auth_auditor', auth_arts, self.evidence, 'task-s3'),
            [],
        )
        # Even if a strict slot sets allow_empty_rows=False and allow_empty_denominator=False,
        # auth_auditor's 3 CSVs remain allowed when header is valid and 0 data rows exist.
        strict_slot = OutputSlot(
            name='bypass_plans',
            port_type=PortType.HARDENING_BYPASS_PLAN_SET,
            allow_empty_denominator=False,
            files=(
                FileRule('analysis_report.md', format='markdown', required=True),
                FileRule('hardening_controls.csv', format='csv', required=True, allow_empty_rows=False),
                FileRule('bypass_plan_index.csv', format='csv', required=True, allow_empty_rows=False),
                FileRule('public_sources.csv', format='csv', required=True, allow_empty_rows=False),
            ),
        )
        raw_map = {row['relative_path']: row['content'].encode('utf-8') for row in auth_arts}
        self.assertEqual(_validate_slot_rules(strict_slot, raw_map), [])

    # ------------------------------------------------------------------
    # 8. End-to-end PortBus + Track 3C integration: JAR vs Python & code_restorer unblock
    # ------------------------------------------------------------------
    def test_08_port_bus_integration_jar_waits_for_restorer_while_python_unblocks_immediately(self) -> None:
        # Task A: Java JAR target -> ExtractedTree lacks source_readable -> api_extractor waits for code_restorer
        self.store.create_task(Task('task-java', 'prod-java', 'audit java', 'authorized', 'simulation_only', status=statuses.RUNNING))
        self.store.append_event(self.ids.mint('evt'), {'kind': 'dag_task_registered', 'task_id': 'task-java', 'regime': 'DAG', 'simulation': True})
        wo_ext_j = WorkOrder('wo-ext-j', 'task-java', 'extract', ('done',), 'extractor', operation='research', research_stage='dag:extract')
        self.store.create_work_order(wo_ext_j)
        jar_art_raw = json.dumps({
            'version': 2,
            'extracted_root_abs': '/home/product/java_app',
            'files': ['WEB-INF/lib/service.jar'],
            'evidence_refs': ['obs-j1'],
        }).encode('utf-8')
        self.evidence.put('task-java', 'ar-ext-j', jar_art_raw, kind='staged_artifact')
        jar_art = {'relative_path': 'extraction_location.json', 'artifact_ref': 'ar-ext-j', 'bytes': len(jar_art_raw), 'evidence_refs': ['obs-j1']}
        publish_delivery_ports_and_ledger(self.store, self.evidence, self.ids, wo_ext_j, 'sess-ej', 'del-101', [jar_art])

        _bound_j, missing_j = resolve_inputs_for_expert(self.store, 'task-java', 'api_extractor')
        self.assertTrue(any('restored_source_required' in m for m in missing_j), missing_j)

        # Partial-usable code_restorer (8/10 restored) publishes RestoredSourceTree -> api_extractor unblocked!
        wo_cr_j = WorkOrder('wo-cr-j', 'task-java', 'restore', ('done',), 'code_restorer', operation='research', research_stage='dag:code_restorer')
        self.store.create_work_order(wo_cr_j)
        res_raw = json.dumps({
            'coverage_contract': 'restoration-coverage/v3',
            'artifact_id': 'service',
            'source_root_abs': '/home/product/java_restored/src',
            'detected_stacks': ['java'],
            'carrier_closure': {
                'primary_code_carrier_count': 10,
                'restored_primary_carrier_count': 8,
                'unresolved_primary_carrier_count': 2,
                'unknown_code_carrier_count': 0,
            },
        }).encode('utf-8')
        self.evidence.put('task-java', 'ar-cr-j', res_raw, kind='staged_artifact')
        res_art = {'relative_path': 'restored_code/service/location.json', 'artifact_ref': 'ar-cr-j', 'bytes': len(res_raw), 'evidence_refs': ['obs-j1']}
        publish_delivery_ports_and_ledger(self.store, self.evidence, self.ids, wo_cr_j, 'sess-cj', 'del-102', [res_art])

        _bound_j2, missing_j2 = resolve_inputs_for_expert(self.store, 'task-java', 'api_extractor')
        self.assertEqual(missing_j2, [])

        # Task B: Pure Python target -> ExtractedTree emits source_readable -> api_extractor unblocks without code_restorer!
        self.store.create_task(Task('task-py', 'prod-py', 'audit py', 'authorized', 'simulation_only', status=statuses.RUNNING))
        self.store.append_event(self.ids.mint('evt'), {'kind': 'dag_task_registered', 'task_id': 'task-py', 'regime': 'DAG', 'simulation': True})
        wo_ext_p = WorkOrder('wo-ext-p', 'task-py', 'extract', ('done',), 'extractor', operation='research', research_stage='dag:extract')
        self.store.create_work_order(wo_ext_p)
        py_raw = json.dumps({
            'version': 2,
            'extracted_root_abs': '/home/product/py_app',
            'files': ['app/main.py', 'app/views.py'],
            'evidence_refs': ['obs-p1'],
        }).encode('utf-8')
        self.evidence.put('task-py', 'ar-ext-p', py_raw, kind='staged_artifact')
        py_art = {'relative_path': 'extraction_location.json', 'artifact_ref': 'ar-ext-p', 'bytes': len(py_raw), 'evidence_refs': ['obs-p1']}
        publish_delivery_ports_and_ledger(self.store, self.evidence, self.ids, wo_ext_p, 'sess-ep', 'del-201', [py_art])

        _bound_p, missing_p = resolve_inputs_for_expert(self.store, 'task-py', 'api_extractor')
        self.assertEqual(missing_p, [])


if __name__ == '__main__':
    unittest.main()
