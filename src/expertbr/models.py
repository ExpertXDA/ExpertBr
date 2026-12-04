"""Validated private configuration and atomic JSON persistence."""

import hashlib
import json
import os
import re
import tempfile
from pathlib import Path, PurePosixPath
from urllib.parse import urlsplit

REPOSITORY = re.compile(r"[A-Za-z0-9][A-Za-z0-9-]{0,38}/[A-Za-z0-9_.-]{1,100}\Z")
MODES = ("full", "named", "alias", "total", "hidden")
FIELDS = ("files", "languages", "categories", "history", "patches", "freshness", "appearance")
METHODS = ("physical", "source")
PROFILE_CARDS = ("overview", "projects", "growth", "languages", "spotlight", "expertsi", "compact", "ultimate")
PRESETS = {
    **{name: f"ExpertXDA/{name}" for name in ("ExpertBridge", "ExpertMagic", "ExpertPvP", "ExpertIDLE", "ExpertChat")},
    "WorldEdit": "EngineHub/WorldEdit", "Paper": "PaperMC/Paper", "Leaf": "Winds-Studio/Leaf",
}


def repository(value):
    value = value.strip()
    if "://" in value:
        url = urlsplit(value)
        if url.scheme != "https" or url.netloc.lower() != "github.com" or url.query or url.fragment:
            raise ValueError("Expected a GitHub repository URL")
        value = url.path.strip("/")
    value = value.removesuffix(".git")
    if not REPOSITORY.fullmatch(value) or value.rsplit("/", 1)[1] in (".", ".."):
        raise ValueError("Expected GitHub owner/repository")
    return value


def subdirectory(value):
    if not value or value == ".":
        return ""
    value = value.replace("\\", "/")
    path = PurePosixPath(value)
    if path.is_absolute() or ".." in path.parts or ":" in value or "\x00" in value:
        raise ValueError("Subdirectory must be relative to the project")
    return path.as_posix()


def read_json(path, default=None):
    try:
        return json.loads(Path(path).read_text(encoding="utf-8-sig"))
    except FileNotFoundError:
        if default is not None:
            return default
        raise


def atomic_write(path, data):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as handle:
        temporary = Path(handle.name)
        try:
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
        except BaseException:
            handle.close()
            temporary.unlink(missing_ok=True)
            raise
    try:
        os.replace(temporary, path)
    finally:
        temporary.unlink(missing_ok=True)


def json_bytes(data):
    return (json.dumps(data, ensure_ascii=False, indent=2, allow_nan=False) + "\n").encode()


def write_json(path, data):
    atomic_write(path, json_bytes(data))


def fingerprint(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True).encode()).hexdigest()


def normalize(config):
    method = config.get("method", "physical")
    if method not in METHODS:
        raise ValueError("Invalid counting method")
    locale = config.get("locale", "en")
    precision = int(config.get("precision", 2))
    if locale not in ("en", "ru") or not 0 <= precision <= 8:
        raise ValueError("Invalid number format")
    card_settings = config.get("cards", {})
    profile_card = config.get("profile_card", "ultimate")
    if not isinstance(card_settings, dict) or profile_card not in PROFILE_CARDS or any(
        not isinstance(options, dict) for name, options in card_settings.items() if name in PROFILE_CARDS
    ):
        raise ValueError("Invalid card configuration")
    projects = []
    seen = set()
    for raw in config.get("projects", []):
        project_id = raw["id"]
        if not re.fullmatch(r"[a-z0-9][a-z0-9_-]{0,63}", project_id) or project_id in seen:
            raise ValueError("Project IDs must be unique lowercase identifiers")
        seen.add(project_id)
        source = raw.get("source", {})
        kind = source.get("kind")
        if kind not in ("local", "github"):
            raise ValueError("Invalid project source")
        location = source.get("location", "").strip()
        if not location:
            raise ValueError("Project source is required")
        source = {
            "kind": kind, "location": repository(location) if kind == "github" else location,
            "ref": str(source.get("ref", "")).strip(), "directory": subdirectory(source.get("directory", "")),
            "private": kind == "local" or source.get("private", True) is not False,
            "working": source.get("working") is True,
        }
        publication = raw.get("publication", {})
        mode = publication.get("mode", "hidden")
        if mode not in MODES:
            raise ValueError("Invalid publication mode")
        alias = str(publication.get("alias", "")).strip()
        name = str(raw.get("name", "")).strip()
        if mode == "alias" and not alias or mode in ("full", "named") and not name:
            raise ValueError("Visible projects need an explicitly chosen name or alias")
        auto = int(raw.get("interval_minutes", 0))
        if not 0 <= auto <= 525600:
            raise ValueError("Invalid update interval")
        projects.append({
            "id": project_id, "name": name, "source": source, "category": str(raw.get("category", "")),
            "color": str(raw.get("color", "")), "icon": str(raw.get("icon", "")),
            "order": int(raw.get("order", len(projects))), "included": raw.get("included", True) is True,
            "interval_minutes": auto, "include": list(map(str, raw.get("include", []))),
            "exclude": list(map(str, raw.get("exclude", []))),
            "gitignore": raw.get("gitignore", True) is True,
            "publication": {"mode": mode, "alias": alias, "fields": [f for f in FIELDS if f in publication.get("fields", [])]},
        })
    return {"method": method, "locale": locale, "precision": precision, "profile_card": profile_card,
            "public_history": config.get("public_history") is True,
            "projects": sorted(projects, key=lambda project: project["order"]),
            "cards": {key: value for key, value in card_settings.items() if key in PROFILE_CARDS}}
