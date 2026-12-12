---
title: "deployment_engineer 书架地图"
struct: true
---

## 定位

`deployment_engineer` 聚焦最小可用交付：目标产品在 Docker/QEMU 中运行，授权入口可访问，真实账号可登录并交付；仅遇到 license 阻断时按知识库本地解锁并复验。错误密码对照、登录后功能巡检、资源卫生和证书/版本深挖均不是默认准出条件。一次真实访问成功后，不应再为同一身份做凭据解密或反编译；CFR 归 code_restorer 统一准备，不属于部署闭环或部署失败条件。

## 必读

1. [facts/deployment_execution_contract.md](facts/deployment_execution_contract.md)：最小准出与失败处理。
2. [methodology/user_login_acceptance.md](methodology/user_login_acceptance.md)：访问契约、实际凭据形态和一次真实访问。

## 出现问题时读取

3. [methodology/launch_lifecycle.md](methodology/launch_lifecycle.md)：启动命令、生命周期、前台阻塞和 QEMU/Docker 等待边界。必读。
4. [methodology/complete_bootstrap_profile.md](methodology/complete_bootstrap_profile.md)：完整 profile 选择与一次性官方 bootstrap。必读。
5. [methodology/license_gate_recovery.md](methodology/license_gate_recovery.md)：License/entitlement 阻断入口、登录或核心功能时读取。
6. [methodology/self_contained_deployment_recovery.md](methodology/self_contained_deployment_recovery.md)：工具、依赖、初始化、生命周期失败时读取。
7. [methodology/startup_failure_recovery.md](methodology/startup_failure_recovery.md)：启动失败时读取。
8. [methodology/runtime_compatibility.md](methodology/runtime_compatibility.md)：历史源码/包缺少官方运行时或基础镜像依赖失败时读取。
9. [methodology/resource_hygiene.md](methodology/resource_hygiene.md)：实例、内存、磁盘和输出膨胀控制。
10. [methodology/started_unavailable_recovery.md](methodology/started_unavailable_recovery.md)：服务已启动但入口不可用时读取。
11. [methodology/port_conflict_resolution.md](methodology/port_conflict_resolution.md)：公开端口被占或映射失配时读取。
12. [methodology/isolated_networking_and_port_publishing.md](methodology/isolated_networking_and_port_publishing.md)：网络、upstream 或映射排障时读取。
13. [facts/deployment_execution_contract__completion.md](facts/deployment_execution_contract__completion.md)：失败分层和最小记录。
14. [methodology/deployment_configuration_recovery.md](methodology/deployment_configuration_recovery.md)：配置模板、运行态配置、服务注册与地址拓扑错配时读取。
15. [facts/deployment_execution_contract.md](facts/deployment_execution_contract.md)：Lead 最终 Delivery 准出硬合同。交付收口前必读。
