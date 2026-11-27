"""Relocation, fixed reference routing and share-package safety. No API requests."""
import json
from pathlib import Path
import shutil
import tempfile
import unittest

import asset_registry as assets
import package_skill


class PortableAssetTests(unittest.TestCase):
    def test_relocated_assets_require_no_author_paths(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder) / 'different device package'
            shutil.copytree(assets.ROOT / 'assets', root / 'assets')
            data = assets.verify_assets(root)
            self.assertEqual(len(data['files']), 16)
            paths, prompt = assets.analysis_context('reverse', 'sachet', [], 'Analyze current clip', root)
            self.assertEqual(paths, [(root / 'assets/product/sealed-packet-hand.jpg').resolve()])
            self.assertIn('Burdock Root Extract', prompt)
            self.assertNotIn(str(assets.ROOT), prompt)
            (root / 'assets/product/sealed-packet-hand.jpg').write_bytes(b'damaged')
            with self.assertRaisesRegex(ValueError, 'changed or damaged'):
                assets.verify_assets(root)

    def test_detection_anchors_are_never_generation_product_refs(self):
        anchors = set(assets.by_role('competitor_detection_only'))
        with tempfile.TemporaryDirectory() as folder:
            copied = Path(folder) / 'pretend-product.jpg'
            shutil.copyfile(next(iter(anchors)), copied)
            with self.assertRaisesRegex(ValueError, 'never generation'):
                assets.assert_generation_safe([copied])
            with self.assertRaises(ValueError):
                assets.analysis_context('reverse', 'box', [copied], 'Reverse')

    def test_only_active_gemini_roles_have_contexts(self):
        for stage in ('general', 'detection', 'qa', 'final-audit', 'audio', 'audio-qa'):
            with self.subTest(stage=stage), self.assertRaisesRegex(ValueError, 'gemini_detect.py'):
                assets.analysis_context(stage, None, [], 'Request')

    def test_phone_reverse_uses_embedded_page_and_preserves_dynamic_person(self):
        with tempfile.TemporaryDirectory() as folder:
            person = Path(folder) / 'current-person.jpg'
            person.write_bytes(b'current-frame')
            references, prompt = assets.analysis_context('reverse', 'screen_page', [person], 'Reverse')
            self.assertEqual(references[0], person.resolve())
            self.assertIn(assets.ROOT / 'assets/lymphloop-product-detail-page.png', references)
            self.assertNotIn(assets.ROOT / 'assets/lymphloop-liquid-color.jpg', references)
            self.assertIn('current_task_evidence', prompt)

    def test_complete_package_fixed_files_and_no_device_runtime(self):
        selected = dict(package_skill.files(package_skill.ROOT))
        self.assertTrue(set(assets.CATALOG).issubset(selected))
        self.assertIn('assets/manifest.json', selected)
        self.assertIn('scripts/transcribe_audio.py', selected)
        self.assertIn('scripts/bootstrap.py', selected)
        self.assertFalse(any(part in path.split('/') for path in selected for part in ['.venv', '.runtime', '.env', '__pycache__']))
        for row in json.loads(selected['assets/manifest.json'])['files']:
            self.assertEqual(assets.hashlib.sha256(selected[row['path']]).hexdigest(), row['sha256'])


if __name__ == '__main__':
    unittest.main()


class DisplayNameVersionTests(unittest.TestCase):
    def test_display_name_carries_skill_version(self):
        """The Codex skill list shows agents/openai.yaml display_name; it said v7.0.0 while the skill was 7.4.0."""
        import re
        root = Path(__file__).resolve().parents[1]
        version = re.search(r'version: "([0-9.]+)"', (root / 'SKILL.md').read_text(encoding='utf-8')).group(1)
        display = re.search(r'display_name: "([^"]+)"', (root / 'agents/openai.yaml').read_text(encoding='utf-8')).group(1)
        self.assertTrue(display.endswith('v' + version), display)
