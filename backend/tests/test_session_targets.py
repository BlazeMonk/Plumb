import tempfile
import unittest
from pathlib import Path

from plumb.service.session_read import read_session_file
from plumb.service.session_paths import resolve_session_path


class SessionTargetReadTest(unittest.TestCase):
    def test_authorized_absolute_target_is_readable(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary) / 'session'
            target_directory = Path(temporary) / 'targets'
            target = target_directory / 'env_state.json'
            root.mkdir()
            target_directory.mkdir(parents=True)
            target.write_text('{"ready": true}', encoding='utf-8')

            result = read_session_file(root, str(target), allowed_read_roots=(str(target_directory),))
            self.assertEqual(result['status'], 'succeeded')
            self.assertEqual(result['value'], {'ready': True})

            listing = read_session_file(root, str(target_directory), allowed_read_roots=(str(target_directory),))
            self.assertIn('env_state.json', str(listing['entries']))

    def test_absolute_paths_outside_authorized_targets_are_rejected(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary) / 'session'
            outside = Path(temporary) / 'outside'
            target = Path(temporary) / 'target'
            root.mkdir()
            outside.mkdir()
            target.mkdir()
            (outside / 'secret.json').write_text('{}', encoding='utf-8')

            with self.assertRaisesRegex(ValueError, 'outside this work order'):
                resolve_session_path(root, str(outside / 'secret.json'), allowed_roots=(str(target),))
            with self.assertRaisesRegex(ValueError, 'outside this work order'):
                resolve_session_path(root, str(outside / 'secret.json'), allowed_roots=())


if __name__ == '__main__':
    unittest.main()
