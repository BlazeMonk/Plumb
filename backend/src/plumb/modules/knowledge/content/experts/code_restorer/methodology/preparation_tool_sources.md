---
title: "还原工具与下载源矩阵"
doc_class: "methodology"
owner: "code_restorer"
source:
  kind: "manual"
  ref: "plumb/scripts/install_preparation_tools.sh#sources"
  at: "2026-11-20"
must_read: false
constraints:
  applies_to:
    - {kind: "expert_class", match: "eq:E"}
    - {kind: "stage", match: "eq:S4"}
    - {kind: "stage", match: "eq:S10"}
  prerequisites:
    - "运行时 / 语言已初步判定"
    - "计划单元已有 bounded inventory"
  stop_conditions:
    - "固定工具或管理员离线制品缺失 -> partial + capability_missing / NEED_SECOND_MEANS"
    - "下载源不可达 -> 交管理员离线分发，不允许目标侧自装"
    - "没有堆栈 / 字节码 / 符号证据 -> 不得宣布恢复"
  neighbor_boundary: "code_restorer=路线选择与覆盖裁决 | deployment_engineer=环境部署 | runner/kernel=受信工具执行 | 下游专家=消费已恢复单元"
evidence_required:
  - "runtime"
  - "tool name"
  - "tool version"
  - "download source"
  - "sha256"
  - "capability state"
---

## 正文

## 原则

- **没有“全语言通用反编译器”。** 每个运行时对应不同的还原目标，不能把 Java / .NET 的源代码级反编译能力虚构到所有语言上。
- 管理员侧应优先使用不依赖 GitHub 的官方注册表源（Maven / NuGet / PyPI / npm），受网络限制时再使用可信镜像。
- 所有制品必须有 **固定版本 + SHA-256**。下载失败时唯一合法动作是 **管理员离线分发** 后重新执行自检，不允许专家或目标机器自装。
- 工具存在不自动等于成全量还原；交付按 `restoration-coverage/v3` 绑定真实输入、多文件输出树和 location 指针。已知关键失败或 unknown/code-bearing unit 必须进入 open_items，不能用“某种语言有工具”代替输出树事实。

## 固定还原源

| 运行时 / 产物 | 当前已落地能力 | 目标 | 工具 / 版本 | 主源 / 备源 |
| --- | --- | --- | --- | --- |
| Java .class / JAR | `cfr` 固定 Preparation Action | 源代码级 Java 重建 | CFR 0.152 | `repo1.maven.org` / `repo.maven.apache.org` |
| .NET .dll / .exe | `ilspy` 固定 Preparation Action | 源代码级 C# 重建 | ILSpy 9.1.0.7988 | `api.nuget.org` / `globalcdn.nuget.org` |
| .NET 运行时 | `ilspy` 的管理员依赖 | 运行 ILSpyCmd | Microsoft .NET 8 runtime | `https://dot.net/v1/dotnet-install.sh` |

## 其他运行时矩阵

| 运行时 / 语言 | 主还原动作 | 当前工具 / 版本 | 下载源 | 备注 |
| --- | --- | --- | --- | --- |
| Python bytecode | `.pyc` 对应运行时反编译 | uncompyle6 3.9.3 | `files.pythonhosted.org` | 并非所有 Python 版本都能可靠还原源代码；无工具时只能交 `disassembly` / `partial + capability_missing`。 |
| JavaScript / minified bundle | sourcemap 解析 + deobfuscation | webcrack 2.16.0 | `registry.npmjs.org` | sourcemaps 走已固定的 `source_map` action；无 `sourcesContent` 时不能用工具凭空重建原始源码。 |
| Electron ASAR | ASAR 枚举 / member extraction | `@electron/asar` 4.3.2 | `registry.npmjs.org` | 只做容器解包，不与反编译混一步。 |
| Native PE / ELF / Mach-O / Go / Rust / C / C++ | 运行时符号 + 静态反编译 + pseudocode | Ghidra 12.2 | `https://github.com/NationalSecurityAgency/ghidra/releases/download/Ghidra_12.2_build/ghidra_12.2_PUBLIC_20261016.zip` | 只能交给人工 pseudocode visitor / runner；不承诺还原成原始源码。 |
| Windows PE / packer / driver / EXE bundle | 专项逆向路线 | exe-reverse / REA | 以文档中的运行时线索匹配 | 需要实际执行、dump 或调试时必须走 runner / kernel 授权。 |

## 跨语言适配规则

- **Kotlin / Scala / Groovy / Clojure 等 JVM 语言**：
  - 先按 `.class` 强制走 `cfr` 流程。
  - 交付仍标为 Java 重建，不是原生语言原始源码。
- **Ruby / PHP packaged source**：
  - 部署载体若直接是源码，应走 `archive_extract` 或 `source_map`。
  - 只有 Zend/launcher/加密壳等包装形态才需 native/runtime 专项路线。
- **Go / Rust / C / C++**：
  - 不提供“源代码级还原”能力；只能按符号和调用图重建 pseudocode，并逐函数登记盲区。
- **混淆 JS / Electron**：
  - 先提取 ASAR，再按 module/source map 对账，不得把混淆结果直接当原始源码。

## 与已固定 Preparation Action 的关系

- **已作为固定 Preparation Action 的能力**：
  - `archive_extract`
  - `archive_extract_disk`
  - `source_map`
  - `javap`
  - `cfr`
  - `ilspy`
- **尚未接入 fixed Preparation Action 的能力**：
  - `uncompyle6`
  - `webcrack`
  - `@electron/asar`
  - `Ghidra analyzeHeadless`
- 这些能力需要先由平台实现**专用 action + 固定输入契约 + 输出对账规则**，再由管理员在 `preparation_tools` 中配置受信路径。不能用现有 `plumb_lab_run` 或通用命令通道直接任意执行下载/安装。

## 离线部署

1. 管理员在有网环境执行 `scripts/install_preparation_tools.sh sources`。
2. 获取上述固定版本 / 哈希对应的 artifacts。
3. 用 **Artifactory / Ops 镜像 / 内部制品库** 作为唯一离线通道分发。
4. 云服务器或实验机管理员放入 `/opt/plumb/preparation-tools/<tool-version>/`。
5. 平台只消费配置中的受信路径，不关心制品如何到达目标机器。
