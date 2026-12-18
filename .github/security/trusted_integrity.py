#!/usr/bin/env python3
"""Trusted security infrastructure integrity verification.

This script must be executed from a trusted base revision,
never from a pull request checkout.
"""

import os
import subprocess
import sys


PROTECTED_PREFIXES = (
    ".github/workflows/",
    ".github/security/",
)

PROTECTED_FILES = (
    ".github/CODEOWNERS",
)


def git(*args):
    return subprocess.check_output(
        ["git", *args],
        stderr=subprocess.PIPE,
    )


def verify_commit(sha):
    if not sha:
        raise ValueError("Missing commit SHA")

    if len(sha) != 40:
        raise ValueError("Expected full 40-character SHA")

    if not all(c in "0123456789abcdef" for c in sha):
        raise ValueError("Invalid commit SHA")

    resolved = git(
        "rev-parse",
        "--verify",
        f"{sha}^{{commit}}",
    ).decode().strip()

    if resolved != sha:
        raise ValueError("Commit SHA mismatch")


def is_protected(path):
    if path in PROTECTED_FILES:
        return True

    return any(
        path.startswith(prefix)
        for prefix in PROTECTED_PREFIXES
    )


def parse_changes(raw):
    if not raw.endswith(b"\0"):
        if raw:
            raise ValueError("Malformed Git diff output")
        return []

    fields = raw[:-1].split(b"\0")
    changes = []
    index = 0

    while index < len(fields):
        status = fields[index].decode("ascii")
        index += 1

        if not status:
            raise ValueError("Empty Git status")

        code = status[0]

        if code not in "ACDMRTUXB":
            raise ValueError(
                f"Unsupported Git status: {status}"
            )

        count = 2 if code in ("R", "C") else 1

        if index + count > len(fields):
            raise ValueError("Incomplete Git diff record")

        paths = [
            value.decode("utf-8", "surrogateescape")
            for value in fields[index:index + count]
        ]

        index += count

        if any(not path for path in paths):
            raise ValueError("Empty Git path")

        changes.append((status, paths))

    return changes


def changed_paths(base, head):
    raw = git(
        "-c",
        "diff.renames=true",
        "diff",
        "--name-status",
        "-z",
        "--find-renames",
        "--find-copies",
        f"{base}...{head}",
    )

    return parse_changes(raw)


def main():
    base = os.environ.get("BASE_SHA", "")
    head = os.environ.get("HEAD_SHA", "")

    verify_commit(base)
    verify_commit(head)

    merge_base = git(
        "merge-base",
        base,
        head,
    ).decode().strip()

    if merge_base != base:
        raise ValueError(
            "BASE_SHA must be an ancestor of HEAD_SHA"
        )

    changes = changed_paths(base, head)

    blocked = []

    for status, paths in changes:
        if any(is_protected(path) for path in paths):
            blocked.append((status, paths))

    print(f"Changed records: {len(changes)}")
    print(f"Protected records: {len(blocked)}")

    if blocked:
        for status, paths in blocked:
            print(
                f"BLOCKED [{status}]: "
                + repr(paths)
            )

        print("TRUSTED INTEGRITY: BLOCKED")
        return 1

    print("TRUSTED INTEGRITY: PASS")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())

    except (
        ValueError,
        UnicodeError,
        subprocess.CalledProcessError,
        OSError,
    ) as exc:
        print(
            "TRUSTED INTEGRITY: ERROR - FAIL CLOSED",
            file=sys.stderr,
        )
        print(
            f"Error type: {type(exc).__name__}",
            file=sys.stderr,
        )
        sys.exit(2)
