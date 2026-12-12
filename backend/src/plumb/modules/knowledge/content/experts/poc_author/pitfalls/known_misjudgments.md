---
title: "RCE PoC 固化误判自查"
doc_class: "pitfall"
owner: "poc_author"
must_read: true
source: {kind: "manual", ref: "operator 2026-10-26", at: "2026-10-26"}
constraints:
  applies_to:
    - {kind: "expert_id", match: "eq:poc_author"}
  misjudge_signals:
    - "脚本只演示原语、登录、回显或前端变化，未执行 command"
    - "把认证后链标为 unauth_rce，或把需手工 token 的链写进固定 CLI"
    - "同时存在两类 RCE 却只交一个脚本或混成一个入口"
    - "上游链缺验证、脚本新增 hop 或改变环境"
    - "只完整重跑一次即交付 stability_result=3_of_3"
    - "把状态码、攻击方本地回显、通用错误页或前端伪造输出当成命令执行"
    - "残留 uploads、sessions、accounts、processes、jobs、tokens 或 files 未清理"
    - "脚本使用第三方依赖、硬编码 IP、真实口令或历史实例配置"
    - "把写不出脚本写成漏洞不存在，或把链路未触发写未验链路已通过"
  contrast_ref:
    - "experts/poc_author/methodology/investigation_protocol"
    - "experts/poc_author/techniques/applicability_matrix"
    - "common/contract/product_final_output"
    - "common/discipline/lab_repro_banner"
    - "chain_analyst"
    - "auth_rce_expert"
    - "unauth_identity_harvester"
    - "review_attack_validator"
---

## 正文

### 1. 链一致性

- 脚本跳步与上游链 ID 逐跳一致；新增跳步、修改入口或 sink、或更换版本即无效。
- 未验材料不进链；需要临时账号、改配置、手工上传或本地替代物即回上游。
- 若同一链路存在不同载荷变体，只在同一脚本内保留必要分支，不另立独立 PoC。

### 2. 身份与入参

- auth 链只用 username/password 进入；unauth 链禁止调用方手工提供身份。
- auth 链中临时取得的 token、file、identity 必须在脚本内部获得并使用，不能变成新的入参。
- unauth 链如果依赖已识别的默认凭证，必须通过**生产稳态生存测试**（仅限正常改密后仍持久有效的未文档化后门或不可轮换内部密钥，不得拿文档化初始管理员口令或“校验旧口令+首次强制改密”标准流程冒充 `unauth_rce`）。
- 不要把安装向导、一次性初始化、首次登录强制改密态、预置库或手工导入账号当作常规未授权态。

### 3. RCE 判定

- 必须能返回或验证 command 在目标后端产生的结果；`HTTP 200`、前端文本、非目标消息或攻击方 stdout 都不够。
- 多跳链应能定位到具体步骤；中间跳成功不能替代最终的 command 结果。
- 对 native/ROP 类，目标侧 crash、反弹本地或 mock 进程输出只能作为候选证据，不能替代 command 执行。
- 有输出差异但不确定是否为目标服务端生成时，脚本应标记缺口，不得把 result 当成功。

### 4. 稳定性

- 样本/参数化 POC 不算交付；必须单文件标准库，可在干净 lab 环境稳定执行。
- 至少 3 次完整重跑，不可用 3 次不同实例结果或旧任务 runlog 混合计数。
- 每次记录执行证据；脚本结果固定可重复。
- 任一次无 command marker 或失败即不得写 `stability_result=3_of_3`。
- 三对照必须包含不受 command 影响的基线与候选对照；目标是区分命令执行、连接错误、认证失败、目标错误和前置缺失。

### 5. 清理

- 每次执行引入的 upload、session、cookie、file、process、job、lock、token、temporary route 必须清理或登记。
- 清理失败或不可逆时写入 residue_state，不能只写完成。
- 禁止把残留当作后续重跑中“已存在”的成功条件。

### 6. 文档与代码

- 用法说明与实际命令入口和代码路径一致；注释不得复制 IP、账号、密码、token 或 secret。
- `poc_index.csv` 行数与脚本目录数一致。
- `evidence.json` 中的 `runlogs` 必须与 lab 指纹一致；没有 runlog 时不得写 3/3。
- 输出中不得写 `confirmed`、`exists`、`verified_rce` 之类的终调结论；只能写 `stable_artifact` 或对应运行证据。
- 0 PoC 时必须给已验 RCE 分母、不可固化原因和缺失上游 hop。
