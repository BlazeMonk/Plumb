---
title: "跨漏洞族高危原语与未授权 RCE 跳板判别矩阵"
doc_class: "technique"
owner: "free_auditor"
must_read: true
source: {kind: "manual", ref: "Sprint 2 cross-family RCE and auth-bypass primitives", at: "2026-12-02"}
constraints:
  applies_to:
    - {kind: "expert_class", match: "eq:E"}
    - {kind: "stage", match: "eq:S10"}
    - {kind: "stage", match: "eq:S11"}
  prerequisites:
    - "物化只读源码树与运行态配置可读"
  falsify_by: "入口受严格强鉴权保护且无任何未授权绕过/凭据跳板、参数经白名单或强类型绑定截断、或死代码未挂载到运行进程时，排除候选。"
  failure_modes:
    - "只扫单一 Sink 关键字而忽略产品自定义插件/脚本/备份恢复执行面"
    - "未核对反向代理或全局 Filter 实际生效顺序即断言未授权可达"
---

## 概述

聚焦最易通往 `unauth_rce` 的六类高价值攻击面，指导 Python 批探脚本设计、精读核验要点与动态验证交接。

## 下一跳

- [自由深度审计规程](../methodology/investigation_protocol.md)
- [自由审计常见误判](../pitfalls/known_misjudgments.md)

## 正文

### 1. 六大高优先级狩猎方向

| 狩猎方向 | 批探信号 | 精读核验重点 | 通往 `unauth_rce` 跳板价值 |
|---|---|---|---|
| **鉴权过滤器与网关错配** | `excludePathPatterns`、`permitAll`、原始 `getRequestURI`、反代前缀转发规则 | 比较网关/Filter 鉴权面与框架路由分发面的路径归一化差异（`;`、`..`、大小写、后缀） | 将后台 RCE 直接降维为未授权 RCE |
| **安装/初始化/维护残留面** | `setup`、`install`、`wizard`、`diagnostic`、`backup/restore`、`import`、`upgrade` | 检查安装完成后锁文件/状态位是否真正阻断请求，或是否存在重入/测试连接端点 | 往往天然免鉴权且自带命令/配置写入能力 |
| **命令、脚本与模板执行** | `ProcessBuilder`、`exec`、` subprocess`、`GroovyShell`、`SpEL`、`OGNL`、`SSTI`、自定义调度器 | 确认外部参数如何流入命令参数或表达式上下文，核查沙箱或转义是否可绕过 | 一跳直接获得服务端代码执行 |
| **反序列化与动态对象派发** | `ObjectInputStream`、`XMLDecoder`、`Fastjson/Jackson` 多态、`pickle`、`yaml.load`、反射调用 | 核对类白名单/`resolveClass`、协议入口可达性及运行环境依赖库中的可用 Gadget | 无需复杂业务状态即可直接 RCE |
| **任意文件写入 / 归档解压穿越** | `ZipInputStream`、`tarfile.extractall`、`MultipartFile.transferTo`、配置模板落盘 | 核查目标目录是否可执行脚本/JSP/PHP、覆盖定时任务/配置或写入插件热加载目录 | 文件写转持久化代码执行 |
| **凭据泄露 / SQL 注入 / SSRF 跳板** | 硬编码签名密钥、JWT 弱密钥、未授权 SQL 注入读表、访问内部管理口 SSRF | 验证能否直接伪造管理员会话 Token、读取管理员哈希/API Key 或打穿回环管理接口 | 解锁全部认证后高危攻击面 |

### 2. 批探脚本编写准则

- **一次遍历多维采集**：单个 Python 脚本遍历物化目录树时，同时提取路由映射注解/注册表、Filter 排除表与高危 Sink 命中行，避免反复全树 I/O。
- **跳过无关噪声目录**：默认跳过前端静态构建产物（`node_modules`、压缩静态资源）、测试桩（`test/`、`tests/`）与标准运行时库，专注产品业务代码与自定义中间件。
