# 文件访问适用矩阵判例补充

归属 `techniques/applicability_matrix.md`。默认不读；只有正文判据不足以判断某个 sink 变体是否适用时才读。

## 判例要点

| 场景 | 适用结论 |
|---|---|
| 校验函数存在，但 sink 调用链未调用 | 不能判为已防护；必须给出校验定义行、每个候选调用点和同链零调用证据 |
| URI、multipart 文件名、归档 entry 名、应用二次拼接段分别净化 | 净化作用域必须与实际可控段相同；外层文件名被净化不代表归档 entry 安全 |
| 文件写入基准目录本身就是目标目录 | 不需要 `..` 也能落到 web 目录；基准之外仍可形成独立越界写原语 |
| 归档解压类 sink | 库通常返回原始 entry 名，是否拒绝 `..` 由调用方决定；中间目录可能由 `createDirectories` 自行创建 |
| 安全函数存在但使用字符串手工拼接 | `Path.GetFullPath`、`normalize`、`createDirectories` 等语义互不相同，不能按函数名推断整套 sink 链 |
| 编码、null byte、UNC、绝对路径等路径变体 | 只能静态标注为待验证变体，是否生效取决于路由层和文件系统层的解码位置与次数 |
| 同一 handler 的不同 WebDAV 或文件动词 | read、write、rename、delete、MKCOL、MOVE、COPY 等分支必须逐一核对，不能由单分支修复推全类 |
| 一个 CVE 或补丁只覆盖一个入口面 | uploads、download、backup、import、restore 等同族文件操作仍需独立清点 |

## 需要保留的机制线索

- **净化位置**：优先检查 canonical compare、`startsWith`、`toRealPath`、rooted path 拒绝是否发生在最终写、读、include 之前。
- **基准目录**：记录实际写入根、目标目录、基准到目标的层级关系；同一产品可能有多个基准目录，不能只看其中一个。
- **运行态限制**：目标 ACL、运行身份、文件锁、只读 docroot、目录是否存在、解释器覆盖范围属于静态不可判项，移交动态验证专家。
- **include/LFI 边界**：认证门、`open_basedir`、`disable_functions`、docroot、rewrite 路由、解释器映射共同决定落点性质；未授权或未发布可达性不删除候选；存在文件访问链路时保留 `trigger_preconditions`/`auth_precondition`，是否未授权由后续专家组合判断。
- **上传落点**：扩展名白名单的实现方式、同产品其他上传点的一致性、上传目录是否 web 可达、`.htaccess` 或 web.config 执行映射必须成组描述。

## 证据要求

- sink、输入来源、拼接点、规范化点、最终文件操作都要有 `file:line`。
- 污点路径必须包含净化那一跳；如果没有净化，写明检索的函数族和零命中结果。
- 归档类必须记录 entry 名来源、解压库及版本、基准目录和最终落点。
- 写入类必须区分“写到目标目录”“写到基准外”“写到可执行目录”“写到敏感文件”四种影响，不得以找不到用途代替否证。
- 禁止在 annex 中写入可直接投递的穿越串；只能保存形态、层级、可控段和解码层级。
