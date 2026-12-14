"""CI routing regression without application imports or infrastructure."""

import importlib.util
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

SCRIPT = Path(__file__).resolve().parents[1] / "ci_scope.py"
spec = importlib.util.spec_from_file_location("ci_scope", SCRIPT)
assert spec and spec.loader
ci = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ci)


class ScopeTests(unittest.TestCase):
    def test_fiscal_only(self):
        # packages/dfe was retired from this checkout (canonical FISC repo owns it).
        # Unknown/historical fiscal paths fall back to conservative shared scope.
        self.assertEqual(
            ci.classify(["packages/dfe/src/plugin.py", "packages/dfe/tests/test_xml.py"]),
            ci.ALL,
        )

    def test_iic_only(self):
        self.assertEqual(
            ci.classify(["iic_copilot/main.py", "frontend/src/App.tsx"]),
            {"core": False, "iic": True, "fisc": False},
        )

    def test_shared_and_unknown_run_everything(self):
        for path in [
            "packages/core/src/app/a.py",
            "packages/core-ui/src/a.tsx",
            "uv.lock",
            "package-lock.json",
            "architecture/boundaries.toml",
            "new-runtime.conf",
            "data/sample_docs/corpus.md",
            "packages/core/src/app/prompt.md",
            "frontend/package.json",
        ]:
            with self.subTest(path=path):
                self.assertEqual(ci.classify([path]), ci.ALL)

    def test_distributed_documentation_runs_shared_checks(self):
        for path in [
            "packages/core/README.md",
            "packages/core-ui/README.md",
            "packages/core/docs/OPERATIONS.md",
        ]:
            with self.subTest(path=path):
                self.assertEqual(ci.classify([path]), ci.ALL)

    def test_dashboards_run_shared_checks_before_deploy_classification(self):
        for path in [
            "deploy/grafana/dashboards/overview.json",
            "deploy/grafana/dashboards/new-dashboard.json",
        ]:
            with self.subTest(path=path):
                self.assertEqual(ci.classify([path]), ci.ALL)
        self.assertEqual(
            ci.classify(["deploy/kyma/deployment.yaml"]),
            {"core": False, "iic": True, "fisc": False},
        )

    def test_documentation_only(self):
        self.assertFalse(
            any(
                ci.classify(
                    [
                        "README.md",
                        "docs/A.md",
                        "packages/core/docs/DISTRIBUTION.md",
                    ]
                ).values()
            )
        )

    def test_mixed_products(self):
        # fiscal product snapshot removed from this checkout; unknown paths are conservative.
        self.assertEqual(
            ci.classify(["iic_copilot/main.py", "packages/dfe/src/main.py"]),
            ci.ALL,
        )

    def test_manual_schedule_and_missing_base(self):
        for event in ["workflow_dispatch", "schedule", "push"]:
            self.assertEqual(ci.select({}, event, "a" * 40), ci.ALL)
        self.assertEqual(ci.select({"before": "0" * 40}, "push", "a" * 40), ci.ALL)

    def test_unavailable_git_base(self):
        with patch.object(ci, "git", side_effect=subprocess.CalledProcessError(1, "git")):
            self.assertEqual(ci.select({"before": "b" * 40}, "push", "a" * 40), ci.ALL)

    def test_actual_git_diff_includes_deleted_and_renamed_paths(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)

            def git(*args):
                return subprocess.check_output(["git", "-C", str(root), *args], text=True).strip()

            git("init", "-q")
            git("config", "user.email", "ci@example.invalid")
            git("config", "user.name", "CI test")
            old = root / "legacy_pkg/src"
            old.mkdir(parents=True)
            (old / "tool.py").write_text("sample")
            git("add", ".")
            git("commit", "-qm", "before")
            base = git("rev-parse", "HEAD")
            (root / "iic_copilot").mkdir()
            (old / "tool.py").rename(root / "iic_copilot/tool.py")
            git("add", "-A")
            git("commit", "-qm", "move into product")
            head = git("rev-parse", "HEAD")
            with patch.object(ci, "git", side_effect=git):
                # retired/unknown legacy path is conservative (core=True), iic path is selected
                self.assertEqual(
                    ci.select({"before": base}, "push", head),
                    {"core": True, "iic": True, "fisc": True},
                )
                event = {"pull_request": {"base": {"sha": base}, "head": {"sha": head}}}
                self.assertEqual(
                    ci.select(event, "pull_request", head),
                    {"core": True, "iic": True, "fisc": True},
                )


if __name__ == "__main__":
    unittest.main()
