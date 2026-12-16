"""Tests for modular plugin discovery, theme sync, and new studio scaffolding."""

import tempfile
import unittest
from pathlib import Path

from core.studio_registry import discover_studios, scaffold_studio
from shared_ui import create_studio_app, create_studio_config, sync_shared_theme


class FrameworkModularityTests(unittest.TestCase):
    def test_discover_existing_studio_plugins(self):
        manifests = discover_studios()
        ids = {m.studio_id for m in manifests}
        self.assertEqual(
            ids,
            {"legacy_doc_studio", "retail_recommender_studio", "research_insight_studio"},
        )
        for m in manifests:
            studio_dir = Path(m.directory)
            self.assertTrue((studio_dir / "rxconfig.py").is_file())
            self.assertTrue((studio_dir / m.app_name / f"{m.app_name}.py").is_file())

    def test_scaffold_new_studio_and_sync_theme(self):
        with tempfile.TemporaryDirectory() as td:
            apps_dir = Path(td) / "apps"
            apps_dir.mkdir(parents=True, exist_ok=True)
            dest = scaffold_studio(
                studio_id="audit_copilot",
                title="Audit Copilot",
                subtitle="Compliance Explorer",
                frontend_port=8512,
                apps_dir=apps_dir,
            )
            self.assertTrue((dest / "studio.json").is_file())
            self.assertTrue((dest / "rxconfig.py").is_file())
            self.assertTrue((dest / "audit_copilot_app" / "audit_copilot_app.py").is_file())
            self.assertTrue((dest / "assets" / "theme.css").is_file())

            discovered = discover_studios(apps_dir=apps_dir)
            self.assertEqual(len(discovered), 1)
            self.assertEqual(discovered[0].studio_id, "audit_copilot")
            self.assertEqual(discovered[0].frontend_port, 8512)
            self.assertEqual(discovered[0].backend_port, 8513)

            css_url = sync_shared_theme(dest)
            self.assertEqual(css_url, "/theme.css")

            cfg = create_studio_config("audit_copilot_app", 8512, 8513)
            self.assertEqual(cfg.frontend_port, 8512)
            app = create_studio_app(dest)
            self.assertIn("/theme.css", app.stylesheets)


if __name__ == "__main__":
    unittest.main()
