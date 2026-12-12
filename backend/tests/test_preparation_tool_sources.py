import subprocess
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / 'scripts' / 'install_preparation_tools.sh'
SOURCES_DOC = (ROOT / 'backend/src/plumb/modules/knowledge/content/experts/code_restorer'
               / 'methodology' / 'preparation_tool_sources.md')


class PreparationToolSourcesTest(unittest.TestCase):
    def test_source_catalog_prints_exact_fixed_and_candidate_sources(self):
        result = subprocess.run([str(SCRIPT), 'root@127.0.0.1', '1', 'sources'],
                                 capture_output=True, text=True, timeout=10, check=True)
        self.assertIn('version=0.152', result.stdout)
        self.assertIn('f686e8f3ded377d7bc87d216a90e9e9512df4156e75b06c655a16648ae8765b2', result.stdout)
        self.assertIn('version=9.1.0.7988', result.stdout)
        self.assertIn('repo1.maven.org', result.stdout)
        self.assertIn('repo.maven.apache.org', result.stdout)
        self.assertIn('api.nuget.org', result.stdout)
        self.assertIn('globalcdn.nuget.org', result.stdout)

    def test_source_catalog_includes_non_github_dependency_candidates(self):
        result = subprocess.run([str(SCRIPT), 'root@127.0.0.1', '1', 'sources'],
                                 capture_output=True, text=True, timeout=10, check=True)
        for label in ('uncompyle6', 'webcrack', 'asar'):
            self.assertIn(label, result.stdout)
        self.assertIn('files.pythonhosted.org', result.stdout)
        self.assertIn('registry.npmjs.org', result.stdout)

    def test_runtime_matrix_covers_jvm_dotnet_python_javascript_and_native(self):
        body = SOURCES_DOC.read_text(encoding='utf-8')
        for row in (
            'Java .class / JAR',
            '.NET .dll / .exe',
            'Python bytecode',
            'JavaScript / minified bundle',
            'Electron ASAR',
            'Native PE / ELF / Mach-O / Go / Rust / C / C++',
        ):
            self.assertIn(row, body)
        self.assertIn('github.com/NationalSecurityAgency/ghidra/releases/download', body)

    def test_github_only_native_tools_require_offline_admin_distribution(self):
        body = SOURCES_DOC.read_text(encoding='utf-8')
        self.assertIn('Ghidra 12.2', body)
        self.assertIn('管理员离线分发', body)
        self.assertIn('不承诺还原成原始源码', body)


if __name__ == '__main__':
    unittest.main()
