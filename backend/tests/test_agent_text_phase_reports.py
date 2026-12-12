import unittest

from plumb.executor.agent_text import select_final_text


def _item(phase=None, text=None):
    return {'type': 'agentMessage', 'phase': phase, 'text': text}


class AgentTextPhaseReportTest(unittest.TestCase):
    def test_phase_report_is_not_fallback_final_text(self):
        self.assertEqual(
            select_final_text(
                _item(None, '[plumb-phase-report:sup-2]\ncurrent phase'),
                None,
                None,
            ),
            (None, None),
        )

    def test_phase_report_discards_earlier_progress_fallback(self):
        self.assertEqual(
            select_final_text(
                _item(None, '[plumb-phase-report:sup-2]\ncurrent phase'),
                None,
                'ordinary progress is not a Delivery',
            ),
            (None, None),
        )

    def test_later_final_answer_survives_an_interim_phase_report(self):
        interim = select_final_text(
            _item(None, '[plumb-phase-report:sup-2]\ncurrent phase'),
            None,
            None,
        )
        self.assertEqual(
            select_final_text(
                _item('final_answer', '{"status":"complete"}'),
                *interim,
            ),
            ('{"status":"complete"}', None),
        )

    def test_unphased_delivery_remains_fallback_text(self):
        self.assertEqual(
            select_final_text(
                _item(None, '{"status":"complete"}'),
                None,
                None,
            ),
            (None, '{"status":"complete"}'),
        )

    def test_final_answer_with_phase_report_marker_is_still_rejected(self):
        self.assertEqual(
            select_final_text(
                _item('final_answer', '[plumb-phase-report:sup-2]\nshould never be final'),
                None,
                None,
            ),
            (None, None),
        )


if __name__ == '__main__':
    unittest.main()
