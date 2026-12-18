#!/usr/bin/env python3
"""Detect protected changes against a trusted Git base."""

import fnmatch
import json
import os
import subprocess
import sys


POLICY_PATH = ".github/security/protected-paths.json"

BOOTSTRAP_DIRECTORIES = (
    ".github/",
    "central/",
    "coordination/",
    "region_runtime/",
    "region_runtime_r1a/",
    "region_runtime_r1b/",
    "node_worker/",
    "gameplay_worker/",
    "ledger/",
    "escrow_runtime/",
    "treasury_runtime/",
    "verified_work_mint/",
    "double_mint_protection/",
    "protocol/",
    "validator/",
    "contract_state_machine/",
    "launcher/",
)

BOOTSTRAP_FILES = (
    "ProjectMainProgression.md",
    "digit_world/accounts.py",
    "digit_world/login_keys.py",
    "digit_world/key_database.py",
    "digit_world/persistent.py",
    "digit_world/server.py",
)

BOOTSTRAP_PATTERNS = ("requirements*.txt",)


def git(*args):
    return subprocess.check_output(
        ["git", *args],
        stderr=subprocess.PIPE,
    )


def validate_policy(data):
    if not isinstance(data, dict):
        raise ValueError("Policy must be an object")

    if data.get("version") != "0.1":
        raise ValueError("Unsupported policy version")

    if data.get("review_required_on_change") is not True:
        raise ValueError("Review requirement cannot be disabled")

    keys = (
        "protected_directories",
        "protected_files",
        "protected_root_patterns",
    )

    for key in keys:
        values = data.get(key)

        if not isinstance(values, list):
            raise ValueError(f"Invalid policy field: {key}")

        if any(
            not isinstance(value, str) or not value
            for value in values
        ):
            raise ValueError(f"Invalid policy values: {key}")

    return data


def load_base_policy(base):
    try:
        raw = git("show", f"{base}:{POLICY_PATH}")
    except subprocess.CalledProcessError:
        # Bootstrap is permitted only when the base tree
        # genuinely lacks the policy.
        tree = git("ls-tree", "-r", "--name-only", base)
        paths = tree.decode().splitlines()

        if POLICY_PATH in paths:
            raise RuntimeError("Base policy exists but cannot be read")

        print("Policy bootstrap: trusted built-in scope")
        return None

    return validate_policy(json.loads(raw))


def protected(path, policy):
    directories = set(BOOTSTRAP_DIRECTORIES)
    files = set(BOOTSTRAP_FILES)
    patterns = set(BOOTSTRAP_PATTERNS)

    if policy is not None:
        directories.update(policy["protected_directories"])
        files.update(policy["protected_files"])
        patterns.update(policy["protected_root_patterns"])

    if path in files:
        return True

    if any(path.startswith(prefix) for prefix in directories):
        return True

    return any(
        "/" not in path and fnmatch.fnmatchcase(path, pattern)
        for pattern in patterns
    )


def changed_paths(base, head):
    raw = git(
        "diff",
        "--name-status",
        "-z",
        "--find-renames",
        "--find-copies",
        f"{base}...{head}",
    )

    fields = raw.decode("utf-8", "surrogateescape").split("\0")

    if fields[-1] != "":
        raise ValueError("Malformed Git diff output")

    fields.pop()

    changes = []
    index = 0

    while index < len(fields):
        status = fields[index]
        index += 1

        if not status:
            raise ValueError("Empty Git status")

        code = status[0]

        if code not in "ACDMRTUXB":
            raise ValueError(f"Unknown Git status: {status}")

        count = 2 if code in ("R", "C") else 1

        if index + count > len(fields):
            raise ValueError("Incomplete Git diff record")

        paths = fields[index:index + count]
        index += count

        changes.append((status, paths))

    return changes


def main():
    base = os.environ.get("BASE_SHA")
    head = os.environ.get("HEAD_SHA")

    if not base or not head:
        raise ValueError("BASE_SHA and HEAD_SHA are required")

    for sha in (base, head):
        git("rev-parse", "--verify", f"{sha}^{{commit}}")

    policy = load_base_policy(base)
    changes = changed_paths(base, head)

    matched = []

    for status, paths in changes:
        if any(protected(path, policy) for path in paths):
            matched.append((status, paths))

    print(f"Changed records: {len(changes)}")
    print(f"Protected records: {len(matched)}")

    for status, paths in matched:
        print(f"REVIEW_REQUIRED [{status}]: {paths!r}")

    if matched:
        print("Decision: REVIEW_REQUIRED")
    else:
        print("Decision: NO_PROTECTED_CHANGES")

    print("Approval enforcement: NOT ENABLED")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception as exc:
        print(
            f"ERROR: Protected path detection failed: {exc}",
            file=sys.stderr,
        )
        sys.exit(2)
