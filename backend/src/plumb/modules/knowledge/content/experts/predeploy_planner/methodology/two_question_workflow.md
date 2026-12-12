---
title: "选机与 Docker/QEMU 工具准备"
doc_class: "methodology"
owner: "predeploy_planner"
must_read: true
source: {kind: "operator ruling", ref: "predeploy directly installs missing carrier tools", at: "2026-11-02"}
constraints:
  applies_to:
    - {kind: "expert_class", match: "eq:A"}
    - {kind: "stage", match: "eq:S2"}
  prerequisites:
    - "TaskPack 提供已授权 lab 节点与 material_root；carrier 可缺失"
    - "runner 提供该节点的执行、安装与观测回执"
  not_applies: []
  stop_conditions:
    - "无授权机器"
    - "final_state 与所有证据已写入 recipe.json"
    - "900 seconds elapsed after recording the obtained state"
neighbor_boundary: "predeploy_planner=选机与 Docker/QEMU/qemu-img 环境工具准备；deployment_engineer=产品部署、修复、启动、端口、健康与功能验证"
evidence_required:
  - "selected_machine_ref and authorization_ref"
  - "initial tool probe receipt"
  - "install action receipt when the required tool is missing"
  - "post-install verification receipt when an installation is attempted"
validity: {as_of: "2026-11-02", review_by: "2027-04-30"}
---

## 1. 选择机器

1. 从 allowed machine、lab authorization 或 task capability 中选择唯一机器。
2. 有多台时选择 TaskPack 最先显式标记的目标机器；没有标记时输出 `blocked`。
3. 只记录授权引用，不解析、替换或推断机器身份。
4. 无授权机器是唯一的前置阻塞。

## 2. 选择工具集

只使用下表，不读取材料、不做安装文档搜索、不做兼容性规划：

| carrier | required runtime tool |
|---|---|
| `container` | Docker |
| `qemu_vm` | `qemu-system-<target_arch>` and `qemu-img` |

`carrier` 只来自 TaskPack 显式值。TaskPack 未提供时固定使用 `container`。禁止通过材料名、压缩包、目录结构或产品文档推断载体。

## 3. 初始观测

执行一次有界观测：

- Docker：检查 `docker` 可执行文件并执行 `docker --version`。
- QEMU：检查 `qemu-system-<target_arch>` 与 `qemu-img`，并各执行 `--version`。
- 探测不可用时记录 `probe_unavailable`，不重复扫描同一机器。

不要用软件包数据库替代直接执行探测，也不要为版本号、镜像、进程或端口追加第二次探测。

## 4. 缺件安装

当初始探测为 `not_installed` 时，直接在选定机器安装一次：

1. 读取当前系统的官方包管理入口。
2. 使用该书包管理入口安装缺失的 Docker 或 QEMU/qemu-img。
3. QEMU 缺任一必需二进制即安装同一个系统包集中的 QEMU 相关组件。
4. 只安装所选 `carrier` 需要的工具，不安装两种运行时。
5. 保留安装命令摘要、退出状态与错误输出。
6. 标准安装失败后不切换陌生渠道、不重装 Docker、不升级内核、不修改材料；直接记录 `required_and_failed` 和 `final_state=install_failed`。

若初始探测已经完整成功，跳过安装，记录 `install_result=none` 与 `final_state=installed`。

## 5. 安装后复测

执行过安装动作时必须复测同一必需二进制：

- Docker：`docker --version` 成功即通过。
- QEMU：`qemu-system-<target_arch> --version` 与 `qemu-img --version` 均成功才通过。

复测成功记录 `required_and_verified` 与 `final_state=installed`；复测失败记录 `required_and_failed` 与 `final_state=install_failed`。不启动目标产品，不加载镜像，不验证产品健康。

## 6. 交付

立即写入 `answer.md` 与 `recipe.json`，二者必须使用相同字段值：

1. 机器、授权、`carrier`、工具与证据一致。
2. `runtime_tool.required_binaries` 与实际观测对象一致。
3. 初始证据、安装证据与最终证据分开登记。
4. 交付给 `deployment_engineer`，本专家不继续等待或派发。
5. Delivery/v1 JSON 只使用标准十个键；不增加 `install_action`、诊断、健康或产品字段。
