---
title: "固定容量路径构造器后缀截断审计"
doc_class: "methodology"
owner: "vuln_file_access"
must_read: false
source: {kind: "external", ref: "public appliance and web path traversal analyses reviewed 2026-10-29; generalized root-cause rules only", at: "2026-10-29"}
constraints:
  applies_to:
    - {kind: "expert_class", match: "eq:E"}
    - {kind: "stage", match: "eq:S10"}
    - {kind: "stage", match: "eq:S11"}
  not_applies:
    - {kind: "expert_class", match: "eq:A"}
    - {kind: "expert_class", match: "eq:B"}
  prerequisites:
    - "路径构造或资源读取 sink 可定位，且调用链可读"
    - "构造器容量、前缀、后缀、终止符和消费者语义可从代码、库文档或制品证据恢复"
  stop_conditions:
    - "构造器容量或截断语义不可恢复 -> blocked 并登记 code_restorer 缺口"
    - "最终写入路径需要运行时归一化才能确定 -> partial，交 dynamic_prober 取运行时证据"
    - "无固定容量、无后缀悬置或多层归一完整闭合 -> 登记排除证据"
  neighbor_boundary: "vuln_route_bypass=URI 或重写映射 | vuln_http_protocol=协议归一 | dynamic_prober=行为证据 | review_attack_validator=最终复验 | 本档=固定容量构造器的静态候选与验证设计"
evidence_required:
  - "builder_capacity_ref"
  - "prefix_suffix_and_terminator_ref"
  - "source_segment_to_sink_taint_path"
  - "final_written_path_model"
  - "validation_view_delta_ref"
  - "verification_spec"
validity: {as_of: "2026-10-29", review_by: "2027-04-29", target_range: "任意含固定容量字符串构造器的本地文件系统、资源路径、归档项或配置读取面"}
---

## 正文

### 1. 根因分型

不要把这类问题简化为“找 `../`”。它来自**容量语义与路径校验视图的时间差**：

```text
固定前缀 + 攻击者可控段 + 固定后缀
    -> 带容量上限的构造器
    -> 实际写入终值
```

如果校验只检查源参数、拼好的逻辑字符串或预期的后缀，而最终消费者使用被容量截断后的真实终值，“预期扩展名 / 预期目录 / 预期资源类型”就可能失去保护作用。

### 2. 构造器模型

逐条恢复以下字段：

- 容量、返回值、实际写入上限和 NUL 终止符语义；
- 前缀是否来自配置、代码常量、租户根或归档模板；
- 可控段来自哪一参数层，及其编码、压缩或模板替换次数；
- 固定后缀、路径分隔符与归一化函数在构造器前后哪个阶段执行；
- 输出被哪一层当作真实文件路径、资源名、URI 或配置 key 消费；
- 同一构造器是否还被备份、下载、语言包、模板、导入导出等功能复用。

必须交代**实际终值**，不能把重载语义、配置字符串或伪代码拼接当作终值。

### 3. 审计步骤

1. **定位候选 sink**：读取、包含、模板加载、配置加载、归档展开、下载和日志读取均纳入分母，不因“只是资源文件”排除。
2. **重建终值模型**：计算前缀、可控段、后缀在容量限制下的真实落点，并说明限制单位是字符、字节还是编码后元素。
3. **比对两个视图**：登记校验函数看到的字符串、构造器后再归一化的字符串和最终消费者拿到的字符串。三者不一致时逐层列差。
4. **检查后缀消解**：推导可控段在什么长度附近使后缀部分或完全截断；禁止把“代码中拼了后缀”当作后缀仍生效。
5. **推广路径族**：目录穿越、盘符或根目录、URL scheme、多个分隔符、大小写和 Unicode 归一、归档条目名、外部资源描述符均按构造器语义生成，不复制外部案例特定字面量。
6. **核对校验作用域**：校验是否发生在最终终值、是否设置同容量模型、是否被网关或框架二次变形。若无法静态确定，登记“待运行实例证据”。

### 4. 证伪与误判

- 消费者只使用容量内的字段且后续具备完整边界校验，给行号证伪；
- 构造器拒绝越限或强制保留后缀，登记库、版本和实现行；
- 后缀截断但可控段无法跨越基目录，不升格为敏感读写；
- 纯显示或非敏感临时文件按落点级别降级；
- 归一化发生在构造器前但路径段来自已归一化输入，必须双证，不可默认安全。

### 5. 交付

以逐点六件套交付；`verification_spec` 必须写入口、编码层、预期终值、目标文件类别、良性阴性对照和可观测回读面。采用不同功能或消费层产生相异终值时拆成独立点。
