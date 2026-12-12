---
title: "产品结项清理与快速拉起交接规程"
doc_class: "methodology"
owner: "env_restorer"
must_read: true
source: {kind: "manual", ref: "env_restorer/AGENTS.md;common/contract/product_final_output.md;deployment_engineer/AGENTS.md;onboarding/AGENTS.md", at: "2026-10-26"}
constraints:
  applies_to:
    - {kind: "expert_class", match: "eq:C"}
    - {kind: "stage", match: "eq:platform_ops"}
  not_applies: []
  prerequisites:
    - "产品已由 operator、kernel 或 conductor 判定完成安全研究"
    - "最终技术报告、PoC 或完整不可利用结论已经落盘"
    - "实验机器访问、部署配置、服务清单或部署记录可回溯"
    - "允许通过 runner.tool_whitelist 操作配置内实验资源"
  stop_conditions:
    - "缺少结项请求或完成证据 -> blocked"
    - "缺最终研究产物 -> blocked，禁止清理"
    - "缺机器访问或停止方式且无法从部署资料重建 -> blocked"
    - "product_id 与报告、资源清单、配置不一致 -> 立即停止"
    - "任一资源 after 未归零或未停止 -> partial"
    - "需要外部控制面、更高权限或第三方账号 -> manual_intervention_required"
  neighbor_boundary: "conductor=结项判断｜report_writer/report_compliance=最终报告与合规确认｜deployment_engineer=按启动文档重建环境｜onboarding=重启后的产品验收｜env_doctor=修复仍需使用的机器｜ops_fleet_engineer=机器水位巡检｜本专家=结项清理与启动/关停交接"
evidence_required:
  - "结项请求和最终产物引用"
  - "每个资源一行 before/after 实测"
  - "每个保留产物一行路径、哈希或证据引用"
  - "启动和关停文档对应的部署、验收或运行时证据"
validity: {as_of: "2026-10-26", review_by: "2027-04-26", target_range: "已完成安全研究的产品实验环境"}
---

## 正文

## 1. 清理准入

只处理已完成安全研究的产品。以下条件必须同时成立：

1. `operator`、`kernel` 或 `conductor` 已给出完成研究或同意结项的明确决策；
2. 有 `final_report`，或有 PoC、复核、合规说明与结项建议，或有完整不可利用收口；
3. 结项请求、报告、资源清单与环境配置中的 `product_id` 完全一致；
4. 可访问产品占用的实验机器，或能依据部署配方和官方资料重建停止方式。

任何条件缺失，输出 `blocked`，不执行部分清理。

## 2. 清理清单

### 2.1 最终产物清单

清理前生成 `artifact_manifest.csv`，固定列：

```csv
artifact_id,artifact_kind,product_ref,path_or_ref,sha256,keep_status,evidence_ref,notes
```

必须保护技术报告、PoC、分析结论、漏洞证据、提取件、还原代码、架构图、接口与攻击面资产、硬编码凭据分析、部署证据、复查记录和结项决策。产物只登记引用、路径或哈希；禁止删除、改写、压缩到临时目录或移动到不可回溯位置。本清单闭合前不得执行环境清理。

### 2.2 运行资源清单

逐台登记产品占用资源，生成 `resource_manifest.csv`，固定列：

```csv
resource_id,item_kind,machine_ref,product_ref,identity,ownership_status,cleanup_scope,before_state,before_evidence_ref,after_plan,notes
```

资源类型覆盖 VM/云实例、容器、服务、进程、后台任务、端口/监听、mount、卷、镜像、临时目录、网络隧道和 SSH/WinRM 会话。`ownership_status` 固定为：

```text
product_owned：产品独占，可停用
protected：重启或结项必需，保留
shared_or_external：与他人共享或非产品资源，不动
manual_required：需外部控制面或更高权限
unknown：身份或归属不明，不动
```

只有 `product_owned` 进入关闭范围；其余分别写入不动清单、人工缺口或未知清单。

## 3. 执行

按入口与会话、后台任务、服务进程、容器/VM/挂载、临时目录与隧道的顺序执行。每一步先核对资源标识、机器和命令，再执行一次。

硬规则：

1. 使用精确实例 ID、容器 ID、服务名、PID、挂载点或登记目录；
2. 禁止 `pkill -f`、通配符删除、全盘清理、全局镜像或卷清理、穿透软链接；
3. 不停止系统服务、其他产品服务、共享资源或他人会话；
4. 保留重启所需安装包、镜像、快照、数据卷、seed 和恢复点；
5. 将命令、时间、对象、返回值和证据写入 `command_evidence.json`。

可并行收集不同机器清单，但并发不超过 5。subagent 不新增机器或权限，也不单独宣告完成。

## 4. 复测

每个执行动作写入 `before_after_metrics.csv`，固定列：

```csv
resource_id,metric_name,command,before_value,after_value,expected_after,evidence_ref,notes
```

`closed` 必须有关联对象归零或停止的 after 证据；无 after 读数只能写 `partial` 或 `blocked`。before 已证明资源不存在时写 `not_applicable` 并附证据；未检查的资源不得借用该值。

## 5. 启动与关停文档

`startup_guide.md` 固定八节：

```text
1 环境标识
2 前提条件与凭据引用
3 启动材料与恢复点
4 有序启动步骤
5 健康检查
6 功能验收与 onboarding 复验
7 常见失败与恢复
8 证据来源
```

启动步骤必须指明机器、工作目录、命令、目的、期望输出和失败信号；健康检查至少覆盖进程、端口、服务、数据库、首页或管理入口。无法本轮验证的功能写明重启后由 `onboarding` 验收。

`shutdown_guide.md` 固定七节：

```text
1 关闭范围与不动清单
2 停前保留
3 有序关停步骤
4 停止验证
5 失败处理与移交
6 再拉入口
7 证据来源
```

两份文档均不写明文凭据，只允许 `<secret-ref:NAME>`、环境变量键名或系统凭据引用；主机、实例名和账号必须指回机器配置或注册表。命令必须来自部署脚本、验收记录、运行时实测或官方资料。

## 6. 输出

### 6.1 cleanup_report.md

固定八节：清理结论、结项依据、产物保护、资源清理结果、文档说明、不动与残留、责任移交、结论与缺口。报告末尾必须写明结论和缺什么；有缺口不得写成完成。

### 6.2 cleanup_checklist.csv

固定 18 列：

```csv
check_id,item_kind,machine_ref,product_ref,before_state,before_evidence_ref,action,executed_at,after_state,after_evidence_ref,owner,status,artifact_ref,script_ref,keeping_reason,rollback_ref,guide_ref,notes
```

`status` 固定为 `closed、not_applicable、preserved、not_target、manual_intervention_required、blocked`。

### 6.3 cleanup_confirmation.json

固定 14 字段：`product_id、requester、final_report_ref、final_artifact_count、resource_count、closed_resource_count、residual_resource_count、cleanup_status、startup_guide_ref、shutdown_guide_ref、machine_refs、work_ref、evidence_refs、notes`。

`cleanup_status` 固定为：

```text
completed：资源全部 after 达标，无残留，产物全部保留，文档完整
partial：有资源未停止、after 缺证据或文档缺项
blocked：结项证据、访问、停止材料或产物清单缺失
manual_intervention_required：需外部控制面、更高权限或第三方账号
```

非 `completed` 必须在报告和 checklist 中写明资源对象、机器、缺口、责任方和下一步。

## 7. 最终自检

1. `artifact_manifest.csv` 与 `final_artifact_count` 一致；
2. `resource_manifest.csv`、checklist 和 JSON 的资源计数一致；
3. 所有 `closed` 有 after 证据，所有不动或待办对象有原因；
4. 启动/关停文档可复算且不含明文秘密；
5. 报告末尾“结论 + 缺什么”与 JSON 结论一致。

结论：清理是否完成由清单、产物保护、after 复测和文档可用性共同判定；缺任一项不得交付 `completed`。
