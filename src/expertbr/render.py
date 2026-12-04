"""Self-contained GitHub cards and badges."""

import colorsys
import re
from datetime import datetime, timedelta, timezone
from html import escape

from .si import display

THEMES = {
    "aurora": ("#101320", "#eff0ff", "#a9afcb", "#23283d", "#8ddcff", "#c5a5ff", "#fa9bc9"),
    "github-dark": ("#0d1117", "#f0f6fc", "#a9b5c3", "#30363d", "#79c0ff", "#7ee787", "#d2a8ff"),
    "github-light": ("#ffffff", "#1f2328", "#526074", "#d0d7de", "#0969da", "#8250df", "#a82e66"),
    "monochrome": ("#171717", "#fafafa", "#bfbfbf", "#414141", "#f5f5f5", "#b9b9b9", "#919191"),
    "cyberpunk": ("#180d28", "#f6f1ff", "#c4acd8", "#3b2755", "#f8f478", "#fa99ef", "#6ffce3"),
    "minimal": ("#f5f4f0", "#212a29", "#505d5d", "#d0d4cf", "#26655b", "#446099", "#934a57"),
}
CARD_TYPES = {
    "overview": ("Overview", "Обзор", ["hero", "metrics"]),
    "projects": ("Projects", "Проекты", ["projects"]),
    "growth": ("Growth", "История", ["growth"]),
    "languages": ("Languages", "Языки", ["languages"]),
    "spotlight": ("Project spotlight", "О проекте", ["hero", "metrics", "categories"]),
    "expertsi": ("ExpertSI", "ExpertSI", ["si"]),
    "compact": ("Code size", "Размер кода", ["hero"]),
    "ultimate": ("Ecosystem overview", "Обзор экосистемы", ["hero", "metrics", "projects", "growth", "si"]),
}
SECTIONS = ("hero", "metrics", "projects", "growth", "languages", "categories", "si")
METRICS = ("lines", "projects", "files", "largest_lines", "mean_lines")
BADGE_TYPES = ("br", "mbr", "lines", "change", "files", "powered")
TYPE = {
    "sans": "Arial,DejaVu Sans,sans-serif",
    "mono": "Consolas,DejaVu Sans Mono,monospace",
    "serif": "Georgia,DejaVu Serif,serif",
}


def color(value, fallback):
    value = str(value).strip().lower()
    if re.fullmatch(r"#[\da-f]{3}(?:[\da-f]{3})?", value):
        return value
    rgb = re.fullmatch(r"rgb\(\s*(\d{1,3})\s*,\s*(\d{1,3})\s*,\s*(\d{1,3})\s*\)", value)
    if rgb and all(int(part) <= 255 for part in rgb.groups()):
        return "#" + "".join(f"{int(part):02x}" for part in rgb.groups())
    hsl = re.fullmatch(r"hsl\(\s*(-?\d{1,5})\s*,\s*(\d{1,3})%\s*,\s*(\d{1,3})%\s*\)", value)
    if hsl:
        hue, saturation, lightness = map(int, hsl.groups())
        if saturation <= 100 and lightness <= 100:
            rgb = colorsys.hls_to_rgb(hue % 360 / 360, lightness / 100, saturation / 100)
            return "#" + "".join(f"{round(part * 255):02x}" for part in rgb)
    return fallback


def xml(value):
    return escape(re.sub(r"[\x00-\x1f\ud800-\udfff\ufffe\uffff]", " ", str(value)))


def shorten(value, limit):
    return value if len(value) <= limit else value[:max(1, limit - 1)] + "…"


def integer(options, key, default, minimum, maximum):
    try:
        return max(minimum, min(maximum, int(options.get(key, default))))
    except (TypeError, ValueError, OverflowError):
        return default


def gradient(colors, name):
    stops = "".join(f'<stop offset="{i / max(1, len(colors) - 1):.4f}" stop-color="{value}"/>'
                    for i, value in enumerate(colors))
    return f'<linearGradient id="{name}" x2="1" y2="1">{stops}</linearGradient>'


def series_shape(points, x, y, width, height):
    dates = [datetime.fromisoformat(point["at"]) for point in points]
    days = [(date if date.tzinfo else date.replace(tzinfo=timezone.utc)).timestamp() for date in dates]
    sizes = [point["lines"] for point in points]
    high, low = max(sizes), min(sizes)
    span_y = high - low
    span_x = days[-1] - days[0]
    return [
        (x + (day - days[0]) / span_x * width if span_x else x + width / 2,
         y + height - (size - low) / span_y * height if span_y else y + height / 2)
        for day, size in zip(days, sizes)
    ]


def render_card(view, kind="overview", preset=None):
    settings = preset or {}
    title_en, title_ru, default_sections = CARD_TYPES[kind]
    locale, precision = view.get("locale", "en"), view.get("precision", 2)

    def tr(en, ru):
        return ru if locale == "ru" else en

    title = str(settings.get("title") or tr(title_en, title_ru))
    width = integer(settings, "width", 460 if kind == "compact" else 700, 300, 1280)
    padding = integer(settings, "padding", 30, 12, 72)
    gap = integer(settings, "gap", 14, 0, 40)
    radius = integer(settings, "radius", 22, 0, 55)
    opacity = integer(settings, "opacity", 100, 0, 100) / 100
    border = integer(settings, "border", 1, 0, 5)
    font = TYPE.get(settings.get("font"), TYPE["sans"])
    theme = THEMES.get(settings.get("theme"), THEMES["aurora"])
    background, foreground, muted, line = (color(settings.get(key), default) for key, default in zip(
        ("background", "foreground", "muted", "stroke"), theme))
    palette = [color(item, theme[4]) for item in settings.get("palette", [])[:8]] or list(theme[4:])
    background_palette = [color(item, background) for item in settings.get("gradient", [])[:8]]
    limit = integer(settings, "limit", 6, 1, 20)
    chart = settings.get("chart", "line")
    legend = settings.get("legend", "below")
    summary = view["summary"]
    projects = view.get("projects", [])
    selection = settings.get("projects", [])
    if selection:
        projects = [row for row in projects if row["name"] in selection or row.get("id") in selection]
    selected = next(iter(projects), None)
    if kind == "spotlight":
        summary = {**(selected or {"lines": 0}), "projects": int(selected is not None)}
        if settings.get("title") is None and selected:
            title = selected["name"]
    elif selection:
        summary = {"lines": sum(row["lines"] for row in projects), "projects": len(projects)}
        if projects and all("files" in row for row in projects):
            summary["files"] = sum(row["files"] for row in projects)
    default_method = tr("Physical lines", "Физические строки") if view["method"] == "physical" else tr("Source lines", "Строки исходного кода")
    unit = settings.get("unit", "auto")
    if unit not in ("auto", "μBr", "mBr", "Br", "kBr", "MBr"):
        unit = "auto"

    def label(value):
        return display(value, unit, precision, locale)

    def number(value):
        formatted = f"{value:,}"
        return formatted.replace(",", " ") if locale == "ru" else formatted

    y = padding
    inner = width - 2 * padding
    right = width - padding
    content = []

    def text(x, pos, value, *, size=14, fill=foreground, weight=400, anchor="start"):
        content.append(f'<text x="{x}" y="{pos}" fill="{fill}" font-size="{size}" font-weight="{weight}" text-anchor="{anchor}">{xml(value)}</text>')

    def line_at(pos):
        content.append(f'<path d="M {padding} {pos} H {right}" stroke="{line}"/>')

    text(padding, y + 16, shorten(title, inner // 12), size=21, weight=700)
    y += 31
    if settings.get("subtitle"):
        text(padding, y + 8, shorten(str(settings["subtitle"]), inner // 8), fill=muted)
        y += 21
    line_at(y)
    y += gap
    sections = dict.fromkeys(item for item in settings.get("sections", default_sections) if item in SECTIONS)
    for section in sections:
        if section == "hero":
            text(padding, y + 49, label(summary["lines"]), size=min(56, inner // 5), weight=700)
            y += 65
        elif section == "metrics":
            labels = {"lines": tr("Lines", "Строки"), "projects": tr("Projects", "Проекты"),
                      "files": tr("Files", "Файлы"), "largest_lines": tr("Largest", "Крупнейший"),
                      "mean_lines": tr("Mean", "Средний")}
            metrics = [item for item in settings.get("metrics", METRICS[:3]) if item in labels and item in summary]
            columns = min(3, max(1, inner // 103), max(1, len(metrics)))
            for index, key in enumerate(metrics):
                x = padding + (index % columns) * (inner // columns)
                pos = y + index // columns * 48
                text(x, pos + 15, labels[key], fill=muted, size=12)
                text(x, pos + 38, shorten(number(round(summary[key])), max(6, (inner // columns) // 10)), size=19, weight=700)
            if metrics:
                y += ((len(metrics) - 1) // columns + 1) * 48
        elif section in ("projects", "languages", "categories"):
            if section == "projects":
                items = [(row["name"], row["lines"], row.get("color")) for row in projects[:limit]]
                heading = tr("Projects", "Проекты")
            elif section == "languages":
                distribution = view.get("languages", {})
                if selection or kind == "spotlight":
                    distribution = {}
                    for row in ([selected] if kind == "spotlight" and selected else projects):
                        for name, stats in row.get("languages", {}).items():
                            distribution[name] = distribution.get(name, 0) + stats["code"]
                items = [(name, count, None) for name, count in sorted(distribution.items(), key=lambda pair: -pair[1])[:limit]]
                heading = tr("Languages by code lines", "Языки по строкам кода")
            else:
                distribution = summary.get("categories", view.get("categories", {}) if not selection else {})
                items = [(name, count, None) for name, count in distribution.items() if count and name != "patch"][:limit]
                heading = tr("Line categories", "Категории строк")
            text(padding, y + 15, heading, size=14, weight=700)
            y += 28
            maximum = max((value for _, value, _ in items), default=1) or 1
            if not items:
                text(padding, y + 14, tr("No measurements to show", "Нет измерений для отображения"), fill=muted)
                y += 23
            for index, (name, value, paint) in enumerate(items):
                bar = legend != "hidden"
                if bar:
                    text(padding, y + 12, shorten(name, max(10, (inner - 125) // 8)), size=13)
                    text(right, y + 12, label(value) if section == "projects" else number(value), size=13, fill=muted, anchor="end")
                top = y + 18 if bar else y
                shade = color(paint, palette[index % len(palette)])
                content.append(f'<rect x="{padding}" y="{top}" width="{inner}" height="5" rx="2.5" fill="{line}"/>')
                content.append(f'<rect x="{padding}" y="{top}" width="{value / maximum * inner:.1f}" height="5" rx="2.5" fill="{shade}"/>')
                y += 35 if bar else 14
        elif section == "growth":
            points = selected.get("history", []) if selected and (kind == "spotlight" or selection) else view.get("history", [])
            points = points[-120:]
            text(padding, y + 16, tr("Measured growth", "Динамика измерений"), weight=700)
            y += 32
            if not points:
                text(padding, y + 15, tr("No historical measurements", "Исторических измерений пока нет"), fill=muted)
                y += 28
            else:
                if legend == "above":
                    text(padding, y + 12, label(points[-1]["lines"]), size=12, fill=muted)
                    y += 25
                height = integer(settings, "chart_height", 95, 55, 250)
                for tick in range(3):
                    line_at(y + tick * height / 2)
                xy = series_shape(points, padding, y + 4, inner, height - 8)
                if chart == "bar":
                    bar_width = max(2, min(18, inner / max(1, len(points)) * .4))
                    for x, point_y in xy:
                        content.append(f'<rect x="{x - bar_width / 2:.2f}" y="{point_y:.2f}" width="{bar_width:.2f}" height="{y + height - point_y:.2f}" rx="2" fill="{palette[0]}"/>')
                else:
                    moves = []
                    for index, ((x, point_y), point) in enumerate(zip(xy, points)):
                        moves.append(f'{"M" if index == 0 or point.get("composition_changed") else "L"} {x:.2f} {point_y:.2f}')
                        if len(xy) < 12 or point.get("composition_changed"):
                            content.append(f'<circle cx="{x:.2f}" cy="{point_y:.2f}" r="3" fill="{palette[1 % len(palette)]}"/>')
                    content.append(f'<path d="{" ".join(moves)}" fill="none" stroke="url(#accent)" stroke-width="2.5"/>')
                y += height + 12
                if legend != "hidden":
                    text(padding, y + 11, points[0]["at"][:10], size=11, fill=muted)
                    text(right, y + 11, points[-1]["at"][:10], size=11, fill=muted, anchor="end")
                    y += 18
        elif section == "si":
            text(padding, y + 22, "1 Br = 90,000 " + tr("lines", "строк"), size=21, weight=700)
            text(padding, y + 43, "ExpertBridge 3.0.0 · ExpertSI/1", fill=muted, size=12)
            y += 51
        y += gap
    line_at(y)
    text(padding, y + 19, default_method + " · ExpertSI/1", size=11, fill=muted)
    text(right, y + 19, "ExpertBr", size=11, fill=muted, anchor="end")
    height = y + 32
    background_fill = "url(#back)" if background_palette else background
    effect = settings.get("effect")
    glow = ""
    shadow = ""
    transform = ""
    if effect == "glow":
        glow = f'<ellipse cx="{width * .76}" cy="0" rx="{width * .46}" ry="{height * .57}" fill="url(#glow)" opacity=".3"/>'
    elif effect == "shadow":
        shadow = (f'<rect x="7" y="9" width="{width - 14}" height="{height - 16}" rx="{radius}" '
                  'fill="#080911" opacity=".8" filter="url(#soft-shadow)"/>')
        transform = f' transform="translate(7 5) scale({(width - 14) / width:.5f} {(height - 15) / height:.5f})"'
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}" role="img">'
            f'<title>{xml(title)} · {xml(default_method)}</title><defs>{gradient(palette, "accent")}'
            f'{gradient(background_palette or [background], "back")}'
            f'<radialGradient id="glow"><stop stop-color="{palette[-1]}"/><stop offset="1" stop-color="{palette[-1]}" stop-opacity="0"/></radialGradient>'
            '<filter id="soft-shadow"><feGaussianBlur stdDeviation="3"/></filter>'
            f'<clipPath id="frame"><rect width="{width}" height="{height}" rx="{radius}"/></clipPath></defs>'
            f'{shadow}<g{transform}><g clip-path="url(#frame)"><rect width="{width}" height="{height}" rx="{radius}" fill="{background_fill}" opacity="{opacity}"/>'
            f'{glow}<rect x="{border / 2}" y="{border / 2}" width="{width - border}" height="{height - border}" rx="{radius}" fill="none" stroke="{line}" stroke-width="{border}"/>'
            f'<rect x="{padding}" y="0" width="{min(72, inner)}" height="3" rx="1.5" fill="url(#accent)"/>'
            f'<g font-family="{font}">{"".join(content)}</g></g></g></svg>')


def render_badge(view, kind="br", style="aurora", *, project=None, days=None):
    if project:
        rows = [row for row in view["projects"] if row["name"] == project or row.get("id") == project]
        if len(rows) != 1:
            raise ValueError("Badge requires one matching project")
        view = {**view, "summary": rows[0], "history": rows[0].get("history", [])}
    summary, locale = view["summary"], view.get("locale", "en")
    precision = view.get("precision", 2)
    method = ("SLOC" if view["method"] == "source" else "physical")
    history = view.get("history", [])
    change = history[-1].get("delta_lines") if history else None
    change_label = "change"
    if days:
        change_label += f" {days}d"
        def instant(point):
            date = datetime.fromisoformat(point["at"])
            return date if date.tzinfo else date.replace(tzinfo=timezone.utc)

        since = instant(history[-1]) - timedelta(days=days) if history else None
        recent = [point for point in history if instant(point) >= since]
        change = recent[-1]["lines"] - recent[0]["lines"] if (
            len(recent) > 1 and not any(p.get("composition_changed") for p in recent[1:])) else None
    options = {
        "br": (f"size · {method}", display(summary["lines"], "Br", precision, locale)),
        "mbr": (f"size · {method}", display(summary["lines"], "mBr", precision, locale)),
        "lines": (f"lines · {method}", f'{summary["lines"]:,}'),
        "change": (f"{change_label} · {method}", display(change, "auto", precision, locale) if change is not None else "—"),
        "files": ("files", f'{summary["files"]:,}' if "files" in summary else "—"),
        "powered": ("powered by", "ExpertBr"),
    }
    key, value = options[kind]
    left = max(42, len(key) * 7 + 16)
    width = left + max(40, len(value) * 7 + 16)
    radius = {"classic": 3, "flat": 0, "aurora": 9}[style]
    right = "url(#badge)" if style == "aurora" else "#255a91"
    text_fill = "#15152a" if style == "aurora" else "#ffffff"
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="24" role="img">'
            f'<title>{xml(key)} {xml(value)}</title><defs>{gradient(["#8ddcff", "#d7b6ff"], "badge")}'
            f'<clipPath id="edge"><rect width="{width}" height="24" rx="{radius}"/></clipPath></defs>'
            f'<g clip-path="url(#edge)"><rect width="{width}" height="24" fill="#25293a"/>'
            f'<rect x="{left}" width="{width - left}" height="24" fill="{right}"/></g>'
            f'<g font-family="Arial,DejaVu Sans,sans-serif" font-size="12" font-weight="600" text-anchor="middle">'
            f'<text x="{left / 2}" y="16" fill="#f3f5ff">{xml(key)}</text>'
            f'<text x="{(left + width) / 2}" y="16" fill="{text_fill}">{xml(value)}</text></g></svg>')


def png(svg):
    from resvg_py import svg_to_bytes

    return svg_to_bytes(svg_string=svg, zoom=2, font_family="Arial")
