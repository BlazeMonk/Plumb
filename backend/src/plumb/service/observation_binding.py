"""Bind the operator's fixed observation authority without goal-derived remote paths."""

from copy import deepcopy
from dataclasses import replace
import json

from plumb.contracts.host_tools import COLLECTION
from plumb.contracts.observation_tools import INSTRUCTIONS
from plumb.persistence.environment_state import initialize


def validate_binding(config, contract):
    node = config.compute_node_public(contract['node_id'])
    if not node or not node['dedicated'] or not node['authorized']:
        raise ValueError('Lab observation requires its explicitly authorized dedicated node.')
    config.compute_node(contract['node_id'])
    return node


def bind_observation(host, task):
    policy = deepcopy(task.lab_observation)
    node = validate_binding(host.config, policy)
    host.lab.authorize(task.task_id, node_id=policy['node_id'], allow_setup=False)
    grant = {'task_id': task.task_id, 'node': node, 'services': [],
             'lab_observation': policy, 'tool_result_projection': 'structured_read_v1',
             'network_access': False, 'documentation_search': False,
             'environment_workflow': False, 'deployment_policy': {'version': 3}}
    host.store._repo.save(COLLECTION, task.task_id, grant, 0)
    # Keep evidence generations and dependency scheduling without a deployment prerequisite.
    initialize(host.store, host.ids, task.task_id)


def attach_observation(host, request, grant):
    from plumb.executor.observation_policy import restrict_request

    # Conversation-owned Lead turns may run before a research Task exists. They still
    # receive secret-path filtering below, but there is no task contract to bind to.
    if request.task_id is None:
        return None
    policy = host.store.load_task(request.task_id).record.lab_observation
    if policy != (grant or {}).get('lab_observation'):
        raise ValueError('Lab observation requires its unchanged, bound task grant.')
    if policy is None:
        return None
    request = restrict_request(replace(request, lab_observation_mode=True))
    if request.role != 'expert':
        return request
    work, session = host._work(request), host._session(request)
    return replace(request, prompt=request.prompt + '\n' + INSTRUCTIONS + '\n'
                   + json.dumps(grant['lab_observation'], ensure_ascii=False),
                   dynamic_tools=host._specs(grant, work, session),
                   tool_result_projection=grant.get('tool_result_projection', 'full'),
                   call_tool=host.session_reader(request))
