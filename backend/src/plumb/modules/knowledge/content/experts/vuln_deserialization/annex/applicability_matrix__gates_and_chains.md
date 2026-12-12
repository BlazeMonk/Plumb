# vuln_deserialization 门与链形态

归属 `techniques/applicability_matrix.md`。默认不读；只有在确认反序列化入口和 gadget 链之前使用。本附录不保存可直接发送的 serialized payload。

## 入口形态

| 形态 | 检查点 |
|---|---|
| Java InputStream/ObjectInputStream | entry function, readObject/readUnresolved, resolveClass |
| .NET BinaryFormatter/SoapFormatter/NRef | surf, deserializer type policy, blind constraints |
| Python pickle/celery marsh | entry, popen gadget, comm builtins |
| PHP | unserialize, spl object, session serialized format |
| Ruby Marshal | allowed class filter, object usage |
| YAML deep serialization | safe_load vs yaml.load, custom object |
| serialized message queue | protocol framing, object type, schema registry |
| Java serialized hidden in DTO/base64/cookie/cache | stream magic and signature before declaring untrusted |

## 链条成立条件

1. 输入从可控 surface 进入反序列化链; metadata、socket、middleware、queue、cache 或 file 均可。
2. 需要明确的 gadget: class/function/object chain。
3. Gadget class must exist in target classpath、binary path、native library or feature set；不能只存在于 dependency metadata 锁文件.
4. classloaders, allowlist/filter, resolved class, accessible constructors and property setters must be tracked.
5. must explain final consumer: command/process/file/SSRF/auth token/remote connection or file read/write.
6. if filter blocks dangerous class, mark candidate blocked; no more repeated generic chain names.
7. 记录 product 自身对象格式、版本和 schema compatibility。不同 language 或 runtime cannot share gadget.
8. Not every serializer creates immediate RCE. First establish data control, object validation, and downstream effect.

## 证据

- entry source, deserializer function, channel parser, filter list, classpath evidence, gadget chain candidates and expected verification method.
- Each chain needs a minimal in-lab verification spec with independent marker. No public payload copied as proof.
