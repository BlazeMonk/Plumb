# Plumb Agent Operational Guide

English | [中文](agent-CN.md)

This guide is for AI coding agents (Codex, Claude Code, OpenCode, etc.) operating Plumb to conduct security research. It defines the standard startup sequence, read-only monitoring workflow, fault recovery boundaries, and hard constraints.

---

## 1. Core Rules & Hard Boundaries

1. **Stay strictly within authorized scope**: Only operate on local material directories listed in `research.read_roots` and isolated private lab nodes explicitly authorized in `compute.nodes` and `--scope`. Never expand scope, scan unauthorized hosts, or modify host systems outside the lab boundary.
2. **Always use the repo launcher `./plumb`**: Invoke every CLI command through `./plumb` in the repository root (which binds `.venv/bin/python` and required dependencies). Do not run bare `python3 -m plumb.cli.main`, which may lack `paramiko` or link an unsupported SQLite version.
3. **Prioritize real deployment and live verification**: For closed-source privately deployed products, dispatch `deployment_engineer` first to deploy the real service on the authorized lab host and confirm readiness before advancing extraction, code restoration, auditing, and dynamic verification.
4. **Single initial goal, zero mid-run interference**:
   - Launch runs headlessly with `start` + `run`.
   - Once started, **only observe status, traces, deliveries, and acceptance results**. Do not manually edit workspace artifacts, pre-create intermediate outputs for experts, mutate `plumb.db`, or bypass the Lead to inject extra steering messages.
   - If a run exposes a platform bug or knowledge defect, stop the run, fix the issue cleanly, and restart in a fresh workspace instead of patching around gates mid-session.
5. **Use a fresh workspace per run**: Never mix historical `plumb.db`, `evidence/`, or `plumb.sessions/` into a new research run. Create a dedicated `.plumb-<product>-<timestamp>` directory for each fresh run.

---

## 2. Standard Headless Startup Sequence (Adaptive + Real Deployment First)

### Step 1: Initialize a Clean Workspace & `plumb.json`

```sh
WS=".plumb-example-product-$(date +%Y%m%d-%H%M%S)"
PRODUCT="example-product"

mkdir -p "$WS"
cp plumb.example.json "$WS/plumb.json"
```

Verify the required fields in `$WS/plumb.json`:

#### Custom LLM Provider (`models`)

Plumb only supports **OpenAI Responses HTTP/SSE** endpoints, and `executor check` requires an explicit provider entry (relying solely on `models.default = "official"` will not pass preflight checks). Configure your provider and point `models.default` to it:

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

- `protocol` must be `"responses"`.
- `api_key` accepts `{"env": "VAR_NAME"}` (recommended), `{"file": "/abs/path/to/key"}`, or a plaintext string; `api_key_env` defaults to `"PLUMB_MODEL_API_KEY"` (must not collide with reserved variables such as `HOME`, `PATH`, or `PLUMB_CODEX_*`).
- Optionally set `providers.<name>.max_inflight` to cap per-provider concurrency, or `models.executable` to pin a specific `codex` binary path.
- After any change to `default`, `base_url`, `model`, or `executable`, re-run Step 2 (`executor check --profile all`).

#### Scheduling, Lab Node & Deployment Policy

- `scheduling`: Recommended `max_inflight: 16`, `max_inflight_per_task: 4`.
- `compute.default` & `compute.nodes.lab`: Set authorized lab SSH `host`, `port`, `user`, `auth`, `remote_root`, `product_dir`, with `dedicated: true`, `authorized: true`, `allow_setup: true`.
- `research`:
  - `read_roots`: Absolute paths to authorized local materials;
  - `default_node`: `"lab"`;
  - `environment_preparation`: `"auto"`;
  - `deployment`: `{"allowed_modes": ["container", "emulation"], "research_order": "adaptive"}` (set `"deployment_first"` if you want a host-enforced gate blocking all static stages until deployment records `ready`).

Export credentials and transport mode in the same shell:

```sh
export PLUMB_MODEL_API_KEY='<your-api-key>'
export PLUMB_CODEX_TRANSPORT=app-server
```

### Step 2: Run Full Executor Preflight Checks (Mandatory)

Before starting any task in a workspace, verify all required profiles (`lead`, `structured`, `format_repair`, `structured+documentation-search`):

```sh
./plumb --workspace "$WS" --product "$PRODUCT" \
  executor check --transport app-server --profile all

./plumb --workspace "$WS" --product "$PRODUCT" \
  executor status --transport app-server
```

Proceed only when every required profile is `verified` and `runtime_ready` is `true`. If a check returns `partial` or times out, inspect `failure_code` and `cleanup_confirmed` instead of blindly increasing timeouts.

### Step 3: Create the Task & Start the Runner

Write `--goal` with explicit lab host, product directory, **real deployment and runtime verification priority**, end-to-end research objective, and authorized private test scope:

```sh
START_OUT=$(./plumb --workspace "$WS" --product "$PRODUCT" --transport app-server \
  start \
    --workflow adaptive \
    --scope "192.0.2.10:/product/example-product" \
    --goal "Conduct security research on example-product under /product/example-product on lab host 192.0.2.10. Prioritize real deployment and live runtime verification first, then proceed through code extraction, code restoration, API extraction, code auditing, dynamic verification, and PoC authoring to determine whether verifiable unauthenticated RCE exists. This target is an authorized private test environment.")

echo "$START_OUT"
```

Read the actual `data.task_id` from JSON output (do not hardcode `task-1`), then launch the driver loop:

```sh
TASK_ID="task-1"   # replace with actual data.task_id from above
./plumb --workspace "$WS" --product "$PRODUCT" --transport app-server run "$TASK_ID"
```

> Note: `run <TASK_ID>` continuously drives Lead planning, parallel expert dispatch, delivery gating, and bounded retries. Do not replace `run` with an empty `work` loop, and do not pipe EOF into interactive `chat` (EOF pauses the task).

---

## 3. Read-Only Monitoring & Health Criteria

Monitor active runs exclusively via read-only commands:

```sh
# 1. Inspect task status, active experts, and work-order counts
./plumb --workspace "$WS" --product "$PRODUCT" --transport app-server status "$TASK_ID"

# 2. Export the complete structured trace (schema: expert-trace/v1)
./plumb --workspace "$WS" --product "$PRODUCT" --transport app-server trace "$TASK_ID" > trace.json
```

### Healthy Run Signals
- `task.status == "running"` and `execution_failures` is empty;
- First work order `wo-1` dispatches to `deployment_engineer` (`research_stage: "lab:environment:deployment"`);
- Once `deployment_engineer` passes acceptance, `lab_environments.status == "ready"` and the Lead advances naturally through `extractor` → `code_restorer` → `api_extractor` → static audit specialists → `dynamic_prober` → `chain_analyst` → `poc_author` → independent review → `report_writer` / `report_compliance`;
- Files under `<workspace>/evidence/` continue updating.

### Post-Run Diagnosis via `trace.json`
Base all performance or quality diagnoses on factual evidence in `trace.json` (`expert-trace/v1`):
- `data.calls`: Per-session status, recorded durations and sources, token usage, and failure codes;
- `data.work_orders` & `data.relations`: Dependency graph, rework loops, review verdicts, and replacements;
- `data.summary.expert_totals` & `data.summary.slowest_calls`: Separate slow remote lab operations from model reasoning wait time or contract mismatch rejections.

---

## 4. Single-Expert Debugging, Corrective Re-Review & Recovery

- **Run a single expert standalone** (skips Conductor while keeping authorization and exit gates):
  ```sh
  ./plumb --workspace "$WS" --product "$PRODUCT" --transport app-server \
    --expert deployment_engineer \
    --prompt "Check deployment prerequisites in the authorized lab environment and report evidence and gaps."
  ```
- **Trigger corrective re-review on a misjudged review work order** (requires a settled failed review work-order ID; preserves original delivery and evidence):
  ```sh
  ./plumb --workspace "$WS" --product "$PRODUCT" \
    re-review "$TASK_ID" "$REVIEW_WORK_ORDER_ID" \
    --reason "Explain specific evidence showing the prior review verdict was incorrect."
  ```
- **Recover only after an unexpected platform interruption**:
  1. Check `status` and verify `cleanup_confirmed` is settled for prior processes;
  2. Never hand-edit SQLite to bypass cleanup checks;
  3. Resume in the original workspace with the exact same `--product` only if authorization and environment remain unchanged.

---

## 5. Knowledge Supply & Workspace Hygiene

- **Knowledge supply is pinned per task**: Starting a task materializes a read-only `knowledge-supply` generation. Edits under `backend/src/plumb/modules/knowledge/content/` do **not** hot-apply to active sessions—run `knowledge-supply refresh` and launch a new workspace/task to validate updated expert knowledge.
- **Clean up stale runtime directories carefully**: After a large run stops completely, remove expired temporary/cache directories if disk usage grows, while **never deleting accepted deliveries, evidence records, final reports, or shipped knowledge sources**.
- **Never commit secrets or workspace data**: Keep `plumb.json`, API keys, `plumb.db`, `evidence/`, and `plumb.sessions/` strictly local.
