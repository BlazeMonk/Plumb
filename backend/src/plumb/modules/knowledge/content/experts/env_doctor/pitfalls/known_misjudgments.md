---
title: "实验机器修复常见误判"
doc_class: "pitfall"
owner: "env_doctor"
must_read: true
source: {kind: "manual", ref: "env_doctor/AGENTS.md;env_doctor/methodology/investigation_protocol.md;env_doctor/techniques/applicability_matrix.md", at: "2026-10-26"}
constraints:
  applies_to:
    - {kind: "expert_class", match: "eq:C"}
    - {kind: "stage", match: "eq:platform_ops"}
  misjudge_signals:
    - "输入问题不来自 ops_fleet_engineer 报告或 predeploy_planner 缺口"
    - "没有 before 读数和根因对象就修改机器"
    - "出现 `pkill -f`、`rm -rf`、`reboot` 或关闭防火墙/安全软件"
    - "把命令退出码当作指标或机器恢复正常"
    - "只做一轮读数就把压力问题写成 ready_for_use"
    - "修复后的指标与 ops 原始 issue 或主机的指标口径不一致"
    - "关键修复动作没有回滚路径或执行结果"
    - "机器只回到 watch 却写成 ready_for_use"
    - "报告中包含密码、key、token、Keychain 值或证书原文"
    - "同一根因修复失败后直接换一种破坏性更大的动作"
  contrast_ref:
    - "experts/env_doctor/methodology/investigation_protocol"
    - "experts/env_doctor/techniques/applicability_matrix"
    - "experts/deployment_engineer/methodology/investigation_protocol"
    - "experts/env_restorer/methodology/investigation_protocol"
---

## 正文

## 1. 无证据乱修

任何修复都要回答三个问题：before 是多少、根因对象是什么、动作为什么最小。缺一个答案时只能诊断，不能修改机器。`exit=0` 或命令返回成功不能替代 after 指标。没有 before 的修复是造成环境漂移的主要原因之一。

## 2. 杀错进程

禁止用 `pkill -f` 一类模式杀进程。这类命令容易把当前会话、诊断工具、runner 或系统服务一并杀掉，因果直接不可回溯。正确做法是取得 PID、完整命令行、用户、工作目录、已运行时长和实验服务名，再用精确 PID 停止。pid消失后要检查服务是否自动重启，并记录新 PID。

## 3. 删除未知文件

磁盘异常时，不能只因为文件最大就删除。必须确认文件属于实验工作区、实验服务或实验用户。默认动作是移动到实验归档区；满足不了归属，就不做。禁止清空系统日志、公司数据、许可证、产品源码或无法确认归属的文件。查找 top inode entries 过程中出现的未知路径必须按 operator 缺件写清。

## 4. 试错式修复

修复失败后立即尝试另一套配置、多重启几遍或破坏性清理，会掩盖实际根因。第二次动作必须以新的证据为条件。自动重试只有一次；同一根因连续两次 unsafe，应写 blocked＋NEED_HUMAN，并准备好机器读数、动作记录与残差。

## 5. 复测闭环不足

压力问题不能只看一次读数。必须保存同机同指标同标签的 before/after，并在至少两轮复测后判定。不能把磁盘使用率下降说成 CPU修复成功，也不能把 `watch` 说成恢复完全。认证问题至少连续两轮连接成功才算稳定。

## 6. 越权与秘密泄漏

不要为修机器而动基础控制面、系统核心配置或安全软件。使用机器凭据时，报告只能记录引用及其可用标志。密码、密钥内容、Keychain 值、token、证书原文一律不得进入交付或 `work-{session_id}/`。信息更早未暴露，不代表本轮修复后可以直接引用。

## 7. 责任误交

`env_doctor` 只修复机器能力和实验环境，不安装目标产品、不改产品代码、不为安装器伪造宿主兼容性。往其他场景转交时必须明确：

- `deployment_engineer` 接手需要以安装或配置方式重新达成的服务状态。
- `env_restorer` 只接手已完成安全研究产品的结项清理与环境交接。
- `conductor` 接手调度减速、换机或新增工作计划。

需要 operator 或带外控制面时，写 `manual_intervention_required` 与缺什么权限，不要扩大当前 agent 权限。

## 8. 隔离环境准备误判

不要把工具缺席当作不可部署的终局；先核实包管理器、磁盘、架构和授权。也不要为了启动产品直接污染宿主：必须安装或准备 QEMU/容器与兼容 guest/rootfs，再交 `deployment_engineer` 在隔离面内安装产品。KVM 缺失时可用 TCG，但性能影响要写入证据；两轮 smoke test 未成功前不得记录 `ready_for_use`。

## 9. 兼容复核文本被改写

不要把原计划的 requirement 翻译成中文、缩短成“服务器有 Docker/QEMU”、或改写成更符合本专家的解释。兼容记录校验的是原计划逐项复核；`aspect` 和 `requirement` 必须原样复制。若原文本本身把产品启动写成环境要求，正确动作是提交真实观测并请求 `predeploy_planner` 修订，而不是在本专家中伪造或扩大验证范围。

也不要要求一台机器同时具备 Docker 和 QEMU。只检查并补齐 `predeploy_planner` 选定的 carrier；未选工具缺席不是缺口。
