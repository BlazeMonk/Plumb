---
title: "License 门控本地解锁"
doc_class: "methodology"
owner: "deployment_engineer"
must_read: false
source: {kind: "incident", ref: "lab deployment entitlement bypass experience", at: "2026-11-05"}
constraints:
  applies_to:
    - {kind: "expert_id", match: "eq:deployment_engineer"}
  prerequisites:
    - "license 明确阻断入口、登录、初始化或核心功能"
  stop_conditions:
    - "候选恢复后仍无法通过一条先前被阻断的真实功能 -> partial，并记录剩余技术缺口"
  neighbor_boundary: "deployment_engineer=部署期许可门控恢复；不生成跨目标通用解锁制品"
evidence_required: ["license_gate_evidence", "bypass_method", "target_scope", "blocked_function_after_bypass", "rollback_or_restore_evidence"]
validity: {as_of: "2026-11-05", review_by: "2027-05-01"}
---

## 1. 判断

只有出现真实阻断才按本档处理。至少记录一条可复现证据：

- 原本启动失败、访问被拒、功能降级或登录受限；
- 与 license/entitlement 相关的错误码、页面、API 响应、日志或配置项；
- 阻断哪一个能力：入口、登录、初始化管理、核心功能或部署必经依赖。

不要把无 license 提示但入口和登录均正常的正常环境强行归类为部署失败，也不要因此逆向整套许可系统。

## 2. 解锁顺序

按目标内最小侵入依次尝试，一条路线成功并验证后停止：

1. **官方可用输入**：安装包自带 license、evaluation、开发模式、测试开关或 TaskPack 提供输入。
2. **本地状态恢复**：重建配置文件、数据库状态、租户/期限字段或产品原生重置流程。
3. **本地状态模拟**：外置校验可在本实验内重建时，以本地服务/文件/接口替代。
4. **运行时 hook**：对许可检查或返回值做可逆注入，优先覆盖可插桩点。
5. **制品副本 patch**：hook 不可行时修改目标制品副本或镜像层；保留原始制品，修改前记录指纹与回滚点。

禁止修改宿主全局时间、内核、防火墙、系统证书或无关服务。禁止生成跨目标通用解锁文件或全局注册机。只恢复许可状态，不改变目标业务逻辑或接口语义。

## 3. 验证

每次候选恢复后，必须复测实际被阻断的能力，而不是只看许可接口返回：

- license 报错消失；
- `/status`、`/health` 或管理面不再把环境标记为 blocked；
- 被阻断入口/登录/核心功能可以通过。
- 启动一次真实请求，取得产品后端响应；
- 容器或进程重启后反解结果或补丁配置仍生效。

如果许可机制同时阻断建号或登录流程，验证必须包含真实账号登录或首启流程完成，证明已从安装态进入可用态。

## 4. 记录

license 恢复信号、方法、实例引用、复验结果和回滚信息只保留为部署过程 observation。它们不生成部署交付文件；最终仅在 `deployment_result.json` 中体现安装完成和登录/页面可用结论。厂商私有材料、云身份或物理加密狗只是外部依赖形态，不允许直接当作“不可恢复”或阻塞理由；需继续尝试本地状态、hook 或制品副本解法。
