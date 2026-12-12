"""Framework-agnostic reconciliation check for api_extractor artifacts.

The checker validates the graph extracted from supplied materials:

    runtime -> route source -> dispatcher -> emitted interface -> CSV row

Version v1 is the legacy inventory graph.  Version v2 adds a staging/release
boundary so a structured baseline can be consumed without silently claiming that
source enumeration is globally complete.
"""
from __future__ import annotations

import argparse
import copy
import csv
import json
import re
import sys
from collections import Counter
from pathlib import Path
from typing import Any

CSV_COLUMNS = (
    'interface_id', 'product_component', 'protocol', 'listen_or_entry_path',
    'bind_scope', 'ingress_or_gateway', 'auth_boundary', 'evidence_ref',
    'source_path', 'notes',
)
SCHEMAS = {'api-route-registry/v1', 'api-route-registry/v2'}
ROUTE_KINDS = frozenset({
    'servlet', 'annotation', 'controller', 'router', 'rpc_service', 'websocket',
    'soap_service', 'proxy_route', 'message_consumer', 'dispatcher',
    'dynamic_registration', 'custom_dispatch', 'other',
})
CLOSURES = {'expanded', 'excluded', 'unresolved', 'duplicate'}
FINAL_STATES = {'complete', 'partial', 'blocked'}
COVERAGE_STATES = {'complete', 'partial'}
DELIVERY_STATES = {'complete', 'partial', 'blocked'}
CANDIDATE_SCHEMAS = {'api-route-source-inventory/v1'}
CANDIDATE_RESOLUTION_STATES = {
    'resolved', 'unresolved_path', 'unresolved_handler',
    'registration_wrapper_unresolved',
}
CANDIDATE_DISPOSITIONS = {'expanded', 'excluded', 'unresolved'}
UNRESOLVED_NODE_FIELDS = {
    'node_id': str, 'route_source_id': str, 'kind': str, 'reason': str,
    'impact': list, 'evidence_refs': list, 'suggested_owner_capability': str,
    'requested_output': str, 'next_step': str, 'status': str,
}


def problem(code: str, location: str, message: str) -> dict[str, str]:
    return {'code': code, 'location': location, 'message': message}


def load_csv(path: Path) -> tuple[list[dict[str, str]], list[dict[str, str]]]:
    errors: list[dict[str, str]] = []
    try:
        with path.open(newline='', encoding='utf-8') as handle:
            reader = csv.DictReader(handle)
            columns = tuple(reader.fieldnames or ())
            rows = list(reader)
    except (OSError, csv.Error) as error:
        return [], [problem('csv.unreadable', str(path), str(error))]
    if columns != CSV_COLUMNS:
        errors.append(problem('csv.columns', '$',
                              'CSV columns must be exactly: ' + ','.join(CSV_COLUMNS)))
    if len({row.get('interface_id') for row in rows if row.get('interface_id')}) != len(rows):
        errors.append(problem('csv.interface_id_duplicate', '$', 'CSV interface_id values must be unique.'))
    return rows, errors


def load_registry(path: Path) -> tuple[dict[str, Any], list[dict[str, str]]]:
    errors: list[dict[str, str]] = []
    try:
        data = json.loads(path.read_text(encoding='utf-8'))
    except (OSError, json.JSONDecodeError) as error:
        return {}, [problem('registry.unreadable', str(path), str(error))]
    if not isinstance(data, dict):
        return {}, [problem('registry.type', '$', 'route_registry.json must be a JSON object.')]
    if data.get('schema') not in SCHEMAS:
        errors.append(problem(
            'registry.schema', '$/schema',
            f'schema must be one of {sorted(SCHEMAS)} (a graph contract, not a language-specific scan).',
        ))
    if data.get('schema') == 'api-route-registry/v1' and 'release' in data:
        errors.append(problem(
            'registry.schema_mixing', '$/release',
            'v1 is the legacy graph contract and cannot carry release; use api-route-registry/v2.',
        ))
    required = ['runtimes', 'route_sources', 'interfaces', 'summary']
    v2 = data.get('schema') == 'api-route-registry/v2'
    if v2:
        required += ['unresolved_nodes', 'release']
    if 'unresolved_nodes' not in data and data.get('schema') == 'api-route-registry/v1':
        required.append('unresolved_nodes')
    for key in required:
        if key not in data:
            errors.append(problem('registry.missing_field', f'$/{key}', f'missing required field {key}'))
    return data, errors


def load_candidate_inventory(path: Path) -> tuple[dict[str, Any], list[dict[str, str]]]:
    """Load a scanner-produced candidate manifest without trusting its prose summary."""
    errors: list[dict[str, str]] = []
    try:
        data = json.loads(path.read_text(encoding='utf-8'))
    except (OSError, json.JSONDecodeError) as error:
        return {}, [problem('candidates.unreadable', str(path), str(error))]
    if not isinstance(data, dict):
        return {}, [problem('candidates.type', '$', 'route_source_candidates.json must be a JSON object.')]
    if data.get('schema') not in CANDIDATE_SCHEMAS:
        errors.append(problem('candidates.schema', '$/schema',
                              f'schema must be one of {sorted(CANDIDATE_SCHEMAS)}.'))
    for key in ('input_snapshot_ref', 'adapter_versions', 'scanned_files', 'scan_gaps', 'candidates', 'dispositions'):
        if key not in data:
            errors.append(problem('candidates.missing_field', f'$/{key}', f'missing required field {key}'))
    versions = data.get('adapter_versions')
    if not isinstance(versions, dict) or not versions:
        errors.append(problem('candidates.adapter_versions', '$/adapter_versions',
                              'adapter_versions must be a nonempty object.'))
    for key in ('scanned_files', 'scan_gaps', 'candidates', 'dispositions'):
        if key in data and not isinstance(data.get(key), list):
            errors.append(problem('candidates.type', f'$/{key}', f'{key} must be an array.'))
    return data, errors


def check_candidate_inventory(
    inventory: dict[str, Any], registry: dict[str, Any],
) -> tuple[dict[str, Any], list[dict[str, str]]]:
    """Require each inventory candidate to have exactly one explicit disposition.

    A candidate is not itself an interface row.  expanded/excluded/unresolved is
    the only legal closure, and unresolved must retain a registry gap instead of
    silently dropping the candidate.
    """
    errors: list[dict[str, str]] = []
    candidates = inventory.get('candidates')
    dispositions = inventory.get('dispositions')
    if not isinstance(candidates, list) or not isinstance(dispositions, list):
        return {}, [problem('candidates.type', '$',
                            'candidates and dispositions must be arrays.')]

    candidate_ids: set[str] = set()
    for index, candidate in enumerate(candidates):
        position = f'$/candidates/{index}'
        if not isinstance(candidate, dict):
            errors.append(problem('candidate.type', position, 'candidate must be an object.'))
            continue
        candidate_id = candidate.get('candidate_id')
        if not isinstance(candidate_id, str) or not candidate_id.strip() or candidate_id in candidate_ids:
            errors.append(problem('candidate.id', f'{position}/candidate_id',
                                  'candidate_id must be unique and nonempty.'))
            continue
        candidate_ids.add(candidate_id)
        for key in ('source_ref', 'discovery_rule_id', 'registrar_symbol'):
            if not isinstance(candidate.get(key), str) or not candidate.get(key, '').strip():
                errors.append(problem('candidate.field', f'{position}/{key}',
                                      f'candidate.{key} must be nonempty.'))
        resolution_state = candidate.get('resolution_state')
        if resolution_state not in CANDIDATE_RESOLUTION_STATES:
            errors.append(problem('candidate.resolution_state', f'{position}/resolution_state',
                                  f'resolution_state must be one of {sorted(CANDIDATE_RESOLUTION_STATES)}.'))
        if candidate.get('path_expression') is None and candidate.get('handler_reference') is None:
            errors.append(problem('candidate.evidence', position,
                                  'a candidate must preserve at least a path expression or handler reference.'))

    source_ids = {
        source.get('route_source_id'): source.get('closure_status')
        for source in registry.get('route_sources', [])
        if isinstance(source, dict) and isinstance(source.get('route_source_id'), str)
    }
    source_ids = {key: value for key, value in source_ids.items() if key}
    unresolved_nodes = registry.get('unresolved_nodes')
    unresolved_node_ids = {
        node.get('node_id')
        for node in unresolved_nodes
        if isinstance(node, dict) and node.get('status') == 'open'
    } if isinstance(unresolved_nodes, list) else set()

    by_candidate: dict[str, list[dict[str, Any]]] = {}
    for index, disposition in enumerate(dispositions):
        position = f'$/dispositions/{index}'
        if not isinstance(disposition, dict):
            errors.append(problem('candidate_disposition.type', position, 'candidate disposition must be an object.'))
            continue
        candidate_id = disposition.get('candidate_id')
        if not isinstance(candidate_id, str) or not candidate_id.strip():
            errors.append(problem('candidate_disposition.id', f'{position}/candidate_id',
                                  'candidate disposition must reference candidate_id.'))
            continue
        if candidate_id not in candidate_ids:
            errors.append(problem('candidate_disposition.unknown', position,
                                  f'unknown candidate_id {candidate_id!r}.'))
        by_candidate.setdefault(candidate_id, []).append(disposition)
        state = disposition.get('disposition')
        if state not in CANDIDATE_DISPOSITIONS:
            errors.append(problem('candidate_disposition.state', f'{position}/disposition',
                                  f'disposition must be one of {sorted(CANDIDATE_DISPOSITIONS)}.'))
            continue
        reason = disposition.get('reason')
        refs = disposition.get('evidence_refs')
        evidence_valid = (isinstance(reason, str) and reason.strip()
                          and isinstance(refs, list) and refs
                          and all(isinstance(ref, str) and ref.strip() for ref in refs))
        route_refs = disposition.get('route_source_ids')
        if state == 'expanded':
            if (not isinstance(route_refs, list) or not route_refs
                    or not all(isinstance(ref, str) and ref in source_ids for ref in route_refs)):
                errors.append(problem('candidate_disposition.expanded', position,
                                      'expanded candidate must reference existing route_source_ids.'))
            else:
                bad_sources = {ref for ref in route_refs if source_ids.get(ref) != 'expanded'}
                if bad_sources:
                    errors.append(problem('candidate_disposition.expanded_status', position,
                                          'expanded candidate cannot point to non-expanded route sources.'))
        elif state == 'excluded':
            if not evidence_valid:
                errors.append(problem('candidate_disposition.excluded', position,
                                      'excluded candidate needs reason and evidence_refs.'))
            if route_refs:
                errors.append(problem('candidate_disposition.excluded_refs', position,
                                      'excluded candidate must not reference emitted route sources.'))
        elif state == 'unresolved':
            if not evidence_valid:
                errors.append(problem('candidate_disposition.unresolved_evidence', position,
                                      'unresolved candidate needs reason and evidence_refs.'))
            gaps = disposition.get('gap_ids')
            if (not isinstance(route_refs, list) or not route_refs
                    or not all(isinstance(ref, str) and ref in source_ids for ref in route_refs)):
                errors.append(problem('candidate_disposition.unresolved_source', position,
                                      'unresolved candidate must reference existing route_source_ids.'))
            else:
                bad_sources = {ref for ref in route_refs if source_ids.get(ref) != 'unresolved'}
                if bad_sources:
                    errors.append(problem('candidate_disposition.unresolved_status', position,
                                          'unresolved candidate must point to unresolved route sources.'))
            if (not isinstance(gaps, list) or not gaps
                    or not all(isinstance(gap, str) and gap in unresolved_node_ids for gap in gaps)):
                errors.append(problem('candidate_disposition.unresolved_gaps', position,
                                      'unresolved candidate must reference open unresolved_nodes IDs.'))

    for candidate_id in candidate_ids:
        if len(by_candidate.get(candidate_id, [])) != 1:
            errors.append(problem('candidate_disposition.count', f'$/candidates/{candidate_id}',
                                  'each candidate must have exactly one disposition.'))

    counts = {
        'candidate_count': len(candidate_ids),
        'expanded_candidate_count': sum(
            item.get('disposition') == 'expanded'
            for item in dispositions if isinstance(item, dict)
        ),
        'excluded_candidate_count': sum(
            item.get('disposition') == 'excluded'
            for item in dispositions if isinstance(item, dict)
        ),
        'unresolved_candidate_count': sum(
            item.get('disposition') == 'unresolved'
            for item in dispositions if isinstance(item, dict)
        ),
    }
    return counts, errors


def parse_gap_stats(text: str) -> int | None:
    matches = tuple(re.finditer(
        r'API_EXTRACTOR_GAP_COUNT[ \t]+open=(?P<open>\d+)[ \t]*',
        text, re.MULTILINE,
    ))
    if len(matches) != 1:
        return None
    try:
        return int(matches[0].group('open'))
    except (TypeError, ValueError):
        return None


def parse_report_stats(text: str) -> tuple[int, Counter[str], int] | None:
    match = re.search(
        r'API_EXTRACTOR_STATS\s+interface_count=(?P<interface_count>\d+)\s+'
        r'protocols=(?P<protocols>[a-z0-9_,=]+)\s+'
        r'unresolved_route_count=(?P<unresolved>\d+)\s*',
        text,
    )
    if not match:
        return None
    protocol_counts = Counter()
    try:
        for entry in match.group('protocols').split(','):
            if '=' in entry:
                name, value = entry.split('=', 1)
                protocol_counts[name] = int(value)
    except (TypeError, ValueError):
        return None
    return int(match.group('interface_count')), protocol_counts, int(match.group('unresolved'))


def check_registry(registry: dict[str, Any], rows: list[dict[str, str]]) -> tuple[Counter[str], list[dict[str, str]]]:
    errors: list[dict[str, str]] = []
    runtimes = registry.get('runtimes')
    sources = registry.get('route_sources')
    interfaces = registry.get('interfaces')
    unresolved_nodes = registry.get('unresolved_nodes')
    summary = registry.get('summary')
    if not all(isinstance(value, list) for value in (runtimes, sources, interfaces)):
        return Counter(), [problem('registry.type', '$',
                                   'runtimes, route_sources and interfaces must be arrays.')]
    if not isinstance(summary, dict):
        return Counter(), [problem('registry.type', '$/summary', 'summary must be an object.')]
    v2 = registry.get('schema') == 'api-route-registry/v2'
    if v2 and not isinstance(unresolved_nodes, list):
        return Counter(), [problem('registry.type', '$/unresolved_nodes',
                                    'unresolved_nodes must be an array.')]
    if registry.get('schema') == 'api-route-registry/v1' and unresolved_nodes is not None and not isinstance(unresolved_nodes, list):
        errors.append(problem('registry.unresolved_nodes', '$/unresolved_nodes',
                              'unresolved_nodes must be an array when supplied.'))
        unresolved_nodes = []

    runtime_ids: set[str] = set()
    for index, runtime in enumerate(runtimes):
        position = f'$/runtimes/{index}'
        if not isinstance(runtime, dict):
            errors.append(problem('runtime.type', position, 'runtime must be an object.'))
            continue
        runtime_id = runtime.get('runtime_id')
        if not isinstance(runtime_id, str) or not runtime_id.strip() or runtime_id in runtime_ids:
            errors.append(problem('runtime.id', f'{position}/runtime_id',
                                  'runtime_id must be unique and nonempty.'))
            continue
        runtime_ids.add(runtime_id)
        for key in ('framework_family', 'language', 'evidence_refs'):
            if not runtime.get(key):
                errors.append(problem('runtime.field', f'{position}/{key}',
                                      f'runtime.{key} must be nonempty.'))

    source_ids: set[str] = set()
    closure_counts = Counter()
    for index, source in enumerate(sources):
        position = f'$/route_sources/{index}'
        if not isinstance(source, dict):
            errors.append(problem('route_source.type', position, 'route source must be an object.'))
            continue
        source_id = source.get('route_source_id')
        if not isinstance(source_id, str) or not source_id.strip() or source_id in source_ids:
            errors.append(problem('route_source.id', f'{position}/route_source_id',
                                  'route_source_id must be unique and nonempty.'))
            continue
        source_ids.add(source_id)
        closure = source.get('closure_status')
        if closure not in CLOSURES:
            errors.append(problem('route_source.closure', f'{position}/closure_status',
                                  f'closure_status must be one of {sorted(CLOSURES)}.'))
        else:
            closure_counts[closure] += 1
        if source.get('runtime_id') not in runtime_ids:
            errors.append(problem('route_source.runtime', f'{position}/runtime_id',
                                  'route source runtime_id must reference a runtime.'))
        for key in ('source_ref', 'route_kind', 'mechanism'):
            value = source.get(key)
            if not isinstance(value, str) or not value.strip():
                errors.append(problem('route_source.field', f'{position}/{key}',
                                      f'route_source.{key} must be nonempty.'))
            elif v2 and key == 'route_kind' and value not in ROUTE_KINDS:
                errors.append(problem('route_source.kind', f'{position}/route_kind',
                                      f'route_kind must be one of {sorted(ROUTE_KINDS)}.'))
        if closure == 'expanded':
            emitted = source.get('emitted_interface_ids')
            if not isinstance(emitted, list) or not emitted or not all(
                isinstance(item, str) and item.strip() for item in emitted
            ):
                errors.append(problem('route_source.empty', f'{position}/emitted_interface_ids',
                                      'expanded route source must emit at least one interface.'))
        elif closure in {'excluded', 'unresolved'} and not isinstance(source.get('closure_reason'), str):
            errors.append(problem('route_source.reason', f'{position}/closure_reason',
                                  'excluded or unresolved route source needs closure_reason.'))
        if v2 and 'parent_route_source_id' not in source:
            errors.append(problem('route_source.parent_explicit', f'{position}/parent_route_source_id',
                                  'v2 requires an explicit parent_route_source_id; roots must be null.'))
        else:
            parent = source.get('parent_route_source_id')
            if parent is not None and (not isinstance(parent, str) or not parent.strip()):
                errors.append(problem('route_source.parent', f'{position}/parent_route_source_id',
                                      'non-root parent_route_source_id must be a nonempty string.'))

    for index, source in enumerate(sources):
        if not isinstance(source, dict):
            continue
        parent = source.get('parent_route_source_id')
        if isinstance(parent, str) and parent not in source_ids:
            errors.append(problem('route_source.parent_missing',
                                  f'$/route_sources/{index}/parent_route_source_id',
                                  f'unknown parent route source {parent!r}.'))
        if v2 and isinstance(source, dict) and source.get('route_source_id') == parent:
            errors.append(problem('route_source.parent_self',
                                  f'$/route_sources/{index}/parent_route_source_id',
                                  'route_source cannot reference itself as parent.'))
    if v2:
        parent_by_source = {
            source.get('route_source_id'): source.get('parent_route_source_id')
            for source in sources
            if isinstance(source, dict)
            and isinstance(source.get('route_source_id'), str)
            and source.get('route_source_id').strip()
            and isinstance(source.get('parent_route_source_id'), str)
        }
        for start in parent_by_source:
            seen = set()
            current = start
            while current in parent_by_source:
                if current in seen:
                    errors.append(problem('route_source.parent_cycle',
                                          f'$/route_sources/{current}/parent_route_source_id',
                                          f'route_source parent chain cycles at {current!r}.'))
                    break
                seen.add(current)
                current = parent_by_source[current]

    interface_ids: set[str] = set()
    for index, interface in enumerate(interfaces):
        position = f'$/interfaces/{index}'
        if not isinstance(interface, dict):
            errors.append(problem('interface.type', position, 'interface must be an object.'))
            continue
        interface_id = interface.get('interface_id')
        if not isinstance(interface_id, str) or not interface_id.strip() or interface_id in interface_ids:
            errors.append(problem('interface.id', f'{position}/interface_id',
                                  'interface_id must be unique and nonempty.'))
            continue
        interface_ids.add(interface_id)
        refs = interface.get('route_source_ids')
        if not isinstance(refs, list) or not refs or not all(
            isinstance(ref, str) and ref in source_ids for ref in refs
        ):
            errors.append(problem('interface.source_binding', f'{position}/route_source_ids',
                                  'Every interface must bind to existing route_source_ids.'))
        for key in ('transport', 'application_protocol', 'bind_evidence_ref'):
            if not isinstance(interface.get(key), str) or not interface.get(key, '').strip():
                errors.append(problem('interface.field', f'{position}/{key}',
                                      f'interface.{key} must be nonempty.'))
        protocol = interface.get('application_protocol')
        if isinstance(protocol, str) and interface_id in {row.get('interface_id') for row in rows}:
            csv_protocol = next(row.get('protocol') for row in rows if row.get('interface_id') == interface_id)
            if protocol != csv_protocol:
                errors.append(problem('interface.protocol_mismatch', f'{position}/application_protocol',
                                      f'application_protocol {protocol!r} must match CSV protocol {csv_protocol!r}.'))

    csv_ids = {row.get('interface_id') for row in rows if row.get('interface_id')}
    if interface_ids and set(interface_ids) != csv_ids:
        errors.append(problem('interface.reconciliation', '$/interfaces',
                              'interface ids differ between route_registry.json and network_interfaces.csv.'))

    closure_by_source = {
        source.get('route_source_id'): source.get('closure_status')
        for source in sources
        if isinstance(source, dict)
        and isinstance(source.get('route_source_id'), str)
        and source.get('route_source_id').strip()
    }
    node_ids: set[str] = set()
    if isinstance(unresolved_nodes, list) and unresolved_nodes:
        node_errors, node_ids = _unresolved_node_errors(v2, unresolved_nodes, source_ids, closure_by_source)
        errors.extend(node_errors)
    for index, source in enumerate(sources):
        if not isinstance(source, dict) or source.get('closure_status') != 'unresolved':
            continue
        if not unresolved_nodes or not any(
            isinstance(node, dict) and node.get('route_source_id') == source.get('route_source_id')
            for node in unresolved_nodes
        ):
            errors.append(problem('route_source.unresolved_missing',
                                  f'$/route_sources/{index}/route_source_id',
                                  'unresolved_nodes must reference the unresolved route source.'))

    coverage_state = 'partial' if closure_counts.get('unresolved', 0) else 'complete'
    csv_protocols = Counter(row.get('protocol') for row in rows)
    errors.extend(_summary_errors(summary, rows, csv_protocols, closure_counts,
                                  coverage_state, v2))
    if v2:
        errors.extend(_release_errors(registry.get('release', {}), coverage_state, node_ids))
    return csv_protocols, errors


def _unresolved_node_errors(v2: bool, nodes: list[Any], source_ids: set[str],
                            closures_by_source: dict[str, Any]) -> tuple[list[dict[str, str]], set[str]]:
    errors: list[dict[str, str]] = []
    seen: dict[str, None] = {}
    for index, node in enumerate(nodes):
        position = f'$/unresolved_nodes/{index}'
        if not isinstance(node, dict):
            errors.append(problem('unresolved_node.type', position, 'unresolved node must be an object.'))
            continue
        if v2:
            for key, kind in UNRESOLVED_NODE_FIELDS.items():
                value = node.get(key)
                if kind is str and (not isinstance(value, str) or not value.strip()):
                    errors.append(problem('unresolved_node.field', f'{position}/{key}',
                                          f'unresolved node {key} must be nonempty.'))
                elif kind is list and (not isinstance(value, list) or not value
                                      or not all(isinstance(item, str) and item.strip() for item in value)):
                    errors.append(problem('unresolved_node.field', f'{position}/{key}',
                                          f'unresolved node {key} must be a nonempty string array.'))
            if node.get('status') != 'open':
                errors.append(problem('unresolved_node.status', f'{position}/status',
                                      "unresolved node status must be 'open'."))
        if v2 and node.get('route_source_id') not in source_ids:
            errors.append(problem('unresolved_node.source', f'{position}/route_source_id',
                                  'unresolved node must reference an existing route_source.'))
        elif v2 and 'inventory_completeness' in (node.get('impact') or []):
            if closures_by_source.get(node.get('route_source_id')) != 'unresolved':
                errors.append(problem('unresolved_node.enumeration_repository',
                                      f'{position}/route_source_id',
                                      'inventory_completeness gaps must attach to an unresolved route source.'))
        node_id = node.get('node_id')
        if not isinstance(node_id, str):
            continue
        if node_id in seen:
            errors.append(problem('unresolved_node.duplicate', f'{position}/node_id',
                                  f'duplicate unresolved node_id {node_id!r}.'))
        seen[node_id] = None
    return errors, set(seen)


def _summary_errors(summary: dict[str, Any], rows: list[dict[str, str]],
                    csv_protocols: Counter[str], closures: Counter[str],
                    coverage_state: str, v2: bool) -> list[dict[str, str]]:
    errors: list[dict[str, str]] = []
    if summary.get('interface_count') != len(rows):
        errors.append(problem('summary.interface_count', '$/summary/interface_count',
                              f'summary.interface_count must equal CSV rows {len(rows)}.'))
    if summary.get('protocol_counts') != csv_protocols:
        errors.append(problem('summary.protocol_counts', '$/summary/protocol_counts',
                              f'summary.protocol_counts must equal CSV counts {dict(csv_protocols)}.'))
    if summary.get('unresolved_route_source_count') != closures.get('unresolved', 0):
        errors.append(problem('summary.unresolved_count', '$/summary/unresolved_route_source_count',
                              'unresolved route counts do not match.'))
    for closure in CLOSURES:
        key = f'{closure}_route_source_count'
        if summary.get(key) != closures.get(closure, 0):
            errors.append(problem('summary.closure_count', f'$/summary/{key}',
                                  f'{closure} route source count does not match.'))
    final_state = summary.get('final_state')
    if final_state not in FINAL_STATES:
        errors.append(problem('summary.final_state', '$/summary/final_state',
                              f'final_state must be one of {sorted(FINAL_STATES)}.'))
    elif final_state == 'complete' and closures.get('unresolved', 0):
        errors.append(problem('summary.complete_with_unresolved', '$/summary/final_state',
                              'complete is forbidden while unresolved route sources remain.'))
    if v2 and (summary.get('coverage_state') != coverage_state):
        errors.append(problem('summary.coverage_state', '$/summary/coverage_state',
                              f'coverage_state must be {coverage_state!r} for '
                              f'{closures.get("unresolved", 0)} unresolved route sources.'))
    return errors


def _release_errors(release: dict[str, Any], coverage_state: str, node_ids: set[str]) -> list[dict[str, str]]:
    errors: list[dict[str, str]] = []
    if not isinstance(release, dict):
        return [problem('release.type', '$/release', 'release must be an object.')]
    allowed = {'stage', 'delivery_state', 'coverage_state', 'allowed_uses', 'limitations', 'gap_ids'}
    if set(release) != allowed:
        errors.append(problem('release.fields', '$/release',
                              'release allows exactly: ' + ','.join(sorted(allowed))))
    if release.get('stage') != 'interface_inventory_baseline':
        errors.append(problem('release.stage', '$/release/stage',
                              "stage must be 'interface_inventory_baseline'."))
    if release.get('delivery_state') not in DELIVERY_STATES:
        errors.append(problem('release.delivery_state', '$/release/delivery_state',
                              f'delivery_state must be one of {sorted(DELIVERY_STATES)}.'))
    if release.get('coverage_state') != coverage_state:
        errors.append(problem('release.coverage_state', '$/release/coverage_state',
                              f'release coverage_state must be {coverage_state!r}.'))
    for key in ('allowed_uses', 'limitations', 'gap_ids'):
        value = release.get(key)
        if not isinstance(value, list) or not all(isinstance(item, str) and item.strip() for item in value):
            errors.append(problem('release.field', f'$/release/{key}', f'{key} must be a string array.'))
            if key == 'allowed_uses':
                continue
    if not release.get('allowed_uses'):
        errors.append(problem('release.allowed_uses', '$/release/allowed_uses',
                              'release.allowed_uses must be nonempty.'))
    if release.get('coverage_state') == 'partial' and 'not_exhaustive' not in (release.get('limitations') or []):
        errors.append(problem('release.limitations', '$/release/limitations',
                              "partial coverage must include the 'not_exhaustive' limitation."))
    gap_ids = release.get('gap_ids')
    if isinstance(gap_ids, list):
        seen_gap_ids = set()
        for item in gap_ids:
            if isinstance(item, str):
                seen_gap_ids.add(item)
            else:
                errors.append(problem('release.field', '$/release/gap_ids',
                                      'release.gap_ids must be a string array.'))
                break
        if len(gap_ids) != len(seen_gap_ids):
            errors.append(problem('release.gap_duplicate', '$/release/gap_ids',
                                  'release.gap_ids must contain unique IDs.'))
        if seen_gap_ids != node_ids:
            errors.append(problem('release.gap_reconciliation', '$/release/gap_ids',
                                  'release.gap_ids must equal unresolved node IDs.'))
    elif not errors:
        errors.append(problem('release.field', '$/release/gap_ids',
                              'gap_ids must be a string array.'))
    if release.get('delivery_state') == 'complete' and not release.get('gap_ids') and node_ids:
        errors.append(problem('release.gaps', '$/release/gap_ids',
                              'complete stage delivery with unresolved gaps requires gap IDs.'))
    return errors


def check_report(report_path: Path, interface_count: int, protocol_counts: Counter[str],
                 unresolved_count: int, open_gap_count: int, *,
                 require_gap_count: bool) -> list[dict[str, str]]:
    try:
        text = report_path.read_text(encoding='utf-8')
    except OSError as error:
        errors = [problem('report.unreadable', str(report_path), str(error))]
        if require_gap_count:
            errors.append(problem('report.gap_stats_missing', str(report_path),
                                  'analysis_report.md must include API_EXTRACTOR_GAP_COUNT open=N.'))
        return errors
    state = parse_report_stats(text)
    if state is None:
        return [problem('report.stats_missing', str(report_path),
                        'analysis_report.md must include the generated API_EXTRACTOR_STATS line.')]
    report_interface_count, report_protocols, report_unresolved = state
    reported_gap_count = parse_gap_stats(text)
    errors: list[dict[str, str]] = []
    if report_interface_count != interface_count:
        errors.append(problem('report.interface_count', '$', 'Report interface count differs from CSV.'))
    if report_protocols != protocol_counts:
        errors.append(problem('report.protocol_counts', '$', 'Report protocol counts differ from CSV.'))
    if report_unresolved != unresolved_count:
        errors.append(problem('report.unresolved_count', '$', 'Report unresolved count differs from route_registry.json.'))
    if reported_gap_count is None:
        if require_gap_count:
            errors.append(problem('report.gap_stats_missing',
                                  str(report_path),
                                  'analysis_report.md must include API_EXTRACTOR_GAP_COUNT open=N.'))
    elif reported_gap_count != open_gap_count:
        errors.append(problem('report.gap_count', '$', 'Report open gap count differs from route_registry.json.'))
    return errors


def save_result(path: Path, interface_count: int, protocol_counts: Counter[str],
                unresolved_route_count: int, open_gap_count: int,
                errors: list[dict[str, str]], candidate_summary: dict[str, Any] | None = None) -> None:
    result = {
        'schema': 'api-route-registry-check/v2',
        'interface_count': interface_count,
        'protocol_counts': dict(sorted(protocol_counts.items())),
        'unresolved_route_source_count': unresolved_route_count,
        'coverage_state': 'partial' if unresolved_route_count else 'complete',
        'open_gap_count': open_gap_count,
        'stage_scope': 'interface_inventory_baseline',
        'candidate_reconciliation': candidate_summary or {},
        'problems': errors,
    }
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('csv', nargs='?', default='network_interfaces.csv')
    parser.add_argument('registry', nargs='?', default='route_registry.json')
    parser.add_argument('--report', default='analysis_report.md')
    parser.add_argument('--candidates', default=None,
                        help='route_source_candidates.json from route_source_inventory.py; when supplied, every candidate needs exactly one disposition.')
    parser.add_argument('--output', default='route_registry_check.json')
    args = parser.parse_args()

    csv_path, registry_path, report_path = map(Path, (args.csv, args.registry, args.report))
    output_path = Path(args.output)
    rows, errors = load_csv(csv_path)
    registry, registry_errors = load_registry(registry_path)
    errors += registry_errors
    protocol_counts = Counter()
    unresolved_count = 0
    if registry.get('schema') in SCHEMAS:
        protocol_counts, check_errors = check_registry(registry, rows)
        errors += check_errors
        sources = registry.get('route_sources')
        if not isinstance(sources, list):
            sources = []
        unresolved_count = sum(1 for source in sources
                               if isinstance(source, dict)
                               and source.get('closure_status') == 'unresolved')
    unresolved_nodes_value = registry.get('unresolved_nodes')
    if not isinstance(unresolved_nodes_value, list):
        unresolved_nodes_value = []
    open_gap_count = sum(
        1 for node in unresolved_nodes_value
        if isinstance(node, dict) and node.get('status') == 'open'
    )
    v2 = registry.get('schema') == 'api-route-registry/v2'
    if v2 or report_path.exists():
        errors += check_report(
            report_path, len(rows), protocol_counts, unresolved_count, open_gap_count,
            require_gap_count=v2,
        )
    candidate_summary: dict[str, Any] = {}
    if args.candidates:
        candidate_inventory, candidate_errors = load_candidate_inventory(Path(args.candidates))
        errors += candidate_errors
        if candidate_inventory:
            candidate_summary, candidate_errors = check_candidate_inventory(candidate_inventory, registry)
            errors += candidate_errors
    save_result(output_path, len(rows), protocol_counts, unresolved_count, open_gap_count, errors,
               candidate_summary)
    print(json.dumps({
        'ok': not errors,
        'interface_count': len(rows),
        'protocol_counts': dict(sorted(protocol_counts.items())),
        'unresolved_route_source_count': unresolved_count,
        'open_gap_count': open_gap_count,
        'candidate_reconciliation': candidate_summary,
        'coverage_state': 'partial' if unresolved_count else 'complete',
        'problems': errors,
    }, ensure_ascii=False, indent=2))
    return 0 if not errors else 2


if __name__ == '__main__':
    sys.exit(main())
