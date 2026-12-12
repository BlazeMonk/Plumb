---
title: "vuln_http_protocol（HTTP 协议与路由解析专家）书架地图"
struct: true
---

## 概述

本库支撑 **HTTP 协议与路由解析专家**(类 E):静态清点**入站帧与解析栈本体**——解析差四模式 `CL-CL`/`CL-TE`/`TE-CL`/`TE-TE`、URI 与 header 两层取值差、重复参数与同名头取值序、配置层与 parser 层错位,按格×层对×字节差异输出 `out-{session_id}/points/<point_id>/` 六件套与覆盖矩阵，交 `dynamic_prober`。**与 `vuln_route_bypass` 的分界写死在规程篇 §1 并互指**(本档管「两层看到什么不同」,它管「门与路由表错位、绕过可达性」);禁止发请求或重放、禁止下 `confirmed`(纯静态 <= `med`)、禁止判绕过成立、禁止判标准件自身 CVE。出处未用公网。码空间:未自造字母数字码;三轴 `A/B/C` 与八族 ①–⑧ 是档内局部序号,**跨档;禁止裸引**;`W1–W11` 属上游 owner;`findings.kind=vuln-http-protocol`。`annex/` 存原件(禁止`doc_class`、默认不读),基座经 `./common/`,角色档见同目录 `AGENTS.md`。

## 本库正文(3 篇;`facts/` 暂空)

**读序=规程 → 技法 → 踩坑**;穷举登记只在本文件。

1. [methodology/investigation_protocol.md](methodology/investigation_protocol.md) —— 入站解析差静态清点规程与六格覆盖矩阵(`methodology`,`must_read: true`)。分界写死/六格清点面(格子清单活形式)/一条的合格线/覆盖矩阵/停止与标记。gate g1/g2/g3 断言源。
2. [techniques/applicability_matrix.md](techniques/applicability_matrix.md) —— 解析差技法判别表(环境×可控度×层对)(`technique`,`must_read: true`)。三轴值域/六招对六格/gate 可断言分型/档边界(禁止越权清单活形式)/`verification_spec` 四必答(活形式)。gate g4 断言源。
3. [pitfalls/known_misjudgments.md](pitfalls/known_misjudgments.md) —— 解析差误判自查:八族信号与正反对照(`pitfall`,`must_read: true`)。八族+档边界类误判。gate gz 断言源。

## `annex/` 原件(3 册,默认不读)

`investigation_protocol__case_law.md`(14686 B)·`applicability_matrix__source_excerpts.md`(19747 B)·`known_misjudgments__case_law.md`(18110 B)。六段头齐(**置信度四值**);明文凭据只登 `<file:line>`。

## 下一跳

- [common/discipline/reading_protocol.md](common/discipline/reading_protocol.md) —— 读库纪律(rule 类)
- [common/contract/vuln_per_point_audit.md](common/contract/vuln_per_point_audit.md) —— 逐点六件套唯一正源
- `dynamic_prober`(`verification_spec` 承接)·`bypass_tester`(绕过三态)·`vuln_route_bypass`(门与路由表错位侧)
- `vuln_object_injection` —— 重复参数/HPP 的**污染后果**归属;本档只管**解析层取首值还是末值**
- `api_extractor` —— 隐式路由与映射差异面的上游登记方(规程篇 §3 只登指针)
