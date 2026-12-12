# Linux/Windows 稳定部署执行模板

> 归属 `facts/deployment_execution_contract.md`，默认不读。仅在生成或复核 Linux/Windows wrapper、核对 stage 证据、排查 exit-code/服务状态失败，或执行 Linux/Windows 安装器时打开。真实执行以 kernel 下发的 wrapper 与 runner 白名单为准。
> 本文只给跨产品下限：产品命令必须来自 TaskPack、制品和匹配版本官方证据，由本专家生成本轮部署作业参数；此处不代写产品私有 install 命令。示例禁止包含口令、token、license、序列号、激活码或 lab IP 字面值。

## 1. 固定执行契约

1. 队列固定为 `preflight -> install -> configure -> start -> verify`，不得删段、跳段或乱序。
2. wrapper 只能调用 runner，并记录调用链；不得擅自修改本轮部署作业参数、安装依赖或临时补 shell。
3. `lab_instance_ref` 必须指向一次性容器、QEMU/KVM/VM 或隔离 rootfs；Docker plan 默认专用 bridge，仅登记 public 端口映射。若仍指向共享实验宿主 OS，`preflight` 直接失败。
4. 产品天然 no-op 的阶段必须记录 `stage=skip, reason=<来自本轮部署作业>`，禁止静默跳过。
5. 任一 stage 失败即停止；重试时复跑受影响阶段，并保留 `start→verify` 有效复测。
6. `exit 0` 只代表 wrapper 调用链完成，不等于部署完成；完成必须有 install/configure/start/verify 的实测证据。
7. macOS、BSD、AIX 或专有 OT OS 不套本模板；无法对应可用载体时输出 blocked。

## 2. Linux wrapper

```bash
#!/usr/bin/env bash
set -Eeuo pipefail
IFS=$'\n\t'

if [[ $# -ne 2 ]]; then
  printf 'usage: stable_deploy_start.sh <recipe_path> <run_id>\n' >&2
  exit 64
fi

readonly RECIPE_PATH="$1"
readonly RUN_ID="$2"
readonly LAB_INSTANCE="${PLUMB_LAB_INSTANCE:?PLUMB_LAB_INSTANCE not set}"
readonly LOG_DIR="${PLUMB_STABLE_DEPLOY_LOG_DIR:?PLUMB_STABLE_DEPLOY_LOG_DIR not set}"
readonly RUNNER_BIN="${PLUMB_RUNNER_BIN:-runner}"
readonly RUN_DIR="${LOG_DIR}/${RUN_ID}"
readonly RUN_LOG="${RUN_DIR}/deploy-start.log"
readonly STAGES=(preflight install configure start verify)

[[ "$RUN_ID" =~ ^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$ ]] || { printf 'invalid run_id\n' >&2; exit 65; }
[[ -f "$RECIPE_PATH" ]] || { printf 'recipe not found: %s\n' "$RECIPE_PATH" >&2; exit 66; }
command -v "$RUNNER_BIN" >/dev/null 2>&1 || { printf 'runner not found: %s\n' "$RUNNER_BIN" >&2; exit 67; }
mkdir -p "$RUN_DIR"

log_stage() {
  local event="$1" stage="$2" rc="${3:-0}" status ts
  status='pass'; [[ "$rc" -eq 0 ]] || status='fail'
  ts="$(date -u +%FT%TZ)"
  printf 'run=%s event=%s stage=%s status=%s exit_code=%s ts=%s\n' \
    "$RUN_ID" "$event" "$stage" "$status" "$rc" "$ts" >>"$RUN_LOG"
}

printf 'run=%s event=stage-plan stages=preflight,install,configure,start,verify\n' "$RUN_ID" >>"$RUN_LOG"

for stage in "${STAGES[@]}"; do
  log_stage 'run-start' "$stage"
  stage_log="${RUN_DIR}/stage-${stage}.log"
  if "$RUNNER_BIN" deploy \
       --lab-instance "$LAB_INSTANCE" \
       --recipe "$RECIPE_PATH" \
       --stage "$stage" \
       --run-id "$RUN_ID" >"$stage_log" 2>&1; then
    log_stage 'run-pass' "$stage"
  else
    rc=$?
    log_stage 'run-fail' "$stage" "$rc"
    log_stage 'run-abort' "$stage" "$rc"
    exit "$rc"
  fi
done

log_stage 'run-complete' verify
printf 'stable-wrapper-execution-complete run=%s\n' "$RUN_ID"
exit 0
```

下限保障：`-Eeuo pipefail` 传播失败、终止未捕获错误、拒绝对管道误判和对未绑定变量放行。这只是稳定执行，不是成功判据。

## 3. Windows wrapper

```powershell
[CmdletBinding()]
param(
  [Parameter(Mandatory = $true)]
  [ValidateNotNullOrEmpty()] [string]$RecipePath,

  [Parameter(Mandatory = $true)]
  [ValidateNotNullOrEmpty()] [string]$RunId,

  [ValidateNotNullOrEmpty()] [string]$RunnerBin = 'runner'
)

Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'

if ($RunId -notmatch '^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$') { throw 'invalid run id' }
if ([string]::IsNullOrWhiteSpace($env:PLUMB_LAB_INSTANCE)) { throw 'PLUMB_LAB_INSTANCE not set' }
if ([string]::IsNullOrWhiteSpace($env:PLUMB_STABLE_DEPLOY_LOG_DIR)) { throw 'PLUMB_STABLE_DEPLOY_LOG_DIR not set' }
if (-not (Test-Path -LiteralPath $RecipePath -PathType Leaf)) { throw "recipe not found: $RecipePath" }

$RunnerCommand = Get-Command $RunnerBin -ErrorAction SilentlyContinue
if ($null -eq $RunnerCommand) { throw "runner not found: $RunnerBin" }

$LabInstance = $env:PLUMB_LAB_INSTANCE
$Stages = @('preflight','install','configure','start','verify')
$LogDir = Join-Path $env:PLUMB_STABLE_DEPLOY_LOG_DIR $RunId
New-Item -ItemType Directory -Force -Path $LogDir | Out-Null
$RunLog = Join-Path $LogDir 'deploy-start.log'

function Write-StageEvent {
  param(
    [ValidateSet('run-start','run-pass','run-fail','run-abort','run-complete')] [string]$Event,
    [Parameter(Mandatory = $true)] [ValidateNotNullOrEmpty()] [string]$Stage,
    [int]$ExitCode = 0
  )
  $status = if ($ExitCode -eq 0) { 'pass' } else { 'fail' }
  $timestamp = (Get-Date).ToUniversalTime().ToString('yyyy-MM-ddTHH:mm:ssZ')
  Add-Content -LiteralPath $RunLog -Value ("run={0} event={1} stage={2} status={3} exit_code={4} ts={5}" -f $RunId,$Event,$Stage,$status,$ExitCode,$timestamp)
}

foreach ($StageName in $Stages) {
  Write-StageEvent -Event run-start -Stage $StageName
  $stageLog = Join-Path $LogDir ("stage-{0}.log" -f $StageName)

  & $RunnerCommand.Source @(
    'deploy',
    '--lab-instance', $LabInstance,
    '--recipe', $RecipePath,
    '--stage', $StageName,
    '--run-id', $RunId
  ) *> $stageLog

  if ($LASTEXITCODE -ne 0) {
    Write-StageEvent -Event run-fail -Stage $StageName -ExitCode $LASTEXITCODE
    Write-StageEvent -Event run-abort -Stage $StageName -ExitCode $LASTEXITCODE
    exit $LASTEXITCODE
  }
  Write-StageEvent -Event run-pass -Stage $StageName
}

Write-StageEvent -Event run-complete -Stage verify
Write-Output ("stable-wrapper-execution-complete run={0}" -f $RunId)
exit 0
```

下限保障：Strict Mode 与 `$ErrorActionPreference='Stop'` 处理脚本错误；外部命令必须显式检查 `$LASTEXITCODE`。`verify` 一律由 runner 阶段完成，wrapper 不自造结果。

## 4. runner 端通用原子检查

以下片段说明 runner 如何证明关键事实，禁止照抄为产品配方，也不得替换单一阶段完整执行。

```powershell
# Windows: package availability, installer exit, service state.
if (-not (Test-Path -LiteralPath $PackagePath -PathType Leaf)) { throw "package-not-found $PackagePath" }

$p = Start-Process -FilePath $InstallerPath -ArgumentList $InstallerArgs -Wait -PassThru
if ($ExpectedExitCodes -notcontains $p.ExitCode) { throw "installer-exit-fail $($p.ExitCode)" }

$svc = Get-Service -Name $ServiceName -ErrorAction Stop
if ($svc.Status -ne 'Running') { throw "service-not-running $($svc.Status)" }
```

```bash
# Linux: package/service state probes must run inside the same isolated boundary.
[[ -f "$DEB_PATH" ]] || exit 70
dpkg --install "$DEB_PATH" || exit 71
systemctl enable --now "$SERVICE" || exit 74
systemctl is-active --quiet "$SERVICE" || exit 75
```

MSI 命令族映射到 `msiexec.exe /i <package> /quiet /norestart /L*v <log>`。返回 `3010` 只表示需要 reboot，不得记录完成。`Running`/`active` 也只是三件式之一，必须继续核对监听、管理接口、健康判据和功能探针。

## 5. 阶段判据

| 阶段 | 合格判据 | 只是不合格证据 |
|---|---|---|
| preflight | 隔离载体可运行，基础 OS/arch/runtime、磁盘、依赖或制品足以继续 | recipe 文件存在 |
| install | 全部官方安装步骤完成，目录/清单/服务注册真实存在 | installer `exit 0` |
| configure | 官方默认配置、初始化及必要 license/state 恢复完成 | 进程或端口先出现 |
| start | 服务/进程以配方身份启动，监听地址与 expected bind 一致 | 进程存在 |
| verify | 真实入口、登录（如适用）和一条功能能力通过 | 任意孤立状态码 |
| snapshot | 只有 verify 全过后建 baseline；teardown 缺失按 g2 fail | 快照存在 |

部署完成后再记录 `stage=deployment-complete`；核心实测项缺失时用 `partial/blocked`，禁止包装成 `verified` 或 `achieved`。

## 6. 官方语法锚

Bash `set`：<https://www.gnu.org/software/bash/manual/html_node/The-Set-Builtin.html>；PowerShell `Set-StrictMode`：<https://learn.microsoft.com/en-us/powershell/module/microsoft.powershell.core/set-strictmode>；`Start-Process -Wait -PassThru`：<https://learn.microsoft.com/en-us/powershell/module/microsoft.powershell.management/start-process>；MSI：<https://learn.microsoft.com/en-us/windows-server/administration/windows-commands/msiexec>；`Get-Service`：<https://learn.microsoft.com/en-us/powershell/module/microsoft.powershell.management/get-service>；systemd：<https://www.freedesktop.org/software/systemd/man/latest/systemctl.html>。

`Start-Process -Wait` 必须配 `-PassThru` 才能读取 exit code。图形向导、Wine、自解压、OCR 或注入安装器不属于本模板。
