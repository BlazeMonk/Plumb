# vuln_admin_surface 管理面形态矩阵

归属 `techniques/applicability_matrix.md`。默认不读；只有在已具备源码/接口面/架构证据并需要定位特权面时使用。

## 常见管理/调试面

| 类型 | 常见入口 |
|---|---|
| 管理命令接口 | backup、restore、upgrade、reset、license、service control、config import/export |
| 调试/诊断接口 | debug、dump、diagnostic、health、status、trace、profile、packet capture |
| 运维工具入口 | CLI、agent RPC、内部 gRPC、管理消息队列、设备维护协议 |
| 系统状态面 | 进程控制、日志路径、配置路径、插件导入、固件更新 |
| 维护账号入口 | factory reset、boot/recovery、setup wizard、emergency account、license account |
| 内部 API | `/internal`、`/admin`、`/management`、`/control`、`console`、`maintenance` |

## 候选条件

1. 入口必须指向产品特权操作、系统状态变更、代码执行、文件读写、认证绕过或后续执行。
2. 只有网络暴露或可通过授权入口间接调用的管理面进入静态候选；本地调试仅记录环境约束。
3. 管理面入口不因路径含 admin 就自动成为特权；必须解析路由和调用行为。
4. 每个入口记录 handler 行、参数、身份要求、可变更状态、副作用、持久化位置和调用链。
5. 管理功能与普通 API 的边界必须清晰；同一方法是诊断还是特权由调用效果决定。

## 输出

- 每个候选面一个记录：入口、协议、调用链、特权条件、预期 source、代码行、控制缺口、后续验证建议。
- 不把管理面直接判定为未授权结论，交由动态验证和认证专家。
