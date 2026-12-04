"""Export an allowlisted analytics view and optionally update a marked README block."""

import re
from pathlib import Path

from .analytics import portfolio, report_csv
from .models import atomic_write, json_bytes
from .render import BADGE_TYPES, CARD_TYPES, render_badge, render_card
from .sources import public_github

START = "<!-- expertbr:start -->"
END = "<!-- expertbr:end -->"
PUBLIC_FILES = ("statistics.json", "statistics.csv", "embed.md",
                *(f"{card}.svg" for card in CARD_TYPES),
                *(f"badge-{badge}.svg" for badge in BADGE_TYPES),
                *(f"{card}-{theme}.svg" for card in CARD_TYPES for theme in ("light", "dark")))
WEB_FILES = ("index.html", "styles.css", "app.js", "cards.js", "kit.js", "mark.svg")
REVEAL_NOTE = (
    "Totals may reveal the combined size of unnamed projects by subtraction. "
    "Historical measurements can reveal changes over time. Old exports may remain in Git and third-party caches."
)


def readme_block(folder="expertbr", page=None, card="ultimate"):
    if not re.fullmatch(r"[a-zA-Z0-9._/-]+", folder) or folder.startswith("/") or ".." in folder.split("/"):
        raise ValueError("Invalid relative README asset path")
    if card not in CARD_TYPES:
        raise ValueError("Invalid profile card")
    picture = f'<picture>\n  <source media="(prefers-color-scheme: dark)" srcset="{folder}/{card}-dark.svg">\n'
    picture += f'  <img src="{folder}/{card}-light.svg" alt="ExpertBr ecosystem statistics">\n</picture>'
    if page:
        if not re.fullmatch(r"https://[A-Za-z0-9./_~-]+", page):
            raise ValueError("Expected an HTTPS analytics page URL")
        picture = f'<a href="{page}">\n{picture}\n</a>'
    return picture + f"\n\n![ExpertBr]({folder}/badge-br.svg)"


def update_readme_bytes(original, markdown):
    if original.count(START.encode()) != 1 or original.count(END.encode()) != 1:
        raise ValueError("README requires exactly one ExpertBr marker pair")
    beginning, rest = original.split(START.encode())
    if END.encode() in beginning:
        raise ValueError("ExpertBr README markers are reversed")
    _, ending = rest.split(END.encode())
    newline = b"\r\n" if b"\r\n" in original else b"\n"
    block = newline.join(line.encode() for line in markdown.splitlines())
    return beginning + START.encode() + newline + block + newline + END.encode() + ending


def safe_path(root, filename):
    root = Path(root).absolute()
    path = root / filename
    for parent in (path, *path.parents):
        if parent.is_symlink() or getattr(parent, "is_junction", lambda: False)():
            raise ValueError("Publication path must use ordinary files and directories")
    return path


def export_site(directory, view=None):
    assets = Path(__file__).with_name("web")
    for filename in WEB_FILES:
        atomic_write(safe_path(directory, filename), (assets / filename).read_bytes())
    guides = Path(__file__).with_name("templates")
    for filename in ("expertbr.yml", "expertbr-local.yml"):
        atomic_write(safe_path(directory, filename), (guides / filename).read_bytes())
    if view is not None:
        atomic_write(safe_path(directory, "statistics.json"), json_bytes(view))
    else:
        placeholder = safe_path(directory, "statistics.json")
        if not placeholder.exists():
            atomic_write(placeholder, json_bytes({"example": True}))


def preview(config, records, *, verify_links=False):
    if verify_links:
        config = {**config, "projects": [{**project, "source": {**project["source"], "private": (
            project["source"]["private"] or not project["included"] or project["publication"]["mode"] != "full"
            or not public_github(project["source"]["location"]))}}
            for project in config["projects"]]}
    return portfolio(config, records)


def card_text(config):
    return {card: {key: config["cards"][card][key] for key in ("title", "subtitle") if config["cards"][card].get(key)}
            for card in CARD_TYPES if config["cards"].get(card) and any(config["cards"][card].get(key) for key in ("title", "subtitle"))}


def publish(config, records, output, *, readme=None, folder="expertbr", page=None, site=False, verify_links=True, view=None):
    view = view if view is not None else preview(config, records, verify_links=verify_links)
    if view.get("schema") != "expertbr.public/1":
        raise ValueError("Expected a public publication view")
    if readme:
        readme = Path(readme).absolute()
        readme = safe_path(readme.parent, readme.name)
    markdown = readme_block(folder, page, config.get("profile_card", "ultimate"))
    new_readme = update_readme_bytes(readme.read_bytes(), markdown) if readme else None
    exports = {"statistics.json": json_bytes(view), "statistics.csv": report_csv(view).encode(),
               "embed.md": markdown.encode()}
    for card in CARD_TYPES:
        preset = config["cards"].get(card, {})
        exports[f"{card}.svg"] = render_card(view, card, preset).encode()
        for preference, theme in (("dark", "github-dark"), ("light", "github-light")):
            options = {key: value for key, value in preset.items() if key not in (
                "background", "foreground", "muted", "stroke", "palette", "gradient", "opacity")}
            exports[f"{card}-{preference}.svg"] = render_card(view, card, {**options, "theme": theme}).encode()
    for badge in BADGE_TYPES:
        exports[f"badge-{badge}.svg"] = render_badge(view, badge).encode()
    destinations = {name: safe_path(output, name) for name in exports}
    for name, content in exports.items():
        atomic_write(destinations[name], content)
    if site:
        export_site(output, view)
    if readme:
        atomic_write(readme, new_readme)
    return view
