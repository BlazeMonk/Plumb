---
title: "vuln_server_injection（服务端其他注入专家）书架地图"
struct: true
---

## 概述

本库支撑 **服务端其他注入专家**(类 E,兜底类):规程篇 §1 先写**定档判据**——模板注入(SSTI)、LDAP/XPath 等查询类注入、配置格式注入、日志/邮件/文件名等非 SQL·非命令·非反序列化·非 XML 的解析面。**归邻档**:SQL/NoSQL → `vuln_sqli`;命令/代码执行与 SSTI→RCE 入口类型 → `vuln_code_exec`(双类申报、禁止自裁);反序列化/XXE → `vuln_deserialization`/`vuln_xxe_xml`;CRLF 双端解析差与走私 → `vuln_http_protocol`;开放重定向 → `vuln_authz_*`。按注入族×charset×消费面输出 `out-{session_id}/points/<point_id>/` 六件套。禁止发请求或重放、禁止下 `confirmed`(静态 <= `med`)。**码空间:未自造字母数字码**;①–⑧ 是档内局部族序,跨档;禁止裸引;母本 config 码引用一律带出处限定。`findings.kind=vuln-server-injection`;`source.kind`=`external`(D20:OWASP/Invicti/PortSwigger,2026-10-18,置信中)。`annex/` 存原件(禁止`doc_class`、默认不读),基座经 `./common/`,角色档见同目录 `AGENTS.md`。

## 本库正文(4 篇;`facts/` 暂空)

**读序=规程 → 数据库客户端专项 → 技法 → 踩坑**;穷举登记只在本文件。

1. [methodology/investigation_protocol.md](methodology/investigation_protocol.md) —— 服务端其他注入:定档、清点、覆盖矩阵与字符集分析规程(`methodology`,`must_read: true`)。§1 定档判据、§2 清点规程、§3 覆盖矩阵(g3,E 类专属义务)、§4 注入字符集分析(g1)、§6 `verification_spec`(g4)、§7 status·停止·双类。gate g1/g2/g4 断言源。
2. [techniques/applicability_matrix.md](techniques/applicability_matrix.md) —— 服务端其他注入技法矩阵(八族 × 可控度 × 消费面)(`technique`,`must_read: true`)。§1 三轴值域+各族字符集、§2 判别表八招、§3 覆盖矩阵投影+`check_kind` 分型、§4 档边界(禁止越权)。gate g3 断言源。
3. [methodology/database_client_option_injection.md](methodology/database_client_option_injection.md) —— 数据库客户端、连接元数据、配置语法和备份/恢复两阶段流转(`methodology`,`must_read: true`)。gate g6 断言源。
4. [pitfalls/known_misjudgments.md](pitfalls/known_misjudgments.md) —— 服务端其他注入误判自查:九族信号与正反对照(`pitfall`,`must_read: true`)。§1 八族误判(禁止误判 → 判例)、§2 档边界类误判(越权=交付无效)。gate gz 断言源。

## `annex/` 原件(2 册,默认不读)

`applicability_matrix__payload_forms.md`(14819 B)·`investigation_protocol__case_law.md`(26580 B)。六段头齐(**置信度四值**);明文凭据只登 `<file:line>`。

## 下一跳

- [common/discipline/reading_protocol.md](common/discipline/reading_protocol.md) —— 读库纪律(rule 类)
- [common/contract/vuln_per_point_audit.md](common/contract/vuln_per_point_audit.md) —— 逐点六件套唯一正源
- `vuln_code_exec`(SSTI/JNDI→RCE 归属)·`vuln_sqli`(三处交界)·`vuln_http_protocol`(CRLF 双端解析差)
- `dynamic_prober`(`verification_spec` 承接)·`review_attack_validator`(`confirmed` 唯一通路)
