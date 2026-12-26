import importlib.util
import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
from argparse import Namespace
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock

MODULE_PATH = Path(__file__).parents[1] / "scripts" / "release.py"
SPEC = importlib.util.spec_from_file_location("trainhard_release", MODULE_PATH)
assert SPEC is not None and SPEC.loader is not None
release = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = release
SPEC.loader.exec_module(release)

SHA = "a" * 40
OTHER_SHA = "b" * 40
TAG = "v2026.12.25"
REPOSITORY = "glemaitre/trainhard"
INFRA_REPOSITORY = "glemaitre/trainhard-infra"
MIGRATION = f"{release.MIGRATIONS_DIR}/002_add_release.py"


class FakeCommands:
    def __init__(self):
        self.expectations = []
        self.calls = []

    def add(self, command, stdout=b"", stderr=b"", returncode=0):
        self.expectations.append(
            (command, subprocess.CompletedProcess(command, returncode, stdout, stderr))
        )

    def __call__(self, command):
        self.calls.append(command)
        if not self.expectations:
            raise AssertionError(f"Unexpected command: {command}")
        expected, result = self.expectations.pop(0)
        if command != expected:
            raise AssertionError(f"Expected command {expected}, got {command}")
        return result

    def assert_done(self, testcase):
        testcase.assertEqual(self.expectations, [])


def add_source_inspections(commands, manifests):
    for kind in release.IMAGE_NAMES:
        commands.add(
            ["docker", "buildx", "imagetools", "inspect", "--raw", release.image(kind, SHA)],
            stdout=manifests[kind],
        )


class TagTests(unittest.TestCase):
    def test_exact_format_and_calendar_date(self):
        self.assertEqual(release.parse_tag(TAG).suffix, 0)
        self.assertEqual(release.parse_tag("v2024.02.29.12").suffix, 12)
        for tag in (
            "2026.12.25",
            "v2026.1.25",
            "v2026.12.25.0",
            "v2026.12.25.01",
            "v2026.02.29",
            "v2026.12.25.1extra",
            "v2026.12.25.١",
        ):
            with self.subTest(tag=tag), self.assertRaises(release.ReleaseError):
                release.parse_tag(tag)

    def test_tag_must_peel_to_full_lowercase_sha(self):
        commands = FakeCommands()
        commands.add(
            ["git", "rev-parse", "--verify", f"refs/tags/{TAG}^{{commit}}"],
            stdout=b"ABC123\n",
        )
        with self.assertRaisesRegex(release.ReleaseError, "full lowercase commit SHA"):
            release.resolve_release(TAG, commands)
        commands.assert_done(self)


class LocalGitTests(unittest.TestCase):
    def setUp(self):
        self.temporary_directory = tempfile.TemporaryDirectory()
        self.repo = Path(self.temporary_directory.name)
        self.previous_directory = Path.cwd()
        self.git("init", "-b", "main")
        self.git("config", "user.name", "Release Test")
        self.git("config", "user.email", "release@example.com")
        self.first_migration = f"{release.MIGRATIONS_DIR}/001_initial.py"
        self.write_migration(self.first_migration, 'revision = "001"\n\ndef upgrade():\n    pass\n')
        self.git("add", ".")
        self.git("commit", "-m", "initial")
        self.git("tag", "v2026.01.01")
        self.second_migration = f"{release.MIGRATIONS_DIR}/002_next.py"
        self.write_migration(self.second_migration, "second")
        self.git("add", ".")
        self.git("commit", "-m", "next")
        self.git("tag", "-a", "v2026.01.02", "-m", "second release")
        self.git("update-ref", "refs/remotes/origin/main", "main")
        os.chdir(self.repo)

    def tearDown(self):
        os.chdir(self.previous_directory)
        self.temporary_directory.cleanup()

    def git(self, *args):
        return (
            subprocess.run(
                ["git", *args],
                cwd=self.repo,
                check=True,
                capture_output=True,
            )
            .stdout.decode()
            .strip()
        )

    def write_migration(self, name, content):
        path = self.repo / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content)

    def test_first_release_on_older_main_commit_lists_existing_migrations(self):
        result = release.resolve_release("v2026.01.01")
        self.assertIsNone(result.previous_tag)
        self.assertEqual(result.migrations, (self.first_migration,))
        self.assertEqual(result.sha, self.git("rev-parse", "v2026.01.01^{commit}"))

    def test_annotated_subsequent_release_lists_only_added_migrations(self):
        result = release.resolve_release("v2026.01.02")
        self.assertEqual(result.previous_tag, "v2026.01.01")
        self.assertEqual(result.migrations, (self.second_migration,))
        self.assertEqual(result.sha, self.git("rev-parse", "v2026.01.02^{commit}"))

    def test_added_migration_diff_disables_rename_detection(self):
        regenerated = f"{release.MIGRATIONS_DIR}/003_regenerated.py"
        self.git("rm", self.first_migration)
        self.write_migration(regenerated, 'revision = "003"\n\ndef upgrade():\n    pass\n')
        self.git("add", ".")
        self.git("commit", "-m", "regenerate migration")
        self.git("tag", "v2026.01.03")
        self.git("update-ref", "refs/remotes/origin/main", "main")
        status = self.git(
            "diff",
            "--name-status",
            "v2026.01.02",
            "v2026.01.03",
            "--",
            release.MIGRATIONS_DIR,
        )
        self.assertTrue(status.startswith("R"), status)
        result = release.resolve_release("v2026.01.03")
        self.assertEqual(result.migrations, (regenerated,))

    def test_same_day_suffix_uses_immediately_previous_release(self):
        self.git("tag", "v2026.01.02.1")
        self.git("tag", "v2026.01.02.2")
        result = release.resolve_release("v2026.01.02.2")
        self.assertEqual(result.previous_tag, "v2026.01.02.1")
        self.assertEqual(result.migrations, ())

    def test_non_main_commit_is_rejected(self):
        self.git("switch", "-c", "side", "v2026.01.01")
        self.write_migration(f"{release.MIGRATIONS_DIR}/003_side.py", "side")
        self.git("add", ".")
        self.git("commit", "-m", "side")
        self.git("tag", "v2026.01.03")
        with self.assertRaisesRegex(release.ReleaseError, "not an ancestor of origin/main"):
            release.resolve_release("v2026.01.03")


class ImageTests(unittest.TestCase):
    def setUp(self):
        self.manifests = {kind: f"{kind}-manifest".encode() for kind in release.IMAGE_NAMES}

    def test_missing_either_source_fails_before_promotion_with_rerun_instructions(self):
        commands = FakeCommands()
        commands.add(
            [
                "docker",
                "buildx",
                "imagetools",
                "inspect",
                "--raw",
                release.image("trainhard-api", SHA),
            ],
            stderr=b"not found",
            returncode=1,
        )
        commands.add(
            [
                "docker",
                "buildx",
                "imagetools",
                "inspect",
                "--raw",
                release.image("trainhard-ui", SHA),
            ],
            stdout=self.manifests["trainhard-ui"],
        )
        with self.assertRaises(release.ReleaseError) as caught:
            release.promote_images(TAG, SHA, commands)
        self.assertIn("Publish images", str(caught.exception))
        self.assertIn("rerun this release workflow", str(caught.exception))
        self.assertFalse(any("create" in call for call in commands.calls))
        commands.assert_done(self)

    def test_existing_target_digest_mismatch_fails_before_any_create(self):
        commands = FakeCommands()
        add_source_inspections(commands, self.manifests)
        commands.add(
            [
                "docker",
                "buildx",
                "imagetools",
                "inspect",
                "--raw",
                release.image("trainhard-api", TAG),
            ],
            stderr=b"not found",
            returncode=1,
        )
        commands.add(
            [
                "docker",
                "buildx",
                "imagetools",
                "inspect",
                "--raw",
                release.image("trainhard-ui", TAG),
            ],
            stdout=b"different-manifest",
        )
        with self.assertRaisesRegex(release.ReleaseError, "different raw manifest digest"):
            release.promote_images(TAG, SHA, commands)
        self.assertFalse(any("create" in call for call in commands.calls))
        commands.assert_done(self)

    def test_promotion_verifies_digests_and_matching_rerun_skips_create(self):
        first = FakeCommands()
        add_source_inspections(first, self.manifests)
        for kind in release.IMAGE_NAMES:
            first.add(
                ["docker", "buildx", "imagetools", "inspect", "--raw", release.image(kind, TAG)],
                stderr=b"not found",
                returncode=1,
            )
        for kind in release.IMAGE_NAMES:
            first.add(
                [
                    "docker",
                    "buildx",
                    "imagetools",
                    "create",
                    "--prefer-index=false",
                    "--tag",
                    release.image(kind, TAG),
                    release.image(kind, SHA),
                ]
            )
        for kind in release.IMAGE_NAMES:
            first.add(
                ["docker", "buildx", "imagetools", "inspect", "--raw", release.image(kind, TAG)],
                stdout=self.manifests[kind],
            )
        release.promote_images(TAG, SHA, first)
        first.assert_done(self)

        rerun = FakeCommands()
        add_source_inspections(rerun, self.manifests)
        for kind in release.IMAGE_NAMES:
            rerun.add(
                ["docker", "buildx", "imagetools", "inspect", "--raw", release.image(kind, TAG)],
                stdout=self.manifests[kind],
            )
        for kind in release.IMAGE_NAMES:
            rerun.add(
                ["docker", "buildx", "imagetools", "inspect", "--raw", release.image(kind, TAG)],
                stdout=self.manifests[kind],
            )
        release.promote_images(TAG, SHA, rerun)
        self.assertFalse(any("create" in call for call in rerun.calls))
        rerun.assert_done(self)

    def test_post_promotion_digest_mismatch_fails(self):
        commands = FakeCommands()
        add_source_inspections(commands, self.manifests)
        for kind in release.IMAGE_NAMES:
            commands.add(
                ["docker", "buildx", "imagetools", "inspect", "--raw", release.image(kind, TAG)],
                stderr=b"not found",
                returncode=1,
            )
        for kind in release.IMAGE_NAMES:
            commands.add(
                [
                    "docker",
                    "buildx",
                    "imagetools",
                    "create",
                    "--prefer-index=false",
                    "--tag",
                    release.image(kind, TAG),
                    release.image(kind, SHA),
                ]
            )
        commands.add(
            [
                "docker",
                "buildx",
                "imagetools",
                "inspect",
                "--raw",
                release.image("trainhard-api", TAG),
            ],
            stdout=b"wrong-manifest",
        )
        with self.assertRaisesRegex(release.ReleaseError, "Digest mismatch after promotion"):
            release.promote_images(TAG, SHA, commands)
        commands.assert_done(self)


class GitHubReleaseTests(unittest.TestCase):
    def test_missing_release_is_created_with_generated_notes(self):
        commands = FakeCommands()
        commands.add(
            ["gh", "release", "view", TAG, "--repo", REPOSITORY, "--json", "url"],
            stderr=b"release not found",
            returncode=1,
        )
        commands.add(
            [
                "gh",
                "release",
                "create",
                TAG,
                "--repo",
                REPOSITORY,
                "--target",
                SHA,
                "--generate-notes",
                "--verify-tag",
            ],
            stdout=b"https://example.com/release\n",
        )
        self.assertEqual(
            release.ensure_github_release(TAG, SHA, REPOSITORY, commands),
            "https://example.com/release",
        )
        commands.assert_done(self)

    def test_existing_release_is_reused_by_exact_tag(self):
        commands = FakeCommands()
        commands.add(
            ["gh", "release", "view", TAG, "--repo", REPOSITORY, "--json", "url"],
            stdout=json.dumps(
                {"targetCommitish": "main", "url": "https://example.com/release"}
            ).encode(),
        )
        self.assertEqual(
            release.ensure_github_release(TAG, SHA, REPOSITORY, commands),
            "https://example.com/release",
        )
        commands.assert_done(self)


class InfraPrTests(unittest.TestCase):
    def setUp(self):
        self.temporary_directory = tempfile.TemporaryDirectory()
        root = Path(self.temporary_directory.name)
        self.work_dir = root / "infra"
        self.work_dir.mkdir()
        self.context = {
            "tag": TAG,
            "sha": SHA,
            "previous_tag": "v2026.12.24",
            "migrations": [MIGRATION],
            "release_url": "https://example.com/release",
        }
        self.context_path = root / "context.json"
        self.context_path.write_text(json.dumps(self.context))
        self.args = Namespace(
            repository=INFRA_REPOSITORY,
            context=str(self.context_path),
            work_dir=str(self.work_dir),
        )

    def tearDown(self):
        self.temporary_directory.cleanup()

    def add_clone_and_list(self, commands, main_release, pull_requests):
        commands.add(["gh", "auth", "setup-git"])
        commands.add(["gh", "repo", "clone", INFRA_REPOSITORY, str(self.work_dir), "--", "--quiet"])
        commands.add(
            ["git", "-C", str(self.work_dir), "show", "origin/main:release"],
            stdout=main_release,
            returncode=0 if main_release else 1,
        )
        commands.add(
            [
                "gh",
                "pr",
                "list",
                "--repo",
                INFRA_REPOSITORY,
                "--state",
                "all",
                "--head",
                f"release/{TAG}",
                "--limit",
                "100",
                "--json",
                "state,url,body,headRefName,headRepositoryOwner",
            ],
            stdout=json.dumps(pull_requests).encode(),
        )

    def run_infra_pr(self, commands):
        stdout = io.StringIO()
        with mock.patch.object(release, "run_command", commands), redirect_stdout(stdout):
            release.infra_pr(self.args)
        return stdout.getvalue()

    def test_new_pr_changes_only_release_and_lists_subsequent_migrations(self):
        commands = FakeCommands()
        self.add_clone_and_list(commands, b"tag=v2026.12.24\nsha=" + b"c" * 40 + b"\n", [])
        branch = f"release/{TAG}"
        commands.add(
            [
                "git",
                "-C",
                str(self.work_dir),
                "ls-remote",
                "--exit-code",
                "--heads",
                "origin",
                f"refs/heads/{branch}",
            ],
            returncode=2,
        )
        commands.add(["git", "-C", str(self.work_dir), "switch", "-c", branch, "origin/main"])
        commands.add(["git", "-C", str(self.work_dir), "add", "--", "release"])
        commands.add(
            ["git", "-C", str(self.work_dir), "diff", "--cached", "--name-only"],
            stdout=b"release\n",
        )
        commands.add(
            [
                "git",
                "-C",
                str(self.work_dir),
                "-c",
                "user.name=trainhard-release",
                "-c",
                "user.email=trainhard-release@users.noreply.github.com",
                "commit",
                "-m",
                f"Release {TAG}",
            ]
        )
        commands.add(["git", "-C", str(self.work_dir), "push", "--set-upstream", "origin", branch])
        body = release.pr_body(self.context)
        commands.add(
            [
                "gh",
                "pr",
                "create",
                "--repo",
                INFRA_REPOSITORY,
                "--head",
                branch,
                "--base",
                "main",
                "--title",
                f"Release {TAG}",
                "--body",
                body,
            ],
            stdout=b"https://example.com/infra-pr\n",
        )
        self.run_infra_pr(commands)
        self.assertEqual(
            (self.work_dir / "release").read_text(), release.release_file(self.context)
        )
        self.assertIn("[GitHub release](https://example.com/release)", body)
        self.assertIn("Migrations added since `v2026.12.24`", body)
        self.assertIn(MIGRATION, body)
        self.assertFalse(any("--force" in call for call in commands.calls))
        commands.assert_done(self)

    def test_pushed_branch_without_pr_is_recovered_without_push(self):
        commands = FakeCommands()
        self.add_clone_and_list(commands, b"old\n", [])
        branch = f"release/{TAG}"
        commands.add(
            [
                "git",
                "-C",
                str(self.work_dir),
                "ls-remote",
                "--exit-code",
                "--heads",
                "origin",
                f"refs/heads/{branch}",
            ],
            stdout=f"{SHA}\trefs/heads/{branch}\n".encode(),
        )
        commands.add(["git", "-C", str(self.work_dir), "fetch", "origin", branch])
        commands.add(
            ["git", "-C", str(self.work_dir), "show", "FETCH_HEAD:release"],
            stdout=release.release_file(self.context).encode(),
        )
        commands.add(
            ["git", "-C", str(self.work_dir), "diff", "--name-only", "origin/main...FETCH_HEAD"],
            stdout=b"release\n",
        )
        body = release.pr_body(self.context)
        commands.add(
            [
                "gh",
                "pr",
                "create",
                "--repo",
                INFRA_REPOSITORY,
                "--head",
                branch,
                "--base",
                "main",
                "--title",
                f"Release {TAG}",
                "--body",
                body,
            ],
            stdout=b"https://example.com/infra-pr\n",
        )
        output = self.run_infra_pr(commands)
        self.assertEqual(output, "https://example.com/infra-pr\n")
        self.assertFalse(any("push" in call or "switch" in call for call in commands.calls))
        commands.assert_done(self)

    def test_first_release_body_lists_all_or_none(self):
        self.context["previous_tag"] = None
        self.context["migrations"] = []
        body = release.pr_body(self.context)
        self.assertIn("Migrations in the first CalVer release", body)
        self.assertIn("None", body)
        self.context["migrations"] = [MIGRATION]
        self.assertIn(MIGRATION, release.pr_body(self.context))

    def test_matching_open_pr_is_reused_without_push(self):
        body = release.pr_body(self.context)
        pull_request = {
            "state": "OPEN",
            "url": "https://example.com/infra-pr",
            "body": body,
            "headRefName": f"release/{TAG}",
            "headRepositoryOwner": {"login": "glemaitre"},
        }
        commands = FakeCommands()
        self.add_clone_and_list(commands, b"old\n", [pull_request])
        branch = f"release/{TAG}"
        commands.add(["git", "-C", str(self.work_dir), "fetch", "origin", branch])
        commands.add(
            ["git", "-C", str(self.work_dir), "show", "FETCH_HEAD:release"],
            stdout=release.release_file(self.context).encode(),
        )
        commands.add(
            ["git", "-C", str(self.work_dir), "diff", "--name-only", "origin/main...FETCH_HEAD"],
            stdout=b"release\n",
        )
        self.run_infra_pr(commands)
        self.assertFalse(any("push" in call for call in commands.calls))
        commands.assert_done(self)

    def test_mismatched_existing_pr_fails_without_push(self):
        body = release.pr_body(self.context)
        pull_request = {
            "state": "OPEN",
            "url": "https://example.com/infra-pr",
            "body": body,
            "headRefName": f"release/{TAG}",
            "headRepositoryOwner": {"login": "glemaitre"},
        }
        commands = FakeCommands()
        self.add_clone_and_list(commands, b"old\n", [pull_request])
        branch = f"release/{TAG}"
        commands.add(["git", "-C", str(self.work_dir), "fetch", "origin", branch])
        commands.add(
            ["git", "-C", str(self.work_dir), "show", "FETCH_HEAD:release"],
            stdout=f"tag={TAG}\nsha={OTHER_SHA}\n".encode(),
        )
        with self.assertRaisesRegex(release.ReleaseError, "refusing to overwrite"):
            self.run_infra_pr(commands)
        self.assertFalse(any("push" in call for call in commands.calls))
        commands.assert_done(self)

    def test_merged_pr_with_matching_main_is_reused(self):
        pull_request = {
            "state": "MERGED",
            "url": "https://example.com/infra-pr",
            "body": release.pr_body(self.context),
            "headRefName": f"release/{TAG}",
            "headRepositoryOwner": {"login": "glemaitre"},
        }
        commands = FakeCommands()
        self.add_clone_and_list(
            commands, release.release_file(self.context).encode(), [pull_request]
        )
        output = self.run_infra_pr(commands)
        self.assertEqual(output, "https://example.com/infra-pr\n")
        self.assertFalse(any("fetch" in call or "push" in call for call in commands.calls))
        commands.assert_done(self)

    def test_merged_pr_with_stale_main_fails(self):
        pull_request = {
            "state": "MERGED",
            "url": "https://example.com/infra-pr",
            "body": release.pr_body(self.context),
            "headRefName": f"release/{TAG}",
            "headRepositoryOwner": {"login": "glemaitre"},
        }
        commands = FakeCommands()
        stale_main = f"tag={TAG}\nsha={OTHER_SHA}\n".encode()
        self.add_clone_and_list(commands, stale_main, [pull_request])
        with self.assertRaisesRegex(release.ReleaseError, "Merged infra pull request.*origin/main"):
            self.run_infra_pr(commands)
        self.assertFalse(any("fetch" in call or "push" in call for call in commands.calls))
        commands.assert_done(self)

    def test_same_named_fork_pr_is_not_reused(self):
        fork_pr = {
            "state": "OPEN",
            "url": "https://example.com/fork-pr",
            "body": release.pr_body(self.context),
            "headRefName": f"release/{TAG}",
            "headRepositoryOwner": {"login": "someone-else"},
        }
        commands = FakeCommands()
        self.add_clone_and_list(commands, release.release_file(self.context).encode(), [fork_pr])
        self.run_infra_pr(commands)
        self.assertFalse(any("fetch" in call or "push" in call for call in commands.calls))
        commands.assert_done(self)

    def test_matching_main_release_file_makes_rerun_a_noop(self):
        commands = FakeCommands()
        self.add_clone_and_list(commands, release.release_file(self.context).encode(), [])
        self.run_infra_pr(commands)
        self.assertFalse(any("push" in call or "create" in call for call in commands.calls))
        commands.assert_done(self)


if __name__ == "__main__":
    unittest.main()
