"""Extract the protocol fields Plumb consumes from actual app-server schema exports."""

import argparse
import json
from pathlib import Path
from pprint import pformat


# These are consumption choices, not a second definition of the protocol's types.
PROJECTIONS = {
    'thread_id': [('thread/tokenUsage/updated', ('threadId',))],
    'turn_id': [('thread/tokenUsage/updated', ('turnId',)),
                ('turn/completed', ('turn', 'id'))],
    'usage_turn_id': [('thread/tokenUsage/updated', ('turnId',))],
    'item_id': [('item/agentMessage/delta', ('itemId',)),
                ('item/completed', ('item', 'id'))],
    'turn': [('turn/completed', ('turn',))],
    'item': [('item/completed', ('item',))],
    'items': [('turn/completed', ('turn', 'items'))],
}
CONSUMED_TOKENS = ('input_tokens', 'cached_input_tokens', 'output_tokens')
ITEM_COLLECTIONS = {'turn/started': 'items', 'turn/completed': 'items',
                    'item/started': 'item', 'item/completed': 'item'}


def _snake(name):
    return ''.join('_' + char.lower() if char.isupper() else char for char in name)


def _variants(node, definitions):
    if '$ref' in node:
        return _variants(definitions[node['$ref'].rsplit('/', 1)[1]], definitions)
    branches = node.get('oneOf') or node.get('anyOf') or node.get('allOf')
    if branches:
        return [part for branch in branches for part in _variants(branch, definitions)]
    return [node]


def _field(nodes, name, definitions):
    fields = [variant['properties'][name] for node in nodes
              for variant in _variants(node, definitions)
              if name in variant.get('properties', {})]
    if not fields:
        raise ValueError(f'Official schema has no consumed field: {name}')
    return fields


def _at(node, path, definitions):
    nodes = [node]
    for name in path:
        nodes = _field(nodes, name, definitions)
    return [variant for node in nodes for variant in _variants(node, definitions)]


def describe(document):
    definitions = document['definitions']
    notifications = {row['properties']['method']['enum'][0]: row['properties']['params']
                     for row in document['oneOf']}
    paths = {}
    for alias, sources in PROJECTIONS.items():
        paths[alias] = tuple(path for method, path in sources
                             if _at(notifications[method], path, definitions))
    for method, alias in ITEM_COLLECTIONS.items():
        _at(notifications[method], paths[alias][0], definitions)
    usage = _at(notifications['thread/tokenUsage/updated'], ('tokenUsage', 'total'), definitions)[0]
    names = {_snake(name): name for name in usage['properties']}
    missing = [name for name in CONSUMED_TOKENS if name not in names]
    if missing:
        raise ValueError(f'Official schema has no consumed token counter: {missing}')
    tokens = tuple(names[name] for name in CONSUMED_TOKENS)
    for name in tokens:
        if usage['properties'][name].get('type') != 'integer':
            raise ValueError(f'Consumed token counter is not an integer: {name}')
    return {'FIELD_PATHS': paths, 'TOKEN_FIELDS': tokens, 'ITEM_COLLECTIONS': ITEM_COLLECTIONS}


def generate(exports):
    descriptions = [describe(json.loads((directory / 'ServerNotification.json').read_text()))
                    for _label, directory in exports]
    if not descriptions or any(item != descriptions[0] for item in descriptions[1:]):
        raise ValueError('Actual binary exports disagree on consumed paths or counter names.')
    labels = ', '.join(label for label, _directory in exports)
    text = ('"""Generated consumption fields; do not edit by hand."""\n\n'
            f'# Sources: actual app-server schema exports {labels}.\n'
            '# Regenerate with scripts/generate_app_server_protocol.py.\n')
    for name, value in descriptions[0].items():
        text += f'\n{name} = {pformat(value, sort_dicts=False, width=95)}\n'
    return text


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--export', action='append', required=True, metavar='LABEL=SCHEMA_DIR')
    parser.add_argument('--output', type=Path, required=True)
    arguments = parser.parse_args()
    exports = [(label, Path(path)) for label, path in
               (value.split('=', 1) for value in arguments.export)]
    arguments.output.write_text(generate(exports))


if __name__ == '__main__':
    main()
