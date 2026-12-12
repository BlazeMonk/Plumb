# 运行环境沙箱调查规程判例补充

归属 `methodology/investigation_protocol.md`。默认不读；只在需要核对边界差集、控制清单或类别归属时读取。

## 调查顺序

1. 先确认起点：远程入口、认证范围、目标进程、执行上下文、运行身份和所在容器、VM、namespace、JVM 或 Wasm runtime。
2. 建立控制清单，逐项记录来源和取值：
   - OCI/Kubernetes/compose/LXC 的 privileged、capability、uid/gid、namespace、挂载、设备、seccomp、LSM 和资源限制；
   - AppArmor、SELinux、seccomp 的 profile、模式、执行修饰符、允许能力、网络、信号、文件和系统调用规则；
   - cgroup 可写点、设备控制器、限额和触发机制；
   - 宿主挂载、控制套接字、共享目录、宿主网络、宿主 PID 或 IPC；
   - 虚拟机后门、guest tools、共享文件夹、剪贴板、guest process、直通设备和宿主 VMM 进程。
3. 明确配置生效来源：制品、编排文件、默认配置、include 覆盖目录、启动代码、系统属性和运行态读数。同名键在不同 profile 中取值可能相反，不能只读第一处。
4. 区分产品边界与我方环境边界。实验室为了启动产品添加的特权、宿主挂载或控制套接字不是产品缺陷，但必须记录影响上限。
5. 记录身份和能力三元组：进程内能力、继承能力、边界能力、运行 uid/gid、PID 1 身份、namespace 映射和宿主视角。
6. 对每个可能跨界点形成“边界、缺口、理论路径”三键模型，不输出逐控制的实测绕过轨迹。
7. 写清前提状态：需要容器内 root、本地 shell、guest 会话、宿主网络、特定 capability、可写 cgroup、设备读写或宿主文件访问时，逐项标记。
8. 明确跨界观测点：宿主文件、宿主进程、宿主身份、宿主网络、独立租户或 guest-to-host 事件。只在沙箱内部看到执行结果不构成逃逸证据。

## 判定规则

- 产品设计允许管理员运行代码时，授权执行只是起点；本专家只评估设计声明边界外的越过能力。
- 没有远程可达入口的本地提权路径登记为前提未达，既不否证也不直接产出。
- seccomp 是 allowlist 时“未列”表示拒绝；是 denylist 时“未列”表示允许。不得用同一句结论套两种模式。
- profile 有 deny 行、存在挂载规则、夸称沙箱或存在配置开关，都不代表路径或动作关闭；须按 profile 块、权限位、能力位和调用语义逐项读。
- LXC include 目录、嵌套 profile、Kubernetes securityContext、启动脚本或运行时扩展可能覆盖初始默认值；先确定最终合成结果。
- 单资产 JVM 缺少 SecurityManager、文件白名单或沙箱配置，只能用于该资产加固陈述，不能推广为产品线无沙箱。
- qemu-user、调试容器、chroot 或实验隔离梯度是研究运行环境，不是目标产品边界。

## 零命中与证据

- 报“该制品无 seccomp/LSM/编排边界”时，必须列出搜索范围、制品层级和阳性对照。
- 应用制品中找不到部署层配置属于拿错制品：保留缺口并请求 compose、Kubernetes manifest、OVF、VMX、LXC profile 或运行环境材料。
- 权限位、设备节点和符号链接在提取中容易失真；据此下负结论前必须复核提取路径。
- 运行态 capability、身份和 namespace 读数只有任务环境可用时才可引用，并注明来源。
- 未测试的通用内核路径、LSM 绕过或宿主接管点必须写“未测试”，不得伪装成否证。

## 状态处理

- 部署编排、LSM profile、seccomp 配置或运行态不可读：`blocked`。
- 只有制品而缺部署层：`partial`，登记缺失材料。
- 起点执行已确认但跨界观测点不可定义：`partial`。
- 身份、capability、namespace 或配置取值需运行态验证：`partial`。
- 控制面完整、无缺口、作用域和对照组完整：可返回无发现。

## 交付边界

本专家交付控制清单和边界差集模型。逐控制绕过归 `bypass_tester`，真实跨界验证归动态验证和复核专家，组合利用归 `chain_analyst`，组件平台自身漏洞归供应链研究。
