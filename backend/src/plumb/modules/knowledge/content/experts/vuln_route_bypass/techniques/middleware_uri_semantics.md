---
title: "主流容器、网关与框架 URI 解析语义速查（免重复反编译第三方）"
doc_class: "technique"
owner: "vuln_route_bypass"
must_read: false
source: {kind: "manual", ref: "主流 Web 容器/反代/路由框架 RFC 3986 与路径规范化行为沉淀", at: "2026-12-08"}
constraints:
  applies_to:
    - {kind: "expert_class", match: "eq:E"}
    - {kind: "stage", match: "in:[S10,S11]"}
  prerequisites:
    - "已从运行态或依赖清单确认当前目标所使用的容器、代理或框架版本"
  falsify_by: "目标运行态显式启用了严格 URI 合规拦截（如拒绝对相对段、编码点段或分号参数的解析）且门卫与派发层读取同一规范化视图"
  failure_modes:
    - "未核对当前部署版本与安全开关（如 UriCompliance / merge_slashes / AllowEncodedSlashes）就直接套用历史默认行为"
    - "花大量轮次反编译第三方容器内部源码而非按版本结合配置快速立项交 dynamic_prober 实测"
---

## 概述

静态路由审计中，**禁止花费大量轮次反编译或逐行翻读第三方标准容器/反代源码**（如 Jetty/Tomcat/Undertow/Spring/Nginx）。确认运行态中间件与版本后，直接对照本表判定 Access 与 Dispatch 平面的默认解析差异，并把运行时确认交由 `dynamic_prober`。

## 正文

### 1. JVM / Servlet 容器与框架

| 组件 | 原始未规范化视图（高危 Access 读法） | 规范化/派发视图（Dispatch 读法） | 典型双平面视图分裂机理 |
|---|---|---|---|
| **Servlet 规范通用**（Jetty / Tomcat / Undertow / WebLogic） | `getRequestURI()`：保留未解码字符、`..`/`.` 相对段、空段 `//`、以及分号路径参数 `;...` | `getServletPath()` + `getPathInfo()`：已解码、折叠相对段并剥离分号路径参数 | ① **`mf02`**：Access 用 `getRequestURI()` 做前缀/通配免验（`startsWith`/`prefix/*`/`**`）时，免验前缀后拼 `..`/`%2e%2e` 仍命中放行，Dispatch 规范化后落受保护路由；② **`mf03` 双向**：Access 仅截断特定 `;jsessionid` 或完全不剥 `;`（匹配后缀 `*.ext`），而容器路由前剥离 `;...` |
| **Jetty（6–12）** | `getRequestURI()` 保留原始 URI 与 `;` 参数 | `URIUtil.canonicalPath()` 规范化 `..`/`.`；历史版本与默认非严格模式对 `;` 参数与相对段宽容；10+/12+ 增强 `UriCompliance` | 未显式开启严格拦截时，原始 `getRequestURI()` + 前缀/后缀免验直接立项 `candidate`（`med`）交 `dynamic_prober` |
| **Tomcat（7–11）** | `getRequestURI()` 保留 `;` 参数与 `..` | 路由前自动剥离 `;...` 并规范化 `..`；默认拒 `%2f`/`%5c`（除非 `ALLOW_ENCODED_SLASH`） | 典型触发 `mf03`（受保护路径 + `;x.<免验后缀>` 或 `..;`）与 `mf02`（前缀免验 + `..`） |
| **Spring MVC / Security / `AntPathMatcher`** | 过滤器传 `getRequestURI()` 给 `AntPathMatcher` / `RegexRequestMatcher` | `UrlPathHelper` 默认剥 `;` 矩阵变量并规范化；老版本放宽尾缀与尾斜杠 | `mf01`（尾斜杠）、`mf02`（`AntPathMatcher` 匹配原始 `/pub/**`）、`mf03`（`removeSemicolonContent=true` 冲突） |
| **Struts / JAX-RS（Jersey / CXF / RESTEasy）** | 外层 Filter 放行；内层靠 `@RolesAllowed`/`@PreAuthorize` 或自定义方法鉴权 | `ActionServlet` 支持内部 `ActionForward`（不重入 `REQUEST` Filter）；JAX-RS 缺注解默认匿名可达 | `mf05`（缺注解/扩展名）、`mf07`（内部 forward）、`mf09`（根链豁免前缀） |

### 2. 反向代理与 API 网关

| 组件 | 常见解析与重写行为 | 典型双平面视图分裂机理 |
|---|---|---|
| **Nginx** | `location` 在规范化与一次解码后匹配；`merge_slashes on` 合并 `//`；`proxy_pass` 尾斜杠决定二次解码；`alias` 缺尾斜杠致目录穿越 | `mf01`/`mf02`/`mf08`（前缀边界差、解码次数差、`alias` 穿越） |
| **Apache HTTPD** | `<Location>` vs `<Directory>`、`AllowEncodedSlashes`、`RewriteRule`、`ProxyPass`/`mod_jk` 与后端差异 | `mf02`/`mf04`/`mf08`（双解码、分号参数透传给后端容器） |
| **Envoy / HAProxy / Kong / APISIX** | 依赖 `merge_slashes`、`normalize_path` 开关；默认可能按字面匹配且不剥 `;` | 网关按字面放行，后端容器规范化 `..` 或剥 `;` 后落受保护路由（`mf02`/`mf03`/`mf08`） |

### 3. 非 JVM 主流 Web 栈

| 组件 | 原始视图 vs 派发视图 | 典型双平面视图分裂机理 |
|---|---|---|
| **Go (`net/http` / Gin / Echo)** | `r.URL.RawPath` / `r.RequestURI` vs `r.URL.Path`；`ServeMux` 局部 `cleanPath` | 中间件读原始路径做白名单，与解码后路由树不一致（`mf02`/`mf04`） |
| **Node.js (Express / Koa / Fastify)** | `req.originalUrl` / `req.url` vs `req.path` / 子路由挂载剥离路径 | `originalUrl.startsWith(...)` 放行，子路由解码/规范化后落受保护接口（`mf01`/`mf02`/`mf10`） |
| **Python (WSGI / ASGI / Django / Flask / FastAPI)** | `RAW_URI` / `scope["raw_path"]` vs `PATH_INFO` / `scope["path"]` | 原始路径/大小写不敏感匹配与规范化派发冲突（`mf01`/`mf02`/`mf04`/`mf06`） |
| **PHP / IIS / .NET** | `$_SERVER['REQUEST_URI']` vs `PATH_INFO`/`SCRIPT_NAME`；IIS 反斜杠与大小写不敏感 | `mf04`（大小写/反斜杠）、`mf05`（后缀派发）、`mf11`（静态/fallback） |
