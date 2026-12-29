#!/usr/bin/env python3
"""Shared validation helpers for GitHub Actions ruleset governance workflows."""

from __future__ import annotations

import re
import stat
import sys
from pathlib import Path
from typing import Any

try:
    import yaml  # type: ignore
except ImportError as exc:  # pragma: no cover
    raise SystemExit("ERROR: PyYAML is required to validate workflow syntax.") from exc

EXPECTED_ACTIONLINT_VERSION = "1.7.7"
EXPECTED_SHELLCHECK_VERSION = "v0.10.0"
FLOATING_VERSION_TOKENS = frozenset({"latest", "stable", "main", "master", "head"})
EXPECTED_RULESETS_DIR = "config/rulesets"
ALLOWED_WRITE_SCOPES = frozenset({"contents"})
FORBIDDEN_STRING_GRANTS = frozenset({"write-all", "read-all"})
PLACEHOLDER_TOKENS = ("REPLACE_WITH", "PLACEHOLDER", "TODO", "FIXME", "CHANGEME", "<", ">")

REQUIRED_WORKFLOW_PATHS = frozenset(
    {
        "config/rulesets/**",
        ".github/actionlint.yaml",
        ".github/workflows/ruleset-drift.yml",
        ".github/workflows/deploy-production.yml",
        "scripts/export_main_rulesets.sh",
        "scripts/check_main_rulesets.sh",
        "scripts/check_ruleset_baselines_normalized.sh",
        "scripts/test_ruleset_slug.sh",
        "scripts/test_ruleset_normalize.sh",
        "scripts/test_ruleset_slug_collision.sh",
        "scripts/test_workflow_guard.py",
        "scripts/workflow_guard_lib.py",
        "scripts/lib/**",
    }
)

ACTIONLINT_VERSION_PATTERN = re.compile(
    r"^\s*ACTIONLINT_VERSION=[\"']?([^\"'\s#\n]+)[\"']?\s*$",
    re.MULTILINE,
)
SHELLCHECK_VERSION_PATTERN = re.compile(
    r"^\s*SHELLCHECK_VERSION=[\"']?([^\"'\s#\n]+)[\"']?\s*(?:#.*)?$",
    re.MULTILINE,
)
HEX_SHA256_PATTERN = re.compile(r"^[0-9a-f]{64}$")
SCRIPT_PATTERN = re.compile(r"(^|[\s/])scripts/check_main_rulesets\.sh(\s|$)")
CHECKOUT_PATTERN = re.compile(r"^actions/checkout(@|$)")


def load_workflow(path: Path) -> dict[str, Any]:
    if not path.is_file():
        raise FileNotFoundError(f"Missing workflow file {path}.")
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError(f"Workflow root in {path} must be a mapping.")
    return data


def arch_label_pattern(arch: str) -> re.Pattern[str]:
    return re.compile(
        rf"^\s*ACTIONLINT_ARCH=[\"']?{re.escape(arch)}[\"']?\s*(?:#.*)?$",
        re.MULTILINE,
    )


def arch_block_pattern(arch: str) -> re.Pattern[str]:
    return re.compile(
        rf"ACTIONLINT_ARCH=[\"']?{re.escape(arch)}[\"']?.*?ACTIONLINT_SHA256=[\"']?([^\"'\s\n]+)[\"']?",
        re.DOTALL,
    )


def verify_actionlint_version(
    workflow_path: Path,
    expected_version: str = EXPECTED_ACTIONLINT_VERSION,
) -> list[str]:
    content = workflow_path.read_text(encoding="utf-8")
    matches = ACTIONLINT_VERSION_PATTERN.findall(content)
    if not matches:
        return [f"Missing ACTIONLINT_VERSION assignment in '{workflow_path}'."]

    failures: list[str] = []
    for version in matches:
        if version != expected_version:
            failures.append(
                f"ACTIONLINT_VERSION in '{workflow_path}' must be pinned to "
                f"'{expected_version}' (found '{version}')."
            )
    return failures


def verify_shellcheck_version(
    workflow_path: Path,
    expected_version: str = EXPECTED_SHELLCHECK_VERSION,
) -> list[str]:
    content = workflow_path.read_text(encoding="utf-8")
    matches = [m.strip() for m in SHELLCHECK_VERSION_PATTERN.findall(content)]
    if not matches:
        return [f"Missing SHELLCHECK_VERSION assignment in '{workflow_path}'."]

    failures: list[str] = []
    if len(set(matches)) > 1:
        failures.append(
            f"Conflicting SHELLCHECK_VERSION assignments in '{workflow_path}': {matches}."
        )

    for version in matches:
        lowered = version.lower()
        if lowered in FLOATING_VERSION_TOKENS:
            failures.append(
                f"Floating SHELLCHECK_VERSION '{version}' is not allowed in '{workflow_path}'."
            )
        elif version != expected_version:
            failures.append(
                f"SHELLCHECK_VERSION in '{workflow_path}' must be pinned to "
                f"'{expected_version}' (found '{version}')."
            )
    return failures


def verify_actionlint_checksum(arch: str, workflow_path: Path) -> list[str]:
    content = workflow_path.read_text(encoding="utf-8")
    arch_matches = list(arch_label_pattern(arch).finditer(content))
    block_matches = list(arch_block_pattern(arch).finditer(content))

    if not arch_matches and not block_matches:
        return [f"Missing {arch} ACTIONLINT_SHA256 assignment in '{workflow_path}'."]

    failures: list[str] = []
    if len(arch_matches) > 1:
        failures.append(
            f"Duplicate {arch} ACTIONLINT_ARCH lines ({len(arch_matches)}) found in '{workflow_path}'."
        )
    if len(block_matches) > 1:
        failures.append(
            f"Duplicate {arch} checksum blocks ({len(block_matches)}) found in '{workflow_path}'."
        )
    if not block_matches:
        failures.append(f"Missing {arch} ACTIONLINT_SHA256 assignment in '{workflow_path}'.")
        return failures

    for match in block_matches:
        digest = match.group(1).strip()
        if any(token in digest.upper() for token in PLACEHOLDER_TOKENS):
            failures.append(f"Placeholder detected in {arch} ACTIONLINT_SHA256 ({digest!r}).")
        elif not HEX_SHA256_PATTERN.match(digest):
            failures.append(
                f"Invalid {arch} ACTIONLINT_SHA256 digest ({digest!r}); "
                "expected a 64-character lowercase hex SHA-256."
            )
    return failures


SHELLCHECK_ARCHITECTURES = ("linux_amd64", "linux_arm64")


def shellcheck_arch_label_pattern(arch: str) -> re.Pattern[str]:
    return re.compile(
        rf"^\s*SHELLCHECK_ARCH=[\"']?{re.escape(arch)}[\"']?\s*(?:#.*)?$",
        re.MULTILINE,
    )


def shellcheck_arch_block_pattern(arch: str) -> re.Pattern[str]:
    return re.compile(
        rf"SHELLCHECK_ARCH=[\"']?{re.escape(arch)}[\"']?.*?SHELLCHECK_SHA256=[\"']?([^\"'\s\n]+)[\"']?",
        re.DOTALL,
    )


def verify_shellcheck_checksum(arch: str, workflow_path: Path) -> list[str]:
    content = workflow_path.read_text(encoding="utf-8")
    arch_matches = list(shellcheck_arch_label_pattern(arch).finditer(content))
    block_matches = list(shellcheck_arch_block_pattern(arch).finditer(content))

    if not arch_matches and not block_matches:
        return [f"Missing {arch} SHELLCHECK_SHA256 assignment in '{workflow_path}'."]

    failures: list[str] = []
    if len(arch_matches) > 1:
        failures.append(
            f"Duplicate {arch} SHELLCHECK_ARCH lines ({len(arch_matches)}) found in '{workflow_path}'."
        )
    if len(block_matches) > 1:
        failures.append(
            f"Duplicate {arch} checksum blocks ({len(block_matches)}) found in '{workflow_path}'."
        )
    if not block_matches:
        failures.append(f"Missing {arch} SHELLCHECK_SHA256 assignment in '{workflow_path}'.")
        return failures

    for match in block_matches:
        digest = match.group(1).strip()
        if any(token in digest.upper() for token in PLACEHOLDER_TOKENS):
            failures.append(f"Placeholder detected in {arch} SHELLCHECK_SHA256 ({digest!r}).")
        elif not HEX_SHA256_PATTERN.match(digest):
            failures.append(
                f"Invalid {arch} SHELLCHECK_SHA256 digest ({digest!r}); "
                "expected a 64-character lowercase hex SHA-256."
            )
    return failures


def verify_actionlint_config(config_path: Path) -> list[str]:
    if not config_path.is_file():
        return [f"Missing required actionlint config file '{config_path}' on disk."]
    try:
        data = yaml.safe_load(config_path.read_text(encoding="utf-8"))
    except yaml.YAMLError as exc:
        return [f"Invalid YAML in '{config_path}': {exc}"]
    if not isinstance(data, dict):
        return [f"Actionlint config root in '{config_path}' must be a mapping."]
    return []


def audit_permissions_mapping(
    label: str,
    perms: object,
    *,
    allow_empty_dict: bool = False,
) -> list[str]:
    failures: list[str] = []

    if isinstance(perms, str):
        normalized = perms.strip().lower()
        if normalized in FORBIDDEN_STRING_GRANTS:
            failures.append(f"{label} must not use broad string permissions '{perms}'.")
        else:
            failures.append(f"{label} must define a scoped 'permissions' mapping, not '{perms}'.")
        return failures

    if not isinstance(perms, dict):
        return [f"{label} 'permissions' must be a mapping, not {type(perms).__name__}."]

    if not perms and not allow_empty_dict:
        return [f"{label} must define a non-empty 'permissions' mapping."]

    for scope, level in perms.items():
        scope_name = str(scope).strip()
        level_name = str(level or "").strip().lower()
        if level_name == "write" and scope_name not in ALLOWED_WRITE_SCOPES:
            failures.append(f"{label} grants overly broad write permission on '{scope_name}'.")
        elif level_name not in {"read", "write", "none"}:
            failures.append(f"{label} has invalid permission level '{level}' for '{scope_name}'.")

    return failures


def verify_permissions_block(workflow_name: str, data: dict[str, Any]) -> list[str]:
    failures: list[str] = []
    top_perms = data.get("permissions")

    if top_perms is None:
        failures.append(f"{workflow_name} must define a top-level 'permissions' mapping.")
    else:
        failures.extend(audit_permissions_mapping(workflow_name, top_perms, allow_empty_dict=False))

    jobs = data.get("jobs")
    if isinstance(jobs, dict):
        for job_name, job in jobs.items():
            if not isinstance(job, dict) or "permissions" not in job:
                continue
            job_perms = job.get("permissions")
            if job_perms is None:
                failures.append(f"{workflow_name} job '{job_name}' has null 'permissions'.")
                continue
            failures.extend(
                audit_permissions_mapping(
                    f"{workflow_name} job '{job_name}'",
                    job_perms,
                    allow_empty_dict=True,
                )
            )

    return failures


def verify_drift_check_steps(workflow_name: str, data: dict[str, Any]) -> list[str]:
    matched_steps: list[str] = []
    failures: list[str] = []

    for job_name, job in (data.get("jobs") or {}).items():
        if not isinstance(job, dict):
            continue

        seen_checkout = False
        for idx, step in enumerate(job.get("steps") or []):
            if not isinstance(step, dict):
                continue

            uses = str(step.get("uses") or "").strip()
            if CHECKOUT_PATTERN.match(uses):
                seen_checkout = True

            run_block = step.get("run")
            if not (isinstance(run_block, str) and SCRIPT_PATTERN.search(run_block)):
                continue

            step_label = step.get("name") or f"step[{idx}]"
            matched_steps.append(f"{job_name}/{step_label}")

            if not seen_checkout:
                failures.append(
                    f"{workflow_name} job '{job_name}' step '{step_label}' "
                    "must run actions/checkout before scripts/check_main_rulesets.sh."
                )

            step_env = step.get("env")
            if not isinstance(step_env, dict):
                step_env = {}

            if not str(step_env.get("GH_TOKEN", "")).strip():
                failures.append(
                    f"{workflow_name} job '{job_name}' step '{step_label}' is missing GH_TOKEN."
                )

            raw_dir = step_env.get("RULESETS_DIR")
            normalized_dir = str(raw_dir or "").strip().rstrip("/")
            if normalized_dir != EXPECTED_RULESETS_DIR:
                failures.append(
                    f"{workflow_name} job '{job_name}' step '{step_label}' "
                    f"must set RULESETS_DIR='{EXPECTED_RULESETS_DIR}' (got {raw_dir!r})."
                )

    if not matched_steps:
        failures.append(f"{workflow_name} must invoke scripts/check_main_rulesets.sh in a job step.")

    return failures


def verify_script_executables(
    scripts_dir: Path,
    *,
    check_permissions: bool | None = None,
) -> tuple[int, list[str]]:
    if not scripts_dir.is_dir():
        return 0, [f"Missing scripts directory '{scripts_dir}'."]

    top_level = sorted(scripts_dir.glob("*.sh"))
    lib_scripts = sorted((scripts_dir / "lib").glob("*.sh")) if (scripts_dir / "lib").is_dir() else []
    scripts = top_level + lib_scripts

    if not top_level:
        return 0, [f"No shell governance scripts found under '{scripts_dir}/*.sh'."]
    if not lib_scripts:
        return len(top_level), [f"No helper scripts found under '{scripts_dir}/lib/*.sh'."]

    if check_permissions is None:
        check_permissions = sys.platform != "win32"

    failures: list[str] = []
    if not check_permissions:
        for script_path in scripts:
            if not script_path.is_file():
                failures.append(f"Script '{script_path}' is not a regular file.")
        return len(scripts), failures

    for script_path in scripts:
        mode = script_path.stat().st_mode
        if not (mode & stat.S_IXUSR):
            failures.append(
                f"Script '{script_path}' is not executable (mode {oct(stat.S_IMODE(mode))}). "
                f"Run: git update-index --chmod=+x {script_path}"
            )
    return len(scripts), failures


def run_workflow_guard(repo_root: Path = Path(".")) -> tuple[int, list[str]]:
    drift_path = repo_root / ".github/workflows/ruleset-drift.yml"
    deploy_path = repo_root / ".github/workflows/deploy-production.yml"
    config_path = repo_root / ".github/actionlint.yaml"

    drift_data = load_workflow(drift_path)
    deploy_data = load_workflow(deploy_path)

    triggers = drift_data.get("on") or drift_data.get(True) or {}
    pr = triggers.get("pull_request") or {}
    paths = set(pr.get("paths") or [])

    failures: list[str] = []
    missing_paths = sorted(REQUIRED_WORKFLOW_PATHS - paths)
    if missing_paths:
        failures.append(f"Missing required pull_request.paths entries: {', '.join(missing_paths)}")

    failures.extend(verify_actionlint_version(drift_path))
    failures.extend(verify_shellcheck_version(drift_path))
    for arch in ("linux_amd64", "linux_arm64"):
        failures.extend(verify_actionlint_checksum(arch, drift_path))
    for arch in SHELLCHECK_ARCHITECTURES:
        failures.extend(verify_shellcheck_checksum(arch, drift_path))

    failures.extend(verify_actionlint_config(config_path))
    failures.extend(verify_permissions_block("ruleset-drift.yml", drift_data))
    failures.extend(verify_permissions_block("deploy-production.yml", deploy_data))

    drift_jobs = drift_data.get("jobs") or {}
    if "verify-main-rulesets" not in drift_jobs:
        failures.append("Missing required job 'verify-main-rulesets' in ruleset-drift.yml.")

    failures.extend(verify_drift_check_steps("ruleset-drift.yml", drift_data))
    failures.extend(verify_drift_check_steps("deploy-production.yml", deploy_data))

    script_count, script_failures = verify_script_executables(repo_root / "scripts")
    failures.extend(script_failures)
    return script_count, failures


def main() -> int:
    try:
        script_count, failures = run_workflow_guard(Path("."))
    except (FileNotFoundError, ValueError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1

    if failures:
        for msg in failures:
            print(f"ERROR: {msg}", file=sys.stderr)
        return 1

    print(
        f"OK: Validated actionlint version & checksums, permissions, actionlint config, "
        f"required paths, checkout order, drift-check env wiring, and {script_count} executable scripts."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
