"""Sprint 3 Track 3A regressions:

1. Expanded read-only and session-private lab effect classification (including prerequisites).
2. Full 68-expert effective_tags coverage from io_registry + target_lanes without omitting-purpose drift.
3. Abolition of preemptive peer-killing holds for ordinary research experts + privilege-inversion closure.
4. Operation-level short hold release on tool completion and settlement reconciliation.
5. Protection of host-verified readiness in adaptive_environment + HostTools against post-ready demotion.
6. Cross-task cooperative target_lane queuing on shared ECS nodes.
"""

from contextlib import contextmanager
from dataclasses import replace
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest

from plumb.contracts.deployment_policy import policy_from_config
from plumb.contracts.io_registry import EXPERT_IO_REGISTRY
from plumb.contracts.lab import LabAuthorization
from plumb.contracts.prerequisite import (
    COLLECTION as PREREQ_COLLECTION,
    DIAGNOSTICS as PREREQ_DIAGNOSTICS,
    TRANSFORMS as PREREQ_TRANSFORMS,
)
from plumb.kernel.effective_tags import (
    ENVIRONMENT_CHANGING,
    ENVIRONMENT_CHANGING_EXPERTS,
    PUBLIC_INTELLIGENCE_ONLY,
    RUNTIME_DEPENDENT,
    RUNTIME_EXPERTS,
    STATIC_EXPERTS,
    STATIC_MATERIAL_DEPENDENT,
    effective_tags_for,
    is_environment_changing,
    runtime_environment_sensitive,
)
from plumb.kernel.host_refusals import record_refusal
from plumb.kernel.ids import IdSequencer
from plumb.kernel.records import Session, Task, WorkOrder, statuses
from plumb.kernel.research_contract import bind as bind_research_contract
from plumb.kernel.store import KernelStore
from plumb.kernel.target_lanes import resolve_shared_node_key, target_lane_reason
from plumb.persistence.environment_state import initialize as initialize_environment
from plumb.persistence.evidence_store import EvidenceStore
from plumb.persistence.repository import Repository
from plumb.service import adaptive_environment
from plumb.service.environment_changes import (
    HELD,
    RELEASED,
    active_holds,
    prepare_repair_refusal,
    record_change_admission,
    release_completed_call_hold,
    repair_action_refusal,
    repair_hold_refusal,
    repair_session_held,
)
from plumb.service.environment_hold_settlement import reconcile_holds
from plumb.service.lab_effects import (
    PRIVATE_PROCESSING,
    RUNTIME_OBSERVATION,
    SHARED_OR_UNKNOWN,
    SOURCE_READ,
    effect_for_operation,
    fixed_read_plan,
    operation_effect,
    run_effect,
)
from plumb.service.lab_resources import LabCallContext
from plumb.service.tool_runtime import HostTools
from plumb.workflow.conductor.impact import work_basis


class ExpandedLabEffectsClassificationTest(unittest.TestCase):
    def test_readonly_commands_and_pipelines_classify_parallel_safe(self):
        runtime_commands = (
            'docker ps',
            'docker ps -a --format "{{.Names}} {{.Ports}}"',
            "docker inspect --format='{{.State.Running}}' app-container",
            'docker inspect app-container',
            'docker logs --tail 200 app-container',
            'docker images',
            'docker port app-container',
            'docker top app-container',
            'ss -tlnp',
            'ss -tulpn | grep 8080',
            'ps aux | grep java | head -n 20',
            'which java',
            'command -v python3',
            'uname -a',
            'id',
            'pwd',
            'df -h',
            'free -m',
            'uptime',
            'docker ps -a | grep web | head -n 5',
        )
        for cmd in runtime_commands:
            with self.subTest(runtime=cmd):
                eff = run_effect(cmd)
                self.assertEqual(eff.classification, RUNTIME_OBSERVATION)
                self.assertTrue(eff.parallel_read_side)
                self.assertFalse(eff.requires_exclusive_node)
                self.assertFalse(eff.shared_or_unknown)

        source_commands = (
            "find /opt/app -maxdepth 3 -type f -name '*.java'",
            "find /opt/app -name '*.class' | sort -u | wc -l",
            'ls -la /opt/app',
            'ls /opt/app | head -n 20',
            'stat /opt/app/app.jar',
            "stat -c '%s %n' /opt/app/app.jar",
            'file -b /opt/app/app.jar',
            'wc -l',
            'wc -l /opt/app/Main.java',
            'wc -w -c -m /opt/app/Main.java',
            'head -n 50 /opt/app/Main.java',
            'tail -n 30 /opt/app/server.log',
            'cat /opt/app/application.yml',
            'nl -ba /opt/app/AuthFilter.java | head -n 40',
            'md5sum /opt/app/app.jar',
            "grep -rn 'Runtime' /opt/app/src /opt/app/conf | head -n 20",
            "egrep -in 'auth|token' /opt/app/a.java | sort -u",
            "fgrep -rn 'secret' /opt/app | wc -l",
            "rg -n --no-heading 'ProcessBuilder' /opt/app | head -n 30",
            'javap -c -p /opt/app/AuthFilter.class',
            'javap -v -cp /opt/app/app.jar com.example.AuthFilter',
            'jar tf /opt/app/app.jar | grep -i controller | head -n 25',
            'jar tvf /opt/app/app.jar',
            'unzip -l /opt/app/app.war | wc -l',
            'unzip -Z1 /opt/app/app.war | sort -u',
            'tar -tf /opt/app/pkg.tar',
            'tar -tzf /opt/app/pkg.tar.gz | head -n 20',
            'tar -tjf /opt/app/pkg.tar.bz2',
            'tar -tJf /opt/app/pkg.tar.xz',
            'strings -n 6 /opt/app/native.so | grep -i token | head -n 10',
            'readelf -s /opt/app/native.so | head -n 20',
            'objdump -d /opt/app/native.so | head -n 50',
            'nm -D /opt/app/native.so | sort -k2 -r | uniq -c',
            "cat /opt/app/routes.txt | cut -d: -f1 | tr 'A-Z' 'a-z' | sort -n -r -k1 | uniq",
        )
        for cmd in source_commands:
            with self.subTest(source=cmd):
                eff = run_effect(cmd)
                self.assertEqual(eff.classification, SOURCE_READ)
                self.assertTrue(eff.parallel_read_side)
                self.assertFalse(eff.requires_exclusive_node)
                self.assertFalse(eff.shared_or_unknown)

    def test_dangerous_commands_and_flags_remain_shared_or_unknown(self):
        dangerous = (
            'find /opt/app -delete',
            'find /opt/app -exec rm -f {} +',
            'find /opt/app -execdir cat {} +',
            'find /opt/app -ok rm {} +',
            'find /opt/app -okdir rm {} +',
            'find /opt/app -fprint /tmp/out',
            'find /opt/app -fprintf /tmp/out "%p\\n"',
            'find /opt/app -fls /tmp/out',
            'docker rm -f app',
            'docker exec app id',
            'docker run --rm alpine id',
            'docker stop app',
            'docker restart app',
            'docker kill app',
            'docker cp app:/etc/passwd /tmp/p',
            'docker build /opt/app',
            'docker logs -f app',
            'sort -o /tmp/sorted /opt/app/list.txt',
            'sort -uo /tmp/sorted /opt/app/list.txt',
            'sort --output=/tmp/sorted /opt/app/list.txt',
            'sort --output /tmp/sorted /opt/app/list.txt',
            'uniq /opt/app/in.txt /tmp/out.txt',
            'cat /opt/app/in.txt | uniq /tmp/out.txt',
            'grep foo /opt/app/a.java > /tmp/out',
            'ls /opt/app >> /tmp/out',
            'ls $(id)',
            'ls `id`',
            'ls /opt/app; rm -rf /tmp/x',
            'ls /opt/app && rm -rf /tmp/x',
            'ls /opt/app || id',
            'rg --pre cat foo /opt/app',
            'rg --pre=cat foo /opt/app',
            'ss -K dst 127.0.0.1',
            'ss --kill dst 127.0.0.1',
            'ss -D /tmp/diag',
            'javap -J-XX:OnError=id com.example.Foo',
            'jar xf /opt/app/app.jar',
            'unzip /opt/app/app.war -d /tmp/out',
            'tar -xzf /opt/app/pkg.tar.gz',
            'tar -tf /opt/app/pkg.tar --to-command=sh',
            'tail -f /opt/app/server.log',
            'file -C -m /tmp/magic',
            'command rm -rf /tmp/x',
            "sed -i 's/a/b/' /opt/app/a.txt",
            'python3 -c "open(\'/tmp/x\', \'w\').write(\'1\')"',
            'rm -rf /tmp/x',
        )
        for cmd in dangerous:
            with self.subTest(dangerous=cmd):
                eff = run_effect(cmd)
                self.assertEqual(eff.classification, SHARED_OR_UNKNOWN)
                self.assertTrue(eff.shared_or_unknown)
                self.assertTrue(eff.requires_exclusive_node)

    def test_expanded_readonly_commands_do_not_break_lab_runner_fixed_read_plan(self):
        # lab_runner.source_read_process only executes the original fixed subset;
        # newly classified read-only commands must stay None in fixed_read_plan so SSH runs them.
        self.assertIsNone(fixed_read_plan('docker ps'))
        self.assertIsNone(fixed_read_plan('find /opt/app -type f'))
        self.assertIsNone(fixed_read_plan('wc -l /opt/app/a.java'))
        self.assertIsNone(fixed_read_plan('javap -c /opt/app/Foo.class'))
        self.assertEqual(fixed_read_plan('sha256sum /product/app.jar'),
                         {'program': 'sha256sum', 'paths': ['/product/app.jar']})

    def test_prerequisite_request_execute_and_operation_effects(self):
        for kind in sorted(PREREQ_DIAGNOSTICS):
            with self.subTest(diagnostic=kind):
                eff = operation_effect('plumb_prerequisite_request', {'spec': {'action_kind': kind}})
                self.assertEqual(eff.classification, RUNTIME_OBSERVATION)
                self.assertTrue(eff.parallel_read_side)
                self.assertFalse(eff.requires_exclusive_node)
                op_eff = effect_for_operation('prerequisite', {'action_kind': kind})
                self.assertEqual(op_eff.classification, RUNTIME_OBSERVATION)

        for kind in sorted(PREREQ_TRANSFORMS):
            with self.subTest(transform=kind):
                eff = operation_effect('plumb_prerequisite_request', {'spec': {'action_kind': kind}})
                self.assertEqual(eff.classification, PRIVATE_PROCESSING)
                self.assertTrue(eff.private_processing)
                self.assertTrue(eff.parallel_read_side)
                self.assertFalse(eff.requires_exclusive_node)
                op_eff = effect_for_operation('prerequisite', {'action_kind': kind})
                self.assertEqual(op_eff.classification, PRIVATE_PROCESSING)

        # plumb_prerequisite_execute resolves action_kind from store via request_id.
        with tempfile.TemporaryDirectory() as root:
            store = KernelStore(Repository(Path(root) / 'store.db'))
            store._repo.save(PREREQ_COLLECTION, 'prereq-extract', {'action_kind': 'archive_extract'}, 0)
            store._repo.save(PREREQ_COLLECTION, 'prereq-diag', {'action_kind': 'service_state'}, 0)
            eff_tr = operation_effect('plumb_prerequisite_execute', {'request_id': 'prereq-extract'}, store=store)
            eff_dg = operation_effect('plumb_prerequisite_execute', {'request_id': 'prereq-diag'}, store=store)
            self.assertEqual(eff_tr.classification, PRIVATE_PROCESSING)
            self.assertEqual(eff_dg.classification, RUNTIME_OBSERVATION)


class FullRosterEffectiveTagsTest(unittest.TestCase):
    def test_all_68_experts_are_partitioned_and_omitted_purpose_defaults_static(self):
        self.assertEqual(len(EXPERT_IO_REGISTRY), 51)
        self.assertEqual(
            ENVIRONMENT_CHANGING_EXPERTS,
            frozenset({'deployment_engineer', 'env_doctor', 'env_restorer'}),
        )
        self.assertEqual(
            RUNTIME_EXPERTS,
            frozenset({
                'surface_mapper', 'dynamic_prober', 'bypass_tester',
                'chain_analyst', 'unauth_identity_harvester', 'auth_rce_expert',
                'poc_author', 'review_attack_validator',
            }),
        )
        covered = ENVIRONMENT_CHANGING_EXPERTS | RUNTIME_EXPERTS | STATIC_EXPERTS
        self.assertEqual(covered, frozenset(EXPERT_IO_REGISTRY))
        self.assertGreaterEqual(len(STATIC_EXPERTS), 40)

        for expert_id in sorted(STATIC_EXPERTS):
            with self.subTest(static_expert=expert_id):
                wo = WorkOrder('wo-1', 'task-1', 'audit', ('done',), expert_id, research_stage='')
                self.assertEqual(effective_tags_for(wo), (STATIC_MATERIAL_DEPENDENT,))
                self.assertFalse(runtime_environment_sensitive(wo))
                self.assertFalse(is_environment_changing(wo))

        for expert_id in sorted(RUNTIME_EXPERTS):
            with self.subTest(runtime_expert=expert_id):
                wo = WorkOrder('wo-1', 'task-1', 'probe', ('done',), expert_id, research_stage='')
                self.assertEqual(effective_tags_for(wo), (RUNTIME_DEPENDENT,))
                self.assertTrue(runtime_environment_sensitive(wo))
                self.assertFalse(is_environment_changing(wo))

        for expert_id in sorted(ENVIRONMENT_CHANGING_EXPERTS):
            with self.subTest(env_expert=expert_id):
                wo = WorkOrder('wo-1', 'task-1', 'deploy', ('done',), expert_id, research_stage='')
                self.assertEqual(effective_tags_for(wo), (ENVIRONMENT_CHANGING, RUNTIME_DEPENDENT))
                self.assertTrue(runtime_environment_sensitive(wo))
                self.assertTrue(is_environment_changing(wo))

    def test_unknown_future_expert_preserves_dynamic_and_environment_stages(self):
        unknown_default = WorkOrder('wo-u1', 'task-1', 'x', ('done',), 'future_expert', research_stage='')
        unknown_dyn = WorkOrder('wo-u2', 'task-1', 'x', ('done',), 'future_expert', research_stage='lab:dynamic')
        unknown_env = WorkOrder('wo-u3', 'task-1', 'x', ('done',), 'future_expert', research_stage='lab:environment:custom')
        unknown_static = WorkOrder('wo-u4', 'task-1', 'x', ('done',), 'future_expert', research_stage='lab:static')
        unknown_prop_dyn = SimpleNamespace(profile_id='future_expert', purpose='dynamic', research_stage='')

        self.assertEqual(effective_tags_for(unknown_default), (RUNTIME_DEPENDENT,))
        self.assertEqual(effective_tags_for(unknown_dyn), (RUNTIME_DEPENDENT,))
        self.assertEqual(effective_tags_for(unknown_env), (ENVIRONMENT_CHANGING, RUNTIME_DEPENDENT))
        self.assertEqual(effective_tags_for(unknown_static), (STATIC_MATERIAL_DEPENDENT,))
        self.assertEqual(effective_tags_for(unknown_prop_dyn), (RUNTIME_DEPENDENT,))


class HoldAbolitionAndShortLockTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.store = KernelStore(Repository(self.root / 'store.db'))
        self.evidence = EvidenceStore(self.root / 'evidence')
        self.ids = IdSequencer(path=self.root / 'ids.db')

    def tearDown(self):
        self.temp.cleanup()

    def _seed_task(self, task_id='task-1', *, host='203.0.113.20', port=22, lead_policy=False):
        task = Task(task_id, 'prod-1', 'audit target', f'{host}:/opt/app',
                    'simulation_only', status=statuses.RUNNING)
        self.store.create_task(task)
        bind_research_contract(self.store, task, 1.0)
        node = {'node_id': f'node-{host}', 'host': host, 'port': port,
                'dedicated': True, 'authorized': True, 'allow_setup': True,
                'remote_root': '/home/plumb'}
        grant = {
            'task_id': task_id, 'node': node, 'services': [],
            'environment_workflow': True, 'remote_target': {'path': '/opt/app'},
        }
        if lead_policy:
            grant['deployment_policy'] = policy_from_config()
        self.store._repo.save('task_capabilities', task_id, grant, 0)
        self.store._repo.save('lab_authorizations', task_id, LabAuthorization(
            task_id, node, ('/opt/app',), allow_setup=True, owner=task_id,
        ).as_dict(), 0)
        initialize_environment(self.store, self.ids, task_id)
        self.store.append_decision(self.ids.mint('op'), {
            'task_id': task_id, 'by': 'operator', 'disposition': 'approved',
        })
        return node

    def _spawn_expert(self, task_id, wo_id, sess_id, expert_id, *, stage='', agent_id=None):
        wo = WorkOrder(wo_id, task_id, f'work for {expert_id}', ('done',), expert_id,
                       status=statuses.RUNNING, operation='research', research_stage=stage)
        self.store.create_work_order(wo)
        persisted = self.store.load_work_order(wo_id).record
        sess = Session(sess_id, wo_id, task_id, 'expert', status=statuses.SESSION_RUNNING,
                       agent_id=agent_id or f'agent-{wo_id}', lease_owner='owner',
                       lease_expires_at=9_999_999_999.0, heartbeat_at=1.0)
        self.store.create_session(sess)
        self.store._repo.save('agents', sess.agent_id, {
            'agent_id': sess.agent_id, 'task_id': task_id, 'expert_id': expert_id,
            'active_session_id': sess_id,
        }, 0)
        self.store.append_event(self.ids.mint('evt'), {
            'kind': 'research_work_claimed', 'task_id': task_id,
            'work_order_id': wo_id, 'session_id': sess_id,
            'lease_owner': 'owner', 'approved_contract': work_basis(persisted),
            'bound_contract': work_basis(persisted),
            'action_permit': {'kind': 'ordinary'}, 'simulation': True,
        })
        return persisted, sess

    def test_ordinary_experts_never_create_hold_or_kill_inflight_peers(self):
        self._seed_task('task-1')
        auth_wo, _ = self._spawn_expert('task-1', 'wo-auth', 'sess-auth', 'auth_auditor', stage='')
        free_wo, _ = self._spawn_expert('task-1', 'wo-free', 'sess-free', 'free_auditor', stage='')
        dyn_wo, _ = self._spawn_expert('task-1', 'wo-dyn', 'sess-dyn', 'dynamic_prober', stage='lab:dynamic')
        surf_wo, _ = self._spawn_expert('task-1', 'wo-surf', 'sess-surf', 'surface_mapper', stage='lab:dynamic')

        for idx, (work, sess_id, tool, args) in enumerate((
            (auth_wo, 'sess-auth', 'plumb_lab_run', {'command': 'javap -c -p /opt/app/Auth.class'}),
            (auth_wo, 'sess-auth', 'plumb_lab_run', {'command': "find /opt/app -name '*.java'"}),
            (auth_wo, 'sess-auth', 'plumb_lab_run', {'command': 'python3 -c "print(123)"'}),
            (free_wo, 'sess-free', 'plumb_lab_run', {'command': 'python3 -c "print(456)"'}),
            (dyn_wo, 'sess-dyn', 'plumb_lab_run', {'command': 'curl -s http://127.0.0.1:8080/login'}),
            (auth_wo, 'sess-auth', 'plumb_prerequisite_request',
             {'spec': {'action_kind': 'archive_extract', 'parameters': {'path': '/opt/app/a.jar', 'members': ['a.class']}}}),
        ), start=1):
            with self.subTest(idx=idx, expert=work.expert_id, tool=tool):
                eff = operation_effect(tool, args)
                refusal = prepare_repair_refusal(
                    self.store, self.ids, work, tool, args, f'call-{idx}',
                    session_id=sess_id, effect=eff,
                )
                self.assertIsNone(refusal)
                self.assertEqual(active_holds(self.store), [])
                # Post-prepare require_hold=True admission check must also pass without a hold!
                self.assertIsNone(repair_action_refusal(
                    self.store, work, tool, args, f'call-{idx}',
                    session_id=sess_id, require_hold=True, effect=eff,
                ))
                # No inflight peer session is ever marked held/killed.
                self.assertFalse(repair_session_held(self.store, 'task-1', 'sess-dyn'))
                self.assertFalse(repair_session_held(self.store, 'task-1', 'sess-surf'))
                self.assertFalse(repair_session_held(self.store, 'task-1', 'sess-auth'))
                self.assertFalse(repair_session_held(self.store, 'task-1', 'sess-free'))

    def test_static_expert_cannot_invert_privilege_against_active_deployment_hold(self):
        self._seed_task('task-1')
        deploy_wo, _ = self._spawn_expert(
            'task-1', 'wo-deploy', 'sess-deploy', 'deployment_engineer', stage='lab:environment:deployment')
        auth_wo, _ = self._spawn_expert('task-1', 'wo-auth', 'sess-auth', 'auth_auditor', stage='')

        # deployment_engineer acquires a real hold.
        cmd = {'command': 'systemctl restart app'}
        refusal = prepare_repair_refusal(
            self.store, self.ids, deploy_wo, 'plumb_lab_run', cmd, 'call-deploy-1',
            session_id='sess-deploy', effect=operation_effect('plumb_lab_run', cmd),
        )
        self.assertIsNone(refusal)
        self.assertEqual([h['work_order_id'] for h in active_holds(self.store)], ['wo-deploy'])
        # auth_auditor is static so it is NOT killed by deployment_engineer's hold.
        self.assertFalse(repair_session_held(self.store, 'task-1', 'sess-auth'))

        # auth_auditor running python3 does NOT create a second hold or kill deployment_engineer.
        self.assertIsNone(prepare_repair_refusal(
            self.store, self.ids, auth_wo, 'plumb_lab_run', {'command': 'python3 -c "print(1)"'},
            'call-auth-1', session_id='sess-auth',
            effect=operation_effect('plumb_lab_run', {'command': 'python3 -c "print(1)"'}),
        ))
        self.assertEqual([h['work_order_id'] for h in active_holds(self.store)], ['wo-deploy'])
        self.assertFalse(repair_session_held(self.store, 'task-1', 'sess-deploy'))

        # Even if auth_auditor attempts plumb_lab_prepare while wo-deploy holds the node,
        # privilege inversion is refused with shared_environment_hold instead of creating a counter-hold.
        prep_refusal = prepare_repair_refusal(
            self.store, self.ids, auth_wo, 'plumb_lab_prepare', {}, 'call-auth-prep',
            session_id='sess-auth', effect=operation_effect('plumb_lab_prepare', {}),
        )
        self.assertIsNotNone(prep_refusal)
        self.assertEqual(prep_refusal['code'], 'shared_environment_hold')
        self.assertEqual([h['work_order_id'] for h in active_holds(self.store)], ['wo-deploy'])
        self.assertFalse(repair_session_held(self.store, 'task-1', 'sess-deploy'))

    def test_deployment_hold_releases_immediately_on_call_completion_while_session_still_running(self):
        self._seed_task('task-1')
        deploy_wo, _ = self._spawn_expert(
            'task-1', 'wo-deploy', 'sess-deploy', 'deployment_engineer', stage='lab:environment:deployment')
        args = {'command': 'systemctl restart app'}
        effect = operation_effect('plumb_lab_run', args)

        self.assertIsNone(prepare_repair_refusal(
            self.store, self.ids, deploy_wo, 'plumb_lab_run', args, 'call-dep-1',
            session_id='sess-deploy', effect=effect,
        ))
        record_change_admission(
            self.store, self.ids, deploy_wo, 'plumb_lab_run', args, 'call-dep-1',
            session_id='sess-deploy', effect=effect,
        )
        self.assertEqual(len(active_holds(self.store)), 1)

        # Simulate HostTools._finish_call completing the tool call while sess-deploy stays RUNNING!
        host = object.__new__(HostTools)
        host.store = self.store
        host.ids = self.ids
        host.environment = SimpleNamespace(observe_result=lambda *_a, **_kw: None)
        host._owner = lambda _req: LabCallContext('task-1', 'wo-deploy', 'agent-wo-deploy', 'sess-deploy')
        host._work = lambda _req: self.store.load_work_order('wo-deploy').record
        host._raise_node_dependency = lambda _res: None
        host._complete_output = lambda *_a, **_kw: None
        host._record = lambda task_id, name, a, res, **kw: (
            kw['observation_id'],
            {**res, 'host_observation_id': kw['observation_id']},
            {'kind': 'host_tool', 'task_id': task_id, 'call_id': kw['call_id'],
             'evidence_id': kw['observation_id']},
        )
        key = '/sessions/sess-deploy:call-dep-1'
        self.store._repo.save('host_tool_calls', key, {
            'task_id': 'task-1', 'work_order_id': 'wo-deploy', 'agent_id': 'agent-wo-deploy',
            'session_id': 'sess-deploy', 'call_id': 'call-dep-1', 'name': 'plumb_lab_run',
            'arguments': args, 'status': 'running', 'environment_generation': 0,
            'operation_effect': effect.as_dict(),
        }, 0)

        request = SimpleNamespace(task_id='task-1', session_dir='/sessions/sess-deploy', publish_runtime=None)
        result = {'status': 'succeeded', 'exit_code': 0, 'cleanup_confirmed': True}
        HostTools._finish_call(host, request, 'plumb_lab_run', args, 'call-dep-1', key, 0, result, True, effect)

        # Session is STILL running, yet the operation-level hold is ALREADY released!
        self.assertEqual(self.store.load_session('sess-deploy').record.status, statuses.SESSION_RUNNING)
        self.assertEqual(active_holds(self.store), [])
        released = self.store.list_events('task-1', kinds=(RELEASED,))
        self.assertEqual(len(released), 1)
        self.assertEqual(released[0]['reason_code'], 'operation_call_settled')
        self.assertEqual(released[0]['released_call_id'], 'call-dep-1')

    def test_settlement_reconciles_completed_or_unstarted_call_holds_safely(self):
        self._seed_task('task-1')
        deploy_wo, sess_deploy = self._spawn_expert(
            'task-1', 'wo-deploy', 'sess-deploy', 'deployment_engineer', stage='lab:environment:deployment')
        args = {'command': 'systemctl restart app'}
        effect = operation_effect('plumb_lab_run', args)

        # Case 1: unstarted call (preexecution refusal with remote_call_started=False) -> reconciles!
        self.assertIsNone(prepare_repair_refusal(
            self.store, self.ids, deploy_wo, 'plumb_lab_run', args, 'call-unstarted',
            session_id='sess-deploy', effect=effect,
        ))
        hold_id = active_holds(self.store)[0]['hold_id']
        record_refusal(
            self.store, self.evidence, self.ids, deploy_wo, sess_deploy,
            'plumb_lab_run', args, 'call-unstarted',
            {'code': 'consumer_cleanup_pending', 'owner': 'host_coordinator',
             'reason': 'waiting', 'retryable': True, 'condition_refs': {'hold_id': hold_id}},
        )
        with self.store.transaction() as tx:
            reconcile_holds(tx, self.ids, 'task-1')
        self.assertEqual(active_holds(self.store), [])

        # Case 2: unconfirmed cleanup must NOT be released until cleanup_confirmed=True!
        self.assertIsNone(prepare_repair_refusal(
            self.store, self.ids, deploy_wo, 'plumb_lab_run', args, 'call-dirty',
            session_id='sess-deploy', effect=effect,
        ))
        record_change_admission(
            self.store, self.ids, deploy_wo, 'plumb_lab_run', args, 'call-dirty',
            session_id='sess-deploy', effect=effect,
        )
        self.store._repo.save('host_tool_calls', 'sess-deploy:call-dirty', {
            'task_id': 'task-1', 'work_order_id': 'wo-deploy', 'session_id': 'sess-deploy',
            'call_id': 'call-dirty', 'name': 'plumb_lab_run', 'arguments': args,
            'status': 'finished', 'invoked_at': 1.0,
            'result': {'status': 'failed', 'cleanup_confirmed': False, 'operation_id': 'lab-dirty-1'},
            'operation_effect': effect.as_dict(),
        }, 0)
        self.store._repo.save('lab_operations', 'lab-dirty-1', {
            'operation_id': 'lab-dirty-1', 'task_id': 'task-1', 'work_order_id': 'wo-deploy',
            'session_id': 'sess-deploy', 'resource': ['203.0.113.20', 22], 'operation': 'run',
            'status': 'failed', 'cleanup_confirmed': False,
        }, 0)
        with self.store.transaction() as tx:
            reconcile_holds(tx, self.ids, 'task-1')
        self.assertEqual(len(active_holds(self.store)), 1)
        self.assertEqual(release_completed_call_hold(self.store, self.ids, 'task-1', 'call-dirty'), [])

        # Once lab_operations cleanup is recovered -> reconcile_holds safely releases even while session runs!
        op_row, op_rev = self.store._repo.load('lab_operations', 'lab-dirty-1')
        self.store._repo.save('lab_operations', 'lab-dirty-1',
                              {**op_row, 'status': 'recovered', 'cleanup_confirmed': True}, op_rev)
        with self.store.transaction() as tx:
            reconcile_holds(tx, self.ids, 'task-1')
        self.assertEqual(active_holds(self.store), [])


class AdaptiveEnvironmentReadinessProtectionTest(unittest.TestCase):
    def _ready_state(self):
        return {
            'task_id': 'task-ready',
            'stage': 'readiness',
            'status': 'ready',
            'generation': 5,
            'material_generation': 3,
            'material_ready': True,
            'verification': {
                'spec': {'service': {'kind': 'container', 'name': 'app'}},
                'checks': {'ready': True},
                'generation': 5,
                'evidence_ids': ['obs-verify-1'],
            },
            'deployment_policy': policy_from_config(),
            'evidence_ids': ['obs-verify-1'],
            'blockers': [],
        }

    def test_adaptive_environment_preserves_ready_state_for_non_env_experts(self):
        ready = self._ready_state()
        for kwargs in ({}, {'expert_id': 'dynamic_prober'}, {'expert_id': 'auth_auditor'},
                       {'expert_id': 'free_auditor'}, {'expert_id': 'surface_mapper'}):
            with self.subTest(begin=kwargs):
                after_begin = adaptive_environment.begin_execution(ready, 'run', **kwargs)
                self.assertEqual(after_begin['status'], 'ready')
                self.assertEqual(after_begin['verification'], ready['verification'])
                self.assertTrue(after_begin['material_ready'])
                self.assertEqual(after_begin['generation'], 5)
                self.assertEqual(after_begin['material_generation'], 3)

            with self.subTest(finish=kwargs):
                after_finish = adaptive_environment.finish_execution(
                    ready, 'wo-probe', 'plumb_lab_run',
                    {'status': 'succeeded', 'exit_code': 0, 'cleanup_confirmed': True},
                    'obs-probe-1', **kwargs,
                )
                self.assertEqual(after_finish['status'], 'ready')
                self.assertEqual(after_finish['verification'], ready['verification'])
                self.assertTrue(after_finish['material_ready'])
                self.assertEqual(after_finish['generation'], 5)

        # Explicit environment-changing expert CAN still transition state.
        after_deploy_begin = adaptive_environment.begin_execution(
            ready, 'run', expert_id='deployment_engineer')
        self.assertEqual(after_deploy_begin['status'], 'running')
        self.assertEqual(after_deploy_begin['generation'], 6)

    def test_host_tools_lab_run_by_research_expert_never_demotes_ready_lead_managed_env(self):
        with tempfile.TemporaryDirectory() as root:
            root_path = Path(root)
            store = KernelStore(Repository(root_path / 'store.db'))
            evidence = EvidenceStore(root_path / 'evidence')
            ids = IdSequencer(path=root_path / 'ids.db')

            task = Task('task-wo18', 'prod-1', 'audit', '203.0.113.18:/opt/app',
                        'simulation_only', status=statuses.RUNNING)
            store.create_task(task)
            bind_research_contract(store, task, 1.0)
            node = {'node_id': 'ecs-18', 'host': '203.0.113.18', 'port': 22,
                    'dedicated': True, 'authorized': True, 'allow_setup': True,
                    'remote_root': '/home/plumb'}
            store._repo.save('task_capabilities', 'task-wo18', {
                'task_id': 'task-wo18', 'node': node, 'services': [],
                'environment_workflow': True, 'deployment_policy': policy_from_config(),
                'remote_target': {'path': '/opt/app'},
            }, 0)
            store._repo.save('lab_authorizations', 'task-wo18', LabAuthorization(
                'task-wo18', node, ('/opt/app',), allow_setup=True, owner='task-wo18',
            ).as_dict(), 0)
            ready = {**self._ready_state(), 'task_id': 'task-wo18'}
            store._repo.save('lab_environments', 'task-wo18', ready, 0)
            store.append_decision(ids.mint('op'), {
                'task_id': 'task-wo18', 'by': 'operator', 'disposition': 'approved',
            })

            wo = WorkOrder('wo-probe', 'task-wo18', 'probe target', ('probe',), 'dynamic_prober',
                           status=statuses.RUNNING, operation='research', research_stage='lab:dynamic')
            store.create_work_order(wo)
            persisted = store.load_work_order('wo-probe').record
            sess = Session('sess-probe', 'wo-probe', 'task-wo18', 'expert',
                           status=statuses.SESSION_RUNNING, agent_id='agent-probe',
                           lease_owner='owner', lease_expires_at=9_999_999_999.0, heartbeat_at=1.0)
            store.create_session(sess)
            store._repo.save('agents', 'agent-probe', {
                'agent_id': 'agent-probe', 'task_id': 'task-wo18',
                'expert_id': 'dynamic_prober', 'active_session_id': 'sess-probe',
            }, 0)
            store.append_event(ids.mint('evt'), {
                'kind': 'research_work_claimed', 'task_id': 'task-wo18',
                'work_order_id': 'wo-probe', 'session_id': 'sess-probe',
                'lease_owner': 'owner', 'approved_contract': work_basis(persisted),
                'bound_contract': work_basis(persisted),
                'action_permit': {'kind': 'ordinary'}, 'simulation': True,
            })

            config = SimpleNamespace(
                workspace=root_path, research={}, compute={},
                compute_node=lambda *_a: None, secret_paths=lambda: (),
                service=lambda _name: None,
            )
            fake_lab = SimpleNamespace(
                run=lambda task_id, **kw: {
                    'status': 'succeeded', 'exit_code': 0, 'stdout': 'HTTP 200', 'stderr': '',
                    'cleanup_confirmed': True, 'evidence_ids': ['lab-intent-1', 'lab-receipt-1'],
                },
            )
            host = HostTools(config, store, evidence, ids, lab=fake_lab, search=object(), captcha=object())
            host._specs = lambda _g, _w, _s: ({
                'name': 'plumb_lab_run',
                'inputSchema': {'type': 'object', 'properties': {'command': {'type': 'string'}},
                                'required': ['command'], 'additionalProperties': False},
            },)

            @contextmanager
            def fake_resource(_req, _grant, _name, owner, _eff):
                yield owner.held(exclusive=True)

            host._resource = fake_resource
            session_dir = root_path / 'sessions' / 'sess-probe'
            session_dir.mkdir(parents=True)
            request = SimpleNamespace(
                task_id='task-wo18', role='expert', agent_id='agent-probe',
                session_dir=str(session_dir), is_cancelled=lambda: False,
                publish_runtime=None, allowed_read_roots=(str(root_path),), denied_read_paths=(),
            )

            reply = host.call(request, 'plumb_lab_run',
                              {'command': 'python3 -c "print(200)"'}, 'call-probe-1')
            self.assertEqual(reply['status'], 'succeeded', reply)

            env_after = store._repo.load('lab_environments', 'task-wo18')[0]
            self.assertEqual(env_after['status'], 'ready')
            self.assertEqual(env_after['generation'], 5)
            self.assertEqual(env_after['material_generation'], 3)
            self.assertTrue(env_after['material_ready'])
            self.assertEqual(env_after['verification'], ready['verification'])
            self.assertEqual(active_holds(store), [])


class CrossTaskTargetLaneQueueingTest(unittest.TestCase):
    def test_cross_task_shared_ecs_node_queues_mutating_and_exclusive_cooperatively(self):
        with tempfile.TemporaryDirectory() as root:
            store = KernelStore(Repository(Path(root) / 'store.db'))

            def seed_task(task_id, host, port=22):
                store.create_task(Task(task_id, 'prod', 'goal', f'{host}:/opt/app',
                                       'simulation_only', status=statuses.RUNNING))
                store._repo.save('task_capabilities', task_id, {
                    'task_id': task_id,
                    'node': {'node_id': f'node-{host}', 'host': host, 'port': port},
                }, 0)

            seed_task('task-a', '203.0.113.50', 22)
            seed_task('task-b', '203.0.113.50', 22)
            seed_task('task-other-host', '198.51.100.99', 22)

            self.assertEqual(resolve_shared_node_key(store, 'task-a'), ('203.0.113.50', 22))
            self.assertEqual(resolve_shared_node_key(store, 'task-b'), ('203.0.113.50', 22))

            def mk_wo(task_id, wo_id, expert_id, target_inst='default_target'):
                wo = WorkOrder(wo_id, task_id, f'run {expert_id}', ('done',), expert_id,
                               status=statuses.PENDING,
                               port_bindings={'target_instance_id': target_inst})
                store.create_work_order(wo)
                return store.load_work_order(wo_id).record

            wo_a_dp = mk_wo('task-a', 'wo-a-dp', 'dynamic_prober', 'inst-1')
            wo_b_dp = mk_wo('task-b', 'wo-b-dp', 'dynamic_prober', 'inst-1')
            wo_b_reset = mk_wo('task-b', 'wo-b-reset', 'env_restorer', 'inst-1')
            wo_b_static = mk_wo('task-b', 'wo-b-static', 'free_auditor', 'inst-1')
            wo_b_other_inst = mk_wo('task-b', 'wo-b-inst2', 'dynamic_prober', 'inst-2')
            wo_other_host_dp = mk_wo('task-other-host', 'wo-oh-dp', 'dynamic_prober', 'inst-1')

            store.create_session(Session('sess-a-dp', 'wo-a-dp', 'task-a', 'expert',
                                         status=statuses.SESSION_RUNNING))

            # Same ECS node + same target_instance_id across tasks -> cooperatively queued!
            reason_mut = target_lane_reason(store, 'task-b', wo_b_dp)
            self.assertIsNotNone(reason_mut)
            self.assertIn('target_lane', reason_mut)
            self.assertIn('task-a', reason_mut)

            reason_excl = target_lane_reason(store, 'task-b', wo_b_reset)
            self.assertIsNotNone(reason_excl)
            self.assertIn('target_lane', reason_excl)

            # Static expert, different target instance, and different ECS host are NEVER blocked!
            self.assertIsNone(target_lane_reason(store, 'task-b', wo_b_static))
            self.assertIsNone(target_lane_reason(store, 'task-b', wo_b_other_inst))
            self.assertIsNone(target_lane_reason(store, 'task-other-host', wo_other_host_dp))

            # Inflight task-a session stays untouched (cooperative queuing, never preemptive kill).
            self.assertEqual(store.load_session('sess-a-dp').record.status, statuses.SESSION_RUNNING)


if __name__ == '__main__':
    unittest.main()
