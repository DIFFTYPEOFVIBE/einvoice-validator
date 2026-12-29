#!/usr/bin/env python3
"""Unit tests for the ruleset-drift workflow guard logic."""

from __future__ import annotations

import os
import stat
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from scripts.workflow_guard_lib import (  # noqa: E402
    EXPECTED_ACTIONLINT_VERSION,
    EXPECTED_SHELLCHECK_VERSION,
    SHELLCHECK_ARCHITECTURES,
    run_workflow_guard,
    verify_actionlint_checksum,
    verify_actionlint_version,
    verify_drift_check_steps,
    verify_permissions_block,
    verify_script_executables,
    verify_shellcheck_checksum,
    verify_shellcheck_version,
)


class WorkflowGuardTests(unittest.TestCase):
    def _base_workflow(self) -> dict:
        return {
            "permissions": {"contents": "read"},
            "jobs": {
                "verify-main-rulesets": {
                    "permissions": {"contents": "read"},
                    "steps": [
                        {"name": "Checkout", "uses": "actions/checkout@v4"},
                        {
                            "name": "Drift check",
                            "env": {
                                "GH_TOKEN": "${{ secrets.GITHUB_TOKEN }}",
                                "RULESETS_DIR": "config/rulesets",
                            },
                            "run": "./scripts/check_main_rulesets.sh",
                        },
                    ],
                }
            },
        }

    def test_valid_workflow_passes(self) -> None:
        wf = self._base_workflow()
        self.assertEqual(verify_permissions_block("ruleset-drift.yml", wf), [])
        self.assertEqual(verify_drift_check_steps("ruleset-drift.yml", wf), [])

    def test_rejects_invalid_job_permissions(self) -> None:
        for bad_perms in ("write-all", "read-all", None, {"actions": "write"}, {"contents": "admin"}):
            with self.subTest(bad_perms=bad_perms):
                wf = self._base_workflow()
                wf["jobs"]["verify-main-rulesets"]["permissions"] = bad_perms
                failures = verify_permissions_block("ruleset-drift.yml", wf)
                self.assertTrue(failures)

    def test_rejects_missing_checkout_before_drift_script(self) -> None:
        wf = self._base_workflow()
        wf["jobs"]["verify-main-rulesets"]["steps"] = [wf["jobs"]["verify-main-rulesets"]["steps"][1]]
        failures = verify_drift_check_steps("ruleset-drift.yml", wf)
        self.assertTrue(any("actions/checkout" in msg for msg in failures))

    def test_actionlint_version_pinned_to_1_7_7(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            wf_path = Path(tmp) / "ruleset-drift.yml"
            wf_path.write_text(f'ACTIONLINT_VERSION="{EXPECTED_ACTIONLINT_VERSION}"\n', encoding="utf-8")
            self.assertEqual(verify_actionlint_version(wf_path), [])

            wf_path.write_text('ACTIONLINT_VERSION="1.7.8"\n', encoding="utf-8")
            self.assertTrue(verify_actionlint_version(wf_path))

    def test_shellcheck_version_pinned_to_v0_10_0(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            wf_path = Path(tmp) / "ruleset-drift.yml"
            wf_path.write_text(f'SHELLCHECK_VERSION="{EXPECTED_SHELLCHECK_VERSION}"\n', encoding="utf-8")
            self.assertEqual(verify_shellcheck_version(wf_path), [])

            wf_path.write_text('SHELLCHECK_VERSION="latest"\n', encoding="utf-8")
            failures = verify_shellcheck_version(wf_path)
            self.assertTrue(any("Floating SHELLCHECK_VERSION" in msg for msg in failures))

            wf_path.write_text('SHELLCHECK_VERSION="v0.9.0"\n', encoding="utf-8")
            failures = verify_shellcheck_version(wf_path)
            self.assertTrue(any("must be pinned to 'v0.10.0'" in msg for msg in failures))

            wf_path.write_text('SHELLCHECK_VERSION="v0.10.0"\nSHELLCHECK_VERSION="v0.9.0"\n', encoding="utf-8")
            failures = verify_shellcheck_version(wf_path)
            self.assertTrue(any("Conflicting SHELLCHECK_VERSION assignments" in msg for msg in failures))


    def test_checksum_guards_and_duplicates(self) -> None:
        valid_sha = "023070a287cd8cccd71515fedc843f1985bf96c436b7effaecce67290e7e0757"
        with tempfile.TemporaryDirectory() as tmp:
            wf_path = Path(tmp) / "ruleset-drift.yml"

            wf_path.write_text(
                f'ACTIONLINT_ARCH="linux_amd64"\nACTIONLINT_SHA256="{valid_sha}"\n',
                encoding="utf-8",
            )
            self.assertEqual(verify_actionlint_checksum("linux_amd64", wf_path), [])

            wf_path.write_text(
                'ACTIONLINT_ARCH="linux_arm64"\nACTIONLINT_SHA256="<REPLACE_WITH_LINUX_ARM64_SHA256>"\n',
                encoding="utf-8",
            )
            self.assertTrue(verify_actionlint_checksum("linux_arm64", wf_path))

            wf_path.write_text(
                f'ACTIONLINT_ARCH="linux_amd64"\nACTIONLINT_ARCH="linux_amd64"\nACTIONLINT_SHA256="{valid_sha}"\n',
                encoding="utf-8",
            )
            failures = verify_actionlint_checksum("linux_amd64", wf_path)
            self.assertTrue(any("Duplicate linux_amd64 ACTIONLINT_ARCH lines" in msg for msg in failures))

    def test_executable_check_catches_non_executable_lib_script(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "scripts"
            (root / "lib").mkdir(parents=True)
            top_script = root / "check_main_rulesets.sh"
            lib_script = root / "lib" / "normalize.sh"
            top_script.write_text("#!/usr/bin/env bash\n", encoding="utf-8")
            lib_script.write_text("#!/usr/bin/env bash\n", encoding="utf-8")
            os.chmod(top_script, 0o755)
            os.chmod(lib_script, 0o644)

            # Windows NTFS does not assign POSIX execute permission bits via os.chmod.
            if sys.platform == "win32":
                orig_stat = Path.stat

                def fake_stat(self_path: Path, *args, **kwargs):
                    st = orig_stat(self_path, *args, **kwargs)
                    if self_path.resolve() == top_script.resolve():
                        return os.stat_result((st.st_mode | stat.S_IXUSR, *st[1:]))
                    return st

                with mock.patch.object(Path, "stat", fake_stat):
                    count, failures = verify_script_executables(root, check_permissions=True)
            else:
                count, failures = verify_script_executables(root, check_permissions=True)

            self.assertEqual(count, 2)
            self.assertEqual(len(failures), 1)

    def test_windows_skips_posix_execute_bit_check_by_default(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "scripts"
            (root / "lib").mkdir(parents=True)
            (root / "check_main_rulesets.sh").write_text("#!/usr/bin/env bash\n", encoding="utf-8")
            (root / "lib" / "normalize.sh").write_text("#!/usr/bin/env bash\n", encoding="utf-8")

            # With check_permissions=False (the default on win32), permissions check is skipped
            count, failures = verify_script_executables(root, check_permissions=False)
            self.assertEqual(count, 2)
            self.assertEqual(failures, [])

    def test_run_workflow_guard_on_repo(self) -> None:
        count, failures = run_workflow_guard(REPO_ROOT)
        self.assertEqual(failures, [])
        self.assertGreaterEqual(count, 14)


class DeployProductionGuardTests(unittest.TestCase):
    def test_deploy_permissions_and_drift_check_wiring(self) -> None:
        wf = {
            "permissions": {"contents": "read"},
            "jobs": {
                "deploy": {
                    "permissions": {"contents": "write"},
                    "steps": [
                        {"name": "Checkout", "uses": "actions/checkout@v4"},
                        {
                            "name": "Verify rulesets",
                            "env": {
                                "GH_TOKEN": "${{ secrets.GITHUB_TOKEN }}",
                                "RULESETS_DIR": "config/rulesets/",
                            },
                            "run": "./scripts/check_main_rulesets.sh",
                        },
                    ],
                }
            },
        }
        self.assertEqual(verify_permissions_block("deploy-production.yml", wf), [])
        self.assertEqual(verify_drift_check_steps("deploy-production.yml", wf), [])


class ShellcheckGuardTests(unittest.TestCase):
    def test_verify_shellcheck_version_pinning(self) -> None:
        bad_cases = (
            ("missing", 'ACTIONLINT_VERSION="1.7.7"\n', "Missing SHELLCHECK_VERSION"),
            ("floating_latest", 'SHELLCHECK_VERSION="latest"\n', "Floating SHELLCHECK_VERSION"),
            ("floating_stable", "SHELLCHECK_VERSION=stable\n", "Floating SHELLCHECK_VERSION"),
            ("bumped_version", 'SHELLCHECK_VERSION="v0.9.0"\n', "must be pinned"),
            (
                "conflicting_override",
                'SHELLCHECK_VERSION="v0.10.0"\nSHELLCHECK_VERSION="v0.11.0"\n',
                "Conflicting SHELLCHECK_VERSION",
            ),
        )

        with tempfile.TemporaryDirectory() as tmp:
            wf_path = Path(tmp) / "ruleset-drift.yml"

            for case_name, snippet, expected_substr in bad_cases:
                with self.subTest(case=case_name):
                    wf_path.write_text(snippet, encoding="utf-8")
                    failures = verify_shellcheck_version(wf_path)
                    self.assertTrue(
                        any(expected_substr in msg for msg in failures),
                        f"Expected {expected_substr!r} in {failures!r}",
                    )

            with self.subTest(case="pinned_with_comment"):
                wf_path.write_text(
                    f'SHELLCHECK_VERSION="{EXPECTED_SHELLCHECK_VERSION}" # pinned release\n',
                    encoding="utf-8",
                )
                self.assertEqual(verify_shellcheck_version(wf_path), [])

    def test_verify_shellcheck_checksum(self) -> None:
        valid_sha = "0123456789abcdef" * 4
        with tempfile.TemporaryDirectory() as tmp:
            wf_path = Path(tmp) / "ruleset-drift.yml"

            for arch in SHELLCHECK_ARCHITECTURES:
                with self.subTest(arch=arch, case="valid"):
                    wf_path.write_text(
                        f'SHELLCHECK_ARCH="{arch}"\nSHELLCHECK_SHA256="{valid_sha}"\n',
                        encoding="utf-8",
                    )
                    self.assertEqual(verify_shellcheck_checksum(arch, wf_path), [])

                with self.subTest(arch=arch, case="placeholder"):
                    wf_path.write_text(
                        f'SHELLCHECK_ARCH="{arch}"\nSHELLCHECK_SHA256="<REPLACE_WITH_SHA256>"\n',
                        encoding="utf-8",
                    )
                    failures = verify_shellcheck_checksum(arch, wf_path)
                    self.assertTrue(any("Placeholder detected" in msg for msg in failures))

                with self.subTest(arch=arch, case="duplicate"):
                    wf_path.write_text(
                        f'SHELLCHECK_ARCH="{arch}"\nSHELLCHECK_SHA256="{valid_sha}"\n'
                        f'SHELLCHECK_ARCH="{arch}"\nSHELLCHECK_SHA256="{valid_sha}"\n',
                        encoding="utf-8",
                    )
                    failures = verify_shellcheck_checksum(arch, wf_path)
                    self.assertTrue(any("Duplicate" in msg for msg in failures))


if __name__ == "__main__":
    unittest.main(verbosity=2)
