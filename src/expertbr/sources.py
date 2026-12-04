"""Read-only local and GitHub sources. Git analysis reads blob objects."""

import base64
import os
import re
import subprocess
import tempfile
from contextlib import contextmanager
from pathlib import Path
from urllib.error import URLError
from urllib.request import Request, urlopen
import json

from pathspec import GitIgnoreSpec

from .models import repository, subdirectory


class SourceError(RuntimeError):
    """Source failure with a diagnostic safe to show in a CI job."""


def git_environment(token=None):
    env = {key: value for key, value in os.environ.items()
           if not key.upper().startswith(("GIT_", "EXPERTBR_READ_TOKEN", "EXPERTBR_WRITE_TOKEN"))}
    env.update(GIT_TERMINAL_PROMPT="0", GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL=os.devnull)
    if token:
        auth = base64.b64encode(f"x-access-token:{token}".encode()).decode("ascii")
        env.update(GIT_CONFIG_COUNT="1", GIT_CONFIG_KEY_0="http.https://github.com/.extraHeader",
                   GIT_CONFIG_VALUE_0=f"Authorization: Basic {auth}")
    return env


def git_command(root, *args):
    return ["git", "-C", str(root), "-c", "core.fsmonitor=false", "-c", "core.hooksPath=" + os.devnull,
            "-c", "protocol.ext.allow=never", "-c", "http.followRedirects=false", *args]


def git(root, *args, token=None, required=True, timeout=120):
    try:
        result = subprocess.run(git_command(root, *args), env=git_environment(token),
                                capture_output=True, timeout=timeout)
    except (OSError, subprocess.TimeoutExpired) as error:
        raise SourceError("Git unavailable or timed out") from error
    if required and result.returncode:
        message = "Git could not read the selected version"
        cause = result.stderr.lower()
        if any(tag in cause for tag in (b"403", b"401", b"authentication", b"could not read username", b"repository not found")):
            message = "Repository unavailable. Check access, repository name and read token expiry."
        if b"429" in cause or b"rate limit" in cause:
            message = "GitHub rate limit reached. Retry after the limit resets."
        raise SourceError(message)
    return result.stdout if result.returncode == 0 else None


def public_github(repo):
    request = Request(f"https://api.github.com/repos/{repository(repo)}",
                      headers={"Accept": "application/vnd.github+json", "User-Agent": "ExpertBr/1.0"})
    try:
        with urlopen(request, timeout=8) as response:
            data = json.load(response)
        return data.get("private") is False and data.get("full_name", "").lower() == repo.lower()
    except (URLError, TimeoutError, ValueError):
        return False


def resolve(root, reference):
    return git(root, "rev-parse", "--verify", "--end-of-options", f"{reference}^{{commit}}").decode().strip()


@contextmanager
def github_objects(repo, ref, token):
    if ref.startswith("-") or any(char.isspace() or char in ":*^~\\" for char in ref):
        raise SourceError("Use a branch, tag or commit as the GitHub ref")
    with tempfile.TemporaryDirectory(prefix="expertbr-") as directory:
        git(directory, "init", "--bare", "--template=")
        git(directory, "fetch", "--quiet", "--depth=1", "--no-tags",
            f"https://github.com/{repository(repo)}.git", ref or "HEAD", token=token)
        yield Path(directory), resolve(directory, "FETCH_HEAD")


def tree_entries(root, commit, prefix):
    entries = git(root, "ls-tree", "-rlz", "--full-tree", commit)
    for entry in entries.split(b"\0"):
        if not entry:
            continue
        meta, name = entry.split(b"\t", 1)
        mode, kind, oid, size = meta.split()
        path = name.decode("utf-8", "surrogateescape")
        if mode not in (b"100644", b"100755") or kind != b"blob":
            continue
        if prefix and not path.startswith(prefix + "/"):
            continue
        yield path.removeprefix(prefix + "/") if prefix else path, oid.decode(), int(size)


@contextmanager
def blob_reader(root):
    with subprocess.Popen(git_command(root, "cat-file", "--batch"), env=git_environment(),
                          stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL) as reader:
        def read(oid, size):
            reader.stdin.write(oid.encode("ascii") + b"\n")
            reader.stdin.flush()
            header = reader.stdout.readline().split()
            if len(header) != 3 or header[0] != oid.encode("ascii") or header[1] != b"blob" or int(header[2]) != size:
                raise SourceError("Git object stream ended unexpectedly")
            contents = reader.stdout.read(size)
            if len(contents) != size or reader.stdout.read(1) != b"\n":
                raise SourceError("Git object stream ended unexpectedly")
            return contents
        try:
            yield read
        finally:
            reader.stdin.close()
            try:
                reader.wait(timeout=5)
            except subprocess.TimeoutExpired:
                reader.kill()


def git_root(path):
    root = git(path, "rev-parse", "--show-toplevel", required=False)
    if root is None:
        return None
    return Path(os.fsdecode(root.rstrip(b"\r\n"))).resolve()


def worktree_files(root, scope, use_ignore, prune):
    top = git_root(root)
    if top and use_ignore:
        raw = git(top, "ls-files", "-z", "--cached", "--others", "--exclude-standard")
        for path in sorted(set(raw.split(b"\0")) - {b""}):
            full = top / os.fsdecode(path)
            if full.is_relative_to(scope):
                yield full, full.relative_to(scope).as_posix()
        return
    # Keep nested ignore files relative to the directory that declares them.
    ancestor_specs = {}
    for here, dirs, names in os.walk(scope, followlinks=False):
        current = Path(here)
        local = current / ".gitignore"
        rules = ancestor_specs.get(current.parent, ())
        if use_ignore and local.is_file() and not local.is_symlink():
            spec = GitIgnoreSpec.from_lines(local.read_text(encoding="utf-8-sig", errors="replace").splitlines())
            rules = (*rules, (current, spec))
        ancestor_specs[current] = rules

        def ignored(child, suffix=""):
            matched = False
            for base, spec in rules:
                result = spec.check_file(child.relative_to(base).as_posix() + suffix)
                if result.include is not None:
                    matched = result.include
            return matched

        dirs[:] = [name for name in sorted(dirs) if not prune((current / name).relative_to(scope).as_posix())
                   and not ignored(current / name, "/") and not (current / name).is_symlink()
                   and not getattr(current / name, "is_junction", lambda: False)()]
        for name in sorted(names):
            full = current / name
            if not ignored(full):
                yield full, full.relative_to(scope).as_posix()


def contained_scope(root, directory):
    scope = (root / subdirectory(directory)).resolve()
    if not scope.is_relative_to(root) or not scope.is_dir():
        raise SourceError("Local source directory unavailable")
    return scope


def tag_refs(root):
    data = git(root, "for-each-ref", "--format=%(refname:short)", "refs/tags")
    return data.decode("utf-8", errors="replace").splitlines()


def commit_date(root, commit):
    data = git(root, "cat-file", "commit", commit)
    match = re.search(rb"^committer .* (\d+) [+-]\d{4}$", data.split(b"\n\n", 1)[0], re.MULTILINE)
    return int(match[1]) if match else None
