"""Bounded automatic recovery for read-only reviewers after provider transport faults."""

import json
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path

from plumb.executor.base import ExecutorError
from plumb.kernel.exit_review import settle_exit_reviews
from plumb.kernel.ids import IdSequencer
from plumb.kernel.records import Session, Task, WorkOrder
from plumb.kernel.runtime_failures import (
    record_failure, retry_state, claim_retry, execution_succeeded,
)
from plumb.kernel.runtime_recovery import recover_startup_failures
from plumb.kernel.store import KernelStore, Stored
from plumb.persistence.evidence_store import EvidenceStore
from plumb.persistence.repository import Repository


def provider_502():
    return {
        'message': 'unexpected status 502 Bad Gateway',
        'codexErrorInfo': {'httpConnectionFailed': {'httpStatusCode': 502}},
    }


class RuntimeTransportRecoveryTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls._temp = tempfile.TemporaryDirectory()
        cls.temp = Path(cls._temp.name)

    @classmethod
    def tearDownClass(cls):
        cls._temp.cleanup()

    def store(self, *, record=True, preclassified=False, transport_failures=1,
              status='blocked', evidence=True):
        """Build one unchanged source submission and its interrupted reviewer."""
        root = Path(tempfile.mkdtemp(dir=self.temp, prefix='transport-'))
        store = KernelStore(Repository(root / 'store.db'))
        evidence = EvidenceStore(root / 'evidence')
        store.create_task(Task('task-1', 'product-1', 'continue research', 'authorized',
                                'simulation', status='running'))
        store.create_work_order(WorkOrder(
            'wo-source', 'task-1', 'source commit', (), 'extractor',
            status='waiting', attempts=1, waiting_for='exit_gate_review'))
        store.append_delivery('del-1000', {
            'delivery_id': 'del-1000', 'work_order_id': 'wo-source', 'attempt': 1,
            'session_id': 'sess-source', 'delivery_contract_version': 2,
            'acceptance_items': [{'id': 'c1', 'text': 'source criterion'}],
            'disposition': 'review_required', 'reason': 'awaiting independent review',
            'output': {}, 'artifacts': [],
        })
        store.create_work_order(WorkOrder(
            'wo-review', 'task-1', 'independent exit review', ('source criterion',),
            'extractor', parent_delivery='del-1000', status=status, attempts=1,
            exit_review_for='wo-source', exit_review_attempt=1,
            exit_review_delivery='del-1000', wait_reason='provider transport failed'))
        store.create_session(Session('sess-1', 'wo-review', 'task-1', 'expert',
                                     status='blocked', provider_id='custom'))

        if preclassified:
            failure = {
                'task_id': 'task-1', 'session_id': 'sess-1', 'work_order_id': 'wo-review',
                'expert_id': 'extractor', 'attempt': 1, 'scope_key': 'work:wo-review',
                'phase': 'result', 'turn_start_attempted': True, 'prior_error': None,
                'error_kind': 'executor_error', 'reason': 'provider transport failed',
                'cleanup_confirmed': True, 'retryable_startup': False,
                'startup_failures': 0, 'max_startup_attempts': 3, 'retry_at': None,
                'created_at': 10, 'recovery_sessions': [], 'resolved': False,
                'transport_failures': transport_failures, 'max_transport_attempts': 3,
            }
            store._repo.save('runtime_failures', 'sess-1', failure, 0)
            store._repo.save('runtime_retry_state', 'work:wo-review', failure, 0)
            if evidence:
                result = {'execution_error': {'phase': 'result', 'provider_error': provider_502()}}
                evidence.put('task-1', 'sess-1-process-result', json.dumps(result).encode(),
                             kind='session_runtime')
            return store, evidence

        if record:
            error = ExecutorError('provider transport failed', cleanup_confirmed=True,
                                  diagnostics={
                                      'phase': 'result', 'turn_start_attempted': True,
                                      'provider_error': provider_502(),
                                  })
            record_failure(store, Session('sess-1', 'wo-review', 'task-1', 'expert',
                                           provider_id='custom'), error, 10)
            stored = store._repo.load('runtime_retry_state', 'work:wo-review')
            if stored and transport_failures != 1:
                state = {**stored[0], 'transport_failures': transport_failures}
                store._repo.save('runtime_retry_state', 'work:wo-review', state, stored[1])
        return store, evidence

    def _set_review_status(self, store, status):
        stored = store.load_work_order('wo-review')
        store.save_work_order(Stored(replace(stored.record, status=status), stored.revision))

    def test_structured_review_502_is_rearmed_and_the_new_review_settles_the_submission(self):
        store, evidence = self.store(record=True)
        recover_startup_failures(store, evidence, 'task-1', 100)

        review = store.load_work_order('wo-review').record
        self.assertEqual(review.status, 'pending')
        self.assertEqual(review.waiting_for, 'provider_retry')
        state = retry_state(store, review.task_id, review)
        self.assertEqual(state['transport_failures'], 1)
        self.assertEqual(state['retry_at'], 100)
        self.assertFalse(state['resolved'])

        # Explicit recovery runs again after a restart. It must treat this as a reservation,
        # not as a new allowance.
        events_before = store.list_events('task-1', kinds=('runtime_retry_rearmed',))
        recover_startup_failures(store, EvidenceStore(evidence.root), 'task-1', 101)
        self.assertEqual(len(events_before), 1)
        self.assertEqual(store.list_events('task-1', kinds=('runtime_retry_rearmed',)), events_before)
        review_work = store.load_work_order('wo-review').record
        review_state = retry_state(store, review_work.task_id, review_work)
        self.assertEqual(review_state['transport_failures'], 1)

        reservation = Session('sess-2', 'wo-review', 'task-1', 'expert',
                              provider_id='custom')
        store.create_session(reservation)
        claim_retry(store, reservation)
        self.assertEqual(retry_state(store, review_work.task_id, review_work)['active_session_id'], 'sess-2')

        self._set_review_status(store, 'completed')
        execution_succeeded(store, reservation)
        store.append_delivery('del-1001', {
            'delivery_id': 'del-1001', 'work_order_id': 'wo-review', 'attempt': 1,
            'disposition': 'accepted', 'reason': 'audit passed', 'output': {
                'exit_gate_coverage': [], 'goal_coverage': [{
                    'criterion_id': 'source criterion', 'verdict': 'met',
                    'evidence_ref': ['ev-1001'], 'reason': 'audit passed',
                }],
            }, 'artifacts': [],
        })

        settle_exit_reviews(store, IdSequencer(), 'task-1', evidence=evidence)

        source = store.load_work_order('wo-source').record
        self.assertEqual(source.status, 'completed')
        self.assertEqual(source.attempts, 1)
        self.assertEqual(source.waiting_for, '')
        original = store.list_deliveries_for_work_order('wo-source')
        self.assertEqual({row['delivery_id'] for row in original}, {'del-1000', 'del-1'})
        published = next(row for row in original if row['delivery_id'] == 'del-1')
        self.assertEqual(published['disposition'], 'accepted')
        item = next(row for row in original if row['delivery_id'] == 'del-1000')
        self.assertEqual(item['disposition'], 'review_required')
        self.assertEqual(item['attempt'], 1)
        settled = [row for row in store.list_events('task-1')
                   if row.get('kind') == 'expert_exit_review_settled']
        self.assertEqual(len(settled), 1)
        self.assertTrue(settled[0]['accepted'])
        self.assertEqual(settled[0]['review_work_order_id'], 'wo-review')
        self.assertEqual(retry_state(store, review_work.task_id, review_work)['resolved'], True)
        self.assertEqual(retry_state(store, review_work.task_id, review_work)['transport_failures'], 0)

    def test_historical_review_transport_failure_is_rearmed_from_structured_receipt(self):
        store, evidence = self.store(record=False, preclassified=True)
        recover_startup_failures(store, evidence, 'task-1', 100)
        work = store.load_work_order('wo-review').record
        state = retry_state(store, work.task_id, work)
        self.assertEqual(work.status, 'pending')
        self.assertEqual(work.waiting_for, 'provider_retry')
        self.assertFalse(state['resolved'])
        self.assertEqual(state['retry_at'], 100)
        self.assertTrue(provider_transport_failure_of(state))

    def test_non_review_work_is_not_armed_by_provider_transport_failure(self):
        store, evidence = self.store()
        stored = store.load_work_order('wo-review')
        store.save_work_order(Stored(replace(stored.record, exit_review_for=''), stored.revision))
        review = store.load_work_order('wo-review').record
        state = retry_state(store, 'task-1', review)
        recover_startup_failures(store, evidence, 'task-1', 100)
        work = store.load_work_order('wo-review').record
        self.assertEqual(work.status, 'blocked')
        self.assertIsNone(state['retry_at'])

    def test_transport_allowance_is_bounded_and_restart_does_not_extend_it(self):
        store, evidence = self.store(record=True)
        session = Session('sess-2', 'wo-review', 'task-1', 'expert', status='blocked', provider_id='custom')
        store.create_session(session)
        error = ExecutorError('provider transport failed again', cleanup_confirmed=True,
                              diagnostics={'phase': 'result', 'turn_start_attempted': True,
                                           'provider_error': provider_502()})
        self._set_review_status(store, 'blocked')
        failure = record_failure(store, session, error, 110)
        self.assertEqual(failure['transport_failures'], 2)
        recover_startup_failures(store, evidence, 'task-1', 120)
        self.assertEqual(store.load_work_order('wo-review').record.status, 'pending')

        session = Session('sess-3', 'wo-review', 'task-1', 'expert', status='blocked', provider_id='custom')
        store.create_session(session)
        self._set_review_status(store, 'blocked')
        failure = record_failure(store, session, error, 130)
        self.assertEqual(failure['transport_failures'], 3)
        self.assertIsNone(failure['retry_at'])
        recover_startup_failures(store, evidence, 'task-1', 140)
        self.assertEqual(store.load_work_order('wo-review').record.status, 'blocked')
        review_work = store.load_work_order('wo-review').record
        self.assertIsNone(retry_state(store, review_work.task_id, review_work)['retry_at'])
        review_state = retry_state(store, review_work.task_id, review_work)
        self.assertEqual(review_state['transport_failures'], 3)

    def test_a_different_fault_class_does_not_refresh_the_transport_allowance(self):
        store, evidence = self.store(record=True)
        recover_startup_failures(store, evidence, 'task-1', 100)

        non_transport = ExecutorError('review protocol was rejected', cleanup_confirmed=True,
                                      diagnostics={'phase': 'result', 'turn_start_attempted': True,
                                                   'error_kind': 'delivery_rejected'})
        reservation = Session('sess-2', 'wo-review', 'task-1', 'expert', status='blocked', provider_id='custom')
        store.create_session(reservation)
        self._set_review_status(store, 'blocked')
        failure = record_failure(store, reservation, non_transport, 110)
        self.assertEqual(failure['error_kind'], 'delivery_rejected')
        self.assertEqual(failure['transport_failures'], 1)
        self.assertFalse(failure['retryable_transport'])

        next_transport = ExecutorError('provider transport failed again', cleanup_confirmed=True,
                                       diagnostics={'phase': 'result', 'turn_start_attempted': True,
                                                    'provider_error': provider_502()})
        reservation = Session('sess-3', 'wo-review', 'task-1', 'expert', status='blocked', provider_id='custom')
        store.create_session(reservation)
        self._set_review_status(store, 'blocked')
        failure = record_failure(store, reservation, next_transport, 120)
        self.assertEqual(failure['transport_failures'], 2)

        recover_startup_failures(store, evidence, 'task-1', 130)
        self.assertEqual(store.load_work_order('wo-review').record.status, 'pending')
        review_work = store.load_work_order('wo-review').record
        review_state = retry_state(store, review_work.task_id, review_work)
        self.assertEqual(review_state['transport_failures'], 2)

    def test_reserved_active_resolved_or_cleanup_pending_review_is_not_rearmed(self):
        def assert_not_armed(update):
            store, evidence = self.store(record=True)
            state, revision = store._repo.load('runtime_retry_state', 'work:wo-review')
            store._repo.save('runtime_retry_state', 'work:wo-review', update(state), revision)
            work_before = store.load_work_order('wo-review').record
            recover_startup_failures(store, evidence, 'task-1', 100)
            self.assertEqual(store.load_work_order('wo-review').record.status, work_before.status)
            self.assertEqual(store.list_events('task-1', kinds=('runtime_retry_rearmed',)), [])

        assert_not_armed(lambda row: {**row, 'resolved': True})
        assert_not_armed(lambda row: {**row, 'active_session_id': 'reserved-review'})
        assert_not_armed(lambda row: {**row, 'retry_at': 200})
        assert_not_armed(lambda row: {**row, 'cleanup_confirmed': False})

    def test_a_replaced_source_review_or_peer_reviewer_blocks_automatic_rearm(self):
        for replacement in ('wo-source', 'wo-review'):
            with self.subTest(replacement_of=replacement):
                store, evidence = self.store(record=True)
                store.create_work_order(WorkOrder(
                    'wo-replacement', 'task-1', 'replacement', (), 'extractor',
                    replacement_of=replacement))
                recover_startup_failures(store, evidence, 'task-1', 100)
                self.assertEqual(store.load_work_order('wo-review').record.status, 'blocked')

        store, evidence = self.store(record=True)
        store.create_work_order(WorkOrder(
            'wo-peer-review', 'task-1', 'peer reviewer', (), 'extractor',
            attempts=1, exit_review_for='wo-source', exit_review_attempt=1,
            exit_review_delivery='del-1000', status='pending'))
        recover_startup_failures(store, evidence, 'task-1', 100)
        self.assertEqual(store.load_work_order('wo-review').record.status, 'blocked')

    def test_a_changed_author_attempt_delivery_or_in_flight_reviewer_blocks_rearm(self):
        store, evidence = self.store(record=True)
        source = store.load_work_order('wo-source')
        store.save_work_order(Stored(replace(source.record, attempts=2), source.revision))
        recover_startup_failures(store, evidence, 'task-1', 100)
        self.assertEqual(store.load_work_order('wo-review').record.status, 'blocked')

        store, evidence = self.store(record=True)
        delivery, revision = store._repo.load('deliveries', 'del-1000')
        store._repo.save('deliveries', 'del-1000',
                         {**delivery, 'disposition': 'accepted'}, revision)
        recover_startup_failures(store, evidence, 'task-1', 100)
        self.assertEqual(store.load_work_order('wo-review').record.status, 'blocked')

        store, evidence = self.store(record=True)
        store.create_session(Session('sess-reservation', 'wo-review', 'task-1', 'expert',
                                     status='running', provider_id='custom'))
        recover_startup_failures(store, evidence, 'task-1', 100)
        self.assertEqual(store.load_work_order('wo-review').record.status, 'blocked')

    def test_product_http_502_and_unclassified_dns_do_not_become_provider_transport(self):
        product_502 = ExecutorError(
            'target product returned HTTP 502', cleanup_confirmed=True,
            diagnostics={'phase': 'execution', 'turn_start_attempted': True,
                         'tool': 'plumb_lab_run'})
        dns = ExecutorError(
            'provider dns lookup failed', cleanup_confirmed=True,
            diagnostics={'phase': 'execution', 'turn_start_attempted': True,
                         'provider_error': {
                             'message': 'getaddrinfo: temporary failure in name resolution',
                             'codexErrorInfo': {'httpConnectionFailed': {}},
                         }})
        for error in (product_502, dns):
            with self.subTest(reason=str(error)):
                store, evidence = self.store(record=False)
                reservation = Session('sess-2', 'wo-review', 'task-1', 'expert',
                                      provider_id='custom')
                store.create_session(reservation)
                failure = record_failure(store, reservation, error, 10)
                self.assertNotEqual(failure['error_kind'], 'provider_transport_failure')
                self.assertFalse(failure['retryable_transport'])
                self.assertEqual(failure['transport_failures'], 0)
                recover_startup_failures(store, evidence, 'task-1', 100)
                self.assertEqual(store.load_work_order('wo-review').record.status, 'blocked')

    def test_provider_transport_classification_requires_structured_provider_receipt(self):
        self.assertTrue(provider_transport_failure_of(
            {'provider_error': provider_502()}))
        self.assertFalse(provider_transport_failure_of(
            {'error_kind': 'provider_transport_failure', 'provider_error': None}))
        self.assertFalse(provider_transport_failure_of(
            {'error_kind': 'provider_transport_failure', 'reason': 'target product 502'}))


def provider_transport_failure_of(failure):
    from plumb.contracts.provider_error import provider_transport_failure
    return provider_transport_failure(failure)


if __name__ == '__main__':
    unittest.main()
