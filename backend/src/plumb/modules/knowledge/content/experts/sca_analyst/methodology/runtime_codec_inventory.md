---
title: "运行时传输编解码组件清单专项"
doc_class: "methodology"
owner: "sca_analyst"
must_read: true
source: {kind: "manual", ref: "运营者 2026-10-28 runtime transport codec 分母裁定", at: "2026-10-28"}
constraints:
  applies_to:
    - {kind: "expert_class", match: "eq:A"}
    - {kind: "stage", match: "eq:S7"}
  not_applies:
    - {kind: "expert_class", match: "eq:E"}
  prerequisites:
    - "制品、提取件、包数据库、镜像层或运行态证据至少一类可读"
    - "产品或框架存在请求体解析、响应解压、导入抓取或流式传输能力"
  stop_conditions:
    - "无传输编解码组件证据且已完成检索 -> no_runtime_transport_codec"
    - "身份或版本无法证明 -> unknown + gap"
    - "漏洞输入缺失 -> missing:<gap>，禁止猜 advisory"
    - "仅发现组件而无外部输入可达 -> component-risk + reachability gap"
  neighbor_boundary: "arch_analyst=入口到 native 桥 | api_extractor=网络入口 | surface_mapper=可达功能域 | code_restorer/runtime 源码=源级分析 | vuln_mem_primitive=解析缺陷 | 本档只做身份、版本与装配证据"
evidence_required:
  - "codec identity and version evidence"
  - "runtime or wrapper ownership evidence"
  - "assembly state evidence"
  - "inbound or outbound input reachability evidence or gap"
  - "vulnerability mapping and affected version assertion"
validity: {as_of: "2026-10-28", review_by: "2027-04-28", target_range: "目标交付闭包内的运行时、框架 wrapper、HTTP body parser、响应解压和传输编解码组件"}
---

## 正文

本规程把纯传输编解码从媒体组件分母中拆出，形成“runtime transport codec”专项。职责止于组件身份、版本、装配状态和组件级漏洞映射；不判断可达性或可利用性。

## 召回族

必查：gzip、deflate、zlib、Brotli、zstd、snappy、lz4、LZMA、私有流压缩，以及运行时内建 transport codec。同时清点 wrapper：body parser、响应解压 decorator、HTTP client wrapper、代理转换器、流式解码库和静态/动态链接 native codec。检索信号包括 `Content-Encoding`、`Accept-Encoding`、inflation/decompression 配置、请求体解析中间件、响应处理中间件、导入或抓取功能。

## 入口方向

必须区分两类方向：

- `inbound`: 外部请求体经网关、解析器或 middleware 到达运行时内建 codec。
- `outbound`: 产品作为客户端、代理或导入器，解析外部响应体，并把内容交入运行时 codec。

仅登记文件不能证明它被产品消费。`assembly_state` 最高到 `packaged`；有运行时加载、配置启用或调用证据才可写 `enabled`。

## 行式与移交

不新增 CSV 列；`notes` 写 `transport_codec_family=<family>` 和 `direction=<inbound|outbound>`。组件漏洞仍写入 `component_vulnerabilities.csv`，`impact_scope=component`，不得升格为产品漏洞。

出现组件风险或可外部输入到达的 codec 时，标准接续为：

```text
sca_analyst component-risk
-> arch_analyst runtime native bridge
-> api_extractor / surface_mapper entry and exposure
-> code_restorer 还原 codec 或 wrapper 源级入口
-> vuln_mem_primitive 解码状态机候选
-> remote_oracle_planner / dynamic_prober
-> binary_exploit_architect / chain_analyst
```

缺少任一环节只能写 `component-risk + gap`，不得给利用结论。
