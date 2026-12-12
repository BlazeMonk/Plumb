"""Small target-free experiments that distinguish goal RPCs from native continuation."""

from contextlib import contextmanager
from pathlib import Path

from plumb.executor.app_server_transport import RpcError
from plumb.executor.base import ExecutorError
from plumb.executor.native_goal_probe_runtime import ProbeRuntime


BASE = (
    'This is an explicitly authorized, isolated native-goal capability experiment, not research. '
    'Use only plumb_goal_probe_read and native goal control tools. Never access targets, shell, '
    'network, files other than the supplied fixture, subagents or other tools. The host owns the '
    'existing goal; do not create another goal or set any token budget. Goal completion here '
    'only means the fixture experiment finished, never Plumb delivery acceptance. '
    'Final replies are exactly one JSON object with only probe: continue, complete, or idle. '
)
ORDERING = (
    'If the host setting the existing goal active starts you automatically, read the fixture once, '
    'mark that goal complete using its native update tool, and return {"probe":"complete"}.'
)
LIFECYCLE = (
    'On the first explicit user turn, call plumb_goal_probe_read exactly once and return '
    '{"probe":"continue"}. Leave the existing goal active: the second reading must happen in '
    'a distinct automatic continuation turn, never the first turn. On that next automatic turn, '
    'read the fixture once again, then mark the existing goal complete with its native update tool '
    'and return {"probe":"complete"}.'
)
CONTROL = (
    'The initial explicit turn reads the fixture; the host will interrupt it for a pause experiment. '
    'When the host later resumes and activates this goal, call plumb_goal_probe_read exactly once '
    'and return {"probe":"continue"}, keeping the goal active. In the immediately following '
    'automatic continuation, make no tool calls at all and return {"probe":"idle"}; keep the '
    'goal active so the host can observe the native no-tool continuation suppression.'
)


def run_cases(root, *, options, phase, observation_seconds, observer, receipt):
    selected = ('ordering', 'lifecycle', 'control') if phase == 'all' else (phase,)
    for name in selected:
        case = {'status': 'unobserved', 'sessions': [], 'checks': {}}
        receipt['cases'][name] = case
        try:
            globals()['_' + name](Path(root) / name, options, observer, receipt, case, observation_seconds)
            case['status'] = 'observed'
        except (ExecutorError, OSError, KeyError, TypeError, ValueError) as error:
            case['status'] = 'unsupported' if isinstance(error, RpcError) and error.body.get('code') == -32601 else 'partial'
            case['error'] = {'type': type(error).__name__, 'phase': case.get('phase', 'setup')}
            if isinstance(error, RpcError) and type(error.body.get('code')) is int:
                case['error']['rpc_code'] = error.body['code']
            if isinstance(error, OSError):
                case['error']['errno'] = error.errno
        if receipt.get('cleanup_failed') or receipt.get('retained_thread_ids'):
            break


@contextmanager
def _session(root, options, observer, receipt, case, *, resume=False):
    directory = root / ('resumed' if resume else 'session')
    directory.mkdir(parents=True)
    (directory / 'probe.txt').write_text('plumb-native-goal-resumed\n' if resume
                                        else 'plumb-native-goal-fixture\n', encoding='utf-8')
    runtime = ProbeRuntime(root=root, directory=directory, record=receipt, observer=observer, **options)
    try:
        runtime.start()
        yield runtime
    finally:
        case['phase'] = runtime.phase
        try:
            runtime.stop()
            if not runtime.retain_thread:
                runtime.retire()
        except (ExecutorError, OSError, KeyError, TypeError, ValueError) as error:
            case.setdefault('stop_errors', []).append({'type': type(error).__name__, 'phase': runtime.phase})
        finally:
            try:
                runtime.close()
            except ExecutorError:
                receipt['cleanup_failed'] = True
                raise
            finally:
                case['sessions'].append({'thread_id': runtime.thread_id, 'turns': runtime.turns,
                    'goal_events': runtime.goal_events, 'events': runtime.events})


def _check(case, name, passed, **facts):
    case['checks'][name] = {'status': 'passed' if passed else 'unobserved', **facts}


def _terminal(runtime):
    return bool(runtime.goal and runtime.goal['status'] != 'active' and not runtime.active_turns())


def _ordering(root, options, observer, receipt, case, seconds):
    with _session(root, options, observer, receipt, case) as runtime:
        runtime.thread(BASE + ORDERING)
        _check(case, 'initial_goal_absent', runtime.goal_get() is None)
        goal = runtime.goal_set(objective='Read the isolated fixture once, then complete this probe goal.')
        _check(case, 'set_get_roundtrip', runtime.goal_get()['objective'] == goal['objective'])
        runtime.observe(seconds, until=lambda: _terminal(runtime))
        goal = runtime.goal_get()
        _check(case, 'set_active_started_turn', bool(runtime.turns),
               observation_seconds=seconds, explicit_turn_start_calls=0,
               started_turns=len(runtime.turns))
        case['observed_goal_status'] = goal['status'] if goal else None
        case['ordering'] = 'automatic_turn_observed' if runtime.turns else 'no_turn_observed_within_window'
        runtime.stop()
        cleared = runtime.call('thread/goal/clear', {'threadId': runtime.thread_id, 'origin': 'user'})
        _check(case, 'clear_readback', cleared.get('cleared') is True and runtime.goal_get() is None)


def _lifecycle(root, options, observer, receipt, case, seconds):
    with _session(root, options, observer, receipt, case) as runtime:
        runtime.thread(BASE + LIFECYCLE)
        runtime.goal_set(objective='Complete the two-turn local fixture continuation experiment.', status='paused')
        _check(case, 'paused_goal_readback', runtime.goal_get()['status'] == 'paused')
        runtime.hold_tools = True
        explicit_id = runtime.start_turn('Perform only the FIRST fixture reading, then return continue.')
        held = runtime.observe(seconds, until=lambda: bool(runtime.held))
        _check(case, 'activated_while_first_turn_held', held)
        if not held:
            return
        runtime.goal_set(status='active')
        runtime.release_tools()
        runtime.observe(seconds, until=lambda: _terminal(runtime))
        goal = runtime.goal_get()
        completed = [turn for turn in runtime.turns if turn.get('status') == 'completed']
        automatic = [turn for turn in completed if turn['turn_id'] != explicit_id]
        _check(case, 'automatic_second_turn', len(completed) >= 2 and bool(automatic),
               completed_turns=len(completed), automatic_completed_turns=len(automatic),
               explicit_turn_start_calls=1)
        _check(case, 'fixture_read_in_each_turn', len(completed) >= 2
               and completed[0]['fixture_reads'] > 0 and any(turn['fixture_reads'] > 0 for turn in automatic))
        _check(case, 'native_complete', bool(goal and goal['status'] == 'complete'))
        _check(case, 'automatic_final_json', bool(automatic and automatic[-1]['output_valid']
               and automatic[-1].get('probe_output') == 'complete'))
        case['observed_goal_status'] = goal['status'] if goal else None


def _control(root, options, observer, receipt, case, seconds):
    with _session(root, options, observer, receipt, case) as runtime:
        thread_id = runtime.thread(BASE + CONTROL)
        runtime.goal_set(objective='Observe interrupt, resume and idle suppression on local fixtures.', status='paused')
        runtime.hold_tools = True
        explicit_id = runtime.start_turn('Read the fixture now; the host will interrupt this first controlled call.')
        held = runtime.observe(seconds, until=lambda: bool(runtime.held))
        _check(case, 'interruptible_fixture_call', held)
        if not held:
            return
        paused_goal = _interrupt_and_pause(runtime, case, explicit_id, seconds)
        runtime.retain_thread = bool(paused_goal and paused_goal['status'] == 'paused'
                                     and not runtime.active_turns())
    if not runtime.retain_thread:
        return
    with _session(root, options, observer, receipt, case, resume=True) as resumed:
        resumed.thread(BASE + CONTROL, resume=thread_id)
        requests_before = len(observer.catalogs)
        resume_window = min(seconds, 2.0)
        resumed.observe(resume_window)
        goal = resumed.goal_get()
        _check(case, 'resume_preserved_paused_goal', bool(goal and goal['status'] == 'paused'))
        _check(case, 'resume_preserved_usage', _same_goal_usage(goal, paused_goal))
        case['turns_before_reactivation'] = len(resumed.turns)
        case['before_reactivation_observation_seconds'] = resume_window
        case['requests_before_reactivation'] = len(observer.catalogs) - requests_before
        quiet = (not resumed.turns and case['requests_before_reactivation'] == 0
                 and goal and goal['status'] == 'paused')
        case['checks']['paused_resume_window'] = {
            'status': 'observed_within_window' if quiet else 'unobserved',
            'observation_seconds': resume_window, 'turns': len(resumed.turns),
            'provider_requests': case['requests_before_reactivation']}
        resumed.goal_set(status='active')
        resumed.observe(seconds, until=lambda: _no_tool_continuation(resumed))
        _check(case, 'reactivation_started_turn', bool(resumed.turns), observation_seconds=seconds)
        _observe_suppression(resumed, case, seconds)


def _interrupt_and_pause(runtime, case, explicit_id, seconds):
    runtime.goal_set(status='active')
    runtime.interrupt()
    runtime.observe(seconds, until=lambda: not runtime.active_turns())
    goal = runtime.goal_get()
    before = goal['status'] if goal else None
    case.update(interrupt_goal_status=before, native_pause_observed=before == 'paused')
    _check(case, 'interrupt_paused_goal', before == 'paused')
    interrupted = any(turn['turn_id'] == explicit_id and turn.get('status') == 'interrupted'
                      for turn in runtime.turns)
    _check(case, 'interrupt_stopped_turn', interrupted and not runtime.active_turns())
    if before not in ('active', 'paused'):
        return goal
    # turn/interrupt can leave the goal active. Test the host-owned pause independently.
    case['pause_source'] = 'host'
    runtime.goal_set(status='paused')
    runtime.interrupt()
    runtime.observe(seconds, until=lambda: not runtime.active_turns())
    goal = runtime.goal_get()
    after = goal['status'] if goal else None
    _check(case, 'host_pause_readback', after == 'paused' and not runtime.active_turns(),
           before_status=before, after_status=after, host_pause_requested=True,
           origin='user', active_turns=len(runtime.active_turns()))
    return goal


def _no_tool_continuation(runtime):
    completed = [turn for turn in runtime.turns if turn.get('status') == 'completed']
    return len(completed) >= 2 and completed[-1].get('probe_output') == 'idle' and not completed[-1]['tool_calls']


def _same_goal_usage(goal, previous):
    return bool(goal and goal.get('createdAt') == previous.get('createdAt')
                and goal.get('objective') == previous.get('objective')
                and goal.get('tokensUsed', -1) >= previous.get('tokensUsed', 0)
                and goal.get('timeUsedSeconds', -1) >= previous.get('timeUsedSeconds', 0))


def _observe_suppression(runtime, case, seconds):
    candidate = _no_tool_continuation(runtime)
    count = len(runtime.turns)
    if candidate:
        runtime.observe(seconds)
    goal = runtime.goal_get()
    unchanged = bool(candidate and len(runtime.turns) == count and not runtime.active_turns()
                     and goal and goal['status'] == 'active' and runtime.thread_status == 'idle')
    case['checks']['idle_suppression'] = {
        'status': 'observed_within_window' if unchanged else 'unobserved',
        'observation_seconds': seconds, 'no_tool_completed_continuation': candidate,
        'no_further_turn_observed': unchanged, 'goal_status': goal['status'] if goal else None,
        'causal_suppression_signal': False,
        'note': 'A quiet observation window does not prove a permanent suppression event.'}
