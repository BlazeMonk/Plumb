# 运行环境沙箱适用矩阵判例补充

归属 `techniques/applicability_matrix.md`。默认不读；只在容器、LXC、内核接口、虚拟化或授权运行代码的隔离层不清时读取。

## 适用面

| 面向 | 判定重点 |
|---|---|
| 特权与 capability | `privileged`、提权开关、add/drop 集合、危险能力位、运行身份和进程身份差异 |
| 控制面与控制套接字 | Docker/containerd/Podman socket、编排 API、派生容器逻辑、由代理转发的控制面 |
| 挂载与设备 | hostPath、bind mount、procfs、sysfs、cgroupfs、设备节点、只读属性、软链接和宿主共享目录 |
| 命名空间与 uid 映射 | PID、IPC、网络、UTS、user namespace、uid/gid 映射、宿主与容器内部身份是否等同 |
| LSM 与系统调用 | AppArmor、SELinux、seccomp allowlist/denylist、no-new-privileges、capability 限制和模块加载规则 |
| cgroup 控制面 | cgroup 可写点、release/notify 机制、限额能力、创建新 cgroup 所需权限 |
| 进程间共享 | 宿主 PID、宿主 IPC、共享内存、共享命名空间、通信 socket 和桥接进程 |
| 虚拟化与 guest tools | hypervisor 后门、共享文件夹、剪贴板、制导文件系统、guest process、设备直通、仿真设备、宿主 VMM 进程 |

## 先决条件

本专家只评估“产品自带隔离层是否可被目标内代码突破”。候选必须先具备：

1. 远程可达的代码执行、命令执行、脚本入口或等效子进程入口。
2. 该执行发生在特定隔离层内，且身份、容器、VM 或沙箱作用域已确认。
3. 存在实际边界差：可访问宿主状态、宿主文件、宿主进程、独立宿主网络或更高权限身份。
4. 跨界观测点可以定义，不能只观察沙箱内部路径。
5. 该 escape 具有产品相关边界；单纯本地用户加实验室容器 root 的常规方式不能直接产出未授权结论。

## 配置与运行态区分

- 制品、编排模板、Dockerfile、compose、LXC profile、AppArmor、SELinux、seccomp、启动参数和运行态读数可能互不相同。
- 禁止把本地环境手动添加的 `privileged`、hostPath 或宿主挂载当产品缺陷；但应登记实验室环境造成的影响上限。
- 嵌套容器、agent 容器、server 容器、UDF 沙箱和内核 namespace 可能属于不同层，不可合并成一个 `boundary`。
- 产品设计允许管理员执行脚本不等于逃逸；本专家只寻找该设计边界外的跨界差集。
- 单资产缺失 SecurityManager、JVM sandbox 或文件白名单不能推广为产品无沙箱。
- 控制套接字用于派生服务时，先分析派生参数构造和远程可达性，再讨论套接字本身的本地提权属性。

## 逃逸方向

- capability 或特权集合允许挂载、命名空间切换、模块、调试、raw IO 或权限切换。
- 控制套接字可创建、修改或操作宿主/其他容器。
- proc/sys/cgroup 控制点可写，且能影响宿主执行。
- 宿主路径、rootfs、镜像目录、宿主 SSH、宿主 cron、systemd 或宿主日志被 bind 挂载并写可写。
- user namespace 映射缺失或错误，使内部身份映射到高权宿主身份。
- seccomp 或 LSM 缺失、complain 模式、宽 allow 规则或 denylist 未列关键调用。
- 虚拟化共享通道、guest tools 或直通设备把 guest 输入送到宿主服务。

## 边界

宿主内核通用 CVE、编排平台自身漏洞或实验室本地提权归组件与供应链研究，不当产品沙箱缺陷。真实跨界、宿主可见产物和身份差异由动态验证与复核专家确认；无效利用链组合归 `chain_analyst`。
