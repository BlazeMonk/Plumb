"""Dynamic verifier admission requires explicit candidate bindings."""

from unittest import TestCase

from plumb.contracts.plan import ProposedWorkOrder
from plumb.kernel.material_admission import dynamic_binding_problem


def proposal(**overrides):
    values = {
        'goal': 'verify point-1 and point-2 mentioned only in this goal text',
        'profile_id': 'dynamic_prober',
        'priority': 1,
        'acceptance': ('produce a verdict for every assigned point',),
        'targets': (),
        'depends_on': (),
        'material_requirements': (),
    }
    values.update(overrides)
    return ProposedWorkOrder(**values)


class DynamicInputAdmissionTest(TestCase):
    def test_empty_dynamic_order_is_rejected_even_when_goal_mentions_points(self):
        reason = dynamic_binding_problem(proposal())
        self.assertIn(
            f'{proposal().profile_id} proposals require explicit candidate/point inputs', reason)
        self.assertIn('point IDs in goal text are not inputs', reason)

    def test_explicit_target_binding_passes(self):
        self.assertEqual(
            dynamic_binding_problem(proposal(targets=('/evidence/point-packages/point-1',))),
            '')

    def test_material_requirement_binding_passes(self):
        self.assertEqual(
            dynamic_binding_problem(proposal(material_requirements=({
                'request_id': 'point-contract',
                'source_refs': (),
                'criterion_ids': ('produce a verdict for every assigned point',),
                'source_scope': ('/source',),
                'representation': 'files',
                'coverage': ('all assigned points',),
            },))),
            '')

    def test_dependency_binding_passes(self):
        self.assertEqual(
            dynamic_binding_problem(proposal(depends_on=('wo-static-analysis',))),
            '')

    def test_reuse_and_replacement_contracts_do_not_hit_the_new_dynamic_admission_rule(self):
        self.assertEqual(dynamic_binding_problem(proposal(work_order_id='wo-existing')), '')
        self.assertEqual(dynamic_binding_problem(proposal(
            replacement_of='wo-blocked', replacement_reason='publish the missing point package',
            rebind_dependents=('wo-consumer',))), '')

    def test_non_dynamic_expert_is_affected_only_by_its_existing_admission_rules(self):
        self.assertEqual(dynamic_binding_problem(proposal(profile_id='vuln_route_bypass')), '')
