import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


SCRIPT = Path(__file__).resolve().parents[1] / "trusted_integrity.py"


def git(repo, *args):
    return subprocess.check_output(
        ["git", "-C", str(repo), *args],
        stderr=subprocess.PIPE,
        text=True,
    ).strip()


def write(repo, name, content):
    path = repo / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")


def commit(repo, message):
    git(repo, "add", "-A")
    git(repo, "commit", "-m", message)
    return git(repo, "rev-parse", "HEAD")


def run_case(initial, changes, mode=None):
    with tempfile.TemporaryDirectory(prefix="trusted-integrity-") as temp:
        repo = Path(temp)

        git(repo, "init", "-q")
        git(repo, "config", "user.name", "Integrity Test")
        git(repo, "config", "user.email", "test@example.invalid")

        for path, content in initial.items():
            write(repo, path, content)

        base = commit(repo, "base")

        for action in changes:
            kind = action[0]

            if kind == "write":
                write(repo, action[1], action[2])
            elif kind == "delete":
                (repo / action[1]).unlink()
            elif kind == "rename":
                src = repo / action[1]
                dst = repo / action[2]
                dst.parent.mkdir(parents=True, exist_ok=True)
                src.rename(dst)
            else:
                raise ValueError(kind)

        head = commit(repo, "change")

        env = os.environ.copy()
        env["BASE_SHA"] = base
        env["HEAD_SHA"] = head

        if mode == "invalid_sha":
            env["HEAD_SHA"] = "INVALID"
        elif mode == "missing_object":
            env["HEAD_SHA"] = "0" * 40
        elif mode == "wrong_ancestry":
            env["BASE_SHA"] = head
            env["HEAD_SHA"] = base

        return subprocess.run(
            [sys.executable, str(SCRIPT)],
            cwd=repo,
            env=env,
            capture_output=True,
            text=True,
        )


class TrustedIntegrityTests(unittest.TestCase):

    def assert_result(self, initial, changes, code, marker, mode=None):
        result = run_case(initial, changes, mode)

        self.assertEqual(
            result.returncode,
            code,
            result.stdout + result.stderr,
        )

        self.assertIn(
            marker,
            result.stdout + result.stderr,
        )

    def test_normal_readme(self):
        self.assert_result(
            {"README.md": "old"},
            [("write", "README.md", "new")],
            0, "TRUSTED INTEGRITY: PASS",
        )

    def test_modify_workflow(self):
        self.assert_result(
            {".github/workflows/security-ci.yml": "old"},
            [("write", ".github/workflows/security-ci.yml", "new")],
            1, "TRUSTED INTEGRITY: BLOCKED",
        )

    def test_add_workflow(self):
        self.assert_result(
            {"README.md": "base"},
            [("write", ".github/workflows/evil.yml", "test")],
            1, "TRUSTED INTEGRITY: BLOCKED",
        )

    def test_delete_workflow(self):
        self.assert_result(
            {".github/workflows/security-ci.yml": "old"},
            [("delete", ".github/workflows/security-ci.yml")],
            1, "TRUSTED INTEGRITY: BLOCKED",
        )

    def test_rename_out(self):
        self.assert_result(
            {".github/workflows/security-ci.yml": "old"},
            [("rename", ".github/workflows/security-ci.yml", "notes.yml")],
            1, "TRUSTED INTEGRITY: BLOCKED",
        )

    def test_rename_in(self):
        self.assert_result(
            {"notes.yml": "old"},
            [("rename", "notes.yml", ".github/workflows/security-ci.yml")],
            1, "TRUSTED INTEGRITY: BLOCKED",
        )

    def test_modify_trusted_script(self):
        self.assert_result(
            {".github/security/trusted_integrity.py": "old"},
            [("write", ".github/security/trusted_integrity.py", "new")],
            1, "TRUSTED INTEGRITY: BLOCKED",
        )

    def test_modify_codeowners(self):
        self.assert_result(
            {".github/CODEOWNERS": "old"},
            [("write", ".github/CODEOWNERS", "new")],
            1, "TRUSTED INTEGRITY: BLOCKED",
        )

    def test_invalid_sha(self):
        self.assert_result(
            {"README.md": "old"},
            [("write", "README.md", "new")],
            2, "TRUSTED INTEGRITY: ERROR - FAIL CLOSED",
            mode="invalid_sha",
        )

    def test_missing_object(self):
        self.assert_result(
            {"README.md": "old"},
            [("write", "README.md", "new")],
            2, "TRUSTED INTEGRITY: ERROR - FAIL CLOSED",
            mode="missing_object",
        )

    def test_invalid_ancestry(self):
        self.assert_result(
            {"README.md": "old"},
            [("write", "README.md", "new")],
            2, "TRUSTED INTEGRITY: ERROR - FAIL CLOSED",
            mode="wrong_ancestry",
        )

    def test_memory_document(self):
        self.assert_result(
            {"Memory.md": "old"},
            [("write", "Memory.md", "new")],
            0, "TRUSTED INTEGRITY: PASS",
        )


if __name__ == "__main__":
    unittest.main()
