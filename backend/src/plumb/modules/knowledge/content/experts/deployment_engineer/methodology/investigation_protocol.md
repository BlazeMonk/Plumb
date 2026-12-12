---
title: "部署调查与闭环规程"
doc_class: "methodology"
owner: "deployment_engineer"
must_read: false
source: {kind: "manual", ref: "deployment execution contract", at: "2026-11-05"}
constraints:
  applies_to:
    - {kind: "expert_class", match: "eq:A"}
    - {kind: "stage", match: "eq:S3"}
    - {kind: "stage", match: "eq:S4"}
  not_applies:
    - {kind: "expert_class", match: "eq:E"}
  prerequisites:
    - "授权机器、制品或 TaskPack 等价入口进入本工单"
    - "至少有一个可管理或可修复的隔离载体线索"
  stop_conditions:
    - "授权机器和 material_root 均不可获得，且无等价 TaskPack 授权 -> blocked"
    - "物理架构或官方输入不可获得，且无可验证替代隔离载体 -> blocked"
    - "物理资源持续低于目标最低要求 -> blocked/partial"
  neighbor_boundary: "deployment_engineer=部署期工具补齐、产品安装、配置、启动、初始化、隔离网络、端口映射和真实可用性验证；部署期不转交 predeploy/env_doctor"
evidence_required:
  - "entry_source"
  - "selected_machine_ref"
  - "carrier"
  - "working_stack_ref"
  - "actual_entry"
  - "access_validation"
  - "license_state"
  - "failure_signal"
  - "repair_action"
  - "rerun_result"
validity: {as_of: "2026-11-04", review_by: "2027-05-01"}
---

## 正文

## 1. 入口与能力

1. 优先读取 `predeploy_planner`。缺失时从 TaskPack、allowed machine、lab authorization、material root 推导等价入口，并登记 `entry_source=predeploy|taskpack`。
2. `carrier=unknown`、工具 `not_installed`、`probe_unavailable` 是本单处理对象，不是入口失败。工具缺失先在授权机器安装并复测。
3. 区分工具文件存在与载体能力：container 需 daemon、存储、网络、权限；QEMU 需二进制、KVM/TCG、磁盘/rootfs、网络和资源。`installed` 不等于 `carrier_ready`。
4. 无远程执行/观测工具且材料未进入会话时，登记通道阻塞，不展开部署恢复流程。

## 2. 还原启动与网络入口

从材料、官方文档、服务定义、launcher 或既有运行对象取得：版本与架构、官方入口、基础镜像/rootfs、官方运行用户、数据/日志目录、内部依赖、public/internal 端口、健康路径、外部地址和首次初始化要求。

网络默认为专用 bridge（QEMU 为隔离 guest 网络），只把 public entry 发布到授权宿主端口；internal/管理端口不发布。Host network 仅作官方形态无法隔离时的证据化 fallback。

## 3. 既有栈优先

创建前只读写授权范围内可能属于目标的容器/VM/rootfs，并用材料路径、挂载、image、entrypoint/cmd、服务身份或版本身份交叉归因，至少两个证据：

- 健康目标：复用，最少补齐真实入口与访问验收证据；不为复用重复做全量进程、端口或功能审计;
- 产品已启动但不可用：修复唯一逻辑栈；
- 非目标：不动，只改本实例宿主端口；
- 未知：只登记，不修改。

## 4. 五段闭环

```text
preflight → install → configure → start → verify
```

`preflight` 只确认本次执行所需的工具、材料、载体和唯一栈选择。`install` 在隔离实例完成产品安装和官方依赖。`configure` 修正用户、目录、配置、初始化、外链和发布地址。`start` 用官方入口有界等待。`verify` 以实际授权入口和符合产品访问契约的一次真实访问/身份验证为准；管理面、内部依赖、基础功能和稳定性只在对应故障发生时下钻。

## 5. 命令输出卫生

1. 远端命令必须显式声明超时、退出码捕获和输出上限，不得让未知内容直接进入模型回执。
2. 对未知文件先做 `file`、`wc -c`、`strings` 等小样本识别；禁止 `cat` 二进制、归档、压缩包、class/JAR、证书或未确认编码文件。
3. 大型上下文先写入本地 `work-{session_id}`，再用 `head`、`strings`、`grep -a` 做文本化采样和截断，不要把完整产物或全量日志直接回显。
4. 诊断或取证只需要能支撑结论的短片段；确需全文时引用证据 ID 或落盘路径，不要在专家回复中展开原始二进制。

## 6. 失败处理

采集失败 stage、命令、返回码和第一个 fatal 后，归因工具/daemon、载体、依赖、初始化、身份权限、网络/路径或资源。可修缺项在本单内最小修复并复跑；证据证明载体不兼容时可切换一次另一类隔离载体。禁止回退宿主 native、反复切换或创建第二套完整产品栈。

## 7. 交付

记录入口协议、机器、载体、唯一逻辑栈、实际可访问地址、启动方式、访问验证、凭据形态或匿名语义、license 状态、关键修复和回滚点。`ready` 只要求隔离载体、真实入口、符合访问契约的真实验收、license 非阻断或已恢复、产物完整；其余检查不作为默认门禁。
