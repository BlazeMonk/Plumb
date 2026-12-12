# vuln_authz_horizontal 调查规程补充

归属 `methodology/investigation_protocol.md`。默认不读。

## 检查流程

1. 从接口清单收集携带 object_id、user_id、file、record 的读取、更新和删除接口。
2. 建立资源归属模型：creator、owner、tenant、organization、department、role、关系表和 ACL。
3. 追踪 resource query、mapper、repository，确认 where 条件是否绑定资源所有者。
4. 追踪 update/delete 的前置读取、授权判断和最终数据变更路径。
5. 核对服务端身份来源：token claims、session 缓存、受信 header 或 request override。
6. 水平越权必须使用同一认证身份，访问另一身份拥有的资源；不能用匿名或登录失败混淆。
7. 记录特殊状态：global admin、group share、public file、tenant default、软删除和共享规则。
8. 缺少 schema、ownership 或身份映射时，先移交给提取或架构专家。
9. 无运行数据无法构造两个身份时，验证脚本仍需保留双身份设计，标记待运行实例证据。

## 证据

- 记录两个身份、两个对象、同一请求前后状态。
- 源码证据必须绑定控制路径、查询条件和状态变更。
- 响应码不是授权结论；必须证明返回敏感数据或发生越权状态转换。
