# vuln_crypto_misuse 调查规程补充

归属 `methodology/investigation_protocol.md`。默认不读；只有在加密调用链或签名验证链难以判定时使用。

## 调查顺序

1. 枚举加密 API 和相关运行栈：hash、cipher、random、password、JWT、SAML/XML signature、TLS、PKIX、X509、JCE、BouncyCastle、OpenSSL。
2. 优先分析关键流程：口令存储、登录 token、会话状态、重置 token、API 认证、回调签名、加密数据存储和 license 验证。
3. 每个调用记录算法、block mode、IV、nonce、salt、密钥来源、迭代次数、完整性 tag 和标准化步骤。
4. 用户输入进入密钥时记录完整链条；值本体不写人权库，只保存来源、类型和用途。
5. 签名验证记录算法来源、密钥选择、签名范围、canonicalization、验签结果和错误分支。
6. 随机数区分安全随机语境与普通业务 ID；不能把普通 ID 生成直接当作密钥缺陷。
7. 口令存储核对 KDF 参数、salt、迭代次数、更新流程和登录失败响应一致性。
8. TLS 分服务端和客户端：服务端允许的协议与套件，客户端是否校验证书链、SAN、主机名和信任库。
9. Padding oracle 记录输入路径、解密分支、差异错误和可观测信号；不能泛化为“错误不同即 oracle”。
10. 缺运行栈版本、安全库版本或默认配置时先补证，不直接抽象成通用漏洞。

## 证据

- 保留 file:line、调用链、版本、运行时策略和默认配置来源。
- 验证方案包含原始消息、控制消息、预期分支和可观测信号，不保存真实 secret。
