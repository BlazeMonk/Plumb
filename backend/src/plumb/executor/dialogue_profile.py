"""A Lead's local assessment capability never inherits research tool authority."""

import json


TOOL_NAME = 'plumb_dialogue_assess'
PROBE_MESSAGE_ID = 'dialogue-probe-input'


def request_problem(request, transport):
    if request.tool_profile != 'dialogue':
        return None
    capability = request.capability_request
    features = capability.features if capability else None
    if (transport != 'app-server' or request.role != 'lead' or request.output_format != 'text'
            or request.documentation_search
            or (features and (features.required or features.optional or features.parameters))):
        return 'Dialogue assessment requires an app-server text Lead without research capabilities.'
    if [tool['name'] for tool in request.dynamic_tools] != [TOOL_NAME]:
        return 'Dialogue permits only its declared local assessment tool.'
    return None


def tool_call_allowed(request, name):
    return (request.role == 'lead' and request.tool_profile == 'dialogue'
            and request.output_format == 'text' and bool(request.conversation_id)
            and name == TOOL_NAME
            and any(tool['name'] == name for tool in request.dynamic_tools))


def probe_arguments():
    return {'inputs': [{'message_id': PROBE_MESSAGE_ID, 'intent': 'discussion',
                        'reason': 'Controlled local assessment.', 'proposal': None}]}


def probe_prompt():
    return ('Executor self-check only. Call ' + TOOL_NAME + ' exactly with '
            + json.dumps(probe_arguments(), ensure_ascii=False)
            + '. This only records a local fixture assessment, not a research action. '
              'Do not use SSH, files, shell, network searches or other tools. '
              'After the host confirms success, reply with the plain text: Dialogue probe complete.')


def probe_assessment(directory, arguments, checks):
    if arguments != probe_arguments():
        raise ValueError('Dialogue self-check must assess only its fixed discussion input.')
    path = directory / 'dialogue-assessment.json'
    path.write_text(json.dumps(arguments, ensure_ascii=False), encoding='utf-8')
    confirmed = json.loads(path.read_text(encoding='utf-8')) == arguments
    checks.append({'check': 'dialogue_assessment',
                   'status': 'succeeded' if confirmed else 'failed'})
    return {'status': 'completed' if confirmed else 'failed', 'staged': confirmed,
            'message_ids': [PROBE_MESSAGE_ID]}
