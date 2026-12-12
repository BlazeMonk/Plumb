---
title: "媒体组件清单专项"
doc_class: "methodology"
owner: "sca_analyst"
must_read: true
source: {kind: "manual", ref: "运营者 2026-10-27 媒体攻击面专项裁定", at: "2026-10-27"}
constraints:
  applies_to:
    - {kind: "expert_class", match: "eq:A"}
    - {kind: "stage", match: "eq:S7"}
  not_applies:
    - {kind: "expert_class", match: "eq:E"}
  prerequisites:
    - "制品、提取件、包数据库、镜像层或运行态证据可用"
    - "目标服务归属闭包可判断组件是否交付"
  stop_conditions:
    - "组件未交付且无加载证据 -> excluded/gap"
    - "身份或版本无法证明 -> unknown + gap"
    - "无结构化漏洞输入 -> missing:<gap>"
  neighbor_boundary: "intel_scout=漏洞输入 | arch_analyst=链路角色 | dynamic_prober=运行期加载 | vuln_mem_primitive=自研或 fork 代码 | 本档只做身份与版本"
evidence_required:
  - "media family and component identity evidence"
  - "source path and version evidence"
  - "assembly state and vulnerability evidence or gap"
validity: {as_of: "2026-10-27", review_by: "2027-04-27", target_range: "目标交付闭包内图片、音频、视频、媒体归档、元数据与嵌入式媒体组件"}
---

## 概述

本规程把图片、视频、音频、媒体归档、元数据处理与文档内嵌媒体组件纳入供应链分母，逐项证明身份与版本，并只按结构化来源映射组件级漏洞。

## 下一跳

- [完整供应链清点规程](investigation_protocol.md) —— CSV、状态与缺口。
- [组件版本取证技法](../techniques/applicability_matrix.md) —— 取证方式。
- [本库书架地图](../overview.md) —— 全部文档读序。

## 正文

### 1. 召回族

`image`：libjpeg-turbo、libpng、libtiff、libwebp、libheif、openjpeg。`video`：FFmpeg/libav、GStreamer、dav1d、aom、libvpx、x264/x265。`audio`：libsndfile、Opus、Vorbis、mpg123。`metadata`：libexif、Exiv2、TagLib。`processing`：ImageMagick、OpenCV、Leptonica/Tesseract。`media_archive_codec`：libarchive、zstd、lzma、lz4；仅用于媒体包、上传归档或媒体管线，纯传输压缩见 [运行时传输编解码组件清单专项](runtime_codec_inventory.md)。`document_embedding`：Poppler、MuPDF、PDFium。`hw_media`：libva、VDPAU、硬件编解码插件。

锚点非闭集。私有格式、无符号解析器、插件与静态库必须召回；无法命名时按二进制证据建行。

### 2. 搜索闭包

媒体压缩归档组件只在媒体容器或文档内嵌媒体场景登记；`Content-Encoding`、请求体 inflation、响应解压和运行时传输编码改读 [运行时传输编解码组件清单专项](runtime_codec_inventory.md)。

查应用层依赖与扩展；native 层共享库、静态库、可执行文件、插件和资源；OS/容器层 dpkg/RPM/apk/opkg 与镜像；运行加载证据需登记。压缩、加壳或加密制品先登 `gap` 并移交还原，不得因不可读缩小分母。

### 3. 行式规则

不新增 CSV 列，`notes` 写 `media_family=<family>`。`assembly_state` 保持 `declared|packaged|referenced|enabled`；仅有文件证据不超过 `packaged`，运行期加载或任务调用才可写 `enabled`。多版本、多架构、多路径与静态/动态形态分行；fork、重打包或补丁版保留原始坐标与交付来源。版本无法证明写 `unknown`，禁止猜版本。漏洞映射只取 `intel_scout` 或 kernel 结构化输入；未修改上游组件保持 `component-risk`。自研或被修改的解析逻辑移交 `vuln_mem_primitive`。
