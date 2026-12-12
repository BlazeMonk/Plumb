"""The host accepts bounded preparation requests, never arbitrary preparation commands."""

import re
from pathlib import PurePosixPath

from plumb.contracts.lab import remote_path

COLLECTION = 'prerequisite_requests'
PHASE = 'lab:environment:prerequisite'
ACTIVE = frozenset({'queued', 'running', 'cleanup_pending', 'awaiting_resume'})
TERMINAL = frozenset({'blocked', 'cancelled', 'stale'})
DIAGNOSTICS = frozenset({'disk', 'path_access', 'accounts', 'packages', 'listeners', 'tools'})
LEGACY_DIAGNOSTICS = DIAGNOSTICS
DIAGNOSTICS |= {'service_state', 'user_path_access', 'container_state'}
TRANSFORMS = frozenset({'archive_extract', 'archive_extract_disk', 'source_map', 'javap', 'cfr', 'cfr_batch', 'ilspy'})
ACTIONS = DIAGNOSTICS | TRANSFORMS
TOOLS = frozenset({'java', 'javap', 'tar', 'unzip', 'node', 'python3', 'docker', 'podman',
                   'qemu-system-x86_64', 'qemu-system-aarch64', 'qemu-img', 'systemctl', 'runuser'})
REPRESENTATIONS = {'archive_extract': 'files', 'archive_extract_disk': 'files', 'source_map': 'source_text',
                   'javap': 'bytecode_disassembly', 'cfr': 'source_text', 'cfr_batch': 'source_text',
                   'ilspy': 'source_text'}
FIXED_PREPARATION_TOOL_ACTIONS = {
    'cfr': ('cfr', '0.152'),
    'cfr_batch': ('cfr', '0.152'),
    'ilspy': ('ilspy', '9.1.0.7988'),
}


def preparation_tool_availability(configured_tools) -> dict[str, dict]:
    """Project controller-configured fixed preparation tool availability without blocking startup.

    An empty ``configured_preparation_tools`` list is valid for tasks that do not need
    fixed decompilers or that run degraded/fallback workflows. Surfacing per-action
    controller availability upfront lets Lead and ``code_restorer`` distinguish local
    ``controller_config`` absence from remote lab failures before issuing futile requests.
    """
    configured = {str(name).strip() for name in (configured_tools or ()) if str(name).strip()}
    projection: dict[str, dict] = {}
    for action_kind, (tool_name, required_version) in FIXED_PREPARATION_TOOL_ACTIONS.items():
        if tool_name in configured:
            projection[action_kind] = {
                'status': 'available',
                'tool_name': tool_name,
                'required_version': required_version,
            }
        else:
            projection[action_kind] = {
                'status': 'unavailable_controller_config',
                'tool_name': tool_name,
                'required_version': required_version,
                'blocker_scope': 'controller_config',
                'repairable_by_expert': False,
                'optional_for_degraded_progress': True,
            }
    return projection


def request_schema(*, version=1):
    strings = {'type': 'array', 'items': {'type': 'string'}, 'minItems': 1}
    return {'type': 'object', 'additionalProperties': False,
            'required': ['criterion_ids', 'source_refs', 'action_kind', 'parameters', 'reason'],
            'properties': {'criterion_ids': strings, 'source_refs': strings,
                'action_kind': {'type': 'string', 'enum': sorted(ACTIONS if version >= 2 else
                                                               LEGACY_DIAGNOSTICS | TRANSFORMS)},
                'parameters': parameter_schema(version=version), 'reason': {'type': 'string'},
                'replaces_request_id': {'type': 'string'}}}


def parameter_schema(*, version=1):
    strings = {'type': 'array', 'items': {'type': 'string'}}
    schema = {'type': 'object', 'additionalProperties': False, 'description':
            'Use only the fields specified for action_kind; the host enforces each action shape. '
            'disk/path_access: paths; accounts/packages/tools: names; listeners: ports; '
            'archive_extract: path,members; archive_extract_disk: path,member,scan_profile; '
            'source_map: path,sources; javap: path; cfr: path and optional member; cfr_batch: path,members; ilspy: path and optional type.',
            'properties': {**{key: strings for key in ('paths', 'names', 'members', 'sources')},
                           'path': {'type': 'string'}, 'member': {'type': 'string'},
                           'type': {'type': 'string'},
                           'scan_profile': {'type': 'string', 'enum': ['bounded', 'full']},
                           'ports': {'type': 'array', 'description': '1..128 TCP port integers, each 1..65535.',
                                     'items': {'type': 'integer'}}}}
    if version >= 2:
        schema['properties']['user'] = {'type': 'string'}
        schema['description'] += (' service_state: names of exact systemd .service units; '
                                   'container_state: names of exact container identities; '
                                   'user_path_access: user,paths.')
    return schema


def prerequisite_specs(tool, *, version=1):
    specs = (
        tool('plumb_prerequisite_request', 'Request an evidenced preparation dependency, without '
             'executing target code. criterion_ids are this Session acceptance IDs. source_refs '
             'must identify supplied original observations. Supported actions: disk/path_access '
             '{paths:[absolute paths]}; accounts {names:[account]}; packages {names:[package]}; '
             'listeners {ports:[integer]}; tools {names:[java,javap,tar,unzip,node,python3]}; '
             'archive_extract {path:absolute archive,members:[exact regular member names]}; '
             'archive_extract_disk {path:absolute archive,member:one exact regular member,scan_profile} streams '
             'up to 64 MiB into the private task directory, requires 16 MiB free-space reserve, and returns '
             'metadata only. scan_profile is bounded (512 MiB) or full (32 GiB hard cap; default). '
             'Read the returned file with plumb_lab_read pages; no whole text is returned. '
             'source_map {path:absolute map,sources:[exact sources entries]}; '
             'javap {path:absolute .class}; cfr {path:absolute .class} or '
             '{path:absolute .jar,member:exact .class member} uses only fixed administrator-configured '
             'CFR 0.152; cfr_batch {path:absolute archive,members:[exact JVM archive carriers]} '
             'bulk-decompiles exact archive members with fixed administrator-configured CFR 0.152 and returns '
             'only compact coverage manifests; ilspy {path:absolute .NET assembly,type:exact FQN} uses fixed '
             'administrator-configured ILSpy 9.1.0.7988. '
             'source_map only materializes embedded sourcesContent; '
             'javap yields a disassembly/symbol map, never Java source. '
             'No arbitrary commands or tool installs. A blocked request reports the missing capability. '
             + _replacement_instructions(version) +
             'The host executes a new fixed request in this call under the shared node lock. '
             'On succeeded, use the returned prerequisite.result_refs/capabilities and read_action '
             'to continue the original work; no helper turn is required. A blocked/stale result '
             'requires its explicit recovery condition, not an automatic retry. Legacy queued '
             'requests retain their assigned helper. A preparation fact is not accepted research.',
             {'spec': request_schema()}, ('spec',)),
        tool('plumb_prerequisite_execute', 'Execute only the fixed action in this assigned prerequisite. '
             'No command arguments, installers or network downloads. Actual output is host-validated; '
             'a stage receipt does not complete your expert delivery or establish service readiness.',
             {'request_id': {'type': 'string'}}, ('request_id',)),
    )
    if version >= 2:
        request = specs[0]
        use = ('Use fixed diagnostics when their bounded observations meet the work goal. ' if version == 3
               else 'Use these instead of shell status predicates. ')
        description = (request['description'] + ' Fixed diagnostics also support service_state '
            '{names:[exact .service unit]}, container_state '
            '{names:[exact container identity]} and user_path_access '
            '{user:account,paths:[absolute paths]}. '
            'tools also accepts docker,podman,qemu-system-x86_64,qemu-system-aarch64,qemu-img,systemctl,runuser. '
            + use + 'Inactive/missing services, absent tools and '
            'negative user access checks are successful observations, not deployment failures. '
            'Transport, diagnostic execution and identity-switch errors remain blockers. '
            'Diagnostics do not change material/environment generations and never establish readiness.')
        specs = (tool(request['name'], description, {'spec': request_schema(version=version)}, ('spec',)), specs[1])
    return specs


def _replacement_instructions(version):
    if version != 3:
        return ('After its explicit recovery condition changes, replaces_request_id can supersede a terminal '
                'request; unchanged conditions and unknown operations cannot be replayed. ')
    return ('A successful fixed diagnostic remains a point-in-time observation after later commands. '
            'To measure again, set replaces_request_id to your own satisfied diagnostic request; this '
            'schedules a fresh operation and new evidence without withdrawing other consumers receipts. '
            'Same-task historical successful original observations may guide this diagnostic; material '
            'transformations still require current valid sources. Terminal failures still require changed '
            'explicit recovery conditions. Unknown or cleanup-pending operations cannot be replayed. ')


def validate_request(spec, work):
    if (not isinstance(spec, dict) or set(spec) - set(request_schema()['properties'])
            or not set(request_schema()['required']) <= set(spec)):
        raise ValueError('Prerequisite needs criterion_ids, source_refs, action_kind, parameters and reason.')
    criteria, references = _strings(spec['criterion_ids']), _strings(spec['source_refs'])
    if not set(criteria) <= set(work.acceptance):
        raise ValueError('Prerequisite criterion_ids must identify this work original acceptance.')
    if not isinstance(spec['reason'], str) or not spec['reason'].strip():
        raise ValueError('Prerequisite reason must explain the missing capability.')
    kind = spec['action_kind']
    if kind not in ACTIONS:
        raise ValueError('capability_missing: this fixed preparation action is not supported.')
    parameters = validate_parameters(kind, spec['parameters'])
    return {**spec, 'criterion_ids': criteria, 'source_refs': references, 'parameters': parameters}


def validate_parameters(kind, parameters):
    keys = {'disk': {'paths'}, 'path_access': {'paths'}, 'accounts': {'names'},
            'packages': {'names'}, 'listeners': {'ports'}, 'tools': {'names'},
            'service_state': {'names'}, 'container_state': {'names'}, 'user_path_access': {'user', 'paths'},
            'archive_extract': {'path', 'members'}, 'archive_extract_disk': {'path', 'member'},
            'source_map': {'path', 'sources'}, 'javap': {'path'},
            'cfr': {'path'}, 'cfr_batch': {'path', 'members'}, 'ilspy': {'path'}}
    if kind == 'cfr':
        allowed = (keys[kind], {'path', 'member'})
    elif kind == 'cfr_batch':
        allowed = (keys[kind],)
    elif kind == 'ilspy':
        allowed = (keys[kind], {'path', 'type'})
    elif kind == 'archive_extract_disk':
        allowed = (keys[kind], {'path', 'member', 'scan_profile'})
    else:
        allowed = (keys[kind],)
    if not isinstance(parameters, dict) or set(parameters) not in allowed:
        raise ValueError('Fixed action parameters do not match ' + kind + '.')
    result = dict(parameters)
    for key in ('paths', 'names', 'members', 'sources'):
        if key in result:
            result[key] = _strings(result[key])
    if 'path' in result:
        result['path'] = remote_path(result['path'])
    if 'paths' in result:
        result['paths'] = [remote_path(path) for path in result['paths']]
    if kind == 'ilspy' and (isinstance(result.get('type'), str)
            and any(ord(char) < 32 or ord(char) == 127 for char in result['type'])):
        raise ValueError('ILSpy type name cannot contain control characters.')
    if kind in ('accounts', 'packages') and any(not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_.:+-]*',
                                                               name) for name in result['names']):
        raise ValueError('Account/package names cannot contain option or shell syntax.')
    if kind == 'tools' and not set(result['names']) <= TOOLS:
        raise ValueError('capability_missing: tool inventory supports only named fixed adapters.')
    if kind == 'container_state' and any(not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_.-]*', name)
                                           for name in result['names']):
        raise ValueError('Container diagnostics require exact literal container identities, without shell syntax.')
    if kind == 'service_state' and any(not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_.@:-]*\.service', name)
                                      for name in result['names']):
        raise ValueError('Service diagnostics require exact systemd .service unit names, without shell syntax.')
    if kind == 'user_path_access' and (not isinstance(result['user'], str) or
            not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_.-]*', result['user'])):
        raise ValueError('User access diagnostics require one literal account name.')
    if 'ports' in result and (not isinstance(result['ports'], list) or not result['ports'] or
            len(result['ports']) > 128 or any(type(port) is not int or not 1 <= port <= 65535
                                             for port in result['ports'])):
        raise ValueError('Listener ports must be 1..65535, at most 128 values.')
    return _archive_parameters(kind, result)


def _archive_parameters(kind, result):
    for key in ('members', 'sources'):
        checker = safe_archive_member if key == 'members' else safe_member
        if key in result and any(not checker(name) for name in result[key]):
            raise ValueError('Archive/source-map names must be relative and cannot escape their output root.')
    if kind == 'archive_extract':
        outputs = [archive_member_output(name) for name in result['members']]
        if any(output is None for output in outputs) or len(set(outputs)) != len(outputs):
            raise ValueError('Archive members must be safe and must not converge on one output path.')
    if kind == 'cfr_batch':
        if (not result['members'] or len(result['members']) > 64
                or any(not safe_archive_member(member)
                       or PurePosixPath(member).suffix.lower() not in
                       ('.jar', '.war', '.ear', '.kar', '.sar', '.apk') for member in result['members'])):
            raise ValueError('CFR batch members must be safe JVM archive carriers.')
    if kind == 'cfr':
        member = result.get('member')
        if (PurePosixPath(result['path']).suffix == '.jar' and not member
                or member and (not safe_archive_member(member) or not member.endswith('.class'))):
            raise ValueError('CFR jar input requires one exact safe .class member.')
    if kind == 'archive_extract_disk' and archive_member_output(result['member']) is None:
        raise ValueError('Disk extraction needs one exact safe regular member name.')
    if result.get('scan_profile') not in (None, 'bounded', 'full'):
        raise ValueError('Archive disk scan profile must be bounded or full.')
    return result


def safe_member(name):
    return bool(name and not PurePosixPath(name).is_absolute() and '\\' not in name
                and '\x00' not in name and not any(part in ('', '.', '..') for part in name.split('/')))


def safe_archive_member(name):
    return archive_member_output(name) is not None


def archive_member_output(name):
    # TAR often preserves the exact member name `./sm8/app.jar` from `tar ... .`. Keep
    # that name for archive lookup, but normalize only the one leading `./` segment
    # when building a private output path. Interior `.` remains unsafe.
    if not isinstance(name, str) or not name:
        return None
    if safe_member(name):
        return name
    if name.startswith('./') and safe_member(name[2:]):
        return name[2:]
    return None


def _strings(values):
    if (not isinstance(values, list) or not 1 <= len(values) <= 128
            or any(not isinstance(value, str) or not value or len(value) > 4096 for value in values)
            or len(set(values)) != len(values)):
        raise ValueError('Preparation lists require 1..128 distinct nonempty strings.')
    return list(values)
