---
title: "二进制补丁差分方法"
doc_class: "methodology"
owner: "code_restorer"
must_read: false
source: {kind: "manual", ref: "operator 2026-10-28 protocol ownership review", at: "2026-10-28"}
constraints:
  applies_to:
    - {kind: "expert_class", match: "eq:E"}
    - {kind: "artifact_type", match: "eq:binary"}
    - {kind: "stage", match: "eq:S4"}
    - {kind: "stage", match: "eq:S10"}
  not_applies:
    - {kind: "artifact_type", match: "eq:source_only"}
  prerequisites:
    - "前后版本/热修复制品可校验，均带 SHA-256、版本与构建身份"
    - "至少一侧已完成还原、符号或伪代码输出"
  stop_conditions:
    - "仅一个版本可读 -> 登记两版本缺口，禁止用单版本猜测修复"
    - "版本或构建差异不可归因 -> 只留差异清单，不下安全结论"
    - "执行、补丁目标或修复认证 -> 交 runner/kernel"
  neighbor_boundary: "vuln_protocol_auth/vuln_crypto_misuse=安全语义 | sca_analyst=版本与组件 | code_restorer=制品配对、函数/调用点差分与还原组织 | kernel/runner=工具执行"
evidence_required:
  - "artifact_pair_hashes"
  - "build_identity_and_version"
  - "function_signature_delta"
  - "call_site_delta"
  - "branch_or_state_delta"
  - "residual_limitations"
---

## 正文

### 1. 前置配对

先建立可比对闭包，不得拿升级包目录中的任意相似文件直接比较：

1. 两版本制品路径、大小、哈希、产品名、版本、构建号和来源；
2. 相同平台、指令集、优化选项、符号可用性和包装层尽量一致；
3. 标注哪些差异可能来自编译器、构建时间、重基地址、打包或版本整理；
4. 无法成对时在 `analysis_report.md` 的 `open_items` 中登记 `patch_pair_missing`，不阻断其他还原交付；若专项任务已有 residual 差分文件，可引用该文件作为证据。

### 2. 差分顺序

1. 先比较文件、节表、导入导出、字符串、符号和函数表，确定候选模块。
2. 再比较函数签名，优先关注参数增删、返回值类型变化和空参/布尔参数删除；
3. 检查调用点是否仍把外部状态、协商值、默认值或布尔开关传给安全相关函数；
4. 对比分支结构，特别是新增的策略读取、默认值校验、状态初始化、错误终止和重复调用；
5. 对比状态结构偏移、对象字段、session 对象和跨阶段状态是否被新增初始化或校验；
6. 对比安全函数与业务文案/协议处理函数的调用关系，标注函数语义来源和推断置信度。
7. 对可能是外联库、压缩数据或高噪声段的文件，登记为不可比，不用字符串差异下结论。

### 3. 差异输出

差分结果必须以精短 open_item 或专用 bounded 差分文件保存；可回调的函数差异只在需要时写入 symbols/mapping 类可选证据。每条差异至少包含：

```text
old_artifact_ref, new_artifact_ref,
function_or_module, delta_type, old_evidence, new_evidence,
call_path_delta, state_delta, residual_limitation
```

不做补丁绕过结论，不打漏洞或 CVE 标签；只给语义线索供后续专家消费。
