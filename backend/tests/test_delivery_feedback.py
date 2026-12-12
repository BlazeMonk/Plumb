"""Projected delivery feedback preserves complete stored checks and reasons."""

import unittest

from plumb.kernel.delivery_feedback import delivery_feedback


class DeliveryFeedbackTest(unittest.TestCase):
    def _delivery(self, count=101):
        checks = [{
            'gate_id': 'static-audit',
            'item_id': 'matrix.trace_ref',
            'verdict': 'unmet',
            'reason': f'row {index} references no trace',
            'check_kind': 'schema',
        } for index in range(count)]
        return {
            'delivery_id': 'del-1',
            'work_order_id': 'wo-1',
            'session_id': 'sess-1',
            'attempt': 1,
            'disposition': 'partial',
            'reason': 'machine checks failed',
            'checks': checks,
        }

    def test_repeated_static_checks_remain_complete_in_projection(self):
        delivery = self._delivery(601)
        feedback = delivery_feedback(delivery)
        self.assertEqual(feedback['gate_check_count'], 601)
        self.assertFalse(feedback['gate_check_compacted'])
        self.assertEqual(feedback['gate_checks'], delivery['checks'])
        self.assertEqual(len(feedback['gate_checks']), 601)
        self.assertEqual(feedback['disposition'], 'partial')

    def test_full_projection_remains_complete_when_compression_not_requested(self):
        reason_lines = [f'group.trace_ref: row {index} references no group trace' for index in range(200)]
        delivery = self._delivery()
        delivery['reason'] = '\n'.join(reason_lines)
        feedback = delivery_feedback(delivery)
        self.assertFalse(feedback['reason_compacted'])
        self.assertEqual(feedback['reason_original_line_count'], 200)
        self.assertEqual(feedback['reason'], delivery['reason'])
        self.assertEqual(feedback['gate_checks'], delivery['checks'])
        self.assertFalse(feedback['gate_check_compacted'])

    def test_compact_lead_projection_is_bounded_but_preserves_failure_metrics(self):
        reason_lines = [f'group.trace_ref: row {index} references no group trace' for index in range(200)]
        delivery = self._delivery(601)
        delivery['reason'] = '\n'.join(reason_lines)
        feedback = delivery_feedback(delivery, compact_reason=True)
        self.assertTrue(feedback['reason_compacted'])
        self.assertEqual(feedback['reason_original_line_count'], 200)
        self.assertEqual(feedback['reason_family_count'], 1)
        self.assertIn('group.trace_ref: count=200', feedback['reason'])
        self.assertLessEqual(len(feedback['reason']), 2_000)
        self.assertTrue(feedback['gate_check_compacted'])
        self.assertEqual(feedback['gate_check_count'], 601)
        self.assertNotEqual(feedback['gate_checks'], delivery['checks'])
        self.assertEqual(feedback['gate_checks'][0]['count'], 601)

    def test_short_feedback_preserves_each_gate_check(self):
        delivery = self._delivery(3)
        feedback = delivery_feedback(delivery)
        self.assertEqual(feedback['gate_check_count'], 3)
        self.assertFalse(feedback['gate_check_compacted'])
        self.assertEqual(len(feedback['gate_checks']), 3)
        self.assertEqual(feedback['gate_checks'], delivery['checks'])

    def test_absent_checks_are_treated_as_empty_not_fatal(self):
        delivery = self._delivery()
        delivery['checks'] = None
        for compact in (False, True):
            with self.subTest(compact_reason=compact):
                feedback = delivery_feedback(delivery, compact_reason=compact)
                self.assertEqual(feedback['gate_check_count'], 0)
                self.assertEqual(feedback['gate_checks'], [])

    def test_compact_projection_is_grouped_and_does_not_infer_malformed_verdicts(self):
        delivery = self._delivery(3)
        checks = [None, '']
        for index in range(80):
            checks.append({
                'gate_id': f'other-gate-{index}',
                'verdict': 'unmet',
                'check_kind': 'schema',
                'item_id': f'x-{index}',
                'reason': 'unmet' * 400,
            })
        delivery['checks'] = checks
        delivery['reason'] = '\n'.join(f'family-{index}: failed' for index in range(200))
        feedback = delivery_feedback(delivery, compact_reason=True)
        self.assertEqual(feedback['gate_check_count'], 82)
        self.assertTrue(feedback['gate_check_compacted'])
        self.assertLessEqual(len(feedback['gate_checks']), 33)
        self.assertGreater(len(feedback['gate_checks']), 2)
        invalid = next(item for item in feedback['gate_checks'] if item['gate_id'] == '__invalid_check__')
        self.assertEqual(invalid['verdict'], 'unknown')
        self.assertLessEqual(invalid['count'], 2)
        self.assertFalse(any(item['verdict'] == 'met' for item in feedback['gate_checks']))
        self.assertTrue(any(item['gate_id'] == '__omitted_groups__' for item in feedback['gate_checks']))

    def test_absent_delivery_remains_none(self):
        self.assertIsNone(delivery_feedback(None))


if __name__ == '__main__':
    unittest.main()
