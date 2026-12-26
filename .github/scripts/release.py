#!/usr/bin/env python3
"""Promote an application release without building images."""

import argparse
import hashlib
import json
import re
import subprocess
import sys
from collections.abc import Callable
from dataclasses import dataclass
from datetime import date
from pathlib import Path

TAG_PATTERN = re.compile(r"v([0-9]{4})\.([0-9]{2})\.([0-9]{2})(?:\.([1-9][0-9]*))?")
SHA_PATTERN = re.compile(r"[0-9a-f]{40}")
IMAGE_NAMES = ("trainhard-api", "trainhard-ui")
MIGRATIONS_DIR = "hub/src/trainhard_hub/infrastructure/database/migrations/versions"


class ReleaseError(RuntimeError):
    """A release check failed."""


@dataclass(frozen=True)
class CalVer:
    tag: str
    day: date
    suffix: int

    @property
    def order(self) -> tuple[date, int]:
        return self.day, self.suffix


@dataclass(frozen=True)
class Release:
    tag: str
    sha: str
    previous_tag: str | None
    migrations: tuple[str, ...]


Command = Callable[[list[str]], subprocess.CompletedProcess[bytes]]


def run_command(command: list[str]) -> subprocess.CompletedProcess[bytes]:
    return subprocess.run(command, capture_output=True, check=False)


def decode(value: bytes) -> str:
    return value.decode(errors="replace").strip()


def output(result: subprocess.CompletedProcess[bytes], action: str) -> bytes:
    if result.returncode:
        detail = decode(result.stderr)
        raise ReleaseError(f"{action} failed" + (f": {detail}" if detail else ""))
    return result.stdout


def is_missing(result: subprocess.CompletedProcess[bytes]) -> bool:
    message = decode(result.stderr).lower()
    return any(
        text in message for text in ("not found", "no such manifest", "manifest unknown", "404")
    )


def parse_tag(tag: str) -> CalVer:
    match = TAG_PATTERN.fullmatch(tag)
    if match is None:
        raise ReleaseError(
            f"Invalid release tag {tag!r}; expected vYYYY.MM.DD or vYYYY.MM.DD.N with N >= 1"
        )
    year, month, day = (int(value) for value in match.group(1, 2, 3))
    try:
        release_day = date(year, month, day)
    except ValueError as error:
        raise ReleaseError(f"Invalid release tag {tag!r}: {error}") from error
    return CalVer(tag, release_day, int(match.group(4) or 0))


def migration_names(raw: bytes) -> tuple[str, ...]:
    prefix = f"{MIGRATIONS_DIR}/"
    return tuple(
        sorted(
            name
            for name in decode(raw).splitlines()
            if name.startswith(prefix)
            and name.endswith(".py")
            and not name.endswith("/__init__.py")
        )
    )


def resolve_release(tag: str, runner: Command = run_command) -> Release:
    current = parse_tag(tag)
    sha = decode(
        output(
            runner(["git", "rev-parse", "--verify", f"refs/tags/{tag}^{{commit}}"]),
            "Resolving the release tag",
        )
    )
    if SHA_PATTERN.fullmatch(sha) is None:
        raise ReleaseError(
            f"Release tag {tag} did not peel to a full lowercase commit SHA: {sha!r}"
        )

    ancestor = runner(["git", "merge-base", "--is-ancestor", sha, "origin/main"])
    if ancestor.returncode == 1:
        raise ReleaseError(f"Release commit {sha} is not an ancestor of origin/main")
    output(ancestor, "Checking the release commit against origin/main")

    tags = decode(
        output(runner(["git", "tag", "--list", "--merged", sha]), "Listing reachable release tags")
    ).splitlines()
    earlier = []
    for candidate_tag in tags:
        try:
            candidate = parse_tag(candidate_tag)
        except ReleaseError:
            continue
        if candidate.order < current.order:
            earlier.append(candidate)
    previous = max(earlier, key=lambda candidate: candidate.order).tag if earlier else None

    if previous is None:
        result = runner(["git", "ls-tree", "-r", "--name-only", sha, "--", MIGRATIONS_DIR])
        action = "Listing migrations for the first release"
    else:
        result = runner(
            [
                "git",
                "diff",
                "--name-only",
                "--diff-filter=A",
                "--no-renames",
                previous,
                sha,
                "--",
                MIGRATIONS_DIR,
            ]
        )
        action = "Listing migrations added since the previous release"
    return Release(tag, sha, previous, migration_names(output(result, action)))


def image(kind: str, tag: str) -> str:
    return f"ghcr.io/glemaitre/{kind}:{tag}"


def raw_digest(raw: bytes) -> str:
    return f"sha256:{hashlib.sha256(raw).hexdigest()}"


def inspect_image(reference: str, runner: Command) -> subprocess.CompletedProcess[bytes]:
    return runner(["docker", "buildx", "imagetools", "inspect", "--raw", reference])


def promote_images(tag: str, sha: str, runner: Command = run_command) -> None:
    sources: dict[str, bytes] = {}
    problems = []
    for kind in IMAGE_NAMES:
        source = image(kind, sha)
        result = inspect_image(source, runner)
        if result.returncode:
            problems.append(f"{source}: {decode(result.stderr)}")
        else:
            sources[kind] = result.stdout
    if problems:
        raise ReleaseError(
            "Cannot inspect both required SHA images; no release artifacts were changed:\n"
            + "\n".join(problems)
            + "\nRerun the origin/main commit's tests workflow through its Publish images job, "
            "wait for both SHA tags, then rerun this release workflow."
        )

    targets: dict[str, bytes | None] = {}
    for kind in IMAGE_NAMES:
        target = image(kind, tag)
        result = inspect_image(target, runner)
        if result.returncode == 0:
            targets[kind] = result.stdout
            if raw_digest(result.stdout) != raw_digest(sources[kind]):
                problems.append(
                    f"{target} has a different raw manifest digest from {image(kind, sha)}"
                )
        elif is_missing(result):
            targets[kind] = None
        else:
            problems.append(f"Cannot inspect {target}: {decode(result.stderr)}")
    if problems:
        raise ReleaseError(
            "Image tag preflight failed; no images were changed:\n" + "\n".join(problems)
        )

    for kind, existing in targets.items():
        if existing is None:
            target = image(kind, tag)
            output(
                runner(
                    [
                        "docker",
                        "buildx",
                        "imagetools",
                        "create",
                        "--prefer-index=false",
                        "--tag",
                        target,
                        image(kind, sha),
                    ]
                ),
                f"Promoting {target}",
            )

    for kind in IMAGE_NAMES:
        target = image(kind, tag)
        raw = output(inspect_image(target, runner), f"Verifying {target}")
        if raw_digest(raw) != raw_digest(sources[kind]):
            raise ReleaseError(
                f"Digest mismatch after promotion: {target} is {raw_digest(raw)}, "
                f"but {image(kind, sha)} is {raw_digest(sources[kind])}"
            )


def ensure_github_release(
    tag: str, sha: str, repository: str, runner: Command = run_command
) -> str:
    existing = runner(["gh", "release", "view", tag, "--repo", repository, "--json", "url"])
    if existing.returncode == 0:
        try:
            release = json.loads(existing.stdout)
        except json.JSONDecodeError as error:
            raise ReleaseError(f"Cannot read the existing release {tag}: {error}") from error
        url = release.get("url")
        if not isinstance(url, str) or not url:
            raise ReleaseError(f"Existing release {tag} has no URL")
        return url
    if not is_missing(existing):
        output(existing, f"Inspecting release {tag}")

    created = output(
        runner(
            [
                "gh",
                "release",
                "create",
                tag,
                "--repo",
                repository,
                "--target",
                sha,
                "--generate-notes",
                "--verify-tag",
            ]
        ),
        f"Creating release {tag}",
    )
    url = decode(created).splitlines()[-1]
    if not url.startswith(("https://", "http://")):
        raise ReleaseError(f"gh release create returned no release URL: {url!r}")
    return url


def promote(args: argparse.Namespace) -> None:
    release = resolve_release(args.tag)
    promote_images(release.tag, release.sha)
    release_url = ensure_github_release(release.tag, release.sha, args.repository)
    context = {
        "tag": release.tag,
        "sha": release.sha,
        "previous_tag": release.previous_tag,
        "migrations": list(release.migrations),
        "release_url": release_url,
    }
    Path(args.context).write_text(json.dumps(context, indent=2) + "\n")
    sys.stdout.write(f"{release_url}\n")


def load_context(path: str) -> dict:
    context = json.loads(Path(path).read_text())
    parse_tag(context["tag"])
    if SHA_PATTERN.fullmatch(context["sha"]) is None:
        raise ReleaseError("The release context does not contain a full lowercase commit SHA")
    if not isinstance(context["migrations"], list) or not all(
        isinstance(name, str) for name in context["migrations"]
    ):
        raise ReleaseError("The release context has an invalid migration list")
    return context


def release_file(context: dict) -> str:
    return f"tag={context['tag']}\nsha={context['sha']}\n"


def pr_body(context: dict) -> str:
    lines = [f"[GitHub release]({context['release_url']})", ""]
    if context["previous_tag"] is None:
        lines.append("Migrations in the first CalVer release:")
    else:
        lines.append(f"Migrations added since `{context['previous_tag']}`:")
    lines.extend(f"- `{name}`" for name in context["migrations"])
    if not context["migrations"]:
        lines.append("None")
    return "\n".join(lines) + "\n"


def show_release_file(work_dir: Path, ref: str, runner: Command) -> bytes | None:
    result = runner(["git", "-C", str(work_dir), "show", f"{ref}:release"])
    return result.stdout if result.returncode == 0 else None


def verify_infra_branch(work_dir: Path, expected: str, runner: Command) -> None:
    actual = show_release_file(work_dir, "FETCH_HEAD", runner)
    if actual != expected.encode():
        raise ReleaseError(
            "The existing infra branch has a different release file; refusing to overwrite it"
        )
    changed = decode(
        output(
            runner(["git", "-C", str(work_dir), "diff", "--name-only", "origin/main...FETCH_HEAD"]),
            "Checking the existing infra branch diff",
        )
    ).splitlines()
    if changed != ["release"]:
        raise ReleaseError(f"The existing infra branch changes {changed}, not only release")


def fetch_infra_branch(work_dir: Path, branch: str, runner: Command) -> None:
    output(
        runner(["git", "-C", str(work_dir), "fetch", "origin", branch]),
        f"Fetching infra branch {branch}",
    )


def create_infra_pr(repository: str, branch: str, tag: str, body: str, runner: Command) -> None:
    url = output(
        runner(
            [
                "gh",
                "pr",
                "create",
                "--repo",
                repository,
                "--head",
                branch,
                "--base",
                "main",
                "--title",
                f"Release {tag}",
                "--body",
                body,
            ]
        ),
        "Creating the infra pull request",
    )
    sys.stdout.write(f"{decode(url)}\n")


def infra_pr(args: argparse.Namespace) -> None:
    context = load_context(args.context)
    tag = context["tag"]
    repository = args.repository
    work_dir = Path(args.work_dir)
    branch = f"release/{tag}"
    expected = release_file(context)
    body = pr_body(context)

    output(run_command(["gh", "auth", "setup-git"]), "Configuring GitHub Git authentication")
    output(
        run_command(["gh", "repo", "clone", repository, str(work_dir), "--", "--quiet"]),
        "Cloning trainhard-infra",
    )
    main_release = show_release_file(work_dir, "origin/main", run_command)

    listed = json.loads(
        output(
            run_command(
                [
                    "gh",
                    "pr",
                    "list",
                    "--repo",
                    repository,
                    "--state",
                    "all",
                    "--head",
                    branch,
                    "--limit",
                    "100",
                    "--json",
                    "state,url,body,headRefName,headRepositoryOwner",
                ]
            ),
            "Listing existing infra pull requests",
        )
    )
    owner = repository.split("/")[0]
    listed = [
        pull_request
        for pull_request in listed
        if pull_request.get("headRefName") == branch
        and (pull_request.get("headRepositoryOwner") or {}).get("login") == owner
    ]
    if len(listed) > 1:
        raise ReleaseError(f"Multiple infra pull requests use {branch}; refusing to choose one")
    if listed:
        pull_request = listed[0]
        state = pull_request["state"].lower()
        if state == "merged":
            if main_release != expected.encode():
                raise ReleaseError(
                    f"Merged infra pull request {pull_request['url']} does not match "
                    "the origin/main release file"
                )
            sys.stdout.write(f"{pull_request['url']}\n")
            return
        if state != "open":
            raise ReleaseError(
                f"Infra pull request {pull_request['url']} is {state}; refusing to reuse it"
            )
        fetch_infra_branch(work_dir, branch, run_command)
        verify_infra_branch(work_dir, expected, run_command)
        if pull_request.get("body", "").strip() != body.strip():
            raise ReleaseError(f"Infra pull request {pull_request['url']} has a different body")
        sys.stdout.write(f"{pull_request['url']}\n")
        return

    if main_release == expected.encode():
        sys.stdout.write("The infra release file already matches; no pull request is needed\n")
        return

    remote = run_command(
        [
            "git",
            "-C",
            str(work_dir),
            "ls-remote",
            "--exit-code",
            "--heads",
            "origin",
            f"refs/heads/{branch}",
        ]
    )
    if remote.returncode not in {0, 2}:
        output(remote, "Checking for an existing infra branch")
    if remote.returncode == 0:
        fetch_infra_branch(work_dir, branch, run_command)
        verify_infra_branch(work_dir, expected, run_command)
    else:
        output(
            run_command(["git", "-C", str(work_dir), "switch", "-c", branch, "origin/main"]),
            "Creating the infra release branch",
        )
        (work_dir / "release").write_text(expected)
        output(run_command(["git", "-C", str(work_dir), "add", "--", "release"]), "Staging release")
        changed = decode(
            output(
                run_command(["git", "-C", str(work_dir), "diff", "--cached", "--name-only"]),
                "Checking the infra release diff",
            )
        ).splitlines()
        if changed != ["release"]:
            raise ReleaseError(f"The infra pull request would change {changed}, not only release")
        output(
            run_command(
                [
                    "git",
                    "-C",
                    str(work_dir),
                    "-c",
                    "user.name=trainhard-release",
                    "-c",
                    "user.email=trainhard-release@users.noreply.github.com",
                    "commit",
                    "-m",
                    f"Release {tag}",
                ]
            ),
            "Committing the infra release",
        )
        output(
            run_command(["git", "-C", str(work_dir), "push", "--set-upstream", "origin", branch]),
            "Pushing the infra release branch",
        )
    create_infra_pr(repository, branch, tag, body, run_command)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    subparsers = parser.add_subparsers(dest="command", required=True)

    promote_parser = subparsers.add_parser("promote")
    promote_parser.add_argument("--tag", required=True)
    promote_parser.add_argument("--repository", required=True)
    promote_parser.add_argument("--context", required=True)
    promote_parser.set_defaults(handler=promote)

    infra_parser = subparsers.add_parser("infra-pr")
    infra_parser.add_argument("--repository", required=True)
    infra_parser.add_argument("--context", required=True)
    infra_parser.add_argument("--work-dir", required=True)
    infra_parser.set_defaults(handler=infra_pr)

    args = parser.parse_args()
    try:
        args.handler(args)
    except ReleaseError as error:
        sys.stderr.write(f"error: {error}\n")
        raise SystemExit(2) from error


if __name__ == "__main__":
    main()
