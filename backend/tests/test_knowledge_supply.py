"""Task supply bindings can adopt an explicit generation refresh."""

import json
from pathlib import Path
import tempfile
import unittest

from plumb.adapters.knowledge_supply import KnowledgeSupply, KnowledgeError


def mount_supply(directory: Path, *, product_id: str):
    products = directory / 'products' / product_id
    experts = products / 'experts'
    experts.mkdir(parents=True)
    index = experts / 'INDEX.json'
    index.write_text(json.dumps({'mounted': True}), encoding='utf-8')
    notes = products
    (notes / 'constraints.md').write_text('constraints\n', encoding='utf-8')
    (notes / 'pitfalls.md').write_text('pitfalls\n', encoding='utf-8')
    return {
        'status': 'mounted', 'workspace': str(directory), 'kb': str(directory / 'kb'),
        'index_ref': str(index), 'expert_count': 1,
        'product_notes': {
            'constraints': str(notes / 'constraints.md'),
            'pitfalls': str(notes / 'pitfalls.md'),
        },
    }


class KnowledgeSupplyBindingTest(unittest.TestCase):
    def test_existing_task_can_adopt_active_generation(self):
        with tempfile.TemporaryDirectory() as directory:
            supply = KnowledgeSupply(Path(directory), mount_fn=mount_supply)
            original = supply(product_id='akana-api-platform')
            supply.begin_task(product_id='akana-api-platform', task_id='task-82')
            refreshed = supply.refresh(product_id='akana-api-platform')
            adopted = supply.adopt_active_for_task(
                product_id='akana-api-platform', task_id='task-82')

            self.assertEqual(adopted['supply']['generation_id'],
                             refreshed['supply']['generation_id'])
            self.assertNotEqual(adopted['supply']['generation_id'],
                                original['supply']['generation_id'])
            self.assertEqual(
                supply.begin_task(product_id='akana-api-platform', task_id='task-82')['supply']['generation_id'],
                refreshed['supply']['generation_id'])

    def test_adoption_requires_an_active_generation(self):
        supply = KnowledgeSupply(Path('/tmp') / 'plumb-missing-supply')
        with self.assertRaises(KnowledgeError):
            supply.adopt_active_for_task(product_id='akana-api-platform', task_id='task-82')


if __name__ == '__main__':
    unittest.main()
