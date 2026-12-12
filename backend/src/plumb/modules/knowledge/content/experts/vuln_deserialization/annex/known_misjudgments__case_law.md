# vuln_deserialization 常见误判

归属 `pitfalls/known_misjudgments.md`。默认不读。

| 误判 | 修正 |
|---|---|
| lockfile 有 gadget 类就报 RCE | 核对真实加载路径和权限 |
| 只看入口不看 classpath | 证明类在目标环境可用 |
| 所有格式都视作反序列化 | 先解析协议和对象边界 |
| 用通用 payload 当目标证明 | 在目标类集合重建链 |
| allowlist/filter 未作用 | 记录具体 denied class 与过滤点 |
| 忽略 runtime version | gadget 对运行栈和版本敏感 |
| 把 metadata 序列化当反序列化 | 记录实际 API |
| 把反序列化成功直接当 RCE | 还需最终 sink 或可观测效果 |
| 忽略队列或 cache 等间接入口 | 建立完整入口路径 |
| 只复制类名不核对 setter/field 类型 | 链条必须能实例化并流转 |
