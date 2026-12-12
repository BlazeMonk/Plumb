"""Partial archive observations point to existing preparation, never claim readable material."""

from pathlib import PurePosixPath

from plumb.contracts.deployment_policy import lead_managed
from plumb.service.preparation_constraints import preparation_limits


def inspection_recovery(result, work, environment):
    material = result.get('material', {})
    issue = material.get('inspection_issue')
    if not issue or result.get('status') != 'succeeded':
        return result
    if lead_managed(environment):
        guidance = (
            'This archive inspection is incomplete. Do not repeat the same bounded scan with a larger '
            'offset or guess unconfirmed member paths. Use indexed=true with optional query="<substring>" '
            'on the lab node, or use read-only plumb_lab_run (tar -tf / tar -xOf or ephemeral '
            'docker run --rm --entrypoint "") to inspect exact listed members without mutating shared state.'
        )
        action = {
            'action': 'use_node_local_archive_inspection',
            'message': guidance,
            'read_action': issue.get('read_action') or {
                'tool': 'plumb_lab_material',
                'arguments': {'path': material.get('path'), 'indexed': True},
            },
            'preparation_limits': preparation_limits(),
        }
        return {**result, 'next_action': action}
    guidance = (
        'This inspection is incomplete. Do not repeat the same listing with a larger offset: '
        'offset does not bypass its read/decode limit. Retain the captured host observation. '
        'Select exact member names established by host evidence; never guess missing entries. '
        'A partial listing does not prove unlisted members are absent. Inspection reads/decode at most '
        '16 MiB and captures at most 64 KiB of member text. Fixed archive_extract preparation can '
        'capture known regular members up to 1 MiB each and 8 MiB per batch. A large batch may be '
        'split; a single oversized file cannot be handled by splitting requests or changing offsets. If required '
        'members cannot be enumerated or the fixed action cannot handle this archive, report '
        'that concrete blocker instead of claiming material readiness.'
    )
    action = {'action': 'report_material_limitation', 'message': guidance}
    if (work.expert_id == 'predeploy_planner' and environment is not None
            and environment['material'] is None):
        action = {
            'action': 'record_material_preparation', 'tool': 'plumb_environment_record',
            'arguments_template': {
                'stage': 'identified', 'summary': issue['message'],
                'evidence_ids': [result['host_observation_id']],
                'details': {'material_access': 'needs_preparation',
                            'remote_directory': str(PurePosixPath(material['path']).parent),
                            'archive_path': material['path']}},
            'required_details': ['product', 'version', 'material_kind'],
            'message': guidance + ' Complete the template from actual host facts; express an unknown '
                       'version explicitly if necessary. Record identified with needs_preparation, '
                       'then cite that checkpoint in a partial/blocked handoff with unresolved criteria. '
                       'The host can assign env_doctor and later resume this planner. This template is '
                       'not yet a complete tool call, a Delivery, or permission to run an installer.',
        }
    action['preparation_limits'] = preparation_limits()
    return {**result, 'next_action': action}
