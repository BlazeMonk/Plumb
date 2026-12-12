"""Explicit author semantics for an exact wait item, never implicit reference deduplication."""

from copy import deepcopy
import json


def classification_schema(binding):
    item = {'type': 'object', 'additionalProperties': False,
        'required': ['item_index', 'classification', 'host_wait_refusal_id', 'reason'],
        'properties': {
            'item_index': {'type': 'integer', 'enum': [row['item_index'] for row in binding['choices']]},
            'classification': {'type': 'string', 'enum': ['retain_external', 'host_only']},
            'host_wait_refusal_id': {'type': 'string',
                'enum': [row['host_wait']['refusal_id'] for row in binding['choices']]},
            'reason': {'type': 'string'}}}
    return {'type': 'object', 'description': 'author-wait-classification/v1',
        'additionalProperties': False, 'required': ['source_delivery_id', 'classifications'],
        'properties': {
            'source_delivery_id': {'type': 'string', 'enum': [binding['source_delivery_id']]},
            'classifications': {'type': 'array', 'items': item,
                'minItems': len(binding['choices']), 'maxItems': len(binding['choices'])}}}


def classify_candidate(original, binding, patch):
    choices = {row['item_index']: row for row in binding['choices']}
    rows = patch['classifications']
    indexes = [row['item_index'] for row in rows]
    if len(indexes) != len(set(indexes)) or set(indexes) != set(choices):
        raise ValueError('Classify every frozen request item exactly once; omitted items cannot be removed.')
    removed = set()
    for row in rows:
        choice = choices[row['item_index']]
        if (not row['reason'].strip() or row['host_wait_refusal_id'] != choice['host_wait']['refusal_id']
                or original['external_input_requests'][row['item_index']] != choice['request']):
            raise ValueError('Each author classification needs its exact original item, host condition and reason.')
        if row['classification'] == 'host_only':
            removed.add(row['item_index'])
    candidate = deepcopy(original)
    candidate['external_input_requests'] = [row for index, row in enumerate(original['external_input_requests'])
                                            if index not in removed]
    return candidate


def classification_content_problem(original, candidate, binding, provenance):
    if not provenance or provenance.get('kind') != 'author-wait-classification/v1':
        return 'Wait classification requires an explicit source-author classification reply.'
    patch = {'source_delivery_id': provenance['source_delivery_id'],
             'classifications': provenance['classifications']}
    if patch['source_delivery_id'] != binding['source_delivery_id']:
        return 'Author classification identifies another source delivery.'
    try:
        expected = classify_candidate(original, binding, patch)
    except ValueError as error:
        return str(error)
    if candidate != expected:
        return 'Author wait classification cannot change original checks, evidence or retained requests.'
    return None


def classification_prompt(state, payload):
    binding = state['wait_classification']
    payload = {**payload, 'mode': 'author_wait_classification',
               'source_binding': binding, 'classification_choices': binding['choices']}
    return ('You are the responsible author of the frozen source delivery. This is a narrowly '
            'authorized SEMANTIC classification of your own named wait requests, not a format-only '
            'repair, new research, target recheck or permission to change any assessment. '
            'Read each complete original request and the exact host refusal/condition supplied. '
            'For EVERY item_index return retain_external or host_only, its exact host_wait_refusal_id '
            'and a nonempty reason naming the condition. host_only explicitly declares that ALL '
            'conditions asserted by that whole original external request are only the supplied '
            'host-coordinator condition, with no separate user, owner, permission, credential or '
            'material requirement. A shared reference or criterion is not proof of that declaration. '
            'If any real external requirement remains, or its ownership is uncertain, choose '
            'retain_external; the entire original item stays unchanged. Never omit an item or '
            'split away an external requirement. This classification does not resolve the HostWait, '
            'mark any criterion met, run a command, or grant execution. No tools or new evidence. '
            'Return only source_delivery_id and classifications in the supplied schema. The host '
            'archives your explicit declaration, composes only the classified request projection, '
            'and reapplies the original delivery and current Lead release gates.\n'
            + json.dumps(payload, ensure_ascii=False))
