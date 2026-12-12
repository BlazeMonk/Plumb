"""Publish observed material activity without turning bounded reads into percentages."""

import time


_INTERVAL_SECONDS = 2.0
_PHASES = {'stat': '读取材料属性', 'identify': '识别材料类型', 'platform': '读取平台信息',
           'archive': '解析压缩包目录', 'text': '读取文本', 'member': '读取选定成员',
           'finished': '材料内容检查已返回，结果以最终回执为准'}


class MaterialProgress:
    def __init__(self, on_output):
        self.on_output = on_output
        self.phase = ''
        self.input_bytes = self.decoded_bytes = self.entries = 0
        self.last_output = None

    def enter(self, phase):
        self.phase = phase
        self._publish(force=True)

    def input_read(self, count):
        self.input_bytes += count
        self._publish()

    def decoded_read(self, count):
        self.decoded_bytes += count
        self._publish()

    def scanned(self, count):
        self.entries = count
        self._publish()

    def _publish(self, *, force=False):
        if self.on_output is None:
            return
        now = time.monotonic()
        if not force and self.last_output is not None and now - self.last_output < _INTERVAL_SECONDS:
            return
        self.last_output = now
        parts = [_PHASES[self.phase]]
        if self.input_bytes:
            # Seek-based archive readers revisit bytes; this is not a unique-byte completion ratio.
            parts.append(f'累计材料读取 {self.input_bytes} 字节（含重复读取）')
        if self.decoded_bytes:
            parts.append(f'累计解码读取 {self.decoded_bytes} 字节')
        if self.entries:
            parts.append(f'已扫描 {self.entries} 个目录项')
        self.on_output('progress', '材料检查 · ' + '；'.join(parts) + '\n')
