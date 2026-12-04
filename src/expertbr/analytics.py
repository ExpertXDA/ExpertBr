"""Historical snapshots, portfolio analytics, and the publication boundary."""

import csv
import io
import json
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path

from .core import STANDARD, Analyzer
from .models import fingerprint, repository
from .sources import SourceError


def now():
    return datetime.now(timezone.utc).isoformat(timespec="microseconds")


def identity(project):
    source = {key: value for key, value in project["source"].items() if key != "private"}
    return fingerprint([source, project["include"], project["exclude"], project["gitignore"]])


class History:
    def __init__(self, path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.connect() as db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS snapshots (
                    project TEXT NOT NULL, recorded TEXT NOT NULL, identity TEXT NOT NULL,
                    report TEXT NOT NULL, label TEXT NOT NULL, PRIMARY KEY(project, recorded, identity)
                );
                CREATE TABLE IF NOT EXISTS events (
                    project TEXT PRIMARY KEY, attempted TEXT NOT NULL, failure TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS portfolios (
                    at TEXT PRIMARY KEY, signature TEXT NOT NULL, mark TEXT NOT NULL,
                    method TEXT NOT NULL, lines INTEGER NOT NULL
                );
            """)

    @contextmanager
    def connect(self):
        db = sqlite3.connect(self.path, timeout=30)
        try:
            with db:
                yield db
        finally:
            db.close()

    def append(self, project, report, *, recorded=None, label="", configuration=None):
        project_id = project["id"]
        stamp = configuration or identity(project)
        at = recorded or now()
        with self.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            if recorded:
                # Git commit timestamps have one-second resolution.
                base = datetime.fromisoformat(recorded)
                until = (base + timedelta(seconds=1)).isoformat(timespec="microseconds")
                for existing, raw, previous_label in db.execute(
                        "SELECT recorded, report, label FROM snapshots WHERE project=? AND identity=?"
                        " AND recorded>=? AND recorded<? ORDER BY recorded", (project_id, stamp, at, until)):
                    if report.get("commit") == json.loads(raw).get("commit"):
                        at, label = existing, label or previous_label
                        break
                    if existing == at:
                        at = (datetime.fromisoformat(existing) + timedelta(microseconds=1)).isoformat(timespec="microseconds")
            db.execute("INSERT OR REPLACE INTO snapshots VALUES (?, ?, ?, ?, ?)",
                       (project_id, at, stamp, json.dumps(report), label))

    def status(self, project, failure=""):
        with self.connect() as db:
            db.execute("INSERT OR REPLACE INTO events VALUES (?, ?, ?)", (project["id"], now(), failure))

    def statuses(self):
        with self.connect() as db:
            return {key: {"attempted": attempted, "failure": failure}
                    for key, attempted, failure in db.execute("SELECT * FROM events")}

    def records(self):
        with self.connect() as db:
            return [{"id": key, "at": recorded, "identity": stamp, "report": json.loads(report), "label": label}
                    for key, recorded, stamp, report, label in db.execute(
                        "SELECT * FROM snapshots ORDER BY recorded, project, identity")]

    def mark_portfolio(self, config):
        projects = {p["id"]: identity(p) for p in config["projects"] if p["included"]}
        method = config["method"]
        newest = {}
        for item in self.records():
            if projects.get(item["id"]) == item["identity"] and item["report"]["standard"] == STANDARD:
                newest[item["id"]] = item
        if len(newest) != len(projects):
            return
        signature = fingerprint([STANDARD, method, sorted(projects.items())])
        mark = fingerprint([signature, [(key, item["at"]) for key, item in sorted(newest.items())]])
        lines = sum(item["report"]["totals"][method] for item in newest.values())
        with self.connect() as db:
            previous = db.execute("SELECT mark FROM portfolios ORDER BY at DESC LIMIT 1").fetchone()
            if (previous or newest) and previous != (mark,):
                db.execute("INSERT INTO portfolios VALUES (?, ?, ?, ?, ?)", (now(), signature, mark, method, lines))

    def private_view(self, config):
        view = portfolio(config, self.records(), audience="private")
        with self.connect() as db:
            generations = db.execute("SELECT at, signature, method, lines FROM portfolios ORDER BY at").fetchall()
        if not generations:
            return view
        projects = {p["id"]: identity(p) for p in config["projects"] if p["included"]}
        signature = fingerprint([STANDARD, config["method"], sorted(projects.items())])
        earliest = generations[0]
        points = []
        if earliest[1] == signature:
            earlier = [point for point in view["history"] if point["at"] < earliest[0]]
            if earlier and earlier[-1]["lines"] == earliest[3] and not earlier[-1].get("releases"):
                earlier.pop()
            points.extend(earlier)
        previous = points[-1]["lines"] if points else None
        peak = max((point["lines"] for point in points), default=0)
        prior_signature = earliest[1]
        for at, current, method, lines in generations:
            changed = current != prior_signature
            point = {"at": at, "method": method, "lines": lines, "br": lines / 90000, "composition_changed": changed}
            peak = lines if changed else max(peak, lines)
            point["record_lines"] = peak
            if previous is not None and not changed:
                point.update(delta_lines=lines - previous, delta_br=(lines - previous) / 90000,
                             milestones=[mark for mark in (1, 2, 5, 10, 20, 50, 100, 1000)
                                         if previous < mark * 90000 <= lines])
            points.append(point)
            previous, prior_signature = lines, current
        view["history"] = points
        return view

    def transfer_local(self, config, payload, *, matching_only=False):
        if payload.get("schema") != "expertbr.local-measurements/1":
            raise ValueError("Expected private local measurements")
        allowed = {p["id"]: identity(p) for p in config["projects"] if p["source"]["kind"] == "local"}
        records = []
        for row in payload["snapshots"]:
            report = row["report"]
            if allowed.get(row["id"]) != row["identity"]:
                if matching_only:
                    continue
                raise ValueError("Transfer does not match the configured local project")
            if report["standard"] != STANDARD:
                raise ValueError("Transfer uses a different measurement standard")
            for key in ("physical", "source", "files", "directories", "code", "comments", "blank"):
                value = report["totals"][key]
                if type(value) is not int or value < 0:
                    raise ValueError("Invalid transferred line count")
            for key in ("categories", "languages", "patches"):
                if not isinstance(report[key], dict):
                    raise ValueError("Missing transferred statistics")
            timestamp = datetime.fromisoformat(row["at"])
            if timestamp.tzinfo is None:
                raise ValueError("Transfer timestamp needs a timezone")
            records.append((row["id"], timestamp.astimezone(timezone.utc).isoformat(timespec="microseconds"),
                            row["identity"], json.dumps(report), str(row.get("label", ""))))
        with self.connect() as db:
            db.executemany("INSERT OR IGNORE INTO snapshots VALUES (?, ?, ?, ?, ?)", records)
        self.mark_portfolio(config)


def scan_project(project, history, *, directory=None, progress=None, token=None, historical_ref=None, label=""):
    source = dict(project["source"])
    if source["kind"] == "local" and directory:
        source["location"] = str(Path(directory) / Path(source["location"]).expanduser())
    if historical_ref:
        source["ref"] = historical_ref
        source["working"] = False
    try:
        read_token = token if source["kind"] == "github" and source["private"] else None
        report = Analyzer(history.path.with_name("cache.sqlite3")).scan(
            source, include=project["include"], exclude=project["exclude"], gitignore=project["gitignore"],
            token=read_token, progress=progress)
        recorded = None
        if historical_ref:
            if report.get("committed_at") is None:
                raise SourceError("Selected version has no Git commit timestamp")
            recorded = datetime.fromtimestamp(report["committed_at"], timezone.utc).isoformat(timespec="microseconds")
        history.append(project, report, recorded=recorded, label=label)
    except (OSError, SourceError, ValueError):
        if not historical_ref:
            history.status(project, "Scan failed. Last successful measurement retained.")
        raise
    if not historical_ref:
        history.status(project)
    return report


def project_report(project, snapshot, method, *, audience):
    report = snapshot["report"]
    publication = project["publication"]
    fields = set(publication["fields"])
    totals = report["totals"]
    row = {"name": project["name"] or project["id"], "lines": totals[method], "br": totals[method] / 90000}
    if audience == "private":
        row.update(id=project["id"], at=snapshot["at"], color=project["color"], icon=project["icon"], included=project["included"],
                   category=project["category"], stats=report, files=totals["files"],
                   languages=report["languages"], categories=report["categories"], patches=report["patches"])
        if "source_files" in totals:
            row["source_files"] = totals["source_files"]
        return row
    mode = publication["mode"]
    if mode == "alias":
        row["name"] = publication["alias"]
    if (mode == "full" and project["source"]["kind"] == "github" and not project["source"]["private"]
            and report.get("public_repository") is True):
        row["link"] = "https://github.com/" + project["source"]["location"]
    if "files" in fields:
        row["files"] = totals["files"]
        if "source_files" in totals:
            row["source_files"] = totals["source_files"]
    for field in ("languages", "categories", "patches"):
        if field in fields:
            row[field] = report[field]
    if "freshness" in fields:
        row["at"] = snapshot["at"]
    if "appearance" in fields:
        row.update(color=project["color"], icon=project["icon"], category=project["category"])
    return row


def compare(left, right):
    if (left["method"], left["standard"]) != (right["method"], right["standard"]):
        raise ValueError("Comparison requires the same ExpertSI version and method")
    difference = right["lines"] - left["lines"]
    return {"difference_lines": difference, "difference_br": difference / 90000,
            "ratio": right["lines"] / left["lines"] if left["lines"] else None,
            "relative_percent": difference * 100 / left["lines"] if left["lines"] else None}


def _series(records, segments, method, *, labels=False):
    previous = None
    peak = None
    points = []
    current = {}
    for at in sorted(records):
        for row in records[at]:
            current[row["id"]] = row
        if len(current) != len(segments):
            continue
        signature = tuple((key, row["identity"], row["report"]["standard"]) for key, row in sorted(current.items()))
        lines = sum(point["report"]["totals"][method] for point in current.values())
        changed = previous is not None and signature != previous[0]
        peak = lines if changed or peak is None else max(lines, peak)
        point = {"at": at, "lines": lines, "br": lines / 90000, "record_lines": peak,
                 "composition_changed": changed}
        if previous is not None and not changed:
            old = previous[1]
            point["delta_lines"] = lines - old
            point["delta_br"] = (lines - old) / 90000
            point["milestones"] = [step for step in (1, 2, 5, 10, 20, 50, 100, 1000)
                                   if old < step * 90000 <= lines]
        if labels:
            marks = [row["label"] for row in records[at] if row["label"]]
            if marks:
                point["releases"] = marks
        points.append(point)
        previous = signature, lines
    return points


def portfolio(config, records, *, audience="public"):
    if audience not in ("private", "public"):
        raise ValueError("Invalid analytics audience")
    private = audience == "private"
    method = config["method"]
    projects = {p["id"]: p for p in config["projects"]
                if private or p["included"] and p["publication"]["mode"] != "hidden"}
    selected = {key: p for key, p in projects.items() if p["included"]}
    latest = {}
    histories = {}
    merged_history = {}
    for row in sorted(records, key=lambda point: point["at"]):
        key = row["id"]
        if key not in projects or row["report"]["standard"] != STANDARD:
            continue
        project = projects[key]
        matches = row["identity"] == identity(project)
        if matches:
            latest[key] = row
        if private or matches and "history" in project["publication"]["fields"]:
            histories.setdefault(key, {}).setdefault(row["at"], []).append(row)
            if key in selected:
                merged_history.setdefault(row["at"], []).append(row)
    rows = []
    all_sizes = []
    languages = {}
    categories = {}
    files = 0
    files_complete = True
    source_files = 0
    source_files_complete = True
    aggregated = 0
    for key, project in projects.items():
        if key not in latest:
            continue
        row = project_report(project, latest[key], method, audience=audience)
        if key in selected:
            all_sizes.append(row["lines"])
            files_complete &= "files" in row
            files += row.get("files", 0)
            source_files_complete &= "source_files" in row
            source_files += row.get("source_files", 0)
        if not private and project["publication"]["mode"] == "total":
            aggregated += 1
            files_complete = False
            source_files_complete = False
            continue
        if key in selected:
            for name, stats in row.get("languages", {}).items():
                languages[name] = languages.get(name, 0) + stats["code"]
            for name, count in row.get("categories", {}).items():
                categories[name] = categories.get(name, 0) + count
        if key in histories:
            row["history"] = _series(histories[key], [key], method, labels=private)
        rows.append(row)
    lines = sum(all_sizes)
    summary = {"lines": lines, "br": lines / 90000, "projects": len(rows) if not private else len(all_sizes)}
    if not aggregated:
        summary.update(largest_lines=max(all_sizes, default=0), mean_lines=lines / len(all_sizes) if all_sizes else 0)
    if files_complete and all_sizes:
        summary["files"] = files
    if source_files_complete and all_sizes:
        summary["source_files"] = source_files
    series = []
    if private or config["public_history"] and all(
        "history" in project["publication"]["fields"] for project in selected.values()
    ):
        series = _series(merged_history, selected, method, labels=private) if selected else []
    if private and series and series[-1]["lines"] != lines:
        series[-1]["composition_changed"] = True
    return {"schema": "expertbr.public/1" if not private else "expertbr.private/1",
            "standard": STANDARD, "method": method, "locale": config["locale"], "precision": config["precision"],
            "summary": summary, "projects": rows, "languages": languages, "categories": categories, "history": series}


def public_from_import(payload):
    """Validate imports against public schema and rebuild supported fields."""
    if payload.get("schema") != "expertbr.public/1" or payload.get("standard") != STANDARD:
        raise ValueError("Expected an ExpertBr public export")
    method = payload.get("method")
    precision = payload.get("precision", 2)
    if method not in ("physical", "source") or not isinstance(precision, int) or not 0 <= precision <= 8:
        raise ValueError("Invalid public method or precision")

    def count(value):
        if type(value) is not int or not 0 <= value <= 10**16:
            raise ValueError("Invalid count in public report")
        return value

    def groups(items):
        return {str(name)[:80]: count(n) for name, n in list(items.items())[:200]}

    def history(points):
        rows = []
        for point in points:
            lines = count(point["lines"])
            date = datetime.fromisoformat(point["at"]).isoformat()
            rows.append({"at": date, "lines": lines, "br": lines / 90000,
                         "composition_changed": point.get("composition_changed") is True})
        rows.sort(key=lambda point: point["at"])
        for previous, point in zip(rows, rows[1:]):
            if not point["composition_changed"]:
                point.update(delta_lines=point["lines"] - previous["lines"],
                             delta_br=(point["lines"] - previous["lines"]) / 90000)
        return rows

    rows = []
    for item in payload["projects"]:
        lines = count(item["lines"])
        row = {"name": str(item["name"])[:180], "lines": lines, "br": lines / 90000}
        for field in ("files", "source_files"):
            if field in item:
                row[field] = count(item[field])
        link = item.get("link")
        if isinstance(link, str) and link.startswith("https://github.com/"):
            try:
                row["link"] = "https://github.com/" + repository(link)
            except ValueError:
                pass
        if "at" in item:
            row["at"] = datetime.fromisoformat(item["at"]).isoformat()
        for field in ("color", "category", "icon"):
            if field in item and isinstance(item[field], str):
                row[field] = item[field][:120]
        if "history" in item:
            row["history"] = history(item["history"])
        for key in ("categories", "patches"):
            if key in item:
                row[key] = groups(item[key])
        if "languages" in item:
            row["languages"] = {str(language)[:80]: {key: count(data[key]) for key in ("code", "physical", "files", "comments", "blank") if key in data}
                                for language, data in item["languages"].items()}
        rows.append(row)
    summary = payload["summary"]
    lines = count(summary["lines"])
    if lines < sum(row["lines"] for row in rows):
        raise ValueError("Public total is smaller than the sum of listed projects")
    clean = {"lines": lines, "br": lines / 90000, "projects": len(rows)}
    for field in ("files", "source_files"):
        if field in summary:
            clean[field] = count(summary[field])
    return {"schema": "expertbr.public/1", "standard": STANDARD, "method": method,
            "locale": "ru" if payload.get("locale") == "ru" else "en", "precision": precision,
            "summary": clean, "projects": rows, "languages": groups(payload.get("languages", {})),
            "categories": groups(payload.get("categories", {})), "history": history(payload.get("history", []))}


def report_csv(view):
    out = io.StringIO(newline="")
    writer = csv.writer(out)
    writer.writerow(("name", "lines", "Br", "method", "standard"))
    for row in view["projects"]:
        name = row["name"]
        if name.lstrip()[:1] in ("=", "+", "-", "@"):
            name = "'" + name
        writer.writerow((name, row["lines"], row["br"], view["method"], view["standard"]))
    return out.getvalue()
