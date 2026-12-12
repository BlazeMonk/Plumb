"""Planning-only declarations shared by production preflight and explicit isolated probes."""

TOOL_NAME = 'plumb_plan_impact'
READ = 'plumb_research_observation'
LIST = 'plumb_research_candidates'
ASSESS = 'plumb_research_assess'
CLASSIFY_WAIT = 'plumb_request_wait_classification'


def specifications():
    from plumb.service.research_timing_tools import _specs
    from plumb.workflow.conductor.impact_tools import tool_spec
    from plumb.workflow.conductor.wait_classification import tool_spec as classification_spec

    return (tool_spec(), classification_spec(), *_specs())


def names():
    return {TOOL_NAME, READ, LIST, ASSESS, CLASSIFY_WAIT}


def probe_prompt(tools):
    selected = {tool['name'] for tool in tools}
    actions = ((TOOL_NAME, 'Call plumb_plan_impact with planning_turn_id="probe-turn", classifications=[]'),
        (CLASSIFY_WAIT, 'Call plumb_request_wait_classification with planning_turn_id="probe-turn", '
            'work_order_id="probe-work", request_id="probe-request", reason="Isolated classification probe"'),
        (READ, 'Call plumb_research_observation with action_id="probe-action"'),
        (LIST, 'Call plumb_research_candidates with include_assessed=true, cursor=0'),
        (ASSESS, 'Call plumb_research_assess with action_id="probe-action", relevance="rejected", '
            'material_role="supporting", question="Is this real research?", '
            'goal_relation="Executor self-check only", reason="This is an isolated probe", '
            'evidence_refs=["probe-observation"], result=null'))
    required_calls = [text for name, text in actions if name in selected]
    if not required_calls:
        return 'Do not call any tools.'
    return ('Before emitting any assistant text, explanation, or final JSON, make exactly these tool calls in order: '
            + ' ; then '.join(required_calls)
            + '. Wait for each call result before making the next call. A final answer without every required tool call '
              'is invalid even if the task appears trivial. These calls do not touch any Task.')


def probe_call(name, args, checks):
    if name == TOOL_NAME and args == {'planning_turn_id': 'probe-turn', 'classifications': []}:
        checks.append({'check': 'lead_impact', 'status': 'succeeded'})
        return {'status': 'committed', 'decision_id': 'probe-impact', 'self_check': True}
    if name == CLASSIFY_WAIT and args == {'planning_turn_id': 'probe-turn',
            'work_order_id': 'probe-work', 'request_id': 'probe-request', 'reason': 'Isolated classification probe'}:
        checks.append({'check': 'lead_wait_classification', 'status': 'succeeded'})
        return {'status': 'requested', 'request_id': 'probe-request', 'self_check': True}
    if name == READ and args == {'action_id': 'probe-action'}:
        checks.append({'check': 'lead_observation', 'status': 'succeeded'})
        return {'action': {'id': 'probe-action'}, 'observations': [{'id': 'probe-observation'}]}
    if name == LIST and args == {'include_assessed': True, 'cursor': 0}:
        checks.append({'check': 'lead_timing_candidates', 'status': 'succeeded'})
        return {'status': 'ok', 'candidate_count': 1, 'candidates': [{'action_id': 'probe-action'}],
                'next_cursor': None, 'self_check': True}
    if (name == ASSESS and args.get('action_id') == 'probe-action'
            and args.get('relevance') == 'rejected' and args.get('result') is None
            and args.get('evidence_refs') == ['probe-observation']
            and any(row['check'] == 'lead_observation' for row in checks)):
        checks.append({'check': 'lead_assessment', 'status': 'succeeded'})
        return {'status': 'recorded', 'assessment_id': 'probe-assessment', 'self_check': True}
    return {'status': 'blocked', 'reason': 'This self-check only accepts its isolated probe arguments.'}
