"""Product-independent compatibility is distinct from a running service's readiness."""

ASPECTS = ('platform', 'architecture', 'package_dependencies', 'runtime_dependencies',
           'service_management', 'resources_permissions')
ASSESSMENTS = ('compatible', 'needs_preparation', 'unknown', 'unsupported')
EXECUTION_MODES = ('native', 'container', 'existing_service', 'emulation', 'other')


def compatibility_status(state):
    return (state.get('compatibility') or {}).get('status', 'unchecked')


def has_compatibility_plan(state):
    plan = state.get('plan') or {}
    return bool(plan.get('execution_environment') and plan.get('compatibility'))


def plan_review_reason(store, state):
    owner = state.get('plan_work_order_id')
    if not owner:
        return '安装方案缺少已核验的完整规划工单；先由 predeploy_planner 补齐原角色准出。'
    work = store.load_work_order(owner).record
    if work.status != 'completed':
        return f'等待安装方案所属完整规划工单 {owner} 通过原专家准出核验。'
    return ''


def environment_phase(work, state):
    if not work.research_stage.startswith('lab:environment'):
        return ''
    parts = work.research_stage.split(':')
    if len(parts) > 2:
        return parts[2]
    # Existing tasks used one generic environment stage; keep their named expert's duty intact.
    return preparation_phase(work.expert_id, state)


def checkpoint_complete(work, state):
    """A host checkpoint releases the next preparation step, not the expert's exit gate."""
    phase = environment_phase(work, state)
    if phase == 'identification':
        return state['material'] is not None
    if phase == 'material_preparation':
        return state['material_ready']
    return False


def preparation_phase(expert_id, state):
    if expert_id == 'predeploy_planner':
        return 'planning' if state and state['material'] else 'identification'
    if expert_id == 'env_doctor':
        return 'compatibility' if state and state['plan'] else 'material_preparation'
    return 'deployment'


def compatibility_schema():
    return {'type': 'object', 'additionalProperties': False, 'required': ['status', 'checks'],
            'properties': {'status': {'type': 'string', 'enum': list(ASSESSMENTS)},
                           'checks': {'type': 'array', 'minItems': len(ASPECTS), 'items': {
                               'type': 'object', 'additionalProperties': False,
                               'required': ['aspect', 'requirement', 'observed', 'status', 'evidence_ids'],
                               'properties': {
                                   'aspect': {'type': 'string', 'enum': list(ASPECTS)},
                                   'requirement': {'type': 'string'}, 'observed': {'type': 'string'},
                                   'status': {'type': 'string', 'enum': list(ASSESSMENTS)},
                                   'evidence_ids': {'type': 'array', 'minItems': 1,
                                                    'items': {'type': 'string'}}}}}}}


def execution_environment_schema():
    return {'type': 'object', 'additionalProperties': False,
            'required': ['mode', 'description', 'rationale'], 'properties': {
                'mode': {'type': 'string', 'enum': list(EXECUTION_MODES)},
                'description': {'type': 'string'}, 'rationale': {'type': 'string'}}}
