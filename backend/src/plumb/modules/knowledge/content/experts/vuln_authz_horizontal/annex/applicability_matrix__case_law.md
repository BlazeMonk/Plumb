# vuln_authz_horizontal 越权面矩阵

归属 `techniques/applicability_matrix.md`。默认不读；只有在需要定位对象归属或资源访问条件时使用。

## 水平越权场景

| 场景 | 判定重点 |
|---|---|
| 对象 ID 替换 | 是否校验 tenant、user、organization 或 owner 归属 |
| 资源读取 | record owner、creator、tenant、scope、ACL、deleted 状态 |
| 更新或删除 | 是否对原始记录重新校验归属 |
| 文件路径 | 用户目录、文件 token、内部路径和路径映射 |
| API key 或 session | 是否绑定用户上下文或目标对象 |
| 列表接口 | 是否泄漏不该返回给该用户的记录 |
| 查询参数覆盖 | user_id、tenant_id、org_id 是否被服务端身份重新绑定 |

## 触发条件

1. 用户输入决定资源 ID，服务端在认证后未重新校验访问权限。
2. 同一接口服务多个 tenant、user 或 organization。
3. 更新或删除前只做存在性检查，不做 owner 归属检查。
4. 多表记录之间的归属或 ACL 没有一起校验。
5. 前端隐藏、按钮权限或客户端筛选不能作为权限控制。

## 输出

每个条目固定记录：接口、资源操作、两个对照身份、缺失授权条件、源码证据、状态差异和动态验证建议。
