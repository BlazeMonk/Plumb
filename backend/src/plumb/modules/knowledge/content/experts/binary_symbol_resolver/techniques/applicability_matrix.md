---
title: "地址与符号解析技法"
doc_class: "technique"
owner: "binary_symbol_resolver"
must_read: true
source: {kind: "manual", ref: "2026-10-28 address resolution technique review", at: "2026-10-28"}
constraints:
  applies_to:
    - {kind: "expert_id", match: "eq:binary_symbol_resolver"}
    - {kind: "stage", match: "eq:S15"}
    - {kind: "target_ref", match: "prefix:native"}
  prerequisites:
    - "模块身份和至少一个锚点可回溯"
  falsify_by:
    - "锚点不属于当前进程或模块"
    - "文件 hash 或 build 指纹不匹配"
    - "表结构与平台或位数不符"
    - "运行映射中没有目标模块"
  failure_modes:
    - "同名文件当同一模块"
    - "wrapper 符号当最终函数"
    - "延迟绑定或运行时补丁后的指针被当作常量"
    - "历史 offset 代替当前观测"
  evidence_required:
    - "anchor_ref"
    - "module_ref"
    - "table_chain"
    - "resolution_steps"
    - "failure_branch"
validity: {as_of: "2026-10-28", review_by: "2027-04-28", target_range: "当前目标的地址解析"}
---

## 正文

| 技法 | 适用条件 | 推导链 | 常见否证 |
|---|---|---|---|
| 锚点归模块 | 有对象、全局、回调或返回地址 | 定归属 -> 推回映射范围 -> 校验映像头 | 锚点来自 JIT 临时对象或其他进程 |
| ELF 动态链 | ELF 程序头和动态段可读 | 程序头 -> 动态段 -> 符号/hash/重定位 -> GOT/PLT | loader 修改表或目标尚未延迟绑定 |
| PE 表链 | PE 导入、导出或重定位表可读 | directory -> IAT/export -> 重定位 -> 目标 | 托管 loader 重排表或入口动态生成 |
| 运行时表链 | 符号缺失但对象表或函数表可读 | 对象表 -> handler/vtable -> 目标方法 | 表会随请求重建或销毁 |
| 导入表聚类 | GOT/IAT 保存跨库指针 | 聚类 -> 识别依赖库 -> 解析库内目标 | 版本、位数或装载路径不同 |
| 交叉模块验证 | 多个模块存在同名符号 | hash + 表结构 + 映射 + 调用语义 | 同名符号是 wrapper 或 stub |
| 有界观测计划 | 只有地址候选和读/响应差异 | 排序候选 -> 记录预算 -> 规划恢复观测 | timeout、崩溃和无权限不可区分 |

技法可以组合，但每个输出只保留当前 `target_ref` 和 build 可复核的地址。历史 offset 只能提示候选，不能作为证据进入结果。
