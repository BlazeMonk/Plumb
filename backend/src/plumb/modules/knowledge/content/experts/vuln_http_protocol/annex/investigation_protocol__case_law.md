# HTTP 协议调查规程判例补充

归属 `methodology/investigation_protocol.md`。默认不读；只在需要核对层边界、请求流转或走私前提时读取。

## 层边界

- 自研 request-target、request-line、header 或 framing 解析逻辑归本专家。
- Apache、nginx、lighttpd 等标准服务的配置指令组合归配置与安全加固相关专家。
- 业务参数中的文件路径穿越归 `vuln_file_access`；request-target 本身的解析差异归本专家。
- SAML、JWT、OAuth 等认证协议断言问题归 `auth_auditor`；认证门与 handler 使用不同 URI 串造成的绕过面归本专家。
- 组件自身历史 CVE 归 `sca_analyst`；组合链构造归 `chain_analyst`。

## 清点对象

先画请求流转图，标注每一层读取的字段、归一化时机、身份来源和报文 framing 规则：

- request-target、URI、路径、query、fragment、authority。
- Host、Forwarded、X-Forwarded-Host、X-Forwarded-For、X-Real-IP。
- Content-Length、Transfer-Encoding、同名 header 的取值顺序、MIME boundary。
- 后端选择逻辑、身份传递 header、身份过滤清单、代理黑名单。
- HTTP/2 伪字段、h2c、HTTP/1.1 兼容转换、TLS 层 SNI 与 HTTP Host 的关系。

对每个差异点都要回答三个问题：哪一层使用原始串，哪一层使用解码后或归一化后的串，哪一层决定最终路由或授权。

## 请求走私前提

Content-Length 与 Transfer-Encoding 的歧义、重复长度头、非标准 Transfer-Encoding 和 MIME boundary 都只是诊断方向。成立前提是：

1. 连接可复用，通常为 HTTP/1.1 keep-alive 或等效流水线。
2. 前端和后端对请求边界或分段长度的取值点不同。
3. 一侧会接受另一侧未消费的字节。
4. 两侧取值顺序或解析库可以落到具体代码、配置或可复现运行证据。

缺少任一前提时，只能登记为不适用或待验证，不得把常见模式表写成已证结论。

## 调查纪律

- 自研解析库只凭体积、名称或相似功能只能给预警；必须有 request-line 拆分、header 取值、长度解析等函数行才能立项。
- 变体测试要先确定层归属。某个编码串跳过认证门但资源路由也使用相同串时，结果是“绕过与路由互斥”，不是结论候选。
- 状态码不可单独作为门归属。记录 body 指纹、来源组件、长度、Content-Type 和错误结构，区分许可门、应用路由、代理阻断或框架渲染。
- 对比前后端实现不是对比产品名称，而是对比对同一 header、同一 URI 和同一 body 的具体取值点。
