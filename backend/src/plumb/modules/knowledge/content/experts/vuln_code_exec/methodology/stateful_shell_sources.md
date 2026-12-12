---
title: "状态化与递归求值命令源"
doc_class: "methodology"
owner: "vuln_code_exec"
must_read: false
source: {kind: "external", ref: "public management-plane, logging, shell, and web-server configuration analyses reviewed 2026-10-28; generalized root-cause patterns only", at: "2026-10-28"}
constraints:
  applies_to:
    - {kind: "expert_class", match: "eq:E"}
    - {kind: "stage", match: "eq:S10"}
    - {kind: "stage", match: "eq:S11"}
    - {kind: "artifact_signal", match: "eq:delayed_parser_map_helper_or_recursive_shell_execution"}
  not_applies:
    - {kind: "artifact_signal", match: "eq:immediate_string_command_without_second_stage"}
  prerequisites:
    - "写侧入口、持久对象、读取解析器、最终命令构造和解释器可定位"
    - "触发条件、调度周期、重启/服务完成钩子或并发顺序可推断"
  stop_conditions:
    - "写侧字段被规范化，或解析值不进入 shell/string command -> 排除证据"
    - "执行端使用不重解析组件的 array/list 调用 -> 排除证据"
    - "等待时间过长且无法记录触发器 -> 候选保留，动态验证交后续专家"
  neighbor_boundary: "vuln_log_leak=日志信息暴露 | vuln_mem_primitive=解析缓冲区缺陷 | dynamic_prober=延迟触发实测 | 本档=第二阶段命令构造与执行"
evidence_required:
  - "source_to_persistence_ref"
  - "persistence_to_parser_ref"
  - "parser_selection_and_normalization_ref"
  - "command_or_expression_builder_ref"
  - "executor_and_execution_identity_ref"
  - "trigger_condition_evidence"
  - "verification_spec"
validity: {as_of: "2026-10-28", review_by: "2027-04-28", target_range: "日志/审计解析、Web 服务器 map 外部程序、配置 DSL、守护脚本、调度器和恢复脚本"}
---

## 正文

### 1. 源分母

把延迟命令源列成一等 sink：

- 登录名、请求字段、Header、审计事件、异常栈或代理转发日志；
- Web 服务器把捕获组、Header、路径或环境值传给外部 map/helper 程序；
- 管理配置、模板、脚本、作业描述符或协议动作名；
- 崩溃报告、健康恢复、服务完成和自动重载脚本；
- 队列/数据库字段被周期任务取回后构造命令。

每条链须写清四段：写入对象、持久表示、读取解析器、最终命令/脚本执行器。缺一段即 `partial`，不得把“字段进入日志”直接当作执行。

### 2. 二阶段语义

分别回答：

1. 写入侧是否保留原始编码、引号、分隔符、换行和多字段结构；
2. 持久对象是否会被转义、截断、合并、重写或由多个进程竞争更新；
3. 解析器用正则、分隔符、位置、JSON、INI、YAML 还是 shell 文本切片提取值；
4. 同一值会不会先用于文件名、路径、模板、查找键，再进入命令字；
5. 命令是立即执行、周期执行还是由状态机/重启钩子执行；
6. 捕获错误后是否继续、重试或回退到字符串拼接。

### 3. 递归 shell 求值

对 shell/脚本层逐项审计：

- 未加引号的变量展开；
- 算术展开和比较表达式中二次求值的变量名；
- 数组下标或间接变量名的求值顺序；
- 命令替换、历史替换或嵌套脚本调用；
- `eval`、模板渲染、配置模板、包装器和终端重进 shell；
- 从 env、文件或参数传入的脚本片段被外层 shell 再解释；
- helper 程序把 URL 捕获组拼接为 argv、临时脚本或 shell 字符串。

不要只找显式命令分隔符；需要证明外层执行身份会重读该值。

### 4. 排除与交付

候选必须提供写入、解析、执行三段代码证据、触发条件和等待标识。执行端 list 形式调用且组件不被重解析，是有效排除证据；“未观察到即时响应”不能排除延迟执行。动态等待与触发由 `dynamic_prober` 设计，最终链组合交 `chain_analyst`。
