import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


SCRIPT = Path(__file__).resolve().parents[1] / "check_protected_paths.py"


def git(repo, *args):
    return subprocess.check_output(
        ["git", "-C", str(repo), *args],
        stderr=subprocess.PIPE,
        text=True,
    ).strip()


def write(repo, name, content):
    path = repo / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content)


def commit(repo, message):
    git(repo, "add", "-A")
    git(repo, "commit", "-m", message)
    return git(repo, "rev-parse", "HEAD")


def run_case(initial, changes, base_policy=None):
    with tempfile.TemporaryDirectory(prefix="protected-gate-") as temp:
        repo = Path(temp)

        git(repo, "init", "-q")
        git(repo, "config", "user.name", "CI Test")
        git(repo, "config", "user.email", "ci@example.invalid")

        for path, content in initial.items():
            write(repo, path, content)

        if base_policy is not None:
            write(
                repo,
                ".github/security/protected-paths.json",
                base_policy,
            )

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

        return subprocess.run(
            [sys.executable, str(SCRIPT)],
            cwd=repo,
            env=env,
            capture_output=True,
            text=True,
        )


class ProtectedPathTests(unittest.TestCase):

    def assert_decision(self, initial, changes, decision):
        result = run_case(initial, changes)

        self.assertEqual(
            result.returncode,
            0,
            result.stdout + result.stderr,
        )

        self.assertIn(
            f"Decision: {decision}",
            result.stdout,
        )

    def test_modify_protected(self):
        self.assert_decision(
            {"ledger/models.py": "old"},
            [("write", "ledger/models.py", "new")],
            "REVIEW_REQUIRED",
        )

    def test_add_protected(self):
        self.assert_decision(
            {"README.md": "base"},
            [("write", "central/new.py", "new")],
            "REVIEW_REQUIRED",
        )

    def test_delete_protected(self):
        self.assert_decision(
            {"digit_world/login_keys.py": "old"},
            [("delete", "digit_world/login_keys.py")],
            "REVIEW_REQUIRED",
        )

    def test_rename_out(self):
        self.assert_decision(
            {"ledger/models.py": "old"},
            [("rename", "ledger/models.py", "notes.py")],
            "REVIEW_REQUIRED",
        )

    def test_rename_in(self):
        self.assert_decision(
            {"notes.py": "old"},
            [("rename", "notes.py", "ledger/models.py")],
            "REVIEW_REQUIRED",
        )

    def test_policy_bypass(self):
        self.assert_decision(
            {"README.md": "base"},
            [
                (
                    "write",
                    ".github/security/protected-paths.json",
                    '{"protected_directories":[]}',
                )
            ],
            "REVIEW_REQUIRED",
        )

    def test_unprotected(self):
        self.assert_decision(
            {"README.md": "old"},
            [("write", "README.md", "new")],
            "NO_PROTECTED_CHANGES",
        )

    def test_invalid_base_policy(self):
        result = run_case(
            {"README.md": "old"},
            [("write", "README.md", "new")],
            base_policy='{"version":"INVALID"}',
        )

        self.assertNotEqual(result.returncode, 0)

    def test_missing_sha(self):
        env = os.environ.copy()
        env.pop("BASE_SHA", None)
        env.pop("HEAD_SHA", None)

        result = subprocess.run(
            [sys.executable, str(SCRIPT)],
            env=env,
            capture_output=True,
            text=True,
        )

        self.assertEqual(result.returncode, 2)


if __name__ == "__main__":
    unittest.main()
