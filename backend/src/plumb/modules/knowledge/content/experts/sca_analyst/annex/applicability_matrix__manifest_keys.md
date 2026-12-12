# sca_analyst 物料清单键位

归属 `techniques/applicability_matrix.md`。默认不读；只有在需要扩展供应链检索键或确认版本来源时使用。

## 分母范围

| 层级 | 常见清单来源 |
|---|---|
| 应用依赖包 | lockfile、pom、gradle、requirements、poetry、package-lock、go.mod、cargo、composer |
| 前端组件 | package metadata、bundle、source map、开发与运行依赖 |
| Java/JVM 依赖 | Maven/Gradle 依赖树、META-INF、lib 目录、WEB-INF/lib |
| Native 二进依赖 | PE/ELF import table、动态库、Windows manifest、GObject extension metadata |
| 容器层 | Dockerfile、OCI manifest、image layer、container image config |
| 操作系统层 | rpm/deb/apk metadata、rootfs、firmware rootfs、包管理清单 |
| 运行时 | JRE/JDK、Python、Node、.NET runtime、server runtime、数据库 client |
| 框架与中间件 | Spring、ASP.NET、Express、FastAPI、OpenResty、Netty、嵌入式 HTTP 服务 |
| 随产品交付的工具 | CLI、agent、升级工具、后台脚本、打包器、诊断器 |
| 源码与库拷贝 | vendor/fork、嵌套依赖、第三方源码表、发行包归档 |

不要只登记应用层依赖。需要按镜像层、运行时加载模块、文件系统证据和进程来源逐层收敛完整范围。

## 核心字段

| 字段 | 要求 |
|---|---|
| component_name | 规范化组件名，不只写文件名 |
| component_type | 源码包、包、二进制组件、容器层、运行时、工具 |
| version | 精确版本、commit、tag、release 或 build 标识 |
| evidence | 文件哈希、路径、metadata 行或解析工具输出 |
| usage | 主模块引用、加载路径、调用点或运行进程 |
| direct_transient | 直接依赖还是传递依赖 |
| known_vulnerability | 基于组件版本映射的已知 CVE/公告编号 |
| confidence | 精确 metadata 为 high；仅 lockfile 为 medium；仅静态字符串为 low |
