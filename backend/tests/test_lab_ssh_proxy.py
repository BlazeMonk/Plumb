from pathlib import Path
from types import SimpleNamespace
import tempfile
import unittest

from plumb.adapters.lab_ssh import SSHLab
from plumb.runtime_config import RuntimeConfigError, load_runtime_config


class FakeSSHClient:
    def __init__(self):
        self.closed = False
        self.transport = SimpleNamespace(open_channel=None)
        self.get_transport = lambda: self.transport

    def close(self):
        self.closed = True

    def set_jump_channel(self, channel):
        def open_jump(kind, dest_addr, src_addr, timeout=None):
            return channel
        self.transport = SimpleNamespace(open_channel=open_jump)


class SSHLabProxyTest(unittest.TestCase):
    def test_target_connection_uses_jump_channel_and_closes_clients(self):
        proxy_client = FakeSSHClient()
        target_client = FakeSSHClient()
        channel = object()
        calls = []

        original = SSHLab._connect_node
        def connect_node(self, node, *, sock=None):
            calls.append((node.node_id, sock))
            if node.node_id == "bj":
                return target_client
            if node.node_id == "lab":
                return proxy_client
            raise AssertionError(node.node_id)

        def open_channel(kind, dest_addr, src_addr, timeout=None):
            self.assertEqual(kind, "direct-tcpip")
            self.assertEqual(dest_addr, ("198.51.100.20", 22))
            self.assertEqual(set(src_addr), {"0.0.0.0", 0})
            self.assertEqual(timeout, 15)
            return channel

        proxy_client.get_transport = lambda: SimpleNamespace(open_channel=open_channel)
        proxy = SimpleNamespace(node_id="lab", host="192.0.2.10", user="root", port=22,
                                auth=SimpleNamespace(password=None, identity_file="/tmp/id_rsa"))
        node = SimpleNamespace(node_id="bj", host="198.51.100.20", user="root", port=22,
                               auth=SimpleNamespace(password=None, identity_file="/tmp/id_rsa"),
                               proxy=proxy)

        lab = SSHLab(node)
        SSHLab._connect_node = connect_node

        with lab:
            self.assertIs(lab.client, target_client)
            self.assertIs(lab.proxy_client, proxy_client)

        SSHLab._connect_node = original
        self.assertEqual(calls, [("lab", None), ("bj", channel)])
          # Focused assertions for ordered close.
        self.assertTrue(target_client.closed)
        self.assertTrue(proxy_client.closed)

    def test_explicit_jump_chain_connects_each_hop_in_reverse(self):
        target_client, first_jump, second_jump = FakeSSHClient(), FakeSSHClient(), FakeSSHClient()
        connect_calls, opened_channels, closed_clients = [], [], []
        clients = {'target': target_client, 'first': first_jump, 'second': second_jump}

        original = SSHLab._connect_node

        def connect_node(self, node, *, sock=None):
            connect_calls.append((node.node_id, sock.label if sock is not None else None))
            return clients[node.node_id]

        def target_channel(kind, dest_addr, src_addr, timeout=None):
            opened_channels.append(('first', dest_addr))
            return SimpleNamespace(label='first-to-target')

        def first_jump_channel(kind, dest_addr, src_addr, timeout=None):
            opened_channels.append(('second', dest_addr))
            return SimpleNamespace(label='second-to-first')

        target_client.set_jump_channel(SimpleNamespace(label='unused'))
        first_jump.set_jump_channel(None)
        second_jump.set_jump_channel(None)

        def patch_transport(client, owner):
            def open_channel(kind, dest_addr, src_addr, timeout=None):
                if owner == 'second':
                    return first_jump_channel(kind, dest_addr, src_addr, timeout)
                assert owner == 'first'
                return target_channel(kind, dest_addr, src_addr, timeout)
            client.transport = SimpleNamespace(open_channel=open_channel)

        patch_transport(first_jump, 'first')
        patch_transport(second_jump, 'second')
        for client in clients.values():
            original_close = client.close
            def close(client=client, original_close=original_close):
                closed_clients.append(next(name for name, item in clients.items() if item is client))
                original_close()
            client.close = close

        second_proxy = SimpleNamespace(node_id='second', host='10.0.0.2', user='root', port=22,
                                       auth=SimpleNamespace(password=None, identity_file=None), proxy=None)
        first = SimpleNamespace(node_id='first', host='10.0.0.1', user='root', port=22,
                                auth=SimpleNamespace(password=None, identity_file=None),
                                proxy=second_proxy)
        target = SimpleNamespace(node_id='target', host='198.51.100.20', user='root', port=22,
                                 auth=SimpleNamespace(password=None, identity_file=None), proxy=first)
        lab = SSHLab(target)
        SSHLab._connect_node = connect_node
        try:
            with lab:
                self.assertIs(lab.client, target_client)
                self.assertEqual(lab.proxy_clients, (first_jump, second_jump))
                self.assertIs(lab.proxy_client, first_jump)
        finally:
            SSHLab._connect_node = original

        self.assertEqual(connect_calls, [('second', None),
                                         ('first', 'second-to-first'),
                                         ('target', 'first-to-target')])
        self.assertEqual(opened_channels, [
            ('second', ('10.0.0.1', 22)),
            ('first', ('198.51.100.20', 22)),
        ])
        self.assertEqual(closed_clients, ['target', 'first', 'second'])

    def test_compute_node_resolves_proxy_and_public_policy_stays_target_only(self):
        with tempfile.TemporaryDirectory() as root:
            workspace = Path(root)
            (workspace / "plumb.json").write_text(
                """{
                    "compute": {
                        "default": "bj",
                        "nodes": {
                            "lab": {
                                "host": "192.0.2.10", "user": "root", "port": 22,
                                "auth": {"password": "secret"}, "dedicated": true, "authorized": true
                            },
                            "bj": {
                                "host": "198.51.100.20", "user": "root", "port": 22,
                                "auth": {"identity_file": "/Users/test/.ssh/id_rsa"},
                                "dedicated": true, "authorized": true, "proxy_node": "lab"
                            }
                        }
                    }
                }""",
                encoding="utf-8",
            )
            node = load_runtime_config(workspace).compute_node("bj")
            self.assertEqual(node.proxy_node, "lab")
            self.assertEqual(node.proxy.host, "192.0.2.10")
            self.assertNotIn("proxy_node", node.public())
            public_node = load_runtime_config(workspace).compute_node_public("bj")
            self.assertEqual(node.public(), public_node)
            self.assertNotIn("proxy_node", public_node)

    def test_compute_proxy_reference_and_cycle_fail_at_configuration_load(self):
        with tempfile.TemporaryDirectory() as root:
            workspace = Path(root)
            (workspace / "plumb.json").write_text(
                """{
                    "compute": {
                        "default": "target",
                        "nodes": {
                            "missing": {"host": "10.0.0.1", "user": "root", "port": 22},
                            "target": {"host": "192.0.2.10", "user": "root", "port": 22,
                                       "proxy_node": "not_defined"}
                        }
                    }
                }""",
                encoding="utf-8",
            )
            with self.assertRaisesRegex(RuntimeConfigError, "must name another compute node"):
                load_runtime_config(workspace)

            (workspace / "plumb.json").write_text(
                """{
                    "compute": {
                        "default": "a",
                        "nodes": {
                            "a": {"host": "10.0.0.1", "user": "root", "port": 22, "proxy_node": "b"},
                            "b": {"host": "10.0.0.2", "user": "root", "port": 22, "proxy_node": "a"}
                        }
                    }
                }""",
                encoding="utf-8",
            )
            with self.assertRaisesRegex(RuntimeConfigError, "must not form a cycle"):
                load_runtime_config(workspace)


if __name__ == "__main__":
    unittest.main()
