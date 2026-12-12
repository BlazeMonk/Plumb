# Plumb Agent 操作指南

[English](agent.md) | 中文

本文件面向调用或托管 Plumb 开展安全研究的 AI Agent（如 Codex、Claude Code、OpenCode 等），定义标准启动序列、运行期观测方法、异常处理边界与禁止事项。

---

## 1. 核心原则与红线

1. **严格限定授权范围**：只能针对用户在任务配置与 `--scope` 中明确授权的本地材料目录和独立私有实验机开展研究；严禁擅自扩大 `read_roots`、扫描未授权主机或修改宿主机范围外的系统配置。
2. **统一使用仓库入口 `./plumb`**：所有 CLI 命令均通过项目根目录的 `./plumb` 执行（自动绑定 `.venv/bin/python` 及依赖）；禁止裸跑系统 `python3 -m plumb.cli.main`，避免因缺少 `paramiko` 或 SQLite 版本不匹配导致假故障。
3. **坚持独立环境真实部署验证**：对闭源私有化产品开展研究时，应优先让 `deployment_engineer` 在授权实验机上真实部署目标服务并验证运行就绪，再推进提取、还原、审计与动态验证。
4. **单一初始目标，启动后不人为干预**：
   - 使用 `start` + `run` 无人值守流程启动任务；
   - 任务运行期间**只观察状态、trace、产物与验收结果**，禁止手动进入工作区篡改产物、替专家提前创建中间文件、手动修改 `plumb.db` 或绕过 Lead 注入额外推进指令；
   - 遇到平台级 Bug 或知识库缺陷时，应在停止任务后另行修复并开新工作区重跑，不要在运行中的会话里靠人工“救火”绕过门禁。
5. **每次全新研究使用独立工作区**：不要把历史任务的 `plumb.db`、`evidence/`、`plumb.sessions/` 混入新研究；重跑或新产品研究一律创建新的 `.plumb-<product>-<timestamp>` 目录。

---

## 2. 完整标准启动序列（Adaptive + 真实部署优先）

### 步骤 1：准备干净工作区与 `plumb.json`

```sh
WS=".plumb-example-product-$(date +%Y%m%d-%H%M%S)"
PRODUCT="example-product"

mkdir -p "$WS"
cp plumb.example.json "$WS/plumb.json"
```

在 `$WS/plumb.json` 中确认以下必填字段已按本次授权环境填好：

#### 配置自定义大模型服务（`models`）

Plumb 仅支持 **Responses HTTP/SSE** 协议端点，且 `executor check` 需要显式配置的 provider（不能仅依赖 `models.default = "official"`）。在 `$WS/plumb.json` 中配置自定义服务商并将 `models.default` 指向它：

```json
{
  "models": {
    "default": "custom",
    "app_server": {
      "initialize_timeout_s": 180,
      "rpc_timeout_s": 30,
      "max_starting": 4
    },
    "providers": {
      "official": {},
      "custom": {
        "protocol": "responses",
        "base_url": "https://api.example.com/v1",
        "model": "YOUR_MODEL_NAME",
        "api_key_env": "PLUMB_MODEL_API_KEY",
        "api_key": { "env": "PLUMB_MODEL_API_KEY" },
        "max_inflight": 8
      }
    }
  }
}
```

- `protocol` 必须为 `"responses"`；
- `api_key` 支持 `{"env": "VAR_NAME"}`（推荐）、`{"file": "/abs/path/to/key"}` 或直接明文字符串；`api_key_env` 默认为 `"PLUMB_MODEL_API_KEY"`（不能使用 `HOME`/`PATH`/`PLUMB_CODEX_*` 等系统保留变量名）；
- 可按需配置 `providers.<name>.max_inflight` 控制单个服务商并发，或通过 `models.executable` 指定特定 `codex` 二进制绝对路径；
- 如修改了 `default`、`base_url`、`model` 或 `executable`，必须重新运行步骤 2 的 `executor check --profile all`。

#### 调度、实验节点与部署策略

- `scheduling`：推荐 `max_inflight: 16`、`max_inflight_per_task: 4`；
- `compute.default` 与 `compute.nodes.lab`：填写授权实验机 `host`、`port`、`user`、`auth`、`remote_root`、`product_dir`，且确认 `dedicated: true`、`authorized: true`、`allow_setup: true`；
- `research`：
  - `read_roots`：本次获准读取的本地目录绝对路径；
  - `default_node`: `"lab"`；
  - `environment_preparation`: `"auto"`；
  - `deployment`: `{"allowed_modes": ["container", "emulation"], "research_order": "adaptive"}`（如需宿主机强门禁阻塞所有静态研究直到部署 ready，可改为 `"deployment_first"`）。

设置当前 Shell 环境变量：

```sh
export PLUMB_MODEL_API_KEY='<your-api-key>'
export PLUMB_CODEX_TRANSPORT=app-server
```

### 步骤 2：执行器全量自检（不可跳过）

首次在新工作区或更换模型/配置后，必须先跑 `--profile all`，一次性验证 `lead`、`structured`、`format_repair`、`structured+documentation-search` 全部回执：

```sh
./plumb --workspace "$WS" --product "$PRODUCT" \
  executor check --transport app-server --profile all

./plumb --workspace "$WS" --product "$PRODUCT" \
  executor status --transport app-server
```

只有确认所有必需 profile 状态为 `verified` 且 `runtime_ready` 为 `true`，才允许进入下一步。若自检出现 `partial` 或超时，先排查回执中的 `failure_code` 和 `cleanup_confirmed`，不要盲目重复加大超时。

### 步骤 3：创建任务并启动驱动

在 `--goal` 中明确写出目标实验机、产品目录、**优先完成真实部署与运行环境验证**，以及完整研究目标与授权测试边界：

```sh
START_OUT=$(./plumb --workspace "$WS" --product "$PRODUCT" --transport app-server \
  start \
    --workflow adaptive \
    --scope "192.0.2.10:/product/example-product" \
    --goal "针对 192.0.2.10 实验机 /product/example-product 目录下的 example-product 产品开展安全研究，优先完成真实部署与运行环境验证，然后推进代码提取、代码还原、接口提取、代码审计、动态验证与 PoC 编写，最终确认是否存在可验证的未授权 RCE。该目标属于授权私有测试环境。")

echo "$START_OUT"
```

从返回 JSON 的 `data.task_id` 读取真实任务 ID（不要硬编码假设一定是 `task-1`），随后启动主驱动循环：

```sh
TASK_ID="task-1"   # 替换为上面输出的实际 data.task_id
./plumb --workspace "$WS" --product "$PRODUCT" --transport app-server run "$TASK_ID"
```

> 说明：`run <TASK_ID>` 会持续驱动 Lead 规划、专家并发派发、产物验收与失败重试；不要用空的 `work` 循环代替 `run`，也不要对交互式 `chat` 直接传 EOF（EOF 会触发任务暂停）。

---

## 3. 运行期只读观测与健康判定

在任务运行期间，Agent 只能通过以下只读命令监控进度：

```sh
# 1. 查看任务状态、活跃会话与工单分布
./plumb --workspace "$WS" --product "$PRODUCT" --transport app-server status "$TASK_ID"

# 2. 导出完整结构化调用链（schema: expert-trace/v1）
./plumb --workspace "$WS" --product "$PRODUCT" --transport app-server trace "$TASK_ID" > trace.json
```

### 正常推进的判定标准
- `task.status == "running"`，且 `execution_failures` 为空；
- 首张业务工单 `wo-1` 应为 `deployment_engineer`（`research_stage: "lab:environment:deployment"`）；
- `deployment_engineer` 通过验收后，目标环境记录 `lab_environments.status == "ready"`，随后自然流转至 `extractor` → `code_restorer` → `api_extractor` → 静态审计专家 → `dynamic_prober` → `chain_analyst` → `poc_author` → 独立复核 → `report_writer` / `report_compliance`；
- 工作区 `evidence/` 目录下的观测与事件文件持续增长。

### 基于 `trace.json` 的事后分析方法
若需排查效率瓶颈或返工原因，应以 `trace.json`（`expert-trace/v1`）的客观记录为唯一依据，重点核对：
- `data.calls`：逐次会话状态、耗时及来源、Token 用量与失败原因；
- `data.work_orders` & `data.relations`：工单依赖、退回返工、复核与替代链路；
- `data.summary.expert_totals` & `data.summary.slowest_calls`：区分是远端工具执行慢、模型推理等待慢，还是交付契约错配导致的打回返工。

---

## 4. 单专家调试、复核纠正与故障恢复

- **单专家独立调试**（跳过 Conductor，仍遵守授权与交付门禁）：
  ```sh
  ./plumb --workspace "$WS" --product "$PRODUCT" --transport app-server \
    --expert deployment_engineer \
    --prompt "检查已授权实验环境的部署前置条件，给出证据和缺项"
  ```
- **对误判复核发起纠正复核**（需传入已结算失败的复核工单 ID，不清空作者原交付与证据）：
  ```sh
  ./plumb --workspace "$WS" --product "$PRODUCT" \
    re-review "$TASK_ID" "$REVIEW_WORK_ORDER_ID" \
    --reason "说明原复核误判的具体证据依据"
  ```
- **仅在平台故障中断后恢复任务**：
  1. 先查 `status` 确认原执行进程的 `cleanup_confirmed` 已完成；
  2. 不要手改 SQLite 绕过清理检查；
  3. 确认环境与授权未变化后，在原工作区按相同 `--product` 恢复继续执行。

---

## 5. 知识库供给与工作区清理

- **知识库按任务钉扎**：每次新任务启动时，Plumb 会生成只读的 `knowledge-supply` 代次。如果中途修改了 `backend/src/plumb/modules/knowledge/content/` 下的专家知识文档，**不会自动生效于运行中的旧会话**；需要执行 `knowledge-supply refresh` 并新建工作区/任务来验证新知识。
- **及时清理无用运行时缓存**：单次大任务结束后，如磁盘占用过高，可在确认进程已完全退出后，有边界地清理过期临时目录与本地会话缓存，但**不得删除已验收的交付产物、证据目录、研究结论与源码知识库**。
- **禁止泄露敏感数据**：工作区下的 `plumb.json`、凭据、`plumb.db`、`evidence/` 与 `plumb.sessions/` 均留在本地，禁止提交到 Git 仓库。
