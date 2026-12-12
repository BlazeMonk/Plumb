# vuln_authz_horizontal 常见误判

归属 `pitfalls/known_misjudgments.md`。默认不读。

| 误判 | 修正 |
|---|---|
| 有登录就默认有归属检查 | 认证不等于授权 |
| 用同一账号访问自己的记录做对照 | 必须使用两个独立身份 |
| 只证明能拿到记录 ID | 需要证明跨用户访问真实资源 |
| 用前端隐藏按钮或 UI 限制当权限 | 必须核对服务端控制路径 |
| 忽略 tenant 或 organization 范围 | 核对资源归属和查询条件 |
| 把明确设置的全局共享判定为越权 | 先记录共享规则 |
| 只验证 GET 未验证 update/delete | 每类操作独立测试 |
| 数据库可见但服务不可访问 | 核对 where 条件和权限路径 |
| 缺少 enterprise schema 仍硬造跨租户结论 | 先请求架构或提取专家补证 |
| 忽略 group share 规则 | 列出规则作用域 |
