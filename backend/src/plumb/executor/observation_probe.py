"""Target-free declarations and a local fixed-reader roundtrip for explicit self-checks."""

import json
from pathlib import Path

from plumb.contracts.host_tools import tool_specs
from plumb.contracts.observation_tools import inline_artifact_spec, observation_request, observation_specs
from plumb.kernel.artifact_staging import artifact_submit_spec

OBJECT_ID = 'probe-properties'
UNSELECTED = 'unselected-self-check-sentinel'


def probe_specs():
    # Node presence selects the same stored-observation declaration; no configured node is read.
    base = tool_specs({'node': {'node_id': 'self-check'}, 'services': []})
    return (*observation_specs(base), inline_artifact_spec(artifact_submit_spec()))


def validate_selection(profile, transport, *, documentation_search=False, native_subagents=False,
                       network_access=False, dynamic_tools=None):
    if (profile not in ('structured', 'lead', 'format_repair') or transport != 'app-server'
            or documentation_search or native_subagents or network_access):
        raise ValueError('Lab observation self-check requires app-server and one explicit '
                         'structured, lead or format_repair profile without search, subagents or network.')
    if dynamic_tools is not None:
        expected = probe_specs() if profile == 'structured' else ()
        if tuple(dynamic_tools) != expected:
            raise ValueError('Lab observation self-check uses only its fixed target-free tool declarations.')


def probe_prompt():
    return (' Then call plumb_lab_observe with object_id="' + OBJECT_ID
            + '". This object is a temporary local self-check fixture, not an SSH target. '
              'Read the selected service.port field from its result.')


class ObservationProbe:
    def __init__(self, directory, checks):
        path = Path(directory).resolve() / 'observation-fixture.properties'
        path.write_text('service.port=8123\nunselected=' + UNSELECTED + '\n', encoding='utf-8')
        self.contract = {'version': 1, 'node_id': 'self-check', 'objects': [{
            'id': OBJECT_ID, 'reader': 'properties', 'path': str(path), 'fields': ['service.port']}]}
        self.checks = checks

    def read(self, args, call_id):
        from plumb.adapters.lab_observation import observe

        descriptor = observation_request(self.contract, **args)
        result = observe(descriptor, args.get('offset', 0), args.get('limit', 65536))
        selected = result.get('observation', {})
        passed = (result.get('status') == 'succeeded' and selected.get('fields') == {'service.port': '8123'}
                  and selected.get('missing_fields') == [] and UNSELECTED not in json.dumps(result))
        self.checks.append({'check': 'lab_observation_fields', 'status': 'succeeded' if passed else 'failed',
                            'object_id': OBJECT_ID, 'call_id': call_id})
        return result
