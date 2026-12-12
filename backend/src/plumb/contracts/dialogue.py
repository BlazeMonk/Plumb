"""A Lead answer describes intent; only the existing control plane can act on it."""

from copy import deepcopy


_INTENT_BRIEF = (
    'This is a conversation reply, not a research planning or execution turn. '
    'Answer the user naturally in their language using the supplied conversation, research_progress '
    '(work_orders, expert_deliveries, port_blackboard, goal_acceptance, execution_failures, stop_reason) '
    'and evidence. '
    'Preserve observation times and uncertainty; historical evidence is not live remote state. '
    'Classify every supplied input exactly once. A question or discussion is discussion, '
    'not a request to resume research. Relevant new facts or constraints are supplement. '
    'Use action_proposal only for an explicit user request to start, continue, pause or stop '
    'research; resolve references from this conversation and ask for clarification when needed. '
    'In action_proposal, set goal_mode=true and populate acceptance ONLY when the user explicitly '
    'requests /goal or persistent acceptance-gated goal mode; for ordinary requests to start research '
    '(even when the user mentions focus areas, questions, or expected findings), set goal_mode=false '
    'and acceptance=[]. '
    'For one request spanning multiple supplied inputs, attach a single action_proposal to the '
    'original request; classify its clarifications or confirmations as discussion or supplement. '
    'A later withdrawal or replacement overrides the earlier request; do not propose the withdrawn action. '
    'A proposal has not executed. Never claim that an action, recovery or cleanup occurred. '
    'For stopped/completed work, supplements remain context, not promised future planning. '
)

DIALOGUE_BRIEF = _INTENT_BRIEF + (
    'You have no execution tools. Return only the requested dialogue response contract, '
    'not plan/v1, work orders, deliveries, or research acceptance.'
)

NATIVE_DIALOGUE_BRIEF = _INTENT_BRIEF + (
    'Before writing the user-facing answer, call plumb_dialogue_assess with a complete '
    'assessment of the frozen inputs. '
    'This tool only stages an assessment; it cannot execute research or release authorization. '
    'A later complete assessment may revise an earlier one during this turn. '
    'After the tool confirms the assessment is staged, answer the frozen inputs fully once '
    'with ordinary assistant text, not a reply JSON envelope. '
    'Do not summarize or repeat the tool arguments, assessment IDs or its receipt in the user-facing answer. '
    'You have no research execution, filesystem, shell or network tools.'
)

_PROPOSAL = {
    'type': 'object', 'additionalProperties': False,
    'required': ['action', 'goal', 'acceptance', 'reason'],
    'properties': {
        'action': {'type': 'string', 'enum': ['start', 'continue', 'pause', 'stop']},
        'goal': {'type': 'string'},
        'goal_mode': {'type': 'boolean'},
        'acceptance': {'type': 'array', 'items': {'type': 'string'}},
        'reason': {'type': 'string'},
    },
}


def dialogue_schema(message_ids):
    return {
        'type': 'object', 'additionalProperties': False, 'required': ['reply', 'inputs'],
        'properties': {
            'reply': {'type': 'string', 'minLength': 1},
            'inputs': {
                'type': 'array', 'minItems': len(message_ids), 'maxItems': len(message_ids),
                'items': {
                    'type': 'object', 'additionalProperties': False,
                    'required': ['message_id', 'intent', 'reason', 'proposal'],
                    'properties': {
                        'message_id': {'type': 'string', 'enum': list(message_ids)},
                        'intent': {'type': 'string', 'enum': [
                            'discussion', 'supplement', 'action_proposal', 'needs_clarification']},
                        'reason': {'type': 'string'},
                        'proposal': {'anyOf': [{'type': 'null'}, deepcopy(_PROPOSAL)]},
                    },
                },
            },
        },
    }


def validate_dialogue_output(output, message_ids):
    from plumb.contracts.schema_validation import schema_problems

    problems = schema_problems(output, dialogue_schema(message_ids))
    if problems:
        raise ValueError('Dialogue response does not match its contract: ' + str(problems))
    validate_dialogue_assessment({'inputs': output['inputs']}, message_ids)
    if not output['reply'].strip():
        raise ValueError('Dialogue reply must not be empty.')
    return output


def dialogue_tool():
    # Frozen IDs belong in host validation, not the thread's persistent tool declaration.
    inputs = dialogue_schema(())['properties']['inputs']
    inputs.pop('minItems')
    inputs.pop('maxItems')
    inputs['items']['properties']['message_id'] = {'type': 'string'}
    return {'type': 'function', 'name': 'plumb_dialogue_assess',
            'description': 'Stage one complete assessment of the frozen conversation inputs. '
                           'This records intent only; no research action is executed.',
            'inputSchema': {'type': 'object', 'additionalProperties': False,
                            'required': ['inputs'], 'properties': {'inputs': inputs}}}


def validate_dialogue_assessment(arguments, message_ids):
    from plumb.contracts.schema_validation import schema_problems

    problems = schema_problems(arguments, dialogue_tool()['inputSchema'])
    if problems:
        raise ValueError('Dialogue assessment does not match its contract: ' + str(problems))
    actual = [item['message_id'] for item in arguments['inputs']]
    if len(set(actual)) != len(actual) or set(actual) != set(message_ids):
        raise ValueError('Dialogue must address each frozen input exactly once.')
    for item in arguments['inputs']:
        proposed = item['intent'] == 'action_proposal'
        if proposed != (item['proposal'] is not None):
            raise ValueError('Only an explicit action intent can carry an action proposal.')
        if proposed and item['proposal']['action'] == 'start' and not item['proposal']['goal'].strip():
            raise ValueError('A research start proposal requires a goal.')
    return arguments
