"""Command-line entry point for ExpertBr."""

import argparse
import os
import sqlite3
import sys
import time
from datetime import datetime
from pathlib import Path

from . import __version__
from .analytics import History, compare, identity, portfolio, public_from_import, report_csv, scan_project
from .core import STANDARD, Analyzer
from .models import atomic_write, json_bytes, normalize, read_json, repository, subdirectory
from .publish import REVEAL_NOTE, card_text, export_site, preview, publish
from .render import BADGE_TYPES, CARD_TYPES, png, render_badge, render_card
from .si import UNITS, convert
from .sources import SourceError, tag_refs


def _arguments():
    parser = argparse.ArgumentParser(prog="expertbr", description="Measure your code in Bridges.")
    parser.add_argument("--version", action="version", version=__version__)
    shared = argparse.ArgumentParser(add_help=False)
    shared.add_argument("--config", type=Path, default=Path("expertbr.private.json"))
    shared.add_argument("--state", type=Path)
    shared.add_argument("--debug", action="store_true", help="Show operation diagnostics without paths or credentials")
    commands = parser.add_subparsers(dest="command", required=True)
    scan = commands.add_parser("scan", parents=[shared], help="Analyze a source or configured projects")
    target = scan.add_mutually_exclusive_group()
    target.add_argument("--repo")
    target.add_argument("--path")
    target.add_argument("--project", action="append")
    scan.add_argument("--ref", default="")
    scan.add_argument("--directory", default="")
    scan.add_argument("--include", action="append", default=[])
    scan.add_argument("--exclude", action="append", default=[])
    scan.add_argument("--working", action="store_true")
    scan.add_argument("--no-gitignore", action="store_true")
    scan.add_argument("--github-public", action="store_true")
    environment = scan.add_mutually_exclusive_group()
    environment.add_argument("--cloud", action="store_true", help="Use last saved snapshots for local sources")
    environment.add_argument("--local-only", action="store_true", help="Analyze configured local projects only")
    scan.add_argument("--watch", action="store_true", help="Keep checking configured update intervals")
    convert_cmd = commands.add_parser("convert", help="Convert between lines and ExpertSI units")
    convert_cmd.add_argument("value")
    convert_cmd.add_argument("--from", dest="source", choices=("lines", "uBr", *UNITS), default="lines")
    convert_cmd.add_argument("--to", dest="target", choices=("lines", "uBr", *UNITS), default="Br")
    convert_cmd.add_argument("--precision", type=int, choices=range(0, 17), default=8, metavar="0..16")
    compare_cmd = commands.add_parser("compare", parents=[shared], help="Compare paths, GitHub repositories or configured project IDs")
    compare_cmd.add_argument("left")
    compare_cmd.add_argument("right")
    compare_cmd.add_argument("--method", choices=("physical", "source"))
    history = commands.add_parser("history", parents=[shared], help="Inspect history or analyze historical commits")
    history.add_argument("--project")
    history.add_argument("--ref", action="append", default=[])
    history.add_argument("--tags", action="store_true", help="Analyze release tags for a local Git repository")
    transfer = history.add_mutually_exclusive_group()
    transfer.add_argument("--transfer-out", type=Path, help="Export private local measurements")
    transfer.add_argument("--transfer-in", type=Path, help="Merge private local measurements")
    history.add_argument("--matching-only", action="store_true", help="Skip transferred projects whose configuration changed")
    history.add_argument("--release", default="")
    history.add_argument("--from", dest="start")
    history.add_argument("--to", dest="end")
    for command, options in (("render", CARD_TYPES), ("badge", BADGE_TYPES)):
        render = commands.add_parser(command, parents=[shared])
        render.add_argument("--type", choices=options, default=next(iter(options)))
        render.add_argument("--input", type=Path, help="Import a public ExpertBr JSON view")
        render.add_argument("--preset", type=Path)
        render.add_argument("--theme")
        render.add_argument("--project", action="append")
        render.add_argument("--style", choices=("aurora", "classic", "flat"), default="aurora")
        if command == "badge":
            render.add_argument("--days", type=int, choices=range(1, 3661), metavar="1..3660")
        render.add_argument("--output", type=Path)
    publish_cmd = commands.add_parser("publish", parents=[shared], help="Inspect or export the public view")
    publish_cmd.add_argument("--approve", action="store_true", help="Accept the preview and write public files")
    publish_cmd.add_argument("--output", type=Path, default=Path("dist/public"))
    publish_cmd.add_argument("--readme", type=Path)
    publish_cmd.add_argument("--asset-path", default="expertbr")
    publish_cmd.add_argument("--page")
    publish_cmd.add_argument("--site", action="store_true")
    output = commands.add_parser("export", parents=[shared])
    output.add_argument("--format", choices=("json", "csv"), default="json")
    output.add_argument("--private", action="store_true")
    web = commands.add_parser("site", help="Build files for GitHub Pages")
    web.add_argument("--output", type=Path, default=Path("dist/site"))
    web.add_argument("--input", type=Path)
    studio = commands.add_parser("studio", parents=[shared])
    studio.add_argument("--port", type=int, default=7280)
    studio.add_argument("--no-browser", action="store_true")
    return parser


def _stdout(value):
    sys.stdout.buffer.write(json_bytes(value))


def _diagnostic(message):
    print(message, file=sys.stderr, flush=True)


def load_config(path):
    return normalize(read_json(path, {}))


def select(config, names):
    projects = config["projects"]
    if not names:
        return projects
    chosen = [project for project in projects if project["id"] in names]
    if len(chosen) != len(set(names)):
        raise ValueError("Unknown project identifier")
    return chosen


def _direct_analysis(args, cache_dir, token):
    source = {"kind": "github" if args.repo else "local",
              "location": repository(args.repo) if args.repo else args.path,
              "private": not args.github_public, "working": args.working,
              "ref": args.ref, "directory": subdirectory(args.directory)}
    return Analyzer(cache_dir / "cache.sqlite3").scan(source, include=args.include, exclude=args.exclude,
                                                       gitignore=not args.no_gitignore,
                                                       token=token if args.repo and not args.github_public else None)


def _scan_many(args, config, history, token):
    chosen = select(config, args.project)
    if not chosen:
        raise ValueError("Add projects to the private config or use --path / --repo")
    results = []
    status = history.statuses()
    for slot, project in enumerate(chosen, 1):
        if args.cloud and project["source"]["kind"] == "local":
            continue
        if args.local_only and project["source"]["kind"] != "local":
            continue
        interval = project["interval_minutes"]
        if args.watch and (not interval or project["id"] in status and (
            time.time() - datetime.fromisoformat(status[project["id"]]["attempted"]).timestamp()
        ) < interval * 60):
            continue
        if args.debug:
            _diagnostic(f"Analyzing project {slot}/{len(chosen)}")
        try:
            scan_project(project, history, directory=args.config.absolute().parent, token=token)
            results.append({"slot": slot, "ok": True})
        except (OSError, SourceError, ValueError):
            _diagnostic(f"Project {slot}/{len(chosen)} scan failed. Last successful measurement retained.")
            results.append({"slot": slot, "ok": False})
    if results:
        history.mark_portfolio(config)
    return results


def run(args):
    if args.command == "convert":
        answer = convert(args.value, args.source, args.target)
        _stdout({"value": format(answer, f".{args.precision}f"), "unit": args.target, "standard": STANDARD})
        return 0
    if args.command == "site":
        export_site(args.output, public_from_import(read_json(args.input)) if args.input else None)
        _stdout({"written": True})
        return 0
    state = args.state or args.config.absolute().parent / ".expertbr"
    token = os.environ.get("EXPERTBR_READ_TOKEN")
    if args.command == "scan" and (args.path or args.repo):
        _stdout(_direct_analysis(args, state, token))
        return 0
    if args.command == "studio":
        from .studio import serve
        serve(args.config.absolute(), state, args.port, not args.no_browser)
        return 0
    config = load_config(args.config)
    history = History(state / "history.sqlite3")
    if args.command == "scan":
        while True:
            results = _scan_many(args, config, history, token)
            if not args.watch:
                output = {"results": results}
                if not args.cloud:
                    output["summary"] = portfolio(config, history.records(), audience="private")["summary"]
                _stdout(output)
                return int(any(not item["ok"] for item in results))
            if results:
                _stdout({"results": results})
                sys.stdout.flush()
            time.sleep(15)
            config = load_config(args.config)
    if args.command == "history":
        if args.transfer_out:
            selected = {project["id"]: identity(project) for project in select(config, [args.project] if args.project else None)
                        if project["source"]["kind"] == "local"}
            rows = [row for row in history.records() if selected.get(row["id"]) == row["identity"]]
            atomic_write(args.transfer_out, json_bytes({"schema": "expertbr.local-measurements/1", "snapshots": rows}))
            _stdout({"exported": len(rows)})
            return 0
        if args.transfer_in:
            history.transfer_local(config, read_json(args.transfer_in), matching_only=args.matching_only)
            _stdout({"imported": True})
            return 0
        if args.ref or args.tags:
            if not args.project:
                raise ValueError("History backfill requires --project")
            project = select(config, [args.project])[0]
            refs = [(ref, args.release) for ref in args.ref]
            if args.tags:
                if project["source"]["kind"] != "local":
                    raise ValueError("--tags requires a local repository. Use --ref for GitHub tags.")
                root = args.config.absolute().parent / Path(project["source"]["location"]).expanduser()
                refs.extend((f"refs/tags/{tag}", tag) for tag in tag_refs(root))
            for ref, label in refs:
                scan_project(project, history, directory=args.config.absolute().parent, token=token,
                             historical_ref=ref, label=label)
        view = history.private_view(config)
        if args.project:
            select(config, [args.project])
        points = next((p.get("history", []) for p in view["projects"] if p["id"] == args.project), []) if args.project else view["history"]
        points = [p for p in points if (not args.start or p["at"][:10] >= args.start) and (not args.end or p["at"][:10] <= args.end)]
        change = compare({**view, "lines": points[0]["lines"]}, {**view, "lines": points[-1]["lines"]}) if (
            len(points) > 1 and not any(p.get("composition_changed") for p in points[1:])) else None
        _stdout({"standard": STANDARD, "method": config["method"], "points": points, "change": change})
    elif args.command == "compare":
        method = args.method or config["method"]
        sources = {p["id"]: p for p in config["projects"]}

        def measure(item):
            if item in sources:
                report = scan_project(sources[item], history, directory=args.config.absolute().parent, token=token)
            else:
                source = {"kind": "local", "location": item} if Path(item).is_dir() else {
                    "kind": "github", "location": repository(item)}
                report = Analyzer(state / "cache.sqlite3").scan(source, token=token)
            return {"lines": report["totals"][method], "method": method, "standard": report["standard"]}

        left, right = measure(args.left), measure(args.right)
        _stdout({"left": left, "right": right, **compare(left, right)})
    elif args.command in ("render", "badge"):
        view = public_from_import(read_json(args.input)) if args.input else preview(config, history.records())
        settings = config["cards"].get(args.type, {})
        if args.preset:
            settings = read_json(args.preset)
        if args.theme:
            settings = {**settings, "theme": args.theme}
        if args.project:
            settings = {**settings, "projects": args.project}
        if args.command == "badge":
            if args.project and len(args.project) != 1:
                raise ValueError("Badge requires one public display name")
            svg = render_badge(view, args.type, args.style, project=next(iter(args.project or ()), None), days=args.days)
        else:
            svg = render_card(view, args.type, settings)
        data = png(svg) if args.output and args.output.suffix.lower() == ".png" else svg.encode()
        if args.output:
            atomic_write(args.output, data)
        else:
            sys.stdout.buffer.write(data)
    elif args.command == "publish":
        view = (publish(config, history.records(), args.output, readme=args.readme,
                        folder=args.asset_path, page=args.page, site=args.site) if args.approve
                else preview(config, history.records(), verify_links=True))
        _stdout({"written": args.approve, "disclosure": REVEAL_NOTE, "data": view, "card_text": card_text(config)})
    elif args.command == "export":
        view = portfolio(config, history.records(), audience="private" if args.private else "public")
        if args.format == "csv":
            sys.stdout.buffer.write(report_csv(view).encode())
        else:
            _stdout(view)
    return 0


def main(argv=None):
    args = _arguments().parse_args(argv)
    try:
        return run(args)
    except KeyboardInterrupt:
        return 130
    except SourceError as error:
        _diagnostic(str(error))
        return 1
    except (OSError, ValueError, KeyError, TypeError, AttributeError, ArithmeticError, sqlite3.Error):
        _diagnostic("ExpertBr could not complete the command. Check configuration, inputs and destination access.")
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
