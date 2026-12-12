import unittest
from types import SimpleNamespace

from plumb.contracts.prerequisite import (
    ACTIONS, REPRESENTATIONS, parameter_schema, prerequisite_specs, validate_parameters,
    validate_request)
from plumb.service.prerequisites import PrerequisiteService


class PreparationToolCapabilityTest(unittest.TestCase):
    def test_ilspy_is_a_fixed_source_transform(self):
        self.assertIn('ilspy', ACTIONS)
        self.assertEqual(REPRESENTATIONS['ilspy'], 'source_text')
        def spec(_name, description, parameters, _arguments):
            return {'name': _name, 'description': description, **parameters}
        description = prerequisite_specs(spec)[0]['description']
        self.assertIn('ilspy {path:absolute .NET assembly,type:exact FQN}', description)
        self.assertEqual(parameter_schema()['properties']['type'], {'type': 'string'})
        self.assertIn('ILSpy 9.1.0.7988', description)

    def test_ilspy_parameters_are_bounded(self):
        parameters = validate_parameters('ilspy', {'path': '/home/product/app/bin/App.dll'})
        self.assertEqual(parameters, {'path': '/home/product/app/bin/App.dll'})
        parameters = validate_parameters(
            'ilspy', {'path': '/home/product/app/bin/App.dll', 'type': 'Namespace.App'})
        self.assertEqual(parameters['type'], 'Namespace.App')
        with self.assertRaisesRegex(ValueError, 'ilspy'):
            validate_parameters('ilspy', {'path': '/home/product/app/bin/App.dll', 'member': 'x'})
        with self.assertRaisesRegex(ValueError, 'control characters'):
            validate_parameters('ilspy', {'path': '/home/product/app.dll', 'type': 'A\nB'})

    def test_fixed_tool_gate_blocks_missing_and_wrong_version(self):
        tools = {
            'cfr': {'path': '/opt/cfr.jar', 'version': '0.152'},
            'ilspy': {'path': '/opt/ilspycmd', 'version': '9.1.0.7988'},
        }
        self.assertIsNone(PrerequisiteService._missing_trusted_tool('cfr', tools))
        self.assertIsNone(PrerequisiteService._missing_trusted_tool('ilspy', tools))
        self.assertIsNotNone(PrerequisiteService._missing_trusted_tool('ilspy', {}))
        self.assertIsNotNone(PrerequisiteService._missing_trusted_tool(
            'cfr', {'cfr': {'path': '/opt/cfr.jar', 'version': '0.153'}}))

    def test_new_cfr_request_contract_rejects_legacy_tool_field(self):
        work = SimpleNamespace(acceptance={'g1'})
        request = {
            'criterion_ids': ['g1'],
            'source_refs': ['host-1'],
            'action_kind': 'ilspy',
            'parameters': {'path': '/home/product/app.dll'},
            'reason': 'restore one managed assembly',
        }
        validated = validate_request(request, work)
        self.assertEqual(validated['action_kind'], 'ilspy')
        self.assertEqual(validated['parameters'], {'path': '/home/product/app.dll'})


if __name__ == '__main__':
    unittest.main()
