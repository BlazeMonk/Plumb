"""Session snapshots, legitimate review claims, and exact fixed-tool material roots."""

from dataclasses import replace
import json
from pathlib import Path
from types import SimpleNamespace

from test_material_input_contract import MaterialFixture
from plumb.contracts.lab_processing import plan
from plumb.contracts.io_registry import PortType
from plumb.kernel.port_bus import mark_packets_stale, publish_packet
from plumb.kernel.port_mounter import mount_port_inputs
from plumb.kernel.records import Session, WorkOrder
from plumb.kernel.restoration_roots import mounted_process_roots
from plumb.kernel.session_material_inputs import freeze_session_material_inputs, session_material_inputs
from plumb.kernel.store import Stored
from plumb.service.lab_resources import LabCallContext
from plumb.service.tool_runtime import HostTools


class SessionMaterialSnapshotTest(MaterialFixture):
    def test_author_completion_precedes_publication_rearming_a_zero_candidate_report(self):
        from plumb.contracts.executor import SessionResult, UsageRecord
        from plumb.kernel.gates import ACCEPTED, GateOutcome
        from plumb.kernel.loop import KernelLoop

        author = self.work(status='running', attempts=1)
        reviewer = WorkOrder('report', 'task', 'report completed research', ('Preserve evidence limits.',),
                             'report_writer', operation='research')
        self.store.create_work_order(reviewer)
        self.assertIsNone(self.bind('report'))
        session = Session('author-session', author.work_order_id, 'task', 'expert', status='running')
        self.store.create_session(session)
        self.evidence.put('task', 'author-report', b'No candidate found in the declared scope.', kind='artifact')
        artifact = {'relative_path': 'analysis_report.md', 'artifact_ref': 'author-report'}
        kernel = KernelLoop.__new__(KernelLoop)
        kernel._ids, kernel._evidence, kernel._max_attempts = self.ids, self.evidence, 3
        result = SessionResult('task', {}, UsageRecord())
        with self.store.transaction() as store:
            kernel._record(store, store.load_work_order(author.work_order_id),
                store.load_session(session.session_id), GateOutcome(ACCEPTED, 'accepted fixture'), result,
                stale=False, artifacts=(artifact,))
        self.assertEqual(self.store.load_work_order(author.work_order_id).record.status, 'completed')
        report = self.store.load_work_order('report').record
        self.assertEqual((report.status, report.attempts), ('pending', 0))

    def test_session_freezes_selection_but_next_attempt_resolves_new_source(self):
        first = self.extracted()
        work = self.work()
        session = Session('first-session', 'audit', 'task', 'expert', status='running')
        self.store.create_session(session)
        freeze_session_material_inputs(self.store, self.ids, work, session)
        before = session_material_inputs(self.store, work, session)
        second = self.extracted()
        self.assertEqual(before['extracted_tree'][0]['packet_id'], first['packet_id'])
        self.assertEqual(session_material_inputs(self.store, work, session), before)
        mounted = mount_port_inputs(self.store, self.evidence, 'task', work.expert_id,
                                    self.root / 'first-session', before)
        self.assertEqual(mounted['slots']['extracted_tree']['packets'][0]['packet_id'], first['packet_id'])
        self.assertEqual(self.store.load_work_order('audit').record.port_bindings, {})
        next_session = replace(session, session_id='next-session')
        freeze_session_material_inputs(self.store, self.ids, work, next_session)
        after = session_material_inputs(self.store, work, next_session)
        self.assertEqual(after['extracted_tree'][0]['packet_id'], second['packet_id'])

    def test_explicit_stale_fences_research_but_format_repair_reuses_original_snapshot(self):
        packet = self.extracted()
        work = self.work()
        session = Session('source-session', 'audit', 'task', 'expert', status='running')
        self.store.create_session(session)
        freeze_session_material_inputs(self.store, self.ids, work, session)
        slots = session_material_inputs(self.store, work, session)
        mark_packets_stale(self.store, 'task', packet_ids=[packet['packet_id']], reason='invalid source')
        with self.assertRaisesRegex(ValueError, 'invalidated'):
            mount_port_inputs(self.store, self.evidence, 'task', work.expert_id,
                              self.root / 'source-session', slots)
        repair = replace(session, session_id='format-session', repair_of_session_id='source-session')
        freeze_session_material_inputs(self.store, self.ids, work, repair)
        self.assertEqual(session_material_inputs(self.store, work, repair), slots)
        self.assertEqual(len(self.store.list_events('task', kinds=('session_material_inputs_bound',))), 1)

    def test_provisional_baseline_is_not_accepted_material(self):
        self.extracted(status='provisional')
        self.work()
        self.assertIsNone(self.bind())
        self.assertEqual(self.store.load_work_order('audit').record.attempts, 0)

    def test_registered_blind_review_accepts_only_its_provisional_claim_slot(self):
        packet = publish_packet(self.store, task_id='task', port_type=PortType.STATIC_CANDIDATE_BUNDLE,
            producer_expert_id='vuln_code_exec', work_order_id='author', status='provisional',
            summary_meta={'candidate_count': 0})
        reviewer = WorkOrder('review', 'task', 'falsify original claim', ('Review the claim.',),
                             'review_falsifier', operation='research')
        self.store.create_work_order(reviewer)
        self.assertIsNotNone(self.bind('review'))
        session = Session('review-session', 'review', 'task', 'expert', status='running')
        freeze_session_material_inputs(self.store, self.ids, reviewer, session)
        slots = session_material_inputs(self.store, reviewer, session)
        self.assertEqual(slots['static_candidates'][0]['packet_id'], packet['packet_id'])
        self.assertEqual(slots['static_candidates'][0]['status'], 'provisional')

    def test_exact_exit_review_preserves_assigned_original_without_bus_requirements(self):
        reviewer = WorkOrder('review', 'task', 'review exact report', ('Check original report.',),
            'review_attack_validator', exit_review_for='author', parent_delivery='original',
            exit_review_delivery='original', inputs=('report-original',))
        self.store.create_work_order(reviewer)
        reviewer = self.store.load_work_order('review').record
        self.assertEqual(self.bind('review'), reviewer)
        freeze_session_material_inputs(self.store, self.ids, reviewer,
            Session('review-session', 'review', 'task', 'expert', status='running'))
        self.assertEqual(self.store.list_events('task', kinds=('session_material_inputs_bound',)), [])


class MountedProcessingTest(MaterialFixture):
    def mount_route(self):
        self.extracted()
        self.route()
        directory = self.root / 'session'
        mount_port_inputs(self.store, self.evidence, 'task', 'vuln_code_exec', directory)
        return directory

    def test_mounted_route_pointer_authorizes_exact_inventory_without_unmounted_tree(self):
        directory = self.mount_route()
        roots = mounted_process_roots(directory, grant={'node': {'remote_root': '/lab'}})
        self.assertIn('/lab/routes', roots)
        self.assertNotIn('/lab', roots)
        args = {'action': 'file_inventory', 'source_path': '/lab/routes', 'output_name': 'inventory'}
        self.assertEqual(plan(args, source_roots=roots, output_root='/lab/private/out')['output_path'],
                         '/lab/private/out/inventory.jsonl')
        for source in ('/lab/extracted', '/other/routes'):
            with self.subTest(source=source), self.assertRaises(ValueError):
                plan({**args, 'source_path': source}, source_roots=roots, output_root='/lab/private/out')

    def test_manifest_path_traversal_cannot_widen_mounted_roots(self):
        directory = self.mount_route()
        manifest_path = directory / 'inputs/_port_manifest.json'
        document = json.loads(manifest_path.read_text())
        document['slots']['route_registry']['packets'][0]['mount_prefix'] = '../foreign'
        manifest_path.write_text(json.dumps(document))
        with self.assertRaisesRegex(ValueError, 'Session input tree'):
            mounted_process_roots(directory, grant={'node': {'remote_root': '/lab'}})

    def test_host_supplies_output_name_and_rejects_directory_basenames(self):
        directory = self.mount_route()
        self.store._repo.save('task_capabilities', 'task', {'node': {'remote_root': '/lab'}}, 0)
        calls = []
        host = HostTools.__new__(HostTools)
        host.store, host.ids = self.store, self.ids
        host._work = lambda _: SimpleNamespace(material_requirements=())
        host.lab = SimpleNamespace(process=lambda task_id, args, **kwargs:
                                   calls.append((args, kwargs)) or {'status': 'succeeded'})
        request = SimpleNamespace(task_id='task', session_dir=directory, is_cancelled=lambda: False)
        HostTools._lab_call(host, request, 'process',
            {'action': 'file_inventory', 'source_path': '/lab/routes'}, 'call',
            LabCallContext('task', 'audit', 'agent', 'session'))
        arguments, options = calls[0]
        self.assertRegex(arguments['output_name'], r'^process-output-\d+\.jsonl$')
        self.assertIn('/lab/routes', options['source_roots'])
        for name in ('../escape', 'out/result.jsonl', '/tmp/result.jsonl'):
            with self.subTest(name=name), self.assertRaises(ValueError):
                plan({**arguments, 'output_name': name}, source_roots=options['source_roots'],
                     output_root='/lab/private/out')
