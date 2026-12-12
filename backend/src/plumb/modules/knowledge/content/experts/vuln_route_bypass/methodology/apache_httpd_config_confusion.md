---
title: "Apache HTTP 配置语义混淆与组合链"
doc_class: "methodology"
owner: "vuln_route_bypass"
must_read: false
source: {kind: "external", ref: "Apache mod_rewrite、DocumentRoot、Handler 与 Proxy confusion cases; CVE-2024-38472/38473/38474/38475/38476/38477/39573; SonicWall-SMA-style composition", at: "2026-10-27"}
constraints:
  applies_to:
    - {kind: "expert_class", match: "eq:E"}
    - {kind: "stage", match: "eq:S10"}
    - {kind: "stage", match: "eq:S11"}
    - {kind: "service_stack", match: "eq:apache_httpd_with_rewrite_alias_or_proxy"}
  not_applies:
    - {kind: "service_stack", match: "eq:apache_httpd_without_effective_config"}
    - {kind: "service_stack", match: "eq:nginx_only"}
    - {kind: "service_stack", match: "eq:lighttpd_only"}
  prerequisites:
    - "运行时或制品证明 Apache HTTPD 为前置、别名或反代层"
    - "生效配置面、模块清单与后端派发目标可还原"
  stop_conditions:
    - "运行时生效配置缺失 -> NEED_EXTRACTION"
    - "规则、模块或作用域未启用 -> 0 面"
    - "仅未修改 Apache 上游 CVE 且无产品自定义组合 -> intel_scout/sca_analyst"
    - "实际落点为文件读写或包含语义 -> vuln_file_access"
    - "实际争议是请求帧或 URI 归一化本体 -> vuln_http_protocol"
  neighbor_boundary: "vuln_route_bypass=门视图与派发视图错配 | vuln_file_access=文件与别名落点 | vuln_http_protocol=请求帧语义 | auth_auditor=登录与权限层 | vuln_ssrf=出站能力 | dynamic_prober=真实请求 | 本档不自判 confirmed"
evidence_required:
  - "apache runtime context"
  - "module inventory"
  - "effective directive tree"
  - "gate view"
  - "rewritten backend or handler view"
  - "version and patch-state evidence"
validity: {as_of: "2026-10-27", review_by: "2027-04-27", target_range: "使用 Apache httpd、mod_rewrite、mod_alias、mod_proxy 或 .htaccess 形成前置映射层的目标产品"}
---

## 概述

本专项把 Apache 配置层还原为门视图与派发视图的可审计语义差；SonicWall-SMA 式组合不是复现上游 CVE，而是证明产品配置将多个看似无害的前置原语组合成新的路由/权限异常。

## 正文

`[K]` = kernel/wrapper。`[本]` = 本档。

### 1. 触发证据

| 面 | 必查 |
|---|---|
| 服务 | `httpd` / `apache2` 进程、监听端口与版本 |
| 配置 | `httpd.conf`、`apache2.conf`、`conf.d`、`sites-enabled`、`mods-enabled`、运行时 vhost、`.htaccess` |
| 干预 | `mod_rewrite`、`mod_alias`、`mod_proxy`、`mod_authz` 的加载状态与生效目录 |
| 规则 | `DocumentRoot`、`Alias`、`ScriptAlias`、`ProxyPass`、`RewriteCond`、`RewriteRule`、`RewriteMap`、`Options FollowSymLinks`、`AllowOverride` |
| 门 | `<Directory>`、`<Files>`、`<Location>`、`Require`、应用层边界或认证 handler |

若只有安装包默认文件而无运行态证据，登记 `NEED_EXTRACTION`。

### 2. 节点建模

1. 将每个入口建一行：外部请求视图 → Apache 门视图 → Rewrite/Alias/Proxy 产物 → 最终文件路径、handler 或上游目标。
2. `RewriteRule` 必须记录 pattern、substitution、flags、作业顺序、条件与作用域。
3. `DocumentRoot`、`Alias`、`ProxyPass` 必须还原为运行实例上的真实路径与目标。
4. `Options`、`AllowOverride`、软链和目录继承必须与规则同格记录。
5. 未命中时写清“未加载、未启用、作用域……”的证据，不得只写“未发现”。

### 3. 必答五问

1. 这是否由产品自带配置、自研模块或 wrapper 造成？
2. 认证门读的是原始路径、规范化路径、文件名还是 URL？
3. Rewrite/Alias/Proxy 产物被哪个组件消费为路径、handler 还是代理目标？
4. 是否有 `Options`、`AllowOverride`、软链、可写/可读目录或重叠 handler 聚合了影响？
5. 该差异是否能推至**路由丢失、认证丢失、文件越界、SSRF 或替代 handler**？

历史 CVE 只作为模式先例；必须同时保留产品版本、配置路径与作用域证据。

### 4. 语义混淆

| 视图差 | 核心问题 |
|---|---|
| 文件路径视图 vs URL 视图 | 门匹配一个目标，Rewrite 或后端派发到另一目标 |
| DocumentRoot vs 非前缀路径 | 会使资源落入 docroot 之外或导入敏感目录 |
| 文件名 vs content-type / handler | 替代 handler 或脚本路径是否可被触发 |
| 本地路径 vs 代理目标 | 是否可命中非预期内网或本地入口 |
| 目录/配置漂移 | `.htaccess`、`Alias`、`Options`、`FollowSymLinks` 是否让原始门失效 |

### 5. 审计流程

1. 收集运行实例的 Apache 版本、模块清单、服务根和用户身份。
2. 还原 include 树与实际生效规则，不把未加载模块当入口。
3. 按入口展开“门视图”与“派发视图”两张表。
4. 记录规则替换前后路径、handler、代理地址和权限视图的变化。
5. 对每个差异点给出本地可复核的差异源，禁止以“版本有 CVE”推出“本产品存在”。
6. 将纯文件/包含语义点转 `vuln_file_access`，代理出站点转 `vuln_ssrf`，帧语义本体转 `vuln_http_protocol`；认证流程转 `auth_auditor`。
7. 每个候选写按照 `vuln_route_bypass` 逐点合同，不做 confirmed 结论。
8. `work-{session_id}/` 放过程配置矩阵；`out-{session_id}/points/<point_id>/` 只保留最终候选与验证说明。

### 6. 收口判据

1. Apache 触发条件已查；未命中需要给出“配置面未存在 / 模块未加载 / 规则未启用 / 无后端组合”四种证据之一。
2. 每个候选都能从具体规则行追到门视图与派发视图。
3. 版本、补丁状态、模块作用域、配置路径、原始请求、派发产物有双侧证据。
4. 若仅是 Apache 上游 CVE 而无产品自定义配置组合或版本暴露，则转 `intel_scout` / `sca_analyst`，不计为产品漏洞。
5. 未知配置规则或新变量可继续检索公开文档；特征明确后必须落回本表。
