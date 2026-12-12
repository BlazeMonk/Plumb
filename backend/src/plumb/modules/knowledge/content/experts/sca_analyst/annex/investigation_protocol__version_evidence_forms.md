# sca_analyst 版本证据规程

归属 `methodology/investigation_protocol.md`。默认不读；仅在版本证据冲突或需要规划完整供应链清单时使用。

## 收集顺序

1. 先从运行时和部署状态读取组件：进程可执行文件、加载模块、image manifest、包管理器记录。
2. 再合并 lockfile、build metadata、发行包元数据和第三方内嵌源码。
3. 每个组件记录组件名、类型、版本、架构、来源、路径、调用点、运行环境和证据。
4. 漏洞情报按“vendor + component + version + architecture”匹配，不只按产品名或组件名搜索。
5. 记录组件阶段：编译期、安装期、运行期、升级工具、独立服务或 managed service。
6. 多版本共存分别登记，不取最高或最低版本代表全局。
7. 识别厂商 fork、重命名包、本地 patch 和定制版本。
8. 只记录已知 CVE 或厂商公告映射，不自行推断新漏洞或执行 PoC。
9. 说明组件是否真实被调用。metadata 中存在但运行时未加载的组件标记为 dormant.
10. 对 base image、系统库、嵌入式运行时和交付工具保持同等优先级。

## CVE 与版本映射

1. 先建立产品名、厂商、组件、版本、架构和发行流映射。
2. 清理厂商别名、产品改用名、fork、内嵌源码 namespace.
3. 检查 fix version 是否与目标版本、架构、发行渠道和厂商 patch 状态一致。
4. 映射冲突时记录 CPE、官方 advisory、包管理器记录和二进制指纹。
5. 对同一 CVE 在不同组件版本、升级路径或补丁版本中分别记录。
