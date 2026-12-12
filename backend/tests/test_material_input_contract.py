"""One port authority, explicit legacy bridging and unchanged work responsibility."""

from dataclasses import replace
import json
from pathlib import Path
import tempfile
import unittest

from plumb.contracts.io_registry import PortType
from plumb.kernel.ids import IdSequencer
from plumb.kernel.material_input_contract import PORT_INPUTS, PORT_STATIC_BRIDGE, material_input_mode
from plumb.kernel.material_input_state import current_input_blocker, reconcile_material_inputs
from plumb.kernel.port_bus import mark_packets_stale, publish_packet
from plumb.kernel.port_material_catalog import material_navigation
from plumb.kernel.product_material_admission import bind_product_material_inputs
from plumb.kernel.records import Session, Task, WorkOrder
from plumb.kernel.static_audit_contract import bind_static_audit_contract
from plumb.kernel.static_audit_inputs import _read_baseline
from plumb.kernel.static_audit_port_bridge import _accepted_source, bridge_available
from plumb.kernel.store import KernelStore, Stored
from plumb.persistence.evidence_store import EvidenceStore
from plumb.persistence.repository import Repository


class MaterialFixture(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.store = KernelStore(Repository(self.root / 'state.db'))
        self.evidence = EvidenceStore(self.root / 'evidence')
        self.ids = IdSequencer()
        self.store.create_task(Task('task', 'product', 'research', 'authorized', 'simulation', status='running'))
        self.store.append_event('bus', {'kind': 'dag_port_bus_initialized', 'task_id': 'task'})

    def extracted(self, **overrides):
        return publish_packet(self.store, task_id='task', port_type=PortType.EXTRACTED_TREE,
            producer_expert_id='extractor', work_order_id='extractor', **overrides)

    def pointer(self, **overrides):
        document = {'schema': 'interface-inventory/v1', 'inventory_dir_abs': '/lab/routes',
            'shard_count': 77, 'interface_count': 2305, 'protocol_counts': {'http': 2305},
            'sample_interface_id': 'route-1', 'coverage_state': 'partial',
            'open_gaps': ['Runtime-only aliases remain unresolved.'], 'evidence_refs': ['raw-route']}
        document.update(overrides)
        return document

    def route(self, *, content=None, path='interface_location.json', extra=(), disposition='accepted', **overrides):
        reference = self.ids.mint('route')
        raw = json.dumps(self.pointer() if content is None else content).encode()
        self.evidence.put('task', reference, raw, kind='accepted_artifact')
        work_id, session_id, delivery_id = (self.ids.mint(key) for key in ('source', 'sess', 'del'))
        self.store.create_work_order(WorkOrder(work_id, 'task', 'enumerate routes', (),
                                              'api_extractor', status='completed', attempts=1))
        self.store.create_session(Session(session_id, work_id, 'task', 'expert', status='finished'))
        artifacts = [{'relative_path': path, 'artifact_ref': reference}, *extra]
        # Real persisted Deliveries carry work/session identity without redundant task_id.
        self.store.append_delivery(delivery_id, {'delivery_id': delivery_id, 'work_order_id': work_id,
            'session_id': session_id, 'attempt': 1, 'disposition': disposition, 'artifacts': artifacts,
            'reason': 'Accepted original.', 'output': {}})
        return publish_packet(self.store, task_id='task', port_type=PortType.ROUTE_REGISTRY,
            producer_expert_id='api_extractor', work_order_id=work_id, session_id=session_id,
            delivery_id=delivery_id, artifacts=artifacts, **overrides)

    def work(self, identifier='audit', *, unit=None, **overrides):
        work = WorkOrder(identifier, 'task', 'audit source', ('Preserve original coverage.',),
                         'vuln_code_exec', operation='research', **overrides)
        if unit:
            policy = {'version': 1, 'unit': unit,
                      'required_sub_item_ids': [] if unit == 'interface_identity' else ['unit-1', 'unit-2']}
            work = bind_static_audit_contract(work, checker_source='def check(snapshot):\n    return []\n',
                                              coverage_policy=policy)
        self.store.create_work_order(work)
        return work

    def bind(self, identifier='audit'):
        return bind_product_material_inputs(self.store, self.evidence, self.ids,
                                             self.store.load_work_order(identifier))


class MaterialAuthorityTest(MaterialFixture):
    def test_port_task_ignores_existing_legacy_index_and_blocks_missing_required_port(self):
        path = self.store.sessions_root / 'product/materials/index.json'
        path.parent.mkdir(parents=True)
        path.write_text('{"entries":[{"type":"extracted_tree"}]}')
        work = self.work(inputs=('old-explicit-reference',))
        self.assertEqual(material_input_mode(self.store, work), PORT_INPUTS)
        self.assertIsNone(self.bind())
        blocked = self.store.load_work_order('audit').record
        self.assertEqual(blocked.attempts, 0)
        self.assertEqual(current_input_blocker(self.store, blocked)['owner'], 'host_material_binding')
        self.extracted()
        self.assertEqual(reconcile_material_inputs(self.store, self.evidence, self.ids, 'task', reason='new input'),
                         ('audit',))
        self.assertEqual(self.store.load_work_order('audit').record.port_bindings, {})

    def test_paused_publication_is_inert_and_resume_rearms_only_current_leaf(self):
        self.work('original', status='blocked', waiting_for='port_inputs_unavailable')
        self.work('successor', status='blocked', waiting_for='port_inputs_unavailable', replacement_of='original')
        task = self.store.load_task('task')
        self.store.save_task(Stored(replace(task.record, status='paused'), task.revision))
        self.extracted()
        self.assertEqual(reconcile_material_inputs(self.store, self.evidence, self.ids, 'task', reason='publication'), ())
        task = self.store.load_task('task')
        self.store.save_task(Stored(replace(task.record, status='running'), task.revision))
        self.assertEqual(reconcile_material_inputs(self.store, self.evidence, self.ids, 'task', reason='continue'),
                         ('successor',))
        self.assertEqual(self.store.load_work_order('original').record.status, 'blocked')
        self.assertEqual(self.store.load_work_order('successor').record.status, 'pending')
        self.assertEqual(len(self.store.list_work_orders('task')), 2)

    def test_navigation_matches_resolver_for_accepted_cross_epoch_source(self):
        old = self.extracted()
        new = self.extracted()
        self.store._repo.save('dag_epochs', 'task', {'task_id': 'task', 'epoch': 2}, 0)
        rows = {row['packet_id']: row for row in material_navigation(self.store, 'task')['packets']}
        self.assertFalse(rows[old['packet_id']]['current'])
        self.assertTrue(rows[new['packet_id']]['current'])
        self.assertFalse(rows[new['packet_id']]['current_epoch'])


class LegacyPortBridgeTest(MaterialFixture):
    def test_semantic_bridge_preserves_frozen_contract_and_marks_pointer_as_provenance(self):
        self.extracted()
        packet = self.route(content=self.pointer(sample_interface_id=' route-1 '))
        original = self.work(unit='semantic_unit')
        bound = self.bind()
        before, after = original.artifact_contract['static_audit'], bound.artifact_contract['static_audit']
        for field in ('local_checker_source', 'coverage_policy', 'schema', 'contract_doc'):
            self.assertEqual(after[field], before[field])
        self.assertEqual(bound.acceptance, original.acceptance)
        self.assertEqual(after['materials_binding'], PORT_STATIC_BRIDGE)
        self.assertEqual(after['material_scope']['anchor_count'], 1)
        self.assertEqual(after['material_scope']['declared_interface_count'], 2305)
        self.assertIsNone(after['material_scope']['covered_interface_count'])
        self.assertFalse(after['material_scope']['identity_set_complete'])
        self.assertEqual(after['material_scope']['open_gaps'], self.pointer()['open_gaps'])
        self.assertEqual(after['report_summary_requirements']['interface_analysis_status'], 'unknown')
        baseline, problems = _read_baseline(after, self.evidence)
        self.assertEqual(problems, [])
        self.assertEqual(len(baseline), 1)
        self.assertEqual(next(iter(baseline.values()))['identifier'], 'route-1')
        self.assertEqual(bound.port_bindings['route_registry'], [packet['packet_id']])
        self.assertEqual(len(self.store.list_events('task', kinds=('static_material_binding_bridged',))), 1)

    def test_interface_identity_rejects_count_or_sample_as_complete_denominator(self):
        self.extracted()
        self.route()
        self.work(unit='interface_identity')
        self.assertIsNone(self.bind())
        work = self.store.load_work_order('audit').record
        self.assertEqual(current_input_blocker(self.store, work)['code'], 'interface_identity_archive_required')
        self.assertEqual(work.attempts, 0)

    def test_full_registry_and_same_delivery_csv_bind_complete_identity_set(self):
        self.extracted()
        self.evidence.put('task', 'identity-csv', b'interface_id\nroute-1\nroute-2\n', kind='accepted_artifact')
        self.route(path='route_registry.json', content={'schema': 'api-route-registry/v2',
            'interfaces': [{'interface_id': 'route-1'}, {'interface_id': 'route-2'}]},
            extra=({'relative_path': 'network_interfaces.csv', 'artifact_ref': 'identity-csv'},))
        self.work(unit='interface_identity')
        config = self.bind().artifact_contract['static_audit']
        self.assertTrue(config['material_scope']['identity_set_complete'])
        baseline, problems = _read_baseline(config, self.evidence)
        self.assertEqual(problems, [])
        self.assertEqual(len(baseline), 2)

    def test_started_or_frozen_audit_is_not_automatically_bridged(self):
        work = self.work(unit='method_family')
        self.store.create_session(Session('prior', 'audit', 'task', 'expert', status='finished'))
        self.assertFalse(bridge_available(self.store, work))
        unstarted = replace(work, work_order_id='unstarted', artifact_contract={'static_audit': {
            **work.artifact_contract['static_audit'], 'materials_index_ref': 'frozen'}})
        self.assertFalse(bridge_available(self.store, unstarted))
        baselined = replace(unstarted, artifact_contract={'static_audit': {
            **work.artifact_contract['static_audit'], 'materials_baselines': [{'artifact_ref': 'original'}]}})
        self.assertFalse(bridge_available(self.store, baselined))
        self.assertIsNone(self.bind())
        self.assertEqual(self.store.load_work_order('audit').record.artifact_contract, work.artifact_contract)

    def test_ambiguous_stale_and_wrong_anchor_sources_block_without_attempt(self):
        self.extracted()
        first = self.route()
        self.route(supersede_previous=False)
        self.work(unit='method_family')
        self.assertIsNone(self.bind())
        stored = self.store.load_work_order('audit')
        static = {**stored.record.artifact_contract['static_audit'],
                  'assigned_baseline_identities': [{'key': 'wrong', 'identifier': 'route-2'}]}
        selected = replace(stored.record, port_bindings={'route_registry': [first['packet_id']]},
                           artifact_contract={**stored.record.artifact_contract, 'static_audit': static})
        self.store.save_work_order(Stored(selected, stored.revision))
        self.assertIsNone(self.bind())
        self.assertEqual(current_input_blocker(self.store, self.store.load_work_order('audit').record)['code'],
                         'provenance_anchor_mismatch')
        mark_packets_stale(self.store, 'task', packet_ids=[first['packet_id']], reason='superseded source')
        self.assertIsNone(self.bind())
        self.assertEqual(self.store.load_work_order('audit').record.attempts, 0)

    def test_source_membership_checks_work_session_and_accepted_delivery_without_redundant_task_id(self):
        packet = self.route()
        self.assertEqual(_accepted_source(self.store, packet)['delivery_id'], packet['delivery_id'])
        for changed in ({'task_id': 'foreign'}, {'work_order_id': 'foreign'}, {'session_id': 'foreign'}):
            with self.subTest(changed=changed), self.assertRaisesRegex(ValueError, 'exact accepted source'):
                _accepted_source(self.store, {**packet, **changed})

    def test_reviewed_source_chain_is_accepted_and_future_promotions_name_the_wrapper(self):
        from plumb.kernel.port_publication import promote_provisional_packets
        from plumb.kernel.port_bus import list_packets

        packet = self.route(disposition='review_required', status='provisional')
        original = self.store.list_deliveries_for_work_order(packet['work_order_id'])[0]
        accepted_id = self.ids.mint('del')
        accepted = {**original, 'delivery_id': accepted_id, 'disposition': 'accepted',
                    'source_delivery_id': original['delivery_id']}
        self.store.append_delivery(accepted_id, accepted)
        unrelated = publish_packet(self.store, task_id='task', port_type=PortType.RUNTIME_SURFACE_MAP,
            producer_expert_id='api_extractor', work_order_id=packet['work_order_id'],
            delivery_id=self.ids.mint('del'), session_id='other-session', status='provisional')
        self.assertEqual(_accepted_source(self.store, packet)['delivery_id'], accepted_id)
        work = self.store.load_work_order(packet['work_order_id']).record
        promote_provisional_packets(self.store, self.evidence, self.ids, work, original['delivery_id'])
        packets = list_packets(self.store, 'task', port_type=PortType.ROUTE_REGISTRY, allow_provisional=False)
        self.assertEqual([row.delivery_id for row in packets], [accepted_id])
        self.assertEqual(self.store._repo.load('port_packets', unrelated['packet_id'])[0]['status'], 'provisional')

    def test_pointer_report_cannot_count_one_sample_as_interface_coverage(self):
        from plumb.kernel.static_audit_report import _validate_report
        from plumb.kernel.static_audit_shared import _ParsedState, STATIC_AUDIT_SCHEMA
        from plumb.kernel.session_prompt import static_material_scope_directive

        self.extracted()
        self.route()
        self.work(unit='semantic_unit')
        bound = self.bind()
        config = bound.artifact_contract['static_audit']
        state = _ParsedState()
        state.report = {**config['report_summary_requirements'], 'schema': STATIC_AUDIT_SCHEMA,
            'confirmed_vulnerability_count': 0, 'vulnerability_count': 0, 'vulnerability_found': 'no',
            'full_analysis_status': 'partial', 'non_interface_surface_analysis_status': 'not inspected',
            'top_gaps': [], 'semantic_unit_denominator': 2, 'semantic_unit_closed_count': 0,
            'semantic_unit_analysis_status': '0/2'}
        self.assertFalse(any(row['code'] == 'report.provenance_scope' for row in _validate_report(state, config)))
        state.report['interface_denominator'] = 1
        self.assertTrue(any(row['code'] == 'report.provenance_scope' for row in _validate_report(state, config)))
        self.assertIn('interface_denominator=null', static_material_scope_directive(bound))

    def test_cross_epoch_accepted_material_is_valid_and_frozen_snapshot_does_not_drift(self):
        self.extracted()
        self.route()
        self.store._repo.save('dag_epochs', 'task', {'task_id': 'task', 'epoch': 2}, 0)
        self.work(unit='method_family')
        bound = self.bind()
        stored = self.store.load_work_order('audit')
        self.store.save_work_order(Stored(bound, stored.revision))
        snapshot = bound.artifact_contract['static_audit']['materials_index_ref']
        self.route()
        rebound = self.bind()
        self.assertEqual(rebound.artifact_contract['static_audit']['materials_index_ref'], snapshot)
        self.assertEqual(rebound.port_bindings, bound.port_bindings)
        mark_packets_stale(self.store, 'task', packet_ids=bound.port_bindings['extracted_tree'], reason='invalid tree')
        self.assertIsNone(self.bind())
        self.assertEqual(self.store.load_work_order('audit').record.artifact_contract['static_audit']['materials_index_ref'], snapshot)
