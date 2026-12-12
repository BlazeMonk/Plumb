# review_oracle 独立意见规程补充

归属 `methodology/investigation_protocol.md`。默认不读；仅在主控提出指定问题、并需要异构第二意见时使用。

## 使用条件

1. 输入必须是只读 handoff 和一个具体问题。不能继承会话记忆，也不能主动读取前序复核结论。
2. 问题应写明：待评估结论、材料清单、边界、输出格式和禁止判断项。
3. 需要回答的问题通常是：结论是否合理、证据是否充分、替代解释是否成立、假设是否遗漏。
4. 不改写他人结论，不改事实，不重复执行任务，不重新发现漏洞。
5. 只基于 handoff 内材料形成第二意见；材料不足时输出 inconclusive 和缺失清单。

## 输出

- `opinion`: 对指定问题的直接回答。
- `reasoning`: 关键推理依据，必须引用 handoff 中的材料。
- `alternatives`: 可能替代解释。
- `risk`: 误判风险。
- `evidence_gaps`: 需要补充的证据。
- `next_expert`: 建议移交给哪个专家，以及具体原因。
- `confidence`: high、medium 或 low，不能与上游结论的置信度混用。

第二意见是校验输入，不拥有终裁权。若与主分析不同，它的结论须回到 review_falsifier、review_attack_validator 或指定专家复核。
