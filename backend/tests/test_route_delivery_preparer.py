from __future__ import annotations

import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

SCRIPT = (Path(__file__).resolve().parents[1]
          / 'src/plumb/modules/knowledge/content/experts/vuln_route_bypass/scripts/prepare_static_delivery.py')
COLUMNS = [
    'coverage_id', 'baseline_key', 'baseline_identifier', 'sub_item_id', 'row_locator',
    'group_id', 'analysis_state', 'result', 'trace_ref', 'class_state', 'class_reason',
    'evidence_refs', 'point_ids', 'gap_ids', 'unresolved_reason', 'makeup_owner', 'next_step',
]


class RouteDeliveryPreparerTest(unittest.TestCase):
    def build_delivery(self, root: Path) -> None:
        rows = []
        for index in range(1, 13):
            point_ids = 'route-mf01-relative-path' if index == 1 else ''
            class_reason = (
                'access gate keeps raw path, dispatch normalizes relative segments'
                if index == 1 else 'no current-system evidence for this route mechanism'
            )
            result = 'candidate' if index == 1 else 'refuted'
            rows.append([
                f'mf{index:02d}', 'route_method_surface', 'route-access-dispatch-methods',
                f'mf{index:02d}', f'route_method_surface.md#mf{index:02d}',
                f'group-mf{index:02d}', 'analyzed', result, f'trace-mf{index:02d}',
                'path_normalization', class_reason, '["host-evidence"]',
                f'"{point_ids}"' if point_ids else '[]', '[]', '',
                'vuln_route_bypass', 'complete method-family audit',
            ])
        # Write raw legacy rows by hand so the test reproduces the bad scalar
        # point_ids shape that caused the host gate to see zero candidates.
        with (root / 'coverage_matrix.csv').open('w', encoding='utf-8', newline='') as stream:
            import csv
            writer = csv.writer(stream, lineterminator='\n')
            writer.writerow(COLUMNS)
            writer.writerows(rows)

        groups = []
        for index in range(1, 13):
            groups.append({
                'group_id': f'group-mf{index:02d}',
                'member_coverage_ids': [f'mf{index:02d}'],
                'trace_ref': f'trace-mf{index:02d}',
                'equivalence_conditions': [],
                'member_bindings': {f'mf{index:02d}': f'mf{index:02d}'},
                'exceptions': [],
            })
        (root / 'coverage_reconciliation.json').write_text(json.dumps({
            'schema': 'vuln-static-audit/v1',
            'traces': [{'trace_id': f'trace-mf{index:02d}', 'kind': 'reverse_trace',
                        'stop_state': 'entry', 'hops': [], 'entry_refs': [], 'gap_ids': []}
                       for index in range(1, 13)],
            'groups': groups,
            'gaps': [],
            'declared_summary': {'candidate_point_count': 0},
        }), encoding='utf-8')

        point_dir = root / 'points' / 'route-mf01-relative-path'
        point_dir.mkdir(parents=True)
        (point_dir / 'point.json').write_text(json.dumps({
            'point_id': 'route-mf01-relative-path',
            'route_bypass_method': {
                'method_id': 'route-mf01-relative-path',
                'representative_witness_refs': ['host-witness'],
            },
        }), encoding='utf-8')
        report_body = '''# Route bypass method-family audit

## 7. Lineage totals
| metric | value |
|---|---:|
| Found findings | 999 |

```json static-audit-summary
{
  "schema": "vuln-static-audit/v1",
  "vulnerability_found": "no",
  "vulnerability_count": 0,
  "route_bypass_method_catalog": {
    "status": "complete",
    "method_family_count": 3,
    "candidate_method_count": 0,
    "candidate_method_ids": ["-", "0"],
    "representative_witness_count": 0
  }
}
```
'''
        (root / 'analysis_report.md').write_text(report_body, encoding='utf-8')

    def test_serializes_legacy_point_ids_and_reconciles_catalog(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self.build_delivery(root)
            run = subprocess.run([sys.executable, str(SCRIPT), '--root', str(root),
                                  '--write'], check=True, text=True, capture_output=True)
            outcome = json.loads(run.stdout)
            self.assertTrue(outcome['ok'])

            import csv
            with (root / 'coverage_matrix.csv').open(newline='', encoding='utf-8') as stream:
                rows = list(csv.DictReader(stream))
            self.assertEqual(len(rows), 12)
            self.assertEqual({len(row) for row in rows}, {17})
            self.assertIn(',', rows[0]['class_reason'])
            self.assertEqual(json.loads(rows[0]['point_ids']), ['route-mf01-relative-path'])

            reconciliation = json.loads(
                (root / 'coverage_reconciliation.json').read_text(encoding='utf-8'))
            self.assertEqual(reconciliation['declared_summary']['candidate_point_count'], 1)
            self.assertTrue(all(group['equivalence_conditions'] for group in reconciliation['groups']))

            report = (root / 'analysis_report.md').read_text(encoding='utf-8')
            self.assertNotIn('Lineage totals', report)
            summary = json.loads(report.split('```json static-audit-summary\n')[1].split('\n```')[0])
            catalog = summary['route_bypass_method_catalog']
            self.assertEqual(catalog['candidate_method_ids'], ['route-mf01-relative-path'])
            self.assertEqual(catalog['candidate_method_count'], 1)
            self.assertEqual(catalog['representative_witness_count'], 1)
            self.assertEqual(summary['vulnerability_count'], 1)
            self.assertEqual(summary['interface_denominator'], 1)
            self.assertEqual(summary['interface_closed_count'], 1)
            self.assertEqual(summary['interface_analysis_status'], '1/1')
            self.assertEqual(summary['semantic_unit_denominator'], 12)
            self.assertEqual(summary['semantic_unit_closed_count'], 12)
            self.assertEqual(summary['semantic_unit_analysis_status'], '12/12')
            self.assertEqual(summary['full_analysis_status'], 'complete')

    def test_partial_route_summary_counts_one_closed_semantic_unit(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self.build_delivery(root)

            import csv
            matrix_path = root / 'coverage_matrix.csv'
            with matrix_path.open(newline='', encoding='utf-8') as stream:
                rows = list(csv.DictReader(stream))
            for row in rows[1:]:
                row['analysis_state'] = 'static_unknown'
                row['result'] = 'unresolved'
                row['point_ids'] = '[]'
                row['gap_ids'] = json.dumps([f"gap-{row['sub_item_id']}"])
                row['unresolved_reason'] = 'required access/dispatch source union remains incomplete'
            with matrix_path.open('w', newline='', encoding='utf-8') as stream:
                writer = csv.DictWriter(stream, fieldnames=list(COLUMNS), lineterminator='\n')
                writer.writeheader()
                writer.writerows(rows)

            reconciliation = json.loads(
                (root / 'coverage_reconciliation.json').read_text(encoding='utf-8'))
            reconciliation['gaps'] = [
                {
                    'gap_id': f"gap-mf{index:02d}",
                    'kind': 'source_unavailable',
                    'affected_coverage_ids': [f'mf{index:02d}'],
                    'reason': 'source/config evidence does not close the method',
                    'next_action': 'collect concrete source/config evidence',
                    'owner': 'vuln_route_bypass',
                    'blocks_closure': True,
                }
                for index in range(2, 13)
            ]
            (root / 'coverage_reconciliation.json').write_text(
                json.dumps(reconciliation, ensure_ascii=False), encoding='utf-8')

            run = subprocess.run([sys.executable, str(SCRIPT), '--root', str(root),
                                  '--write'], check=True, text=True, capture_output=True)
            self.assertTrue(json.loads(run.stdout)['ok'])
            report = (root / 'analysis_report.md').read_text(encoding='utf-8')
            summary = json.loads(
                report.split('```json static-audit-summary\n')[1].split('\n```')[0])
            self.assertEqual(summary['interface_denominator'], 1)
            self.assertEqual(summary['interface_closed_count'], 0)
            self.assertEqual(summary['interface_analysis_status'], '0/1')
            self.assertEqual(summary['semantic_unit_denominator'], 12)
            self.assertEqual(summary['semantic_unit_closed_count'], 1)
            self.assertEqual(summary['semantic_unit_analysis_status'], '1/12')
            self.assertEqual(summary['full_analysis_status'], 'partial')
            self.assertEqual(
                summary['route_bypass_method_catalog']['unresolved_method_count'], 11)

    def test_rejects_ambiguous_method_family_ids(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self.build_delivery(root)
            matrix_path = root / 'coverage_matrix.csv'
            with matrix_path.open(newline='', encoding='utf-8') as stream:
                import csv
                rows = list(csv.DictReader(stream))
            rows[1]['sub_item_id'] = 'mf01'
            with matrix_path.open('w', newline='', encoding='utf-8') as stream:
                writer = csv.DictWriter(stream, fieldnames=list(COLUMNS), lineterminator='\n')
                writer.writeheader()
                writer.writerows(rows)
            run = subprocess.run([sys.executable, str(SCRIPT), '--root', str(root)],
                                  text=True, capture_output=True)
            self.assertEqual(run.returncode, 2)
            self.assertIn('frozen vuln_route_bypass method families', run.stderr)

    def test_rejects_handwritten_csv_that_changes_field_count(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            row = ['mf01', 'route_method_surface', 'route-access-dispatch-methods',
                   'mf01', 'route_method_surface.md#mf01', 'group-mf01', 'analyzed',
                   'candidate', 'trace-mf01', 'path_normalization',
                   'raw path gate, resolver normalizes', '["host"]', '["point"]', '[]', '',
                   'vuln_route_bypass', 'audit']
            lines = [','.join(COLUMNS)]
            for index in range(1, 13):
                copy = list(row)
                copy[0] = f'mf{index:02d}'
                lines.append(','.join(copy))
            # The comma in copy[10] is intentionally unquoted, so every line has
            # 18 physical CSV fields while the header declares 17.
            (root / 'coverage_matrix.csv').write_text('\n'.join(lines) + '\n', encoding='utf-8')
            (root / 'coverage_reconciliation.json').write_text(
                '{"schema":"vuln-static-audit/v1","groups":[],"gaps":[],"declared_summary":{}}',
                encoding='utf-8')
            (root / 'analysis_report.md').write_text(
                '```json static-audit-summary\n{}\n```', encoding='utf-8')
            run = subprocess.run([sys.executable, str(SCRIPT), '--root', str(root)],
                                 text=True, capture_output=True)
            self.assertEqual(run.returncode, 2)
            self.assertIn('expected 17', run.stderr)

    def test_candidate_without_separator_package_is_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self.build_delivery(root)
            (root / 'points' / 'route-mf01-relative-path' / 'point.json').unlink()
            run = subprocess.run([sys.executable, str(SCRIPT), '--root', str(root)],
                                 text=True, capture_output=True)
            self.assertEqual(run.returncode, 2)
            self.assertIn('candidate point route-mf01-relative-path', run.stderr)


if __name__ == '__main__':
    unittest.main()
