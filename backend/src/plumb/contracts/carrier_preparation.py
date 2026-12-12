"""New task preparation separates a carrier plan from the later running product."""

from plumb.contracts.deployment_compatibility import compatibility_status, has_compatibility_plan
from plumb.contracts.deployment_policy import isolated_planning


def preparation_step(state):
    if isolated_planning(state):
        # deployment_first is a single direct cloud deployment gate. The deployment expert
        # derives the minimal carrier/entry inputs from TaskPack and authorization when a
        # separate planner handoff is unavailable.
        return ('deployment', 'deployment_engineer',
                '在唯一授权云服务器上直接完成目标产品部署：读取 TaskPack/授权材料，'
                '必要时固定上传制品，选择 TaskPack 允许的最小容器载体，安装并启动目标服务。'
                '记录 deployment_spec 的 runtime/readiness 后调用 plumb_lab_verify；'
                '不得把容器 running、安装 exit 0 或计划中的探针当成 ready。部署失败时在本工单内取证、'
                '最小修复并完整复跑，不另派 predeploy_planner 或 env_doctor。',
                '取得宿主验证的目标服务 ready，或记录有证据的部署阻塞；未 ready 不进入下游研究。')
    if not has_compatibility_plan(state) or not state.get('plan_work_order_id'):
        phase = 'planner' if state['material'] is None else 'planning'
        return (phase, 'predeploy_planner',
                '识别产品、版本和部署制品，读取必要安装资料，选择任务允许的隔离载体。'
                '记录最小 documented 计划及 isolation_blueprint：唯一授权节点、载体、基础镜像或 guest、'
                '能力缺口及负责人。仅对部署所需资料请求固定准备，不等待全量解包或源码还原。'
                '服务身份和健康检查保持 planned；不要求产品已安装或服务 active。'
                '完整角色结束时按原准出门交付 recipe.json，供环境与部署专家读取。',
                '以原始资料和宿主观测完成隔离载体蓝图、六项载体兼容性及最小安装移交，或明确具体阻塞。')
    if compatibility_status(state) != 'compatible':
        return ('compatibility', 'env_doctor',
                '读取已接纳 recipe.json，在唯一授权节点准备所选容器或 QEMU 载体能力。'
                '只复查原计划六项载体要求；缺工具按有据来源准备。产品尚未安装、目标服务未启动、'
                '健康接口未验证均交给部署专家，不当作载体故障。'
                '观测使用固定诊断，成功后记录 compatible，再完成原角色独立准出。',
                '用宿主证据确认原蓝图载体能力可供部署使用，或记录真实载体阻塞；不替代产品启动验收。')
    return ('deployment', 'deployment_engineer',
            '读取已接纳 recipe.json，按 isolation_blueprint 建立隔离载体、安装产品并启动服务。'
            '取得实际服务身份后记录 deployment_spec 的 runtime/readiness，再由 plumb_lab_verify 验证。'
            'Docker 就绪探针支持 host 网络、专用 bridge 与已发布端口的容器命名空间监听归属核验；QEMU 须符合托管进程与宿主 loopback 端口归属。'
            '不能把载体 running、安装 exit 0 或计划中的健康检查当成目标服务 ready。',
            '取得隔离载体内目标服务的宿主就绪验证，或记录安装、启动或探针能力的具体阻塞。')


def next_action(state, work):
    if state['status'] in ('blocked', 'static_only'):
        return {'action': 'report_blocker', 'message': '保留具体阶段阻塞；未通过宿主验证不宣称部署完成。'}
    if state['material'] is None:
        return {'action': 'identify', 'message': '识别部署制品和平台，收集最小安装资料；不做全量源码恢复。'}
    phase = work.research_stage.rsplit(':', 1)[-1]
    if phase in ('planner', 'planning'):
        if state.get('plan_work_order_id') == work.work_order_id and has_compatibility_plan(state):
            return {'action': 'finish_plan', 'message': '计划已登记；提交 recipe.json 并完成原角色独立准出。'}
        return {'action': 'document_plan', 'message': '登记所选载体与最小移交计划，服务身份及健康检查保持 planned。'}
    if phase == 'compatibility':
        ready = compatibility_status(state) == 'compatible'
        return {'action': 'finish_carrier_preparation' if ready else 'prepare_carrier',
                'message': ('载体兼容性已登记；完成原角色准出后交部署专家安装启动。' if ready else
                            '准备所选载体并复测原六项要求；目标服务未启动不是载体阻塞。')}
    if state['status'] == 'ready':
        return {'action': 'research', 'message': '目标服务已通过宿主验证，继续授权研究。'}
    if state.get('deployment_spec'):
        return {'action': 'verify_runtime', 'message': '按登记的实际服务身份和健康检查执行 plumb_lab_verify。'}
    return {'action': 'deploy_and_register', 'message': '在隔离载体安装启动目标，登记实际 deployment_spec 后验证。'}


INSTRUCTIONS = (
    'This Task uses deployment policy v2. Follow its allowed_modes and research_order, never infer '
    'the execution carrier from an archive suffix or absence of a Dockerfile. All operations stay on '
    'the one task-authorized node. predeploy_planner identifies the artifact and captures the minimum '
    'installation documentation, then records documented with a selected isolation_blueprint. '
    'Do not require full extraction, decompilation or an active target service before planning. '
    'Only genuinely needed deployment inputs use fixed prerequisite requests. '
    'documented has steps as an array, service_identity={plan,source_ref}, health_checks as planned '
    'entries, teardown={scope,state:"planned"}, execution_environment and six evidence-backed '
    'compatibility checks for the chosen carrier. Unknown facts remain unknown/needs_preparation. '
    'isolation_blueprint binds selected_machine_ref to the granted node_id and states carrier, '
    'rationale, primary_base_os and capability_gaps. Preserve the same blueprint in recipe.json. '
    'Current supported carriers are container and qemu_vm; another carrier needs an explicit unsupported '
    'result, not a claim of lifecycle support. Native host installation is outside this policy. '
    'The complete planner role and independent exit review must pass before carrier preparation. '
    'env_doctor prepares and checks the carrier, preserving the original six requirements, then records '
    'compatible. Product installation, target service activation and application health belong to '
    'deployment_engineer, not this compatibility checkpoint. Use structured fixed diagnostics for '
    'inactive/missing/denied observations; these facts are not themselves failed installations. '
    'deployment_engineer installs and starts the product inside the selected carrier, then records '
    'deployment_spec={runtime,readiness} using the observed managed service identity. No future PID '
    'or live unit is required in the planner handoff. Only plumb_lab_verify establishes ready against '
    'that registered spec. Docker probes support host, bridge and published-port container listener '
    'ownership checks; QEMU must fit generic managed-process and host-loopback ownership checks. '
    'Do not claim other network or VM topologies '
    'are verified. deployment_first defers ordinary static/dynamic research until verified ready, '
    'while environment helpers and independent audits remain schedulable. Phase receipts never '
    'replace the original role contract, independent review, authorization or append-only evidence.'
)


DIRECT_INSTRUCTIONS = (
    'This Task uses deployment policy v2 as a direct cloud deployment gate. The host dispatches only '
    'deployment_engineer before ordinary research. deployment_engineer owns material handling, entry '
    'derivation from TaskPack, minimal container setup, product startup, deployment_spec registration and '
    'plumb_lab_verify. Do not introduce predeploy_planner or env_doctor for this initial path. '
    'Ordinary static/dynamic research remains gated until the host records status=ready. '
    'A failed deployment stays inside the same deployment owner unless it records a concrete blocker. '
    'Only plumb_lab_verify establishes ready against the registered actual service identity. '
    'Docker endpoint probes support host, bridge and published-port container listener ownership '
    'checks; preserve isolation topology and do not switch to host networking merely to satisfy a '
    'probe. If the required topology is unsupported, record blocked with original evidence.'
)
