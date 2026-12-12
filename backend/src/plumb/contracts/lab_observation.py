"""Operator-selected SSH observations; model requests can only name a frozen object."""

from copy import deepcopy
from pathlib import PurePosixPath
import re

READERS = frozenset({'properties', 'json_fields', 'log_counts', 'material_text'})


def normalize_lab_observation(value):
    """Validate the external grant once, without interpreting a goal or scope sentence."""
    if value is None:
        return None
    if not isinstance(value, dict) or set(value) != {'version', 'node_id', 'objects'}:
        raise ValueError('Lab observation requires exactly version, node_id and objects.')
    if type(value['version']) is not int or value['version'] != 1:
        raise ValueError('Lab observation version must be 1.')
    _text(value['node_id'], 'node_id')
    objects = value['objects']
    if not isinstance(objects, list) or not objects:
        raise ValueError('Lab observation objects must be a nonempty array.')
    identifiers = set()
    for item in objects:
        _validate_object(item)
        if item['id'] in identifiers:
            raise ValueError('Lab observation object ids must be unique.')
        identifiers.add(item['id'])
    # Callers may retain their input dict; it must not become a way to edit a task's grant.
    return deepcopy(value)


def observation_object(contract, object_id):
    for item in contract['objects']:
        if item['id'] == object_id:
            return deepcopy(item)
    raise ValueError('The observation object is not authorized for this task.')


def _validate_object(item):
    base = {'id', 'reader', 'path'}
    if not isinstance(item, dict) or not base <= set(item):
        raise ValueError('Each observation requires id, reader and path.')
    _text(item['id'], 'object id')
    reader = item['reader']
    if not isinstance(reader, str) or reader not in READERS:
        raise ValueError('Unknown lab observation reader.')
    selection = 'markers' if reader == 'log_counts' else 'full_text' if reader == 'material_text' else 'fields'
    if set(item) - (base | {'container', selection}) or selection not in item:
        raise ValueError('Observation fields must match the selected fixed reader.')
    _file_path(item['path'])
    if 'container' in item and (not isinstance(item['container'], str)
            or re.fullmatch(r'[0-9a-f]{64}', item['container']) is None):
        raise ValueError('Observation container must be a complete 64-character Docker id.')
    if reader == 'material_text':
        if item['full_text'] is not True:
            raise ValueError('Material text requires explicit full_text=true authorization.')
    elif reader == 'log_counts':
        _markers(item['markers'])
    else:
        _fields(item['fields'], json_pointer=reader == 'json_fields')


def _file_path(value):
    _text(value, 'file path')
    path = PurePosixPath(value)
    if (not path.is_absolute() or value == '/' or value.endswith('/')
            or any(part in ('.', '..', '') for part in value.split('/')[1:])
            or any(character in value for character in '*?[]')):
        raise ValueError('Observation path must name one exact absolute file without glob or traversal.')


def _fields(values, *, json_pointer):
    if not isinstance(values, list) or not values:
        raise ValueError('Observation fields must be a nonempty array.')
    for value in values:
        _text(value, 'field')
        if json_pointer and (not value.startswith('/') or re.search(r'~(?![01])', value)):
            raise ValueError('JSON fields must be nonempty JSON Pointers with valid escapes.')
    if len(set(values)) != len(values):
        raise ValueError('Observation fields must be unique.')


def _markers(values):
    if not isinstance(values, dict) or not values:
        raise ValueError('Log markers must be a nonempty label-to-literal object.')
    for label, literal in values.items():
        _text(label, 'marker label')
        _text(literal, 'literal marker')


def _text(value, label):
    if (not isinstance(value, str) or not value.strip()
            or any(ord(character) < 32 or 127 <= ord(character) < 160 for character in value)):
        raise ValueError('Observation ' + label + ' must be nonempty text without control characters.')
