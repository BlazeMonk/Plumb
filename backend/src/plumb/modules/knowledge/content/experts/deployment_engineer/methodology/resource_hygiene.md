---
title: "部署资源卫生与实例收敛"
doc_class: "methodology"
owner: "deployment_engineer"
must_read: false
source: {kind: "incident", ref: "lab instance and memory governance incidents", at: "2026-11-06"}
constraints:
  applies_to:
    - {kind: "expert_class", match: "eq:A"}
    - {kind: "stage", match: "eq:S3"}
    - {kind: "stage", match: "eq:S4"}
  not_applies:
    - {kind: "expert_class", match: "eq:E"}
  prerequisites:
    - "selected_machine_ref、carrier、runtime_tools.selected 和目标制品引用可读"
    - "容器/VM/rootfs 观测工具可用，或缺失工具已由本专家安装并复测"
  stop_conditions:
    - "无法只读归因既有实例 -> 不做删除或重建，先 blocked＋未归因证据"
    - "目标依赖宿主全局清理或未授权对象 -> 越界 blocked"
    - "唯一候选不可恢复且没有恢复点 -> blocked＋损坏证据"
  neighbor_boundary: "deployment_engineer=部署过程中的工具补齐、对象收敛与单目标实例清理 | 结项后清理=复位流程；部署期不得另派 owner"
evidence_required:
  - "target_attribution"
  - "working_instance_ref"
  - "retained_objects"
  - "removed_objects"
  - "space_before_after"
  - "memory_before_after"
  - "stack_budget"
  - "cleanup_safety_rule"
validity: {as_of: "2026-11-05", review_by: "2027-05-01", target_range: "单 lab 作用域内的部署实例、镜像、临时盘和中间产物"}
---

## 正文

### 0. 创建前内存预算

创建或重启任何产品/依赖实例前，先记录宿主 available memory、swap、container RSS 与既有目标栈占用。为当前栈规定一个可运行的内存预算；预算优先来自制品文档、既往启动日志或同产品健康栈实测，不做指数和默认值推算。

当前栈会导致宿主低于预留水位时，优先做以下动作，而不是反复触发 OOM：

1. 停止不在当前研究活动内的、已验收的其他目标隔离栈，只 `stop` 不删除，并保留重启/访问记录。
2. 改用同一产品要求下更省内存的官方/兼容运行时或独立依赖服务变体。
3. 仍不足时输出 blocked/partial，写明宿主水位与需要暂停的栈。

任何一个外部依赖启动导致其他目标栈或宿主 OOM 都属于当前部署失败；不得在同一内存向量上重启第三次。每次 OOM 后必须记录 `OOMKilled` 或 kernel kill 证据，再修正内存预算或水位。

### 1. 创建前资源预算

创建任何实例前先只读盘点既有容器、VM、镜像和临时盘。默认预算：

```text
1 target = 1 working logical stack = 1 working image lineage = 1 recovery_ref
```

- 发现健康目标或正在恢复的目标，只登记并使用该实例；不重复导入、构建或克隆。
- 必须新建时，先在部署计划中写出将创建或缺席的对象引用、替代对象和预计来源；无引用不得创建。
- 失败假设的临时对象必须在下一次修复前删除；不得通过继续新建副本替代归因。
- 与既有运行对象发生名称/端口冲突时，先归因并复用、恢复或改映射；禁止另建一批同目标测试实例。

部署过程中同一目标同一时间只允许一套逻辑工作栈处于启动面：

```text
1 target = 1 working logical stack
```

- 产品自身需要数据库、缓存、反代等组件时，这些组件容器可以在同一编排栈内并存。
- 已有目标逻辑栈健康 -> 直接 `reuse_existing_environment`，不得另建。
- 已有目标逻辑栈 `unavailable` -> 优先恢复该栈，不得并行新建副本。
- 必须替换旧实例时，先记录证据和恢复点，再在替换完成后删除旧的研究自建实例。
- 验证、日志、调试、依赖检查不得另外克隆完整产品实例；观测应使用只读命令或临时最小探针（如随退随清的只读短探针 `docker run --rm --entrypoint "" <image> cat <file>` 或 `tar -xOf` 读取镜像内启动脚本与配置，不计为第二套目标实例，也不违反单逻辑栈约束）。

### 2. 镜像与数据盘收敛

- `image_ref` 只允许使用本专家依据制品证据选择并为该目标固定的产品镜像/基础镜像；不为每次重试重新构建或重新导入新变体。
- 制品目录优先用证据化挂载或只读引用；禁止每次试错复制一份完整产品目录。
- 临时 VM 盘/rootfs/中间 tar/rootfs 目录只在确认当前实例不可恢复后创建，并在切换完成时删除。
- 记录并保留一个 `recovery_ref` 够用；不为每个失败假设生成新快照。

### 3. 清理边界

只读盘点后按归因清理：

| 归因 | 允许的清理 |
|---|---|
| target | 停止并删除本任务创建的失败实例、临时盘、研究自建镜像和中间产物 |
| research_created | 可删除；先保留日志和证据引用 |
| unrelated/out-of-scope | 不删除、不重启、不迁移；只登记 |
| unknown | 不动对象；注册观测缺口 |

禁止全局清理：

```text
docker system prune
docker image prune -a
docker volume prune
广泛的 rm -rf / qcow2 全目录
按名称前缀模糊 rm/rmi/kill
```

只有明确是本任务创建并有 `instance_ref`/`image_ref`/路径证据的对象，才可删除。

### 4. 交付记录

`working_instance_count` 表示逻辑栈数量，不是物理容器数量。同一个逻辑栈内部的数据库、缓存、反代、队列等组件容器不计为第二套目标实例，但必须在 `retained_objects` 中列出 `component_container_refs`。

`deploy_log` 或 `env_state` 必须给出一行结论：

```json
{
  "space_control": {
    "working_instance_ref": "",
    "working_instance_count": 1,
    "retained_objects": [{"kind": "container|image|volume|rootfs|temporary_file", "ref": "", "reason": ""}],
    "removed_objects": [{"kind": "", "ref": "", "reason": "", "evidence_ref": ""}],
    "cleanup_safety": "target_and_research_created_only",
    "space_before_mb": 0,
    "space_after_mb": 0
  }
}
```

`working_instance_count > 1`、超预算保留同类 image/recovery/临时盘、未清除 target/research_created 失败对象、或对 unrelated/unknown 执行改动，均不得标记 `achieved`。

### 5. 输出与存储膨胀控制

远端/实例内排查命令必须显式限流：单命令优先加行数/字节上限、超时和退码捕获。未知文件先 `file`、`wc -c`、小样本 `head/strings`，不得把完整 bundle、代码树、二进制或循环探测直接流入模型回执。对大文件只保存一条可引用摘要；临时证据不应持续生成新副本。若两次限定排查仍不能推进，记录失败证据并停止，不得继续扩大搜索范围。

### 6. 阻塞条件

无法继续收敛时不得制造新副本。应写明：

- 当前唯一实例不可恢复的证据；
- 已避免创建的新对象；
- 无法删除对象的归因；
- 写明剩余风险是候选损坏、恢复点缺失还是物理水位不足，并给出已尝试的自修复证据。
