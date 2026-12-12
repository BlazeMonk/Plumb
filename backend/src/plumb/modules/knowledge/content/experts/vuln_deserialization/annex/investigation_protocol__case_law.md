# vuln_deserialization 调查规程补充

归属 `methodology/investigation_protocol.md`。默认不读；只有在入口和 gadget 未闭合时使用。

## 调查顺序

1. 枚举 entry: API, web request, RPC, message queue, cache, uploaded file, cookie, session, distributed runtime, job, restore snapshot.
2. Identify serializer and object format: Java, .NET, PHP, Python, .NET, YAML, messagepack, Avro, custom binary.
3. trace input bytes from network entry to deserializer. If bytes are base64 or embedded in JSON, record parser and byte boundary.
4. Normalize state: trust boundary, validation, type filter, resolver, filter chain, signature, module allowlist.
5. Search gadget chains only for actual server classpath and product packages; map class availability to file or artifact evidence.
6. For each gadget chain, capture callable site, required setter/field types, return-capture sink and target execution runtime.
7. When allowlist/filter exists, classify the restricted classes and compare to known gadget paths. Without options, cannot declare guaranteed RCE.
8. Always check service code version, JDK/.NET/Python/PHP runtime, dependencies and obfuscated class renaming.
9. record gadget chain endpoint and required state interaction: stateful session, request body, token, no method, certificate.
10. 反序列化 bug should be static candidate; dynamic actual exploit 由 dynamic_prober / chain_analyst 完成.

## 证据

- output entry route, serializer line, classpath provenance, filter constraint, gadget chain candidates, verification method and required runtime.
- public PoC can only be used as hint. It must be rebuilt against target classes.
- no result if only metadata lock list without runtime existence.
