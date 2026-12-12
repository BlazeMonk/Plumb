---
title: "vuln_deserialization（反序列化专家）书架地图"
struct: true
---

## 概述

本库支撑 **反序列化专家**(类 E,探索者)的工作。四类知识文档按 `doc_class` 分(`annex/` **禁止`doc_class`**,只存原件):`methodology/` 调查规程、`techniques/` 技法族、`pitfalls/` 误判负样本、`facts/` 客观情报、`annex/` 原件(默认不读)。基座纪律经 `./common/` 可达。角色档(你是谁、可用工具、准出门禁)见同目录 `AGENTS.md`。

每个入口×载体×触发面×触发形态独立输出 `out-{session_id}/points/<point_id>/` 六件套。**已落地 7 篇正文**(核心三篇 + 契约生成代理、响应 getter 往返、原生内存移交、XML 对象图重构四个专项,全部 `must_read: true`),`annex/` 3 册原件(默认不读),`facts/` 暂无种子文档。**读序**:规程 → 契约生成代理专项 → 响应 getter 往返专项 → 原生内存移交专项 → 技法 → 踩坑。
注意: 技法篇与踩坑篇 `source.kind` 为 `"external"`(两条公网判例:rapid7 的 Tomcat CVE-2025-24813、devco.re 的 PHP 序列化链),正文逐条标了检索日与置信度,禁止当 primary fact 用。

## 下一跳

- [common/discipline/reading_protocol.md](common/discipline/reading_protocol.md) —— 开工第一件事:怎么读知识库(rule 类,必读)
- [common/contract/vuln_per_point_audit.md](common/contract/vuln_per_point_audit.md) —— 逐点六件套唯一正源
- [methodology/investigation_protocol.md](methodology/investigation_protocol.md) —— 要清点本类 sink:24 格矩阵的分母、依赖树三源、登记行式、0 命中怎么办、何时该停
- [methodology/schema_generated_proxy.md](methodology/schema_generated_proxy.md) —— 要审计远端契约导入、生成代理、动态类型、传输绑定与次级本地/远端副作用；gate g6 断言源
- [methodology/getter_roundtrip_side_effects.md](methodology/getter_roundtrip_side_effects.md) —— 要审计响应编组触发 getter/custom serializer/lazy load，并把数据源、文件、远程资源转成次级材料；gate g7 断言源
- [methodology/xml_object_reconstruction.md](methodology/xml_object_reconstruction.md) —— 要审计 XMLDecoder 或 XML 描述的对象图、目标内类型解析、构造器和延迟触发，把 file 写入后交给启动器或恢复器消费的场景登记为反序列化候选；gate g9 断言源
- [techniques/applicability_matrix.md](techniques/applicability_matrix.md) —— 要选招:按触发面(B1–B4)与闸门态选反序列化判定手法,以及怎么证明某招在此目标不适用
- [methodology/native_memory_handoff.md](methodology/native_memory_handoff.md) —— 命中递归解析、共享状态表、回调扩容或旧引用消费时，登记 native_memory_candidate 并移交 vuln_mem_primitive；gate g8 断言源。
- [pitfalls/known_misjudgments.md](pitfalls/known_misjudgments.md) —— 交付前自查:复现前自加依赖导致的假阳性、名义校验当闸门、gadget 在包内但全量 401 时如何区分认证前置与真实反序列化链

- `vuln_mem_primitive` —— 承接 `native_memory_candidate`
- `dynamic_prober` —— 承接逐点 `verification_spec`
- `heap_layout_planner` / `binary_symbol_resolver` / `runtime_object_forger` / `binary_exploit_architect` —— 原生利用分体计划与蓝图
