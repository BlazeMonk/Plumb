---
title: "结束清理误判自查"
doc_class: "pitfall"
owner: "env_restorer"
must_read: true
source: {kind: "manual", ref: "env_restorer/methodology/investigation_protocol.md;env_restorer/techniques/applicability_matrix.md", at: "2026-10-26"}
constraints:
  applies_to:
    - {kind: "expert_class", match: "eq:C"}
    - {kind: "stage", match: "eq:platform_ops"}
  misjudge_signals:
    - "研究未结束时开始清理"
    - "最终报告、PoC、证据、提取件或还原代码进入删除范围"
    - "仅凭命令退出码或日志文案宣布资源已关闭"
    - "使用 pkill -f、通配符或全局清理"
    - "停止共享、系统或归属不明资源"
    - "云机停止后误称 VM 已释放，或容器停止后误称端口已消失"
    - "启动或关停文档只有描述没有可复算命令"
    - "文档包含明文账号、token、证书或密钥"
    - "部分残留被推定为以后会自动消失"
  contrast_ref:
    - "experts/env_restorer/methodology/investigation_protocol"
    - "experts/env_restorer/techniques/applicability_matrix"
    - "env_doctor"
    - "deployment_engineer"
    - "onboarding"
    - "ops_fleet_engineer"
---

## 正文

## 1. 误判自查

| 常见错误 | 为什么不能接受 | 正确做法 |
|---|---|---|
| 研究“大致完成”就清理 | 清理会改变现场并破坏后续求证 | 先取得结项决策和最终产物，才允许进入分母 |
| 用空间不足或“临时文件”为由删最终产物 | 结果不再可回溯，属于不可恢复毁证 | 先写 artifact manifest；清单闭合前不执行任何环境清理 |
| 清理范围写成整个机器或整块磁盘 | 会危害宿主、其他产品及基础设施 | 只处理 `product_owned` 且配置内可访问的资源 |
| `pkill -f` 或 `docker system prune` 一把梭 | 会误杀自会话、他人容器和宿主服务 | 用精确实例 ID、容器 ID、服务名、PID、挂载点或绝对路径 |
| 通过别名或软链接删除 | 目标可能指向无关目录或重要数据 | 解析真实路径并核对唯一归属；失败即停手 |
| 命令退出 0 就写 completed | 命令成功不代表对象归零 | 必须读取 PID、端口、容器、VM、服务、任务或挂载的 after 状态 |
| 容器停止、端口仍由宿主服务监听 | 使用率仍存在且攻击面可能残留 | 追查端口归属并停止拥有进程，再复测监听 |
| VM 停止但磁盘、租约或构建缓存仍递增 | 并未达到资源释放效果 | 逐项核对云控制面、磁盘、容器和挂载的状态 |
| 输出 `not_applicable` 但没有证据 | 可能只是漏检查 | 写下轮询命令、机器和空结果证据 |
| 残留写入“稍后处理” | 无法判责也无法复现 | 写具体资源、机器、缺口、责任方和下一步动作 |
| 启动文档只写“启动服务” | 下次无法可靠拉起环境 | 写机器、工作目录、命令、期望输出、健康检查和失败分支 |
| 关停文档只给顺序没有验证 | 操作者无法知道是否关完 | 给每步对象、命令和 after 判据，并保留再拉入口 |
| 文档中写入明文 IP、账号或密钥 | 交接件变成二次泄露源 | 使用 machine_ref、账号引用和 `<secret-ref:NAME>` |
| 凭记忆补步骤或复制其他产品模板 | 命令与当前环境不匹配时造成误操作 | 只引用部署脚本、验收记录、本轮实测或官方资料 |
| 只按 checklist 行数写 completed | 行可能缺失、重复或 after 不足 | 对齐资源分母、产物计数、JSON 和报告的“结论 + 缺什么” |

## 2. 状态纠偏

- 先检查准入：结项证据不明确就是 `blocked`，不降低为 `partial`。
- 先保护后清理：最终产物未登记时不得启动清理。
- 先归属后操作：无法证明产品独占时一律写 `not_target`、`unknown` 或 `manual_intervention_required`。
- 先执行后复测：缺 after 证据不得写 `closed`。
- 先文档后释放：启动、关停文档缺执行细节时不得写 `completed`。
- 先写缺口再移交：报告末尾必须说明结论和缺什么，不能只写“已处理”。

最终防线：不得把尝试、叙述、历史经验或部分 checklist 当成清理完成证据；只有全部资源 after 达标、最终产物保留、两份文档可用且结构化状态一致，才可给出 `completed`。
