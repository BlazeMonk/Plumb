---
title: "按生态与二进制形态选择供应链取证手法"
doc_class: "technique"
owner: "sca_analyst"
must_read: true
source: {kind: "manual", ref: "本项目 expert_io_contracts.md §4.1/sca_analyst · tool allow/forbid · 历史 annex · 运营者 2026-10-22 native 依赖完备裁定", at: "2026-10-22"}
annex: ["applicability_matrix__manifest_keys.md"]
constraints:
  applies_to:
    - {kind: "expert_class", match: "eq:A"}
    - {kind: "stage", match: "eq:S7"}
  prerequisites:
    - "制品、提取快照、包数据库或镜像元数据至少一类可读"
    - "漏洞输入优先来自 intel_scout 或 kernel；无输入时只交清单并登记缺口"
  falsify_by: "所列证据源均不存在，或只有研究环境引入文件；此时不得强行套生态行，应改走相邻层并登记 gap"
  failure_modes:
    - "只用 SBOM 扫描器结果当完整清单"
    - "native 二进制无包名即跳过"
    - "版本范围、tag 或符号名当装定版本"
    - "同一二进制多路径漏并或误并"
evidence_required:
  - "生态或二进制形态识别证据"
  - "版本证据位置"
  - "静态或运行时来源证据"
  - "被排除层或被否定判断的作用域与阳性对照"
validity: {as_of: "2026-10-22", review_by: "2027-01-22", target_range: "本地只读解析的制品/快照；禁止执行目标二进制；禁止运行期版本命令"}
---

## 概述

本篇规定怎样从应用包、运行时、native 二进制、OS/容器层和运行时证据中取得组件身份、版本和漏洞映射依据。结论要可复算；解析不到值就登记 `unknown`，不得替代推断。

## 下一跳

- [清点规程](../methodology/investigation_protocol.md)：分母、CSV 结构、状态语义。
- [误判自查](../pitfalls/known_misjudgments.md)：版本猜测、身份混淆、覆盖幻觉。
- [书架地图](../overview.md)：本库结构。
- [基座阅读协议](../common/discipline/reading_protocol.md)：阅读与申报口径。

## 正文

`[K]` ＝ kernel/wrapper：派单、输入装配、门禁判定、终态与冲突标记。
`[本]` ＝ sca_analyst：只读解析与登记，并通过本地只读扫描器、权威公开只读漏洞库 API（如 OSV）或上游输入完成第三方组件漏洞映射；不执行目标、不向目标业务发请求、不解包、不写知识库、不自记终态。

### 1. 版本证据优先级

同一组件可能同时出现声明、锁定、包元数据、文件名、运行时观测和 binary string。证据优先级如下：

1. **锁定/解析结果**：package-lock、composer.lock、Cargo.lock、Gemfile.lock、Go buildinfo、resolved lock、镜像 digest。
2. **包内元数据**：Maven pom/MANIFEST、npm package.json、pkg metadata、RPM header、dpkg status、apk installed DB、PE VersionInfo。
3. **文件名或路径**：仅作为候选值，必须被包元数据或 runtime evidence 证实。
4. **静态字符串**：binary version string、soname、help 文本、静态嵌入 copyright/date；可到组件族时才可给 release 线。
5. **运行时证据**：进程 maps、加载模块、服务文件、runtime banner、`--version` 输出。若自己不能执行目标，必须引用已有 runtime snapshot，否则写“待运行实例证据”并移交。
6. **符号/类名**：默认只能补身份，不能证明版本；写 `unknown`。

### 2. 证据矩阵

| 对象 | 优先读取 | 只读手法 | 禁止与失败处置 |
|---|---|---|---|
| Java/JVM | `WEB-INF/lib`、pom、pom.properties、MANIFEST、Gradle/Maven lock、类路径配置 | 归档列表、XML/properties 解析；冲突先信包内解析值 | 声明范围不当版本；传递依赖无实物或 lock 即 `unknown`；仅复制给 agent 的包只到 `packaged` |
| JS/PHP/Python/Ruby/.NET 包 | package/lock、Composer、dist-info、gemspec、NuGet 资产、vendor/source | lock 与实物元数据互验，vendor 逐包登记 | asar 或加密目录交 `extractor`；版本未证写 `unknown`；未加载最高 `packaged` |
| 语言 runtime 与扩展 | bundled JRE/Python/Node/PHP/.NET、`.pyd/.node/.jar/.so` | release 文件、包元数据、版本串、入口配置 | 解释器 bundle 不是宿主包；EOL 只作为事实，不映射产品漏洞 |
| ELF/static library | `.so/.a/.elf`、native 插件 | `file -b`、`readelf`、`objdump`、`nm`、`ar t`、`strings`、hash | 禁止 `ldd` 和执行目标；soname/`GLIBC_x.y` 不等于版本；静态库只到族时写 `unknown` |
| PE/.NET/Mach-O | `.dll/.exe/.lib/.dylib`、Mono assembly、Go binary | PE VersionInfo/imports、Mach-O load commands、buildinfo、PDB 字符串 | PDB 或文件名非版本；加密/UPX 登记缺口并交 `extractor` 或 `code_restorer` |
| OS/rootfs/container | `/var/lib/dpkg/status`、RPM DB、`/lib/apk/db/installed`、`/usr/lib/opkg/status`、layer history、`os-release` | 包 DB 解析、层清单与 image/config 元数据对账 | 未解 layer 或 rootfs 即 `partial`；基础镜像与厂商层必须区分；tag 只作候选 |
| runtime snapshot | 进程 maps、启动配置、容器内文件、加载插件 | 已有快照只读解析，再与静态坐标和版本对账 | 本档不能自取 runtime；缺证据交 `dynamic_prober` 或 `deployment_engineer`；路径不可映射写 gap |

### 3. native 完整性检查

缺任何一面即 `partial`：

- 可执行、解释器、main binary、工具型二进制和启动脚本引用全部入分母。
- 动态依赖用 header 静态解析；记录 rpath、`${origin}`、插件目录等查找逻辑，但不运行 `ldd`。
- `.a/.lib`、BusyBox applet、静态嵌入字符串全部登记；只到组件族时版本写 `unknown`。
- 包数据库与实际文件互相校验；两边证据冲突或缺失时就保留事实并登记 gap。

### 4. 身份归一与去重

- 应用包用 `{ecosystem}:{canonical coordinate}`，fork/shaded/repack 不按文件名取 canonical 名。
- 同一组件多版本、多架构、多 scope 分行；同文件多路径共享 hash，用 `;` 汇总路径。
- 软链接按真实目标登记，链接名写入 notes。
- 裸二进制用 `native:{normalized_name}@{sha256_prefix}` 归一；身份不能靠单一类名或符号确定。
- 静态库与动态库即使版本相同，仍是两个装配形态，分别保留 `assembly_state` 和 `scope`。

### 5. 版本范围与漏洞映射

- 先登记组件版本，再映射漏洞版本范围；顺序不能颠倒。
- CVE 标题、厂商名、scanner score 不能替代 `affected_version_assertion`。
- 供应商修订和 backport 版本必须原样登；不能用 upstream fixed 版本直接判 `not_affected`。
- 无 CVE 的漏洞只有 vendor advisory、source doc 或 OSV 给出版本范围才可登记；否则 `inconclusive`。
- EOL、无修复、backport 只作为 notes，不替代适用范围。
- scanner 输出必须作为输入证据对账；身份或版本无法归一时不得写成产品结论。

### 6. Gate 可断言形态

- **Schema**：两张 CSV 表头固定；五层和 native 四面全部有行为或 gap。
- **Evidence**：每行有静态或运行时证据；版本来源可定位；扫描器行可回溯到实际路径。
- **Manual**：所有漏洞 `impact_scope=component`；无产品可利用性、严重性或缺价值结论；未覆盖层进入报告 §7。
