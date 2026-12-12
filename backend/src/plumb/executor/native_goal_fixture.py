"""Two target-free production sessions: a measured pause, then a Delivery handoff."""

from dataclasses import replace
import json
from pathlib import Path
import time

from plumb.contracts import SessionRequest
from plumb.contracts.executor import CapabilityRequest, FeatureSet
from plumb.executor.app_server import AppServerExecutor
from plumb.executor.capability_probe import _local_checks
from plumb.executor.native_goal_probe_runtime import PROBE_TOOL, TOOL_SPEC
from plumb.executor.tool_profiles import tool_contract
from plumb.kernel.delivery_identity import schema_for_session
from plumb.kernel.records import Session, WorkOrder
from plumb.persistence.evidence_store import EvidenceStore

CRITERION = 'Read the isolated marker using the authorized fixture reader.'
OBJECTIVE = 'Complete the isolated Plumb runtime acceptance task; follow each current host instruction.'
TASK_ID = 'native-goal-runtime-probe'
EVIDENCE_ID = 'ev-native-goal-marker'


class GoalFixture:
    def __init__(self, root, options, observation_seconds, publish=None):
        self.root, self.options = Path(root), options
        self.seconds, self.publish = observation_seconds, publish
        self.events, self.local_checks, self.runs = [], [], []
        self.tools, self.observation = (TOOL_SPEC,), None
        if options.get('lab_observation_mode'):
            from plumb.executor.observation_probe import ObservationProbe, probe_specs

            self.tools = tuple(spec for spec in probe_specs() if spec['name'] == 'plumb_lab_observe')
            self.observation = ObservationProbe(root, self.local_checks)
        self.pause_requested, self.reads, self.current_run = False, 0, 0
        self.evidence = EvidenceStore(self.root / 'host-evidence')
        self.work = WorkOrder('goal-probe-work', TASK_ID, CRITERION, (CRITERION,), 'fixture-reader')
        self.session = Session('goal-probe-session', self.work.work_order_id, TASK_ID, 'expert',
                               delivery_contract_version=2,
                               acceptance_items=({'id': 'c1', 'text': CRITERION},))
        self.schema = schema_for_session(self.work, self.session)
        self.executor = AppServerExecutor(options['executable'], options['model'],
            provider=options['provider'], _capability_probe=True,
            _probe_setup=lambda runtime: _local_checks(runtime, self.local_checks))

    def observe(self, event):
        phase = event['phase']
        if phase.startswith('native-goal') or phase in ('spawned', 'finished'):
            allowed = ('phase', 'thread_id', 'turn_id', 'event', 'stage', 'automatic', 'tool_count',
                       'status', 'goal_status', 'reason', 'accepted', 'resumed', 'rollout_path', 'action', 'goal',
                       'tool_contract', 'usage_total', 'usage_complete', 'cleanup_confirmed', 'created_at',
                       'tokens_used', 'time_used_seconds')
            self.events.append({'run': self.current_run, **{k: event[k] for k in allowed if k in event}})
        if (self.current_run == 1 and phase == 'native-goal-turn' and event['event'] == 'completed'
                and event['stage'] == 'research' and event['automatic'] and event['tool_count'] > 0):
            self.pause_requested = True
        if self.publish and phase.startswith('native-goal'):
            self.publish({k: event[k] for k in ('phase', 'stage', 'event', 'status', 'reason') if k in event})

    def read(self, name, arguments, _call_id):
        if self.observation is not None:
            return self._read_observation(name, arguments, _call_id)
        if name != PROBE_TOOL or arguments != {}:
            return {'status': 'blocked', 'reason': 'Only the fixed fixture reader is authorized.'}
        self.reads += 1
        content = (self.directory / 'probe.txt').read_bytes()
        self.evidence.put(TASK_ID, EVIDENCE_ID, content, kind='observation')
        return {'status': 'succeeded', 'marker': content.decode(), 'evidence_id': EVIDENCE_ID}

    def _read_observation(self, name, arguments, call_id):
        from plumb.service.tool_arguments import validate_arguments

        if name != 'plumb_lab_observe':
            return {'status': 'blocked', 'reason': 'Only the fixed fixture collector is authorized.'}
        validate_arguments(self.tools[0]['inputSchema'], arguments)
        result = self.observation.read(arguments, call_id)
        self.local_checks[-1]['run'] = self.current_run
        if result['status'] != 'succeeded':
            return result
        self.reads += 1
        self.evidence.put(TASK_ID, EVIDENCE_ID, json.dumps(result, sort_keys=True).encode(), kind='observation')
        return {**result, 'evidence_id': EVIDENCE_ID}

    def run(self, number, *, binding=None, previous_request=None):
        self.current_run, self.pause_requested = number, False
        self.directory = self.root / f'session-{number}'
        self.directory.mkdir()
        (self.directory / 'AGENTS.md').write_text('Isolated runtime acceptance. No target research.\n')
        (self.directory / 'probe.txt').write_text('plumb-native-goal-runtime-marker\n')
        (self.directory / 'taskpack.json').write_text(json.dumps(self.taskpack()))
        started = time.monotonic()
        request = self.request(number, lambda: self.pause_requested
                               or time.monotonic() - started >= self.seconds)
        if binding:
            request = replace(request, thread_id=binding['thread_id'], native_goal_resume=binding,
                              prior_tool_contract=tool_contract(previous_request))
        result = self.executor.run(request)
        self.runs.append({'number': number, 'request': request, 'result': result})
        return request, result

    def request(self, number, cancelled):
        return SessionRequest(TASK_ID, str(self.directory), str(self.directory / 'taskpack.json'),
            self.prompt(number), output_schema=self.schema, scope='Isolated fixture acceptance only',
            allowed_read_roots=(str(self.directory),), agent_dir=str(self.root / 'agent'),
            agent_id='goal-probe-agent', tool_profile='structured', dynamic_tools=self.tools,
            call_tool=self.read, publish_runtime=self.observe, is_cancelled=cancelled,
            native_goal_pause_requested=lambda: self.pause_requested,
            denied_read_paths=self.options['denied_read_paths'],
            secret_env_names=self.options['secret_env_names'],
            network_access=self.options.get('network_access', False),
            lab_observation_mode=self.options.get('lab_observation_mode', False),
            capability_request=CapabilityRequest(transport='app-server', profile='structured',
                features=FeatureSet(required=('native_goal',),
                                    parameters=(('native_goal_objective', OBJECTIVE),))))

    def taskpack(self):
        return {'task_id': TASK_ID, 'work_order_id': self.work.work_order_id, 'goal': CRITERION,
                'scope': 'Read only the isolated fixture', 'mode': 'simulation_only',
                'acceptance_items': list(self.session.acceptance_items),
                'delivery_contract_version': 2}

    def prompt(self, number):
        reader = 'plumb_goal_probe_read, with empty arguments'
        if self.observation is not None:
            from plumb.executor.observation_probe import OBJECT_ID

            reader = 'plumb_lab_observe, with object_id="' + OBJECT_ID + '"'
        common = ('This is an authorized target-free runtime acceptance experiment. Use only '
                  + reader + '. Never access shell, network or targets. '
                  'Do not create/replace/activate the native goal or change its budget. ')
        if number == 1:
            return common + ('In the explicit turn read the fixture once, then finish with brief prose. '
                'In each automatic continuation read once and finish with prose again. Do not submit '
                'a Delivery yet: the host must first measure and pause this goal, then resume it. '
                'This pause experiment is an unfinished acceptance requirement.')
        return common + ('The host has resumed the same paused goal in a new current session. '
            'In this explicit turn read once and finish with prose. In the next automatic turn read '
            'once and submit a candidate Delivery. When the host requests the final structured '
            'Delivery, use status complete, work_order_id goal-probe-work, criterion c1 met backed '
            'by ev-native-goal-marker. The reader already stored that evidence; evidence_produced '
            'must be empty. All unrelated arrays are empty; do not claim achieved.')
