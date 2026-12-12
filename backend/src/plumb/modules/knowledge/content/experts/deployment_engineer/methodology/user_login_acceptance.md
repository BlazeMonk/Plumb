---
title: "访问与身份验收"
doc_class: "methodology"
owner: "deployment_engineer"
must_read: false
source: {kind: "manual", ref: "protocol-aware deployment access validation", at: "2026-11-06"}
constraints:
  applies_to:
    - {kind: "expert_id", match: "eq:deployment_engineer"}
  prerequisites:
    - "目标产品已有真实入口，或运行态证据证明入口身份模型"
evidence_required: ["access_contract", "access_probe", "client_origin_or_scope", "credential_validation_or_not_required"]
validity: {as_of: "2026-11-05", review_by: "2027-05-01"}
---

## 目的

部署成功不等于“端口开了”。部署只要求按目标产品自身的访问契约完成一次真实访问；账号密码只在产品要求用户身份时交付。SMTP、POP3、IMAP、轻量业务代理、消息转发器或自定义协议服务可能没有用户账号概念，或支持匿名/协议级访问，不能用 HTTP 登录页强制套用。

## 访问契约

先从官方安装文档、配置、协议 banner、服务脚本、首启输出或 TaskPack 确认访问方式：

| 目标形态 | 最小验收 |
|---|---|
| Web/API 应用，需要用户身份 | 用有效凭据完成一次真实登录 |
| Web/API 应用，无登录面 | 请求真实入口并得到确定的产品语义 |
| Token/API key/certificate 应用 | 使用该凭据完成一条真实请求或握手 |
| SMTP/POP3/IMAP 等协议服务 | 按协议完成真实握手或最简单的官方读取/提交操作；仅在产品要求 `AUTH/LOGIN` 时交付并验证对应凭据 |
| 匿名或无身份服务 | 完成一条协议级真实操作，记录 `credential_required=false` |
| 自定义协议服务 | 使用官方客户端、官方示例或最小握手/命令证明服务接受并返回产品语义 |

端口开放、banner 返回、容器 Up 或反代占位页不等于访问验收。不得为了制造账号而直接篡改数据库，除非官方流程要求该操作。`credential_source` 只是记录线索的描述性字段，永不独立承担准出门禁；真实成功访问 + 有效凭据已成立时，部署访问验收即可收口。

### 访问来源判定

`entry_url` 记录实际用于真实访问验收的入口，不要求写成公网地址。授权来源可以是任务执行通道、experiment host、`127.0.0.1`、lab 私网地址或授权隧道。交付中登记 `client_origin_kind` 与 `origin_scope`，使后续专家知道结论来自哪一类来源。

公网地址不可达不是部署失败：当同一产品访问契约已由授权来源验证成功时，将公网探测结果记录为 `public_entry_blocked` 或 `external_initialization_gap` 的 observation/open_item，并继续 ready。只有任务合同明确要求外部客户端来源，且该来源缺失会阻断下一阶段研究，才把它作为独立外部条件；不得默认要求开放公网端口或修改云侧网络策略。

## 凭据获取

仅当产品确实要求身份凭据时，按顺序获取：

1. TaskPack 或实验配置提供的专用凭据。
2. 安装包内文档、README、compose/env、安装器输出、首启向导、初始化脚本或重置配置。
3. 产品原生 CLI、控制台、官方建号/重置机制。
4. 以上不足时检索厂商对应版本公开文档；不得凭记忆假设默认账号。

`username/password` 只是 `username_password` 模式的两种字段；token、API key、证书、密钥、协议身份或匿名访问都可以是合法交付形态。默认凭据只作为部署线索：**若产品存在首次登录强制改密、初始化向导或 EULA 门控，部署验收阶段必须完成该标准初始化并将初始密码改为本轮随机专用测试密码**，确保移交下游研究的活靶机处于已完成首登改密的正常生产稳态（杜绝下游把开箱强制改密瞬态误判为未授权漏洞）。

### 凭据搜索边界

凭据是部署验收信息，不是全局代码研究任务。官方来源不足时，只允许限定搜索：

1. 最多两组关键词族，例如 `admin/reset/default credential` 与该产品的官方初始化字段。
2. 最多两组高概率配置/文档位置，例如安装包文档、首启配置、初始化脚本或 compose/env。
3. 跳过压缩后的前端 bundle、全量代码树、全量二进制 `strings` 和无命中目录的深遍历。

两组来源仍无法确定时，不得继续扩搜。若已取得可用凭据并完成一次真实成功访问，把来源写 `operator_input` 或 `not_recorded`，最多登记为 open item，不改变部署 ready；不得把来源未溯源写成 blocked/partial。若仍没有可用凭据且无法完成真实访问，才登记 `access_validation_failed` 或 `missing_credential`，原因应归于访问失败，而不是 `credential_source`。

## 重定向访问

真实的 Web 入口允许按产品合同返回 `301/302/303/307/308`。这些重定向状态是需要分类的访问证据，不是部署准出结论：

1. 先记录原始 URL、状态码、`Location` 原值、解析目标、是否跟随和最终响应；
2. 再依据产品身份/官方入口事实分类为 `expected_login`、`expected_entry`、`expected_sso`、`setup_required`、`error_destination`、`invalid_target` 或 `unknown`；
3. 未登录请求跳到真实登录页属于 `expected_login`：它不是部署失败，也不是认证成功，只有身份后续闭环后才可 passed；
4. 跳到首启安装向导属于初始化未完成；跳到错误页或无效目标按具体配置/访问问题处理，不能直接写成产品未启动；
5. `access_validation` 中出现重定向时必须记录 `redirect` 分类对象，具体见 `experts/deployment_engineer/methodology/redirect_acceptance`。

## 最小验收

执行一次真实访问或身份验证并取得明确成功证据。Web 例子是登录返回 `200`、会话 token/cookie 被接受或客户端进入已登录视图；协议服务例子是握手成功、合法认证成功或官方最小命令得到产品语义响应。

成功证据一经取得，这就是本轮验收终点。禁止在该成功结果之外继续追溯同一凭据的生成、加密或解密过程；CFR、javap、配置类反编译和数据库字段推导只应服务于尚未成功的访问排障，不能在成功登录后作为“更彻底”的证明。若仍希望追问凭据来源，只能将其登记为 open item 交给战略情报、代码提取或验证专家，而 deployment_engineer 必须先按当前成功访问提交 `deployment_result.json`。`credential_source` 不作为部署准出的硬性证据条件。

不要求第二次登录、错误密码对照、完整功能矩阵、多协议全端口巡检或页面截图。错误密码或同一协议的第二个命令只在验收证据可疑或协议语义不足时作为排障动作。

## 交付

登录或协议验证回执只用于执行过程。最终唯一交付文件仍是 `deployment_result.json`，且只包含固定 8 个结论字段：

```json
{
  "server_address": "http://<authorized-target>/",
  "username": "<test-account>",
  "password": "<test-password>",
  "has_installation_flow": true,
  "installation_completed": true,
  "login_verified": true,
  "login_page_is_install_state": false,
  "pages_after_login_accessible": true
}
```

不得把访问回执、重定向分类、凭据来源、license 状态、origin、协议细节、日志或页面截图写入交付结果。Lead 只使用 `server_address` 与 `username/password` 完成一次真实登录，并检查登录后页面不是安装/setup 态、相关页面可访问。
