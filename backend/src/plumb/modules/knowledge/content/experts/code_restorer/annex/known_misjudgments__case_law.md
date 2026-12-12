# code_restorer 常见误判

归属 `pitfalls/known_misjudgments.md`。默认不读。

| 误判 | 修正 |
|---|---|
| 先选工具再判断语言 | 先识别架构、VM、entropy、header 和 entry point |
| 把裸地址当最终坐标 | 先确认基址、PIC、节地址、加载地址和 ASLR 影响 |
| 把伪代码共现当数据流证明 | 需要参数传递、返回值、调用点或运行时证据 |
| 把长行截断当作未定义 | 检查反编译输出列宽、日志截断和 jump/else 拼接 |
| 把反编译产物当原始源码 | 在报告中如实标记 reconstruction，并保留可选映射或符号证据；专项合同要求映射表时才必须生成 |
| 把多点符号共现当成同一对象 | 比较 module、class、signature、heap base、field offset 和 function pointer |
| 用单个工具成功说明还原正确 | 至少说明关键 edge case 和交叉验证方式 |
| 把压缩失败或解密失败写成无可还原 | 检查归档层、加密层、架构/端序、运行环境和密钥来源 |
| 把资源名或函数字符串当真实符号 | 保留分离的 observation 和 restored name |
| 在输出中只堆 code dump | out-{session_id}/ 必须包含清晰源码树、location 指针、报告和缺口；映射表仅按专项合同生成 |
| 把虚拟机 opcode 当普通控制流 | 先重建 opcode dispatch 和 handler 表 |
| 一次结果修复后续所有问题 | 每次产物组装时重新核对原始制品哈希 |
| 声称“工具可用”，未验证目标环境 | 将 tool availability 记录为待验证项 |
