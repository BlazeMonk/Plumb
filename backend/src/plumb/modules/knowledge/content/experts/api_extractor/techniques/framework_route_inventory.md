---
title: "框架族路由注册机制矩阵"
doc_class: "technique"
owner: "api_extractor"
must_read: true
source: {kind: "manual", ref: "public framework routing conventions reviewed 2026-11-14; evolving taxonomy", at: "2026-11-14"}
annex: []
constraints:
  applies_to:
    - {kind: "expert_class", match: "eq:A"}
    - {kind: "stage", match: "eq:S9"}
  prerequisites:
    - "framework_first_route_discovery.md 已完成框架/运行时识别"
  falsify_by:
    - "framework identity 无法由依赖、imports、配置或字节码证实"
    - "路由定义不是该框架公开注册 mechanism"
    - "没有真实 server bind、gateway mapping 或协议入口证据"
    - "只有 path 字符串或前端调用，无后端注册点"
  failure_modes:
    - "只提取 JAX-RS/Spring/Express 等常见注解并停止"
    - "把框架名或协议名当作接口"
    - "忽略 servlet、DI、OSGi、config、proxy、RPC、message、自定义注册表"
    - "将公开机制清单当成封闭全集，不针对未知机制新增候选行"
evidence_required:
  - "framework_identity_ref"
  - "route_definition_ref"
  - "handler_or_registration_ref"
  - "bind_or_ingress_ref"
validity: {as_of: "2026-11-14", review_by: "2027-02-14", target_range: "公开框架路由注册机制；未知机制按 source/config/code 还原"}
---

## 正文

本表是种子，不是全集。先识别目标实际使用的框架，再按其公开文档和本产品装配材料确认所有注册 mechanism；未覆盖的机制必须生成新的 route-source candidate，不得事后补一个路径了事。

| 框架族 | 路由注册位置 |
|---|---|
| Servlet / HttpHandler | web.xml、`@WebServlet`、`ServletContext.addServlet`、`ServletRegistration.addMapping`、OSGi HttpService/Whiteboard、自定义 servlet registration/factory、Jetty/Tomcat handler、Kestrel/IIS handler |
| JAX-RS / Jakarta REST | `@Path`、Application subclasses/getClasses/getSingletons、providers/filter、web.xml/Jersey/Spring 配置、生成的 client/service facade |
| Spring MVC/WebFlux | `@RequestMapping` / `@GetMapping` 等、`RouterFunction`、`WebMvcConfigurer`、XML bean、actuator/admin、gateway route predicates |
| Java RPC / OSGi / DI | WSDL/JAX-WS service endpoint、RMI、Hessian Burlap/AMF、blueprint/SCR/OSGi bean、自定义 DI bean 注册、启动器 addHandler/addServlet/addService |
| Python | Django URLconf/includes/views, Flask `@app.route`, FastAPI/Starlette decorators + APIRouter, Tornado handlers, aiohttp routes, Pyramid config, ASGI subclasses, admin sites |
| Node / JS | Express/Koa/Fastify router verbs and prefixes, Nest controllers/decorators/router modules, Next/Middleware, Hapi routes, SvelteKit/remix handlers, generated OpenAPI clients |
| Go | `net/http.HandleFunc`, mux/router registrations, Gin/Echo/Fiber/Chi/Swagger annotations, gRPC-gateway, protocol handlers, embedded server tables |
| .NET | MVC/WebAPI/[Route], minimal API Map*, middleware endpoints, controller conventions, WCF contracts, HttpHandler/HttpModule, Kestrel endpoints |
| PHP / Ruby / Perl | Laravel routes/controllers, Symfony routing/YAML, WordPress hooks/admin-ajax, front controller/action map; Rails routes/concerns/mountable engines, Sinatra routes, PSGI/Plack/Mojolicious routes |
| Rust / native / C++ | actix/axum/warp routes, event loop handler map, CGI/FastCGI, custom command/path tables, extension/plugin registration, code-generated bindings |
| API contract / gateway | OpenAPI/Swagger, WSDL/IDL/proto/GraphQL schema, route manifest, API gateway location, proxy rewrite, ingress backend, service mesh route, cloud function mapping |
| WS / RPC / queue | upgrade/subprotocol handlers, GraphQL resolvers, gRPC service registrations, SOAP/XML-RPC/JSON-RPC dispatch, topic/queue/routing key consumers, broker-to-HTTP bridges |
| Custom dispatch | path/action/opcode/command table、feature/page ID、legacy adapter、反射 resolver、script callback、admin console module map、插件生命周期 addRoute/addPage/addCommand |
| Frontend reconciliation | SPA route/action/fetch/table、OpenAPI docs、error pages; 仅作候选，待后端注册点或 gateway 证实 |

### 执行口径

1. 每个框架列出 definition→method/path/action→handler→auth/filter→bind/ingress 图，不复述框架名。
2. 构建期/启动期注册、动态 add 调用、配置启用和插件注入必须按注册点回溯到 handler。
3. Proxy/gateway 改写后，输出外部 route，同时保留内部 back-end route 对应关系。
4. 语言无关注错位：路由可在 XML、JSON、DSL、binary table、annotation、runtime DI 或字符串常量中。
5. 遇未认识机制时保存源/配置位置并扩展 route-source candidate；不因不在本表而停止。
