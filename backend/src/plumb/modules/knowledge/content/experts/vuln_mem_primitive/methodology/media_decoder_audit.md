---
title: "媒体解码器内存原语审计专项"
doc_class: "methodology"
owner: "vuln_mem_primitive"
must_read: true
source: {kind: "manual", ref: "运营者 2026-10-27 媒体攻击面专项裁定；内部媒体解析漏洞方法论台账", at: "2026-10-27"}
constraints:
  applies_to:
    - {kind: "expert_class", match: "eq:E"}
    - {kind: "stage", match: "eq:S10"}
  not_applies:
    - {kind: "expert_class", match: "eq:B"}
  prerequisites:
    - "自研解析器、wrapper 或 fork/补改媒体组件可读"
    - "至少一个媒体入口或字段可回溯"
  stop_conditions:
    - "缺陷完全在未修改上游库 -> 移交 sca_analyst"
    - "仅资源耗尽且无越界读写 -> 不入原语候选"
    - "缺边界公式或污点路径 -> 候选/缺口，不判能力级"
  neighbor_boundary: "sca_analyst=组件风险 | dynamic_prober=真实触发 | code_restorer=还原 | vuln_file_access=路径 | vuln_code_exec=外部命令 | 本档止于静态原语证据"
evidence_required:
  - "media input source and taint path"
  - "boundary calculation and sink evidence"
  - "capability proof or explicit unproved state"
  - "verification_spec and falsifier"
validity: {as_of: "2026-10-27", review_by: "2027-04-27", target_range: "目标产品自研、wrapper、fork 或补改媒体组件"}
---

## 概述

本规程审计目标产品自研或厂商改过的媒体解码器、解析 wrapper 与转换层，把尺寸、长度、状态和计算字段追到 native 内存读写 sink；未修改上游库的已知 CVE 归 `sca_analyst`。

## 下一跳

- [内存原语调查规程](investigation_protocol.md) —— 五面、六件套与覆盖矩阵。
- [内存原语判别技法](../techniques/applicability_matrix.md) —— 能力分级与验证设计。
- [本库书架地图](../overview.md) —— 全部文档读序。

## 正文

### 1. 归属分流

自研图片、音频、视频、容器、压缩流或元数据解析器全量审计；wrapper 审计尺寸换算、分配、错误恢复与调用边界；fork/补改组件只审计修改逻辑；外部工具路径与参数归相邻注入专家。

### 2. 必查输入与缺陷模式

审宽、高、通道、位宽、stride、tile、palette；box/chunk/sample/frame 计数、offset、索引长度；熵表、量化表、restart interval、packet count；tag 数、字符串长度、缩略图、ICC、字幕；decoder context、局部 frame、错误恢复、async callback；output buffer、zero-copy/share buffer 与写入边界。

缺陷模式：分配/写入长度不同源；整数溢出致小分配；错误/重置/异步生命周期 UAF 与 double-free；元数据二次解码；旁系格式补丁遗漏；共享 frame、硬件解码和跨进程映射边界不一致。

### 3. 证据与收口

候选必须有入口、边界公式、同源比较、逐跳污点到内存 sink 的 `file:line`、实例函数、能力证据与证伪设计。`verification_spec` 写基线、字段差异、机器信号和反例；执行归 `dynamic_prober`。

纯解压炸弹、CPU/内存耗尽不是本档候选；有独立越界读写则另立候选。0 命中时列出媒体入口、已读解析单元、输入域与五面覆盖。
