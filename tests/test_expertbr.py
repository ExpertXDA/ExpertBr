import json
import subprocess
import sys
import xml.etree.ElementTree as ET

import pytest

from expertbr import publish, sources
from expertbr.analytics import History, compare, portfolio, scan_project
from expertbr.core import Analyzer, measure
from expertbr.models import normalize, write_json
from expertbr.render import BADGE_TYPES, CARD_TYPES, THEMES, png, render_badge, render_card
from expertbr.si import UNITS, convert, display


def git(root, *args):
    return subprocess.check_output(["git", "-C", str(root), *args], stderr=subprocess.STDOUT).decode().strip()


def save(root, path, text):
    destination = root / path
    destination.parent.mkdir(parents=True, exist_ok=True)
    if isinstance(text, bytes):
        destination.write_bytes(text)
    else:
        destination.write_text(text, encoding="utf-8")
    return destination


def initialize(root):
    root.mkdir(exist_ok=True)
    git(root, "init", "-q")
    git(root, "config", "user.email", "test@example.invalid")
    git(root, "config", "user.name", "ExpertBr Test")
    git(root, "config", "core.autocrlf", "false")


def commit(root, message):
    git(root, "add", ".")
    git(root, "commit", "-qm", message)
    return git(root, "rev-parse", "HEAD")


def project(id="internal-id", mode="hidden", **kwargs):
    return {"id": id, "name": "Approved display", "source": {"kind": "local", "location": "SENSITIVE_SOURCE_PATH"},
            "publication": {"mode": mode, "alias": "Public alias"}, **kwargs}


@pytest.mark.parametrize("unit,lines", list(UNITS.items()))
def test_units(unit, lines):
    assert convert(lines, "lines", unit) == 1
    assert convert(3, unit, "lines") == lines * 3
    assert convert(90000) == 1
    assert display(0) == "0.00 Br"
    assert display(90000, "mBr", 0) == "1,000 mBr"
    assert display(-89999, "auto", 1) == "-1.0 Br"
    assert display(1, "mBr", 3, "ru") == "0,011 mBr"


@pytest.mark.parametrize("data", [
    b"// comment\r\n\r\nclass Foo {} // inline\r",
    "// comment\n\nclass Foo {} // inline".encode("utf-16"),
    "// café\n\nclass Foo {} // inline\n".encode("cp1252"),
    "// комм\n\nclass Foo {} // inline\n".encode("utf-32"),
])
def test_physical_comments_and_encodings(data):
    assert measure(data, "java") == {"physical": 3, "code": 1, "comments": 1, "blank": 1}
    assert measure(b"", "python")["physical"] == 0
    assert measure(b"\x00\x17\x00", "text", True) is None
    assert measure(b'print("# value")\n# comment', "python") == {"physical": 2, "code": 1, "comments": 1, "blank": 0}
    assert measure(b"#include <stdio.h>\n", "c")["code"] == 1


def test_selection_categories_worktree_patches_and_cache(tmp_path):
    root = tmp_path / "workspace"
    root.mkdir()
    save(root, ".gitignore", "*.log\nignored.py\n")
    save(root, "ignored.py", "raise Exception()")
    save(root, "src/main.java", "// header\n\nclass Main {}\n")
    save(root, "src/nested/.gitignore", "*.py\n!keep.py\n")
    save(root, "src/nested/skip.py", "ignore = 1")
    save(root, "src/nested/keep.py", "keep = 1")
    save(root, "node_modules/dependency.js", "alert(1)")
    save(root, "dist/keep.js", "const bundled = 1;")
    save(root, "dist/drop.js", "const dropped = 1;")
    save(root, "tests/MainTest.java", "class MainTest{}")
    save(root, "docs/page.md", "# intro")
    save(root, "configuration.yml", "# config\nkey: true")
    save(root, "build.gradle", "plugins {}")
    save(root, "binary.py", b"A\x00\x1c")
    save(root, "generated.py", "# @generated\nx=1")
    save(root, "script.min.js", "let x=2;")
    save(root, "paper.patch", "--- a/file\n+++ b/file\n@@ -1,2 +1,2 @@\n old\n-before\n+after\n")
    analyzer = Analyzer(tmp_path / "cache.sqlite3", workers=3)
    source = {"kind": "local", "location": root.as_posix()}
    first = analyzer.scan(source, include=["dist/*.js"], exclude=["dist/drop.js"])
    assert first["totals"]["physical"] == 14
    assert first["totals"]["source"] == 3
    assert first["totals"]["files"] == 10
    assert first["totals"]["directories"] == 5
    assert first["categories"] == {"source": 5, "tests": 1, "docs": 1, "config": 6, "build": 1, "patch": 6}
    assert first["patches"] == {"added": 1, "removed": 1, "context": 1, "physical": 6, "files": 1}
    assert first["languages"]["Java"]["code"] == 2
    assert "Diff" not in first["languages"]
    second = analyzer.scan(source, include=["dist/*.js"], exclude=["dist/drop.js"])
    assert second["cache_hits"] > 8
    save(root, "src/main.java", "class Main {}\nclass Second {}")
    updated = analyzer.scan(source, include=["dist/*.js"], exclude=["dist/drop.js"])
    assert updated["cache_hits"] == second["cache_hits"] - 1
    assert updated["totals"]["source"] == 4
    assert updated["totals"]["physical"] == 13


def test_git_objects_tags_scope_ignore_and_no_checkout(tmp_path):
    root = tmp_path / "git-tree"
    initialize(root)
    empty = Analyzer().scan({"kind": "local", "location": str(root)})
    assert empty["totals"]["files"] == 0
    save(root, "folder/test.py", "a = 1\n")
    save(root, ".gitignore", "excluded/\n")
    save(root, "excluded/bad.py", "exec('raise RuntimeError()')")
    old = commit(root, "initial")
    git(root, "tag", "v1")
    save(root, "folder/test.py", "a = 2\nb = 3\n")
    save(root, "page.md", "# tracked")
    new = commit(root, "another")
    save(root, "folder/test.py", "a = 4\nb = 5\nc = 6\n")
    save(root, "folder/new.py", "x = 1\n")
    analyzer = Analyzer(tmp_path / "cache.sqlite3")
    settings = {"kind": "local", "location": str(root), "directory": "folder"}
    assert analyzer.scan(settings)["commit"] == new
    assert analyzer.scan(settings)["totals"]["physical"] == 2
    assert analyzer.scan({**settings, "ref": "v1"})["commit"] == old
    assert analyzer.scan({**settings, "ref": old})["totals"]["physical"] == 1
    assert analyzer.scan({**settings, "working": True})["totals"]["physical"] == 4
    with pytest.raises(sources.SourceError):
        analyzer.scan({**settings, "directory": "excluded", "ref": old})
    assert git(root, "rev-parse", "HEAD") == new
    assert git(root, "status", "--short").splitlines() == ["M folder/test.py", "?? folder/new.py"]


def test_path_safety(tmp_path):
    source = tmp_path / "source"
    source.mkdir()
    outside = save(tmp_path, "secret.py", "secret = 'never read'")
    try:
        (source / "linked.py").symlink_to(outside)
    except (OSError, NotImplementedError):
        pytest.skip("Symlink creation unavailable")
    assert Analyzer().scan({"kind": "local", "location": str(source)})["totals"]["physical"] == 0
    with pytest.raises(ValueError):
        publish.safe_path(source, "linked.py")


def test_github_auth_is_scoped_and_errors_are_safe(monkeypatch, tmp_path):
    monkeypatch.setenv("GIT_CONFIG_PARAMETERS", "inject")
    monkeypatch.setenv("EXPERTBR_READ_TOKEN", "REAL_SECRET")
    env = sources.git_environment("REAL_SECRET")
    assert "GIT_CONFIG_PARAMETERS" not in env
    assert "EXPERTBR_READ_TOKEN" not in env
    assert env["GIT_CONFIG_KEY_0"] == "http.https://github.com/.extraHeader"
    assert "REAL_SECRET" not in repr(env)
    captured = []

    def fail_with_secret(cmd, **kwargs):
        captured.append(cmd)
        return subprocess.CompletedProcess(cmd, 128, b"", b"fatal: 401 REAL_SECRET SENSITIVE_SOURCE_PATH")

    monkeypatch.setattr(sources.subprocess, "run", fail_with_secret)
    with pytest.raises(sources.SourceError, match="token expiry") as error:
        sources.git(tmp_path, "fetch", "https://github.com/org/repo.git", token="REAL_SECRET")
    assert "REAL_SECRET" not in str(error.value)
    assert "SENSITIVE_SOURCE_PATH" not in str(error.value)
    assert "REAL_SECRET" not in repr(captured)


def test_github_selected_ref_for_private_and_verified_public(monkeypatch, tmp_path):
    import contextlib
    initialize(tmp_path)
    save(tmp_path, "code.py", "a = 1\n")
    head = commit(tmp_path, "fixture")
    seen = []

    @contextlib.contextmanager
    def transport(repo, ref, token):
        seen.append((repo, ref, token))
        yield tmp_path, head

    monkeypatch.setattr(sources, "github_objects", transport)
    monkeypatch.setattr(sources, "public_github", lambda name: name == "org/public")
    store = History(tmp_path / "state" / "history.sqlite3")
    config = normalize({"projects": [
        {"id": "public", "name": "Public name", "source": {"kind": "github", "location": "org/public", "private": False, "ref": "stable"}, "publication": {"mode": "full"}},
        {"id": "private", "name": "Private alias", "source": {"kind": "github", "location": "org/private"}, "publication": {"mode": "full"}},
    ]})
    for item in config["projects"]:
        scan_project(item, store, token="SENSITIVE")
    assert seen == [("org/public", "stable", None), ("org/private", "", "SENSITIVE")]
    visible = portfolio(config, store.records())
    assert visible["projects"][0]["link"] == "https://github.com/org/public"
    assert "link" not in visible["projects"][1]
    monkeypatch.setattr(sources, "public_github", lambda _: False)
    monkeypatch.setattr(publish, "public_github", lambda _: False)
    assert "link" not in publish.preview(config, store.records(), verify_links=True)["projects"][0]


def fake_report(lines):
    return {"standard": "ExpertSI/1", "totals": {"physical": lines, "source": lines // 2, "files": 2,
            "directories": 1, "code": lines // 2, "comments": 0, "blank": 0},
            "languages": {"SECRET_LANGUAGE": {"code": 12}}, "categories": {"source": lines},
            "patches": {"files": 1}, "commit": "SENSITIVE_COMMIT_ID", "path": "SENSITIVE_SOURCE_PATH",
            "secret": "SENSITIVE_READ_TOKEN"}


def test_privacy_all_modes_svg_json_csv_and_full_readme_bytes(tmp_path):
    config = normalize({"public_history": True, "projects": [
        project("secret-hidden"), project("only-total", "total"), project("as-alias", "alias"),
        project("named", "named"), project("full", "full"), project("excluded", "named", included=False),
    ]})
    store = History(tmp_path / "state" / "history.sqlite3")
    for i, item in enumerate(config["projects"], 1):
        store.append(item, fake_report(i * 100), label="SECRET_RELEASE")
    rows = store.records()
    view = portfolio(config, rows)
    assert view["summary"] == {"lines": 1400, "br": 1400 / 90000, "projects": 3}
    assert view["history"] == []
    assert view["projects"][0] == {"name": "Public alias", "lines": 300, "br": 300 / 90000}
    assert "link" not in view["projects"][-1]
    readme = save(tmp_path, "README.md", b"\xef\xbb\xbf# Keep\r\n<!-- expertbr:start -->\r\nold\r\n<!-- expertbr:end -->\ntrailer\r\n")
    exported = tmp_path / "publication"
    publish.publish(config, rows, exported, site=True, readme=readme, verify_links=False)
    assert readme.read_bytes().startswith(b"\xef\xbb\xbf# Keep\r\n<!-- expertbr:start -->\r\n<picture>")
    assert readme.read_bytes().endswith(b"<!-- expertbr:end -->\ntrailer\r\n")
    files = set()
    for path in exported.iterdir():
        files.add(path.name)
        output = path.read_text(encoding="utf-8")
        for secret in ("SENSITIVE_", "SECRET_LANGUAGE", "SECRET_RELEASE", "secret-hidden", "only-total", "as-alias"):
            assert secret not in output
    assert set(publish.PUBLIC_FILES) <= files
    assert set(publish.WEB_FILES) <= files
    with pytest.raises(ValueError):
        publish.update_readme_bytes(b"just a readme", "new")


def test_history_real_measurements_stale_and_composition(tmp_path):
    workspace = tmp_path / "code"
    initialize(workspace)
    save(workspace, "main.py", "x = 1\n")
    old = commit(workspace, "v1")
    save(workspace, "main.py", "x = 2\ny = 3\n")
    commit(workspace, "v2")
    item = project(project_id := "bridge", "named")
    item["source"]["location"] = str(workspace)
    item["publication"]["fields"] = ["history"]
    config = normalize({"projects": [item], "public_history": True})
    entry = config["projects"][0]
    history = History(tmp_path / "state" / "history.sqlite3")
    scan_project(entry, history)
    history.mark_portfolio(config)
    scan_project(entry, history, historical_ref=old, label="v1")
    assert [point["lines"] for point in portfolio(config, history.records())["history"]] == [1, 2]
    assert portfolio(config, history.records())["history"][-1]["delta_lines"] == 1
    assert all("releases" not in point for point in portfolio(config, history.records())["history"])
    assert history.private_view(config)["history"][0]["releases"] == ["v1"]
    changed = {**config, "method": "source"}
    history.mark_portfolio(changed)
    series = history.private_view(changed)["history"]
    assert series[-1]["composition_changed"] and "delta_lines" not in series[-1]
    assert series[-1]["method"] == "source"
    with pytest.raises(ValueError):
        compare({"method": "physical", "standard": "ExpertSI/1", "lines": 9}, {"method": "source", "standard": "ExpertSI/1", "lines": 10})
    assert compare({"method": "source", "standard": "ExpertSI/1", "lines": 0}, {"method": "source", "standard": "ExpertSI/1", "lines": 10})["ratio"] is None
    workspace.rename(tmp_path / "disconnected")
    with pytest.raises(sources.SourceError):
        scan_project(entry, history)
    assert history.statuses()[project_id]["failure"]
    assert portfolio(config, history.records())["summary"]["lines"] == 2
    clone = History(tmp_path / "second-state" / "history.sqlite3")
    transfer = {"schema": "expertbr.local-measurements/1", "snapshots": history.records()}
    clone.transfer_local(config, transfer)
    clone.transfer_local(config, transfer)
    assert clone.records() == history.records()


def test_all_card_types_themes_badges_and_injection(tmp_path):
    config = normalize({"locale": "ru", "projects": [project("named", "named")]})
    history = History(tmp_path / "history.sqlite3")
    history.append(config["projects"][0], fake_report(45200))
    data = portfolio(config, history.records())
    for card in CARD_TYPES:
        for theme in THEMES:
            graphic = render_card(data, card, {"theme": theme, "title": '<script>alert(1)</script>', "width": 320,
                                               "palette": ['url("https://evil.invalid")'], "gradient": ["#218eef", "hsl(80, 52%, 70%)"]})
            root = ET.fromstring(graphic)
            assert root.tag.endswith("svg") and root.attrib["width"] == "320"
            assert "<script>" not in graphic and "evil.invalid" not in graphic
            assert "ExpertSI/1" in graphic
    for kind in BADGE_TYPES:
        for style in ("aurora", "classic", "flat"):
            ET.fromstring(render_badge(data, kind, style))
    assert png(render_card(data)).startswith(b"\x89PNG\r\n\x1a\n")


def test_cli_publication_stdout_is_scoped(tmp_path):
    item = project("bridge", "alias")
    location = tmp_path / "private_location"
    location.mkdir()
    save(location, "unpublished.py", "real_secret_value=1")
    item["source"]["location"] = str(location)
    config_file = tmp_path / "private.json"
    write_json(config_file, {"projects": [item]})
    run = [sys.executable, "-m", "expertbr.cli"]
    subprocess.run([*run, "scan", "--config", str(config_file)], check=True, capture_output=True)
    preview = subprocess.run([*run, "publish", "--config", str(config_file)], check=True, capture_output=True)
    body = json.loads(preview.stdout)
    assert not body["written"] and body["data"]["projects"][0]["name"] == "Public alias"
    assert "private_location" not in (preview.stdout + preview.stderr).decode()
    assert "real_secret_value" not in preview.stdout.decode()
    cloud = subprocess.run([*run, "scan", "--cloud", "--config", str(config_file)], check=True, capture_output=True)
    assert json.loads(cloud.stdout) == {"results": []}
