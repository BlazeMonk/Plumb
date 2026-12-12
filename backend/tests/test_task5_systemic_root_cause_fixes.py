"""Comprehensive systemic regression suite for task-5 root causes and 10+1 downstream landmines.

Covers:
1. Decoupling ``research_timing_tools`` from synchronous Conductor Lead turns (even with 120+
   ``research_action_candidate`` events), deterministic host-clock ``timing_projection``,
   exclusion of L0 deployment/environment noise, and opt-in ``research_timing_tools`` FIFO +
   in-turn ``assessed`` closure + ``rejected`` ``result=None`` normalization.
2. Lead ``stop_reason='timeout'`` and transient ``ExecutorError`` auto-recovery (up to 3 clean-thread
   retries without poisoning ``Task.status = BLOCKED``, and persisting ``planning_status`` on
   exhaustion), plus conditional ``invalidate`` during ``pause`` / ``takeover(resume=True)`` to
   preserve ``ready`` lab environments.
3. Dual-clock ``app_server._Runtime`` idle heartbeat + post-``_start_turn`` hard ceiling +
   ``host_calls.answer_tool`` soft-steer ``max_tool_calls`` convergence reply.
4. TUI ``/goal`` & CLI ``ensure_task_port_bus`` (``dag_port_bus_initialized`` without hijacking
   ``registration()``) and post-deploy ``maybe_auto_dispatch_extractor_after_deploy`` on remote ECS
   targets with empty ``read_roots``.
5. Dual-machine (macOS controller + remote Linux ECS) ``PortGate`` stack & ``unknown_auth_boundary_count``
   extraction from local ``EvidenceStore`` ``host-observation-*`` receipts when remote paths do not
   exist locally (preventing skipping ``code_restorer`` on ``.jar``/``.war`` targets).
6. Zero-candidate static audit closure into ``report_writer`` (including ``ec67335``
   ``coverage_status="refuted"`` ``point.json`` exclusion) and non-zombie ``BLOCKED`` transition in
   ``bind_product_material_inputs``.
7. ``shard_and_verify_interfaces.py`` natural English ``do``/``action``/``vm`` exclusion reasons +
   optional ``unknown_auth_boundary_count`` key, ``format_recovery`` L0 ``partial`` gap
   ``criterion_ids`` backfill, ``deployment_engineer`` omitted-``purpose`` L0 contract stability,
   ``artifact_validation`` optional deployment keys, ``parallel_restore.py --carrier-list`` explicit
   JS bundle preservation, ``product_final_output`` ``unversioned`` fallback, and
   ``review_attack_validator`` / ``chain_analyst`` doc contract alignment.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from plumb.adapters.knowledge_supply import KnowledgeSupply
from plumb.contracts.delivery import Delivery
from plumb.contracts.executor import SessionRequest, SessionResult, UsageRecord
from plumb.contracts.io_registry import PortType
from plumb.contracts.plan import ProposedWorkOrder
from plumb.executor.app_server import _Runtime
from plumb.executor.host_calls import answer_tool
from plumb.executor.lead_tools import specifications as lead_tool_specs
from plumb.kernel import IdSequencer, KernelStore, statuses
from plumb.kernel.artifact_validation import _deployment_result_problem
from plumb.kernel.delivery_identity import _is_deployment_author, schema_for_session
from plumb.kernel.delivery_submission import (
    judge_final_delivery,
    prepare_submission,
    submission_outcome,
)
from plumb.kernel.expert_policy import _deployment_business_contract, bind_exit_gate
from plumb.kernel.format_recovery import archive_final, normalize_exempted_exit_gate_refs
from plumb.kernel.ledger import BudgetLedger
from plumb.kernel.port_bus import (
    PACKET_ACCEPTED,
    build_planner_view,
    list_packets,
    publish_packet,
    resolve_inputs_for_expert,
)
from plumb.kernel.port_gate import extract_packet_capabilities_and_meta, validate_expert_outputs
from plumb.kernel.port_mounter import mount_port_inputs
from plumb.kernel.port_publication import has_port_bus, has_positive_findings, publish_delivery_ports_and_ledger
from plumb.kernel.product_final_output import _product_version_directory
from plumb.kernel.product_material_admission import bind_product_material_inputs
from plumb.kernel.records import Session, Task, WorkOrder
from plumb.kernel.research_contract import bind as bind_research_contract
from plumb.kernel.session_requests import (
    DEFAULT_LEAD_IDLE_TIMEOUT_S,
    DEFAULT_LEAD_TIMEOUT_S,
    _request_idle_timeout,
    _request_timeout,
    build_request,
)
from plumb.kernel.store import Stored
from plumb.kernel.vuln_ledger import VulnLedgerReducer
from plumb.persistence.environment_state import initialize as init_env_state, save as save_env_state
from plumb.persistence.evidence_store import EvidenceStore
from plumb.persistence.repository import Repository
from plumb.service.environment_changes import should_invalidate_environment_on_control
from plumb.service.facade import build_service
from plumb.service.research_timing import record_tool_observation, timing_projection
from plumb.service.research_timing_tools import ASSESS, LIST, READ, attach as attach_timing
from plumb.workflow.conductor.planning_status import blocked_problem, continue_planning
from plumb.workflow.dag_engine import (
    ensure_task_port_bus,
    maybe_auto_dispatch_extractor_after_deploy,
    registration,
)


KB_ROOT = Path(__file__).resolve().parents[1] / 'src' / 'plumb' / 'modules' / 'knowledge' / 'content'
SHARD_SCRIPT = KB_ROOT / 'experts' / 'api_extractor' / 'scripts' / 'shard_and_verify_interfaces.py'
RESTORE_SCRIPT = KB_ROOT / 'experts' / 'code_restorer' / 'scripts' / 'parallel_restore.py'


class _FakeTransport:
    def __init__(self):
        self.written = []
        self.last_act = None
        self.process = SimpleNamespace(returncode=0)
        self.forced_shutdown = False
        self.raw = ''
        self.diagnostics = {'stderr': ''}

    def write(self, payload):
        self.written.append(payload)

    def last_activity_monotonic(self):
        return self.last_act

    def publish(self, _event):
        pass

    def close(self):
        pass


class _TimeoutThenPlanExecutor:
    """Simulates Lead hitting fixed timeout(s) before recovering on a fresh clean thread."""

    def __init__(self, *, timeouts_before_ok: int = 2):
        self.timeouts_before_ok = timeouts_before_ok
        self.lead_calls = 0
        self.seen_prompts: list[str] = []
        self.seen_threads: list[str | None] = []
        self.seen_dynamic_tools: list[tuple[str, ...]] = []

    def run(self, request: SessionRequest) -> SessionResult:
        if request.role == 'lead':
            self.lead_calls += 1
            self.seen_prompts.append(request.prompt)
            self.seen_threads.append(request.thread_id)
            self.seen_dynamic_tools.append(tuple(t['name'] for t in request.dynamic_tools))
            if self.lead_calls <= self.timeouts_before_ok:
                return SessionResult(
                    task_id=request.task_id,
                    output=None,
                    usage=UsageRecord(input_tokens=500, output_tokens=100, cost_usd=0.01, complete=False),
                    stop_reason='timeout',
                )
            return SessionResult(
                task_id=request.task_id,
                output={
                    'progress_narrative': 'Deployment accepted; dispatching extractor.',
                    'stop_recommendation': False,
                    'next_work_orders': [
                        {
                            'profile_id': 'extractor',
                            'goal': 'Materialize readonly source tree.',
                            'priority': 1,
                            'acceptance': ['Deliver valid extraction_location.json.'],
                        }
                    ],
                },
                usage=UsageRecord(input_tokens=600, output_tokens=150, cost_usd=0.01, complete=True),
            )
        return SessionResult(
            task_id=request.task_id,
            output={},
            usage=UsageRecord(input_tokens=100, output_tokens=50, cost_usd=0.001, complete=True),
        )


class Task5SystemicRootCauseFixesTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.store = KernelStore(Repository(self.tmp / 'plumb.db'))
        self.evidence = EvidenceStore(self.tmp / 'evidence')
        self.ids = IdSequencer()

    def _create_task(self, task_id='task-5', read_roots=()):
        task = Task(
            task_id, 'prod-demo', 'Find unauth RCE', 'authorized-lab',
            'simulation_only', read_roots=tuple(read_roots), status=statuses.RUNNING,
        )
        self.store.create_task(task)
        self.store.save_budget(task_id, BudgetLedger().as_dict(), 0)
        bind_research_contract(self.store, task, now=100.0)
        self.store._repo.save('task_capabilities', task_id, {
            'task_id': task_id,
            'remote_target': {'host': '10.0.0.8', 'path': '/opt/target'},
            'node': {'host': '10.0.0.8', 'port': 22},
        }, 0)
        return task

    def test_01_research_timing_decoupled_from_lead_and_projects_host_clocks(self):
        self._create_task('task-5')
        self.assertEqual(len(lead_tool_specs()), 5)

        dep_wo = WorkOrder(
            'wo-dep', 'task-5', 'Deploy target', ('ready',), 'deployment_engineer',
            research_stage='lab:environment:deployment',
        )
        api_wo = WorkOrder('wo-api', 'task-5', 'Extract routes', ('routes',), 'api_extractor')
        aud_wo = WorkOrder('wo-aud', 'task-5', 'Audit RCE', ('points',), 'free_auditor')
        for wo in (dep_wo, api_wo, aud_wo):
            self.store.create_work_order(wo)

        # 99 deployment_engineer remote runs + failed probes MUST be filtered at ingress!
        for idx in range(99):
            record_tool_observation(self.store, {
                'task_id': 'task-5',
                'session_id': 'sess-dep',
                'work_order_id': 'wo-dep',
                'call_id': f'call-dep-{idx}',
                'name': 'plumb_lab_run',
                'arguments': {'cwd': '/opt/target/app', 'command': 'ls -la'},
                'invoked_at': 110.0 + idx,
                'observed_at': 111.0 + idx,
                'recorded_at': 111.0 + idx,
                'result': {'status': 'succeeded', 'host_observation_id': f'obs-dep-{idx}'},
            })
        cand_after_deploy = [
            ev for ev in self.store.list_events('task-5')
            if ev.get('kind') == 'research_action_candidate'
        ]
        self.assertEqual(cand_after_deploy, [])

        # Real research observations from api_extractor & free_auditor ARE recorded with host clocks
        for idx in range(120):
            obs_id = f'obs-res-{idx}'
            self.evidence.put('task-5', obs_id, json.dumps({'stdout': 'route ok'}).encode('utf-8'), kind='host_observation')
            record_tool_observation(self.store, {
                'task_id': 'task-5',
                'session_id': 'sess-api',
                'work_order_id': 'wo-api' if idx == 0 else 'wo-aud',
                'call_id': f'call-res-{idx}',
                'name': 'plumb_lab_read' if idx == 0 else 'plumb_lab_run',
                'arguments': {'path': '/opt/target/web.xml', 'cwd': '/opt/target'},
                'invoked_at': 200.0 + idx,
                'observed_at': 202.0 + idx,
                'recorded_at': 202.0 + idx,
                'result': {
                    'status': 'succeeded',
                    'host_observation_id': obs_id,
                    'document': {'text': '<web-app/>'},
                },
            })

        VulnLedgerReducer.record_static_candidates(
            self.store, task_id='task-5', product_id='prod-demo',
            source_expert_id='free_auditor', point_ids=['p-rce-1'], delivery_id='del-aud-1',
        )
        proj = timing_projection(self.store, 'task-5')
        self.assertTrue(proj['enabled'])
        self.assertEqual(proj['qualification'], 'host_observed_research_action')
        self.assertIsNotNone(proj['material'])
        self.assertIsNotNone(proj['research'])
        self.assertIsNotNone(proj['result'])
        self.assertEqual(proj['research_delay_s']['status'], 'met')

        # Build Lead SessionRequest with 120 candidates present: 0 timing tools & 0 prompt bloat!
        lead_dir = self.tmp / 'lead_sess'
        lead_dir.mkdir()
        tp = lead_dir / 'taskpack.json'
        tp.write_text('{}', encoding='utf-8')
        self.store.create_session(Session('lead-61', 'lead-61', 'task-5', 'lead', status=statuses.SESSION_RUNNING))
        fake_kernel = SimpleNamespace(
            _store=self.store,
            _evidence=self.evidence,
            _ids=self.ids,
            _clock=SimpleNamespace(now=lambda: 400.0),
            _host_tools=None,
            _session_cancelled=lambda _tid, _sid: False,
            _attach_tools=lambda req: req,
        )
        with patch.dict(os.environ, {}, clear=False):
            os.environ.pop('PLUMB_LEAD_TIMING_QUALIFICATION', None)
            req = build_request(
                fake_kernel, 'task-5', 'lead-61', lead_dir, tp,
                prompt='Plan next wave.', output_schema={'type': 'object'}, role='lead',
            )
        tool_names = {t['name'] for t in req.dynamic_tools}
        self.assertNotIn(READ, tool_names)
        self.assertNotIn(ASSESS, tool_names)
        self.assertNotIn(LIST, tool_names)
        self.assertNotIn('Research timing candidates:', req.prompt)
        self.assertEqual(req.timeout_s, DEFAULT_LEAD_TIMEOUT_S)
        self.assertEqual(req.idle_timeout_s, DEFAULT_LEAD_IDLE_TIMEOUT_S)
        self.assertGreaterEqual(req.max_tool_calls, 16)

    def test_02_opt_in_timing_tools_fifo_closure_and_rejected_null_normalization(self):
        self._create_task('task-optin')
        self.store.create_work_order(WorkOrder('wo-aud', 'task-optin', 'Audit', ('ok',), 'free_auditor'))
        for idx in range(55):
            obs_id = f'obs-{idx}'
            self.evidence.put('task-optin', obs_id, json.dumps({'idx': idx}).encode('utf-8'), kind='host_observation')
            record_tool_observation(self.store, {
                'task_id': 'task-optin',
                'session_id': 'sess-1',
                'work_order_id': 'wo-aud',
                'call_id': f'c-{idx}',
                'name': 'plumb_lab_run',
                'arguments': {'cwd': '/opt/target'},
                'invoked_at': 10.0 + idx,
                'observed_at': 11.0 + idx,
                'recorded_at': 11.0 + idx,
                'result': {'status': 'succeeded', 'host_observation_id': obs_id},
            })
        sess = Session(
            'lead-opt', 'lead-opt', 'task-optin', 'lead',
            status=statuses.SESSION_RUNNING, lease_owner='w1', lease_expires_at=9999.0,
            agent_id='ag-lead',
        )
        self.store.create_session(sess)
        self.store._repo.save('agents', 'ag-lead', {
            'agent_id': 'ag-lead', 'task_id': 'task-optin', 'active_session_id': 'lead-opt',
        }, 0)
        fake_kernel = SimpleNamespace(
            _store=self.store,
            _evidence=self.evidence,
            _ids=self.ids,
            _clock=SimpleNamespace(now=lambda: 100.0),
        )
        base_req = SessionRequest(
            task_id='task-optin', session_dir=str(self.tmp), taskpack_path=str(self.tmp / 'tp.json'),
            prompt='Plan', role='lead', call_tool=lambda *_a: {'status': 'ok'},
        )
        attached = attach_timing(base_req, fake_kernel, 'lead-opt')
        # FIFO page 0 starts with earliest action timing-obs-0!
        page0 = attached.call_tool(LIST, {'include_assessed': False, 'cursor': 0}, 'call-list-0')
        self.assertEqual(page0['candidates'][0]['action_id'], 'timing-obs-0')

        attached.call_tool(READ, {'action_id': 'timing-obs-0'}, 'call-read-0')
        # Passing non-null result with relevance='rejected' normalizes cleanly instead of raising ValueError!
        res = attached.call_tool(ASSESS, {
            'action_id': 'timing-obs-0',
            'relevance': 'rejected',
            'material_role': 'supporting',
            'question': 'Is this target research?',
            'goal_relation': 'Setup check',
            'reason': 'Not research',
            'evidence_refs': ['obs-0'],
            'result': {'assertion': 'none', 'conditions': 'none', 'limitations': 'none'},
        }, 'call-assess-0')
        self.assertEqual(res['status'], 'recorded')

        # In-turn assessed set updates immediately!
        page0_after = attached.call_tool(LIST, {'include_assessed': False, 'cursor': 0}, 'call-list-1')
        self.assertEqual(page0_after['candidates'][0]['action_id'], 'timing-obs-1')

    def test_03_lead_timeout_auto_retries_clean_thread_without_blocking_task(self):
        mount = KnowledgeSupply(workspace=self.tmp / 'kb_ws')
        executor = _TimeoutThenPlanExecutor(timeouts_before_ok=2)
        svc = build_service(
            db_path=self.tmp / 'svc.db',
            evidence_root=self.tmp / 'svc_ev',
            executor=executor,
            product_id='demo-prod',
            mount=mount,
        )
        self.addCleanup(svc.shutdown_worker)

        pkg_dir = self.tmp / 'src_pkg'
        pkg_dir.mkdir()
        (pkg_dir / 'App.java').write_text('class App {}\n', encoding='utf-8')
        started = svc.start_goal(
            scope='demo-scope',
            goal='Find unauth RCE in App',
            read_roots=(str(pkg_dir),),
            acceptance=('Verify RCE or exhaust pipeline.',),
        )
        task_id = started['task_id']
        ensure_task_port_bus(svc._store, svc._evidence, svc._ids, task_id)
        svc._record_control(task_id, 'approved')

        outcome = svc._conductor.plan_round(task_id)
        self.assertFalse(outcome.plan_rejected, outcome.reason)
        self.assertEqual(executor.lead_calls, 3)
        self.assertEqual(svc._store.load_task(task_id).record.status, statuses.RUNNING)
        self.assertIsNone(blocked_problem(svc._store, task_id))
        self.assertEqual(len(outcome.materialized), 1)
        self.assertIn('Host Lead execution recovery:', executor.seen_prompts[-1])
        for dyn_tools in executor.seen_dynamic_tools:
            self.assertNotIn(READ, dyn_tools)

    def test_04_exhausted_lead_timeouts_persist_planning_status_for_continuation(self):
        mount = KnowledgeSupply(workspace=self.tmp / 'kb_ws2')
        executor = _TimeoutThenPlanExecutor(timeouts_before_ok=10)
        svc = build_service(
            db_path=self.tmp / 'svc2.db',
            evidence_root=self.tmp / 'svc2_ev',
            executor=executor,
            product_id='demo-prod',
            mount=mount,
        )
        self.addCleanup(svc.shutdown_worker)
        pkg_dir = self.tmp / 'src_pkg2'
        pkg_dir.mkdir()
        (pkg_dir / 'App.java').write_text('class App {}\n', encoding='utf-8')
        started = svc.start_goal(
            scope='demo-scope',
            goal='Find unauth RCE',
            read_roots=(str(pkg_dir),),
            acceptance=('Verify RCE.',),
        )
        task_id = started['task_id']
        svc._record_control(task_id, 'approved')

        outcome = svc._conductor.plan_round(task_id)
        self.assertTrue(outcome.execution_failed)
        self.assertEqual(executor.lead_calls, 4)  # 1 initial + 3 automatic retries
        prob = blocked_problem(svc._store, task_id)
        self.assertIsNotNone(prob)
        self.assertEqual(prob['failure_kind'], 'execution_failed')
        with svc._store.transaction() as tx:
            continue_planning(tx, svc._ids, task_id, now=999.0)
        self.assertIsNone(blocked_problem(svc._store, task_id))

    def test_05_runtime_dual_clock_idle_heartbeat_and_soft_steer_tool_budget(self):
        transport = _FakeTransport()
        called = []
        req = SessionRequest(
            task_id='t-clock',
            session_dir=str(self.tmp),
            taskpack_path=str(self.tmp / 'tp.json'),
            prompt='Plan',
            role='lead',
            tool_profile='lead',
            timeout_s=480.0,
            idle_timeout_s=0.05,
            max_tool_calls=2,
            dynamic_tools=({'name': 'plumb_plan_impact', 'inputSchema': {'type': 'object'}},),
            call_tool=lambda name, _args, _cid: (called.append(name) or {'status': 'committed'}),
        )
        rt = _Runtime(transport, req, model='gpt-test', enable_native_subagents=False)
        rt.state.thread_id = 'th-1'
        rt.state.turn_id = 'tu-1'
        rt.last_turn_activity = time.monotonic() - 1.0
        self.assertTrue(rt._timed_out())

        # During host tool execution, idle timeout is suspended
        rt.in_host_tool_call = True
        self.assertFalse(rt._timed_out())
        rt.in_host_tool_call = False

        # Fresh stdout activity resets idle timer
        transport.last_act = time.monotonic()
        self.assertFalse(rt._timed_out())

        # Soft-steer tool budget returns convergence instruction on call #3 without executing tool
        for idx in range(1, 4):
            answer_tool(rt, {
                'id': f'rpc-{idx}',
                'params': {
                    'tool': 'plumb_plan_impact',
                    'arguments': {},
                    'callId': f'c-{idx}',
                    'threadId': 'th-1',
                    'turnId': 'tu-1',
                },
            })
        self.assertEqual(len(called), 2)
        third_reply = transport.written[-1]['result']
        self.assertFalse(third_reply['success'])
        self.assertIn('tool_budget_exhausted', third_reply['contentItems'][0]['text'])

    def test_06_conditional_environment_invalidation_and_tui_goal_auto_extract(self):
        self._create_task('task-env', read_roots=())
        ensure_task_port_bus(self.store, self.evidence, self.ids, 'task-env')
        self.assertTrue(has_port_bus(self.store, 'task-env'))
        self.assertIsNone(registration(self.store, 'task-env'))

        env_state = init_env_state(self.store, self.ids, 'task-env')
        save_env_state(
            self.store, self.ids,
            {**env_state, 'status': 'ready', 'verification': {'ok': True, 'url': 'http://10.0.0.8:8080'}},
            text='ready',
        )

        dep_bytes = json.dumps({
            'server_address': 'http://10.0.0.8:8080',
            'username': 'admin',
            'password': 'secret',
            'has_installation_flow': False,
            'installation_completed': True,
            'login_verified': True,
            'login_page_is_install_state': False,
            'pages_after_login_accessible': True,
            'container_name': 'target-web',
            'product_components': ['portal', 'admin'],
        }).encode('utf-8')
        self.assertFalse(_deployment_result_problem(json.loads(dep_bytes)))
        self.evidence.put('task-env', 'ar-dep', dep_bytes, kind='artifact')
        publish_packet(
            self.store,
            task_id='task-env',
            port_type=PortType.RUNTIME_ENV_STATE,
            producer_expert_id='deployment_engineer',
            work_order_id='wo-dep',
            artifacts=[{'relative_path': 'deployment_result.json', 'artifact_ref': 'ar-dep'}],
            capabilities=['container_up', 'http_reachable', 'auth_ready'],
            summary_meta={'server_address': 'http://10.0.0.8:8080'},
            slot_name='runtime_env',
            status=PACKET_ACCEPTED,
        )

        # Ready target with no mutating session/hold MUST NOT be invalidated on Lead recovery!
        self.assertFalse(should_invalidate_environment_on_control(self.store, 'task-env'))
        # Even with an in-flight read-only op pre-cleanup, pre-check (include_uncleaned_ops=False) stays False!
        self.store._repo.save('lab_operations', 'op-ro-1', {
            'task_id': 'task-env', 'status': 'running', 'cleanup_confirmed': False,
        }, 0)
        self.assertFalse(
            should_invalidate_environment_on_control(self.store, 'task-env', include_uncleaned_ops=False),
        )
        self.store._repo.save('lab_operations', 'op-ro-1', {
            'task_id': 'task-env', 'status': 'cancelled', 'cleanup_confirmed': True,
        }, 1)
        self.assertFalse(
            should_invalidate_environment_on_control(self.store, 'task-env', include_uncleaned_ops=True),
        )

        # TUI /goal on remote ECS (read_roots == ()) auto-materializes extractor immediately after deploy!
        ext_wo_id = maybe_auto_dispatch_extractor_after_deploy(self.store, self.ids, 'task-env')
        self.assertIsNotNone(ext_wo_id)
        ext_wo = self.store.load_work_order(ext_wo_id).record
        self.assertEqual(ext_wo.expert_id, 'extractor')
        self.assertTrue(ext_wo.research_stage.endswith(':auto_extract'))
        self.assertIn('extraction_location.json', ext_wo.acceptance[0])

    def test_07_dual_machine_evidencestore_fallback_for_stacks_and_auth_gaps(self):
        self._create_task('task-dual')
        # Real HostTools._record nested envelope ('result': {...}) + wrapper source_ref 'install.sh'!
        remote_find_obs = {
            'call_id': 'call-1',
            'tool': 'plumb_lab_run',
            'arguments': {'cwd': '/opt/target', 'command': 'find extracted_tree -type f'},
            'result': {
                'status': 'succeeded',
                'stdout': '/home/ecs/out/extracted_tree/WEB-INF/lib/core.jar\n'
                          '/home/ecs/out/extracted_tree/WEB-INF/classes/LoginServlet.class\n'
                          '/home/ecs/out/extracted_tree/index.jsp\n',
            },
        }
        self.evidence.put('task-dual', 'host-observation-ext-1', json.dumps(remote_find_obs).encode('utf-8'), kind='host-tool-observation')
        ext_loc = {
            'version': 2,
            'kind': 'materialized_readonly_tree',
            'extracted_root_abs': '/nonexistent_remote_ecs/out/extracted_tree',
            'read_only': True,
            'file_index_path': '/nonexistent_remote_ecs/out/file_index.txt',
            'file_count': 3,
            'source_ref': '/opt/target/install.sh',
            'evidence_refs': ['host-observation-ext-1'],
        }
        caps, meta = extract_packet_capabilities_and_meta(
            'extractor', 'extracted_tree',
            [{'relative_path': 'extraction_location.json', 'content': json.dumps(ext_loc)}],
            self.evidence, 'task-dual',
        )
        self.assertIn('java', meta.get('detected_stacks', ()))
        self.assertNotIn('source_readable', caps)  # Compiled .jar/.class requires code_restorer!

        publish_packet(
            self.store, task_id='task-dual', port_type=PortType.EXTRACTED_TREE,
            producer_expert_id='extractor', work_order_id='wo-ext',
            artifacts=[], capabilities=caps, summary_meta=meta,
            slot_name='extracted_tree', status=PACKET_ACCEPTED,
        )
        view = build_planner_view(self.store, 'task-dual')
        self.assertEqual(view['spine_next'], ['code_restorer'])

        # Route registry fallback via real nested host-tool-observation stdout JSON when inventory_dir_abs is remote
        shard_stdout_obs = {
            'call_id': 'call-api-1',
            'tool': 'plumb_lab_run',
            'arguments': {'cwd': '/opt/target', 'command': 'python3 shard_and_verify_interfaces.py'},
            'result': {
                'status': 'succeeded',
                'stdout': json.dumps({
                    'ok': True,
                    'interface_count': 120,
                    'unknown_auth_boundary_count': 19,
                    'unresolved_prefix_count': 4,
                }),
            },
        }
        self.evidence.put('task-dual', 'host-observation-api-1', json.dumps(shard_stdout_obs).encode('utf-8'), kind='host-tool-observation')
        if_loc = {
            'schema': 'interface-inventory/v1',
            'inventory_dir_abs': '/nonexistent_remote_ecs/out/interface_shards',
            'shard_count': 1,
            'interface_count': 120,
            'protocol_counts': {'http': 120},
            'sample_interface_id': 'http_get_login',
            'coverage_state': 'complete',
            'open_gaps': [],
            'evidence_refs': ['host-observation-api-1'],
        }
        _rcaps, rmeta = extract_packet_capabilities_and_meta(
            'api_extractor', 'route_registry',
            [{'relative_path': 'interface_location.json', 'content': json.dumps(if_loc)}],
            self.evidence, 'task-dual',
        )
        self.assertEqual(rmeta.get('unknown_auth_boundary_count'), 19)
        self.assertEqual(rmeta.get('unresolved_prefix_count'), 4)

    def test_08_zero_candidate_and_refuted_points_route_cleanly_to_report_writer(self):
        self._create_task('task-zero')
        ensure_task_port_bus(self.store, self.evidence, self.ids, 'task-zero')
        publish_packet(
            self.store, task_id='task-zero', port_type=PortType.EXTRACTED_TREE,
            producer_expert_id='extractor', work_order_id='wo-ext',
            artifacts=[], capabilities=['tree_ready', 'source_readable'],
            summary_meta={'detected_stacks': ['python']}, slot_name='extracted_tree',
        )
        publish_packet(
            self.store, task_id='task-zero', port_type=PortType.ROUTE_REGISTRY,
            producer_expert_id='api_extractor', work_order_id='wo-api',
            artifacts=[], capabilities=['routes_indexed'],
            summary_meta={'interface_count': 10}, slot_name='route_registry',
        )

        # Static audit finishes with 0 candidate points + 1 ec67335 refuted point.json!
        aud_wo = WorkOrder('wo-free', 'task-zero', 'Audit', ('done',), 'free_auditor', status=statuses.COMPLETED)
        self.store.create_work_order(aud_wo)
        refuted_pt = json.dumps({
            'point_id': 'ref-1',
            'expert_id': 'free_auditor',
            'coverage_ids': ['cov-1'],
            'expert_class_state': 'safe_parameterized',
            'coverage_status': 'refuted',
            'state': 'included',
            'evidence_refs': ['ev-1'],
            'sink': {'location': 'app.py:12', 'primitive': 'sql'},
        }).encode('utf-8')
        report_md = b'# Static Audit\n\n0 exploitable candidates found.\n'
        self.evidence.put('task-zero', 'ar-ref-pt', refuted_pt, kind='artifact')
        self.evidence.put('task-zero', 'ar-rep-md', report_md, kind='artifact')
        arts = [
            {'relative_path': 'points/ref-1/point.json', 'artifact_ref': 'ar-ref-pt'},
            {'relative_path': 'analysis_report.md', 'artifact_ref': 'ar-rep-md'},
        ]
        self.assertEqual(validate_expert_outputs('free_auditor', arts, self.evidence, 'task-zero'), [])
        self.assertFalse(
            has_positive_findings(
                'free_auditor', SimpleNamespace(findings=()), arts, self.evidence, 'task-zero',
            )
        )
        publish_delivery_ports_and_ledger(
            self.store, self.evidence, self.ids, aud_wo, 'sess-free', 'del-free', arts,
        )
        self.assertEqual(VulnLedgerReducer.list_entries(self.store, 'task-zero'), [])

        bound, missing = resolve_inputs_for_expert(self.store, 'task-zero', 'report_writer')
        self.assertEqual(missing, [])
        self.assertIn('static_candidates', bound)
        mount_dir = self.tmp / 'rep_mount'
        mount_dir.mkdir()
        mount_port_inputs(self.store, self.evidence, 'task-zero', 'report_writer', mount_dir, bound)
        fan_in_pts = json.loads(
            (mount_dir / 'inputs' / 'static_candidates' / '_fan_in_points.json').read_text(encoding='utf-8')
        )
        self.assertEqual(fan_in_pts, [])
        view = build_planner_view(self.store, 'task-zero')
        self.assertEqual(view['spine_next'], ['report_writer'])

        # Missing required PortBus input transitions work order to BLOCKED instead of zombie PENDING
        premature_poc = WorkOrder('wo-poc', 'task-zero', 'Write PoC', ('poc',), 'poc_author', status=statuses.PENDING)
        self.store.create_work_order(premature_poc)
        res = bind_product_material_inputs(
            self.store, self.evidence, self.ids, self.store.load_work_order('wo-poc'),
        )
        self.assertIsNone(res)
        self.assertEqual(self.store.load_work_order('wo-poc').record.status, statuses.BLOCKED)

    def test_09_shard_script_english_do_action_and_optional_keys_plus_explicit_carrier_restore(self):
        work_dir = self.tmp / 'api_work'
        work_dir.mkdir()
        out_shards = self.tmp / 'api_out' / 'interface_shards'
        loc_path = self.tmp / 'api_out' / 'interface_location.json'
        (work_dir / 'component_progress.json').write_text(json.dumps({
            'components': [{'name': 'web', 'active': True, 'status': 'scanned'}],
        }), encoding='utf-8')
        # Natural English with "do", "action", and negated "*.jsp files were NOT excluded"!
        (work_dir / 'exclusion_summary.json').write_text(json.dumps({
            'raw_registrations': 12,
            'deduped_registrations': 12,
            'emitted_interfaces': 2,
            'exclusions': [
                {'category': 'css_images', 'count': 6, 'reason': 'Static CSS/PNG assets that do not expose HTTP routes'},
                {'category': 'fonts', 'count': 4, 'reason': 'Client static files with no server action; *.jsp files were NOT excluded'},
            ],
        }), encoding='utf-8')
        records_jsonl = work_dir / 'interfaces.jsonl'
        records_jsonl.write_text(
            '\n'.join([
                json.dumps({
                    'interface_id': 'http_1', 'product_component': 'web', 'protocol': 'http',
                    'listen_or_entry_path': '/login', 'bind_scope': '0.0.0.0:8080',
                    'ingress_or_gateway': 'direct', 'auth_boundary': 'unknown',
                    'source_path': 'Web.java', 'evidence_ref': 'ev-1', 'notes': 'login',
                }),
                json.dumps({
                    'interface_id': 'http_2', 'product_component': 'web', 'protocol': 'http',
                    'listen_or_entry_path': 'unresolved_prefix:/admin', 'bind_scope': '0.0.0.0:8080',
                    'ingress_or_gateway': 'direct', 'auth_boundary': 'authenticated',
                    'source_path': 'Web.java', 'evidence_ref': 'ev-2', 'notes': 'admin',
                }),
            ]) + '\n',
            encoding='utf-8',
        )
        run = subprocess.run(
            [
                sys.executable, str(SHARD_SCRIPT),
                '--from-jsonl', str(records_jsonl),
                '--out-dir', str(out_shards),
                '--location', str(loc_path),
                '--component-progress', str(work_dir / 'component_progress.json'),
                '--exclusion-summary', str(work_dir / 'exclusion_summary.json'),
                '--evidence-ref', 'host-observation-1',
            ],
            capture_output=True, text=True, check=True,
        )
        self.assertTrue(json.loads(run.stdout)['ok'])
        loc_doc = json.loads(loc_path.read_text(encoding='utf-8'))
        self.assertEqual(loc_doc['unknown_auth_boundary_count'], 1)
        self.assertEqual(loc_doc['unresolved_prefix_count'], 1)

        # Verify --verify-dir accepts the emitted optional keys
        vrun = subprocess.run(
            [sys.executable, str(SHARD_SCRIPT), '--verify-dir', str(out_shards), '--location', str(loc_path)],
            capture_output=True, text=True, check=True,
        )
        self.assertTrue(json.loads(vrun.stdout)['ok'])

        # Real *.do wholesale static exclusion MUST still be rejected!
        (work_dir / 'exclusion_bad.json').write_text(json.dumps({
            'raw_registrations': 20, 'deduped_registrations': 20, 'emitted_interfaces': 2,
            'exclusions': [{'category': 'legacy *.do mappings', 'count': 18, 'reason': 'static resource'}],
        }), encoding='utf-8')
        bad_run = subprocess.run(
            [
                sys.executable, str(SHARD_SCRIPT),
                '--from-jsonl', str(records_jsonl),
                '--out-dir', str(self.tmp / 'bad_shards'),
                '--location', str(self.tmp / 'bad_loc.json'),
                '--exclusion-summary', str(work_dir / 'exclusion_bad.json'),
                '--evidence-ref', 'host-observation-1',
            ],
            capture_output=True, text=True, check=False,
        )
        self.assertEqual(bad_run.returncode, 2)

        # parallel_restore.py preserves explicit --carrier-list JS bundle instead of skipping it!
        bundle_dir = self.tmp / 'ext_js'
        bundle_dir.mkdir()
        bundle_js = bundle_dir / 'app.bundle.js'
        bundle_js.write_text('!function(e){var r={};function n(t){return e[t].call(r)}}(modules);\n', encoding='utf-8')
        carrier_list = self.tmp / 'carriers.txt'
        carrier_list.write_text(str(bundle_js) + '\n', encoding='utf-8')
        restore_out = self.tmp / 'restored_out'
        rrun = subprocess.run(
            [
                sys.executable, str(RESTORE_SCRIPT),
                '--carrier-list', str(carrier_list),
                '--out-dir', str(restore_out),
                '--artifact-id', 'web-bundle',
            ],
            capture_output=True, text=True, check=True,
        )
        rjson = json.loads(rrun.stdout)
        self.assertEqual(rjson['location']['carrier_closure']['primary_code_carrier_count'], 1)

    def test_10_l0_partial_gap_backfill_deployment_contract_version_fallback_and_docs(self):
        self._create_task('task-l0')
        # 1) L0 partial delivery with exit_gate_item_ids=["g3"] & criterion_ids=[] backfills criterion_ids!
        ext_wo = bind_exit_gate(
            WorkOrder('wo-ext-p', 'task-l0', 'Extract tree', ('Materialize tree',), 'extractor'),
            {'exit_gate': {'id': 'g', 'items': [{'id': 'g3', 'assert': 'x', 'check_kind': 'manual'}]}},
            store=self.store, evidence=self.evidence,
        )
        sess = Session(
            'sess-ext-p', 'wo-ext-p', 'task-l0', 'expert',
            delivery_contract_version=3,
            acceptance_items=({'id': 'c1', 'text': 'Materialize tree'},),
        )
        self.evidence.put('task-l0', 'obs-gap', b'disk mount pending', kind='host_observation')
        raw_payload = {
            'work_order_id': ext_wo.work_order_id,
            'status': 'partial',
            'findings': [],
            'goal_coverage': [{
                'criterion_id': 'c1', 'verdict': 'unmet',
                'evidence_ref': ['obs-gap'], 'reason': 'container stopped',
            }],
            'open_items': ['mount container'],
            'evidence_produced': [],
            'material_dependencies': [],
            'exit_gate_coverage': [],
            'artifacts': [],
            'artifact_refs': [],
            'external_input_requests': [],
            'runtime_prerequisite_gaps': [{
                'gap_id': 'gap-1',
                'condition_kind': 'missing_listener',
                'target_instance_ref': 'obs-gap',
                'observed_state': 'Target container stopped.',
                'minimum_unlock_condition': 'Start target container',
                'suggested_owner_expert_id': 'deployment_engineer',
                'criterion_ids': [],
                'exit_gate_item_ids': ['g3'],
                'evidence_refs': ['obs-gap'],
            }],
            'host_control_waits': [],
        }
        raw_res = SessionResult(
            task_id='task-l0',
            output=raw_payload,
            usage=UsageRecord(input_tokens=10, output_tokens=10, complete=True),
            final_text=json.dumps(raw_payload, ensure_ascii=False),
        )
        self.store.create_work_order(ext_wo)
        self.store.create_session(sess)
        archive_final(self.evidence, sess, raw_res)
        prepared, diags, cprob = prepare_submission(
            self.evidence, ext_wo, sess, raw_res, store=self.store,
        )
        self.assertEqual(diags, (), diags)
        self.assertIsNone(cprob)
        gap_row = prepared.output['runtime_prerequisite_gaps'][0]
        self.assertEqual(gap_row['exit_gate_item_ids'], [])
        self.assertEqual(gap_row['criterion_ids'], ['Materialize tree'])

        delivery = Delivery.from_dict(prepared.output)
        outcome = submission_outcome(
            self.store, self.evidence, ext_wo, sess, prepared, diags, cprob,
            [], None,
            lambda: judge_final_delivery(
                self.store, self.evidence, ext_wo, sess.session_id, delivery, artifacts=[],
            ),
            raw_output=raw_payload,
        )
        self.assertEqual(outcome.disposition, 'partial', outcome.reason)
        self.assertIn('运行态前置缺口', outcome.reason)

        # 2) deployment_engineer keeps L0 4-key business contract even when research_stage is '' or 'dag:1:bootstrap'
        for stg in ('', 'dag:1:bootstrap'):
            dwo = WorkOrder('wo-d', 'task-l0', 'Deploy', ('ok',), 'deployment_engineer', research_stage=stg)
            self.assertTrue(_deployment_business_contract(dwo))
            self.assertTrue(_is_deployment_author(dwo))
            d_sess = Session(
                's-d', 'wo-d', 'task-l0', 'expert',
                delivery_contract_version=3,
                acceptance_items=({'id': 'c1', 'text': 'ok'},),
            )
            schema = schema_for_session(dwo, d_sess)
            self.assertEqual(
                sorted(schema['required']),
                ['artifact_refs', 'goal_coverage', 'status', 'work_order_id'],
            )

        # 3) product_final_output falls back to 'unversioned' when no explicit version event exists
        self.assertEqual(_product_version_directory(self.store, 'task-l0'), 'unversioned')

        # 4) review_attack_validator & chain_analyst docs aligned with PortBus contracts
        rav_md = (KB_ROOT / 'experts' / 'review_attack_validator' / 'AGENTS.md').read_text(encoding='utf-8')
        self.assertIn('cleanup_receipt', rav_md)
        self.assertNotIn('factory 复位确认（factory_snapshot_ref、closed_resources[]）、target_ref、lab_instance_ref、环境指纹齐备；缺任一项不得执行', rav_md)
        chain_md = (KB_ROOT / 'experts' / 'chain_analyst' / 'AGENTS.md').read_text(encoding='utf-8')
        self.assertIn('inputs/validated_vulns/', chain_md)


if __name__ == '__main__':
    unittest.main()
