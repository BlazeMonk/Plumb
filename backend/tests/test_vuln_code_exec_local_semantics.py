import importlib.util
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = (ROOT / 'src/plumb/modules/knowledge/content/experts/vuln_code_exec/scripts/'
          'static_audit_check.py')


def load_checker():
    spec = importlib.util.spec_from_file_location('vuln_code_exec_static_audit_check', SCRIPT)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module.check


class VulnCodeExecLocalSemantics(unittest.TestCase):
    def setUp(self):
        self.check = load_checker()

    def row(self, **overrides):
        row = {
            'coverage_id': 'c1',
            'group_id': 'g1',
            'trace_ref': 't1',
            'analysis_state': 'analyzed',
            'class_state': 'other',
            'result': 'refuted',
            'class_reason': 'The concrete servlet reads no request-controlled script or command.',
            'point_ids': [],
        }
        row.update(overrides)
        return row

    def snapshot(self, rows, groups=None):
        return {
            'expert_id': 'vuln_code_exec',
            'rows': rows,
            'groups': groups or [{
                'group_id': 'g1',
                'trace_ref': 't1',
                'equivalence_conditions': ['same handler'],
                'exceptions': [],
            }],
            'points': {},
        }

    def test_weak_group_cannot_carry_generic_negative(self):
        problems = self.check(self.snapshot(
            [self.row(class_reason='Group G10 is a HTTP route family; full A1-A6 enumeration found no user-controlled command or evaluator sink.')],
            groups=[{
                'group_id': 'g1',
                'trace_ref': 't1',
                'equivalence_conditions': ['same accepted source_path', 'same registration family',
                                          'shared A1-A6 applicability scan'],
                'exceptions': [],
            }],
        ))
        codes = {item['code'] for item in problems}
        self.assertIn('expert.generic_negative_reason', codes)
        self.assertIn('expert.weak_group_negative', codes)

    def test_split_exception_may_have_its_own_trace(self):
        problems = self.check(self.snapshot(
            [self.row(trace_ref='t-exception', class_reason='The concrete servlet only renders a static template.')],
            groups=[{
                'group_id': 'g1',
                'trace_ref': 't1',
                'equivalence_conditions': ['same accepted source_path'],
                'exceptions': ['c1'],
            }],
        ))
        self.assertEqual(problems, [])

    def test_access_control_is_not_refutation(self):
        problems = self.check(self.snapshot(
            [self.row(class_reason='The endpoint requires authentication, so it is not accessible anonymously.')],
        ))
        self.assertIn('expert.auth_as_refutation', {item['code'] for item in problems})


if __name__ == '__main__':
    unittest.main()
