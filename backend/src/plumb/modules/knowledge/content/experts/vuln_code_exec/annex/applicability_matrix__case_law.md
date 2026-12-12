# vuln_code_exec 代码执行形态矩阵

归属 `techniques/applicability_matrix.md`。默认不读；只有在需要定位解释器、模板或命令族 sink 时使用。本附录不保存可直接发送的利用 payload。

## 主要形态

| 形态 | 常见位置 |
|---|---|
| Shell 命令注入 | subprocess、system、exec、ProcessBuilder、Runtime.exec、os.system |
| 脚本 eval | eval、exec、Function、动态解释器、脚本引擎 |
| 模板注入 | FreeMarker、Velocity、Thymeleaf、Jinja、Twig、模板字符串 |
| 表达式或规则引擎 | SpEL、OGNL、MVEL、JEXL、自定义表达式、规则引擎 |
| 插件或批处理 | 宏、批处理、数据转换、自定义动作、维护脚本 |
| Native 互操作 | JNI、JNA、P/Invoke、CGO、FFI、COM、进程归调用 |
| 定时任务脚本 | scheduler、队列任务、备份动作、上报脚本 |
| 外部命令配置 | 备份工具路径、杀毒扫描命令、压缩工具、网关脚本 |

## 必查条件

1. 输入、配置或存储数据可控，并真实到达执行点。
2. 解释器类型必须映射到目标实现和运行栈语义。
3. 检查源码中的过滤器、编码、拼接、quote、空格、参数列表、白名单和沙箱。
4. 区分“合法提供脚本功能”和“未授权用户可将脚本送入引擎”；后者的权限边界是关键。
5. 记录执行运行身份、模块加载路径、沙箱限制、禁用函数、签名校验和默认配置。
6. 验证方案必须包含外显 marker、进程证据或服务端输出，不使用模板错误页作执行证据。

## 输出

每个候选记录：控制参数、解释器实例、过滤器或清洗点、sink 行、调用链、后续验证原语和运行前置。本专家只输出静态候选，真实执行结果由动态验证、绕过和链路专家完成。
