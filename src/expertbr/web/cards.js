import { bridge, cards, escapeXML, metrics, number, paint, pointsXY, themes } from './kit.js';

const fontFamilies = { sans: 'Arial,DejaVu Sans,sans-serif', mono: 'Consolas,DejaVu Sans Mono,monospace', serif: 'Georgia,DejaVu Serif,serif' };
const cut = (text, max) => String(text).length <= max ? text : String(text).slice(0, Math.max(1, max - 1)) + '…';
const gradient = (colors, id) => `<linearGradient id="${id}" x2="1" y2="1">${colors.map((color, i) =>
  `<stop offset="${i / Math.max(1, colors.length - 1)}" stop-color="${color}"/>`).join('')}</linearGradient>`;
const clamp = (value, backup, min, max) => typeof value === 'number' && Number.isFinite(value) ? Math.min(max, Math.max(min, Math.round(value))) : backup;

export function drawCard(view, kind, preset) {
  const { locale, precision, method } = view;
  const tr = (en, ru) => locale === 'ru' ? ru : en;
  const [en, ru, blocks] = cards[kind];
  const width = clamp(preset.width, kind === 'compact' ? 460 : 700, 300, 1280);
  const pad = clamp(preset.padding, 30, 12, 72);
  const gap = clamp(preset.gap, 14, 0, 40);
  const radius = clamp(preset.radius, 22, 0, 55);
  const border = clamp(preset.border, 1, 0, 5);
  const opacity = clamp(preset.opacity, 100, 0, 100) / 100;
  const right = width - pad;
  const inner = width - pad * 2;
  const [, bg, fg, dim, edge, ...palette] = Object.hasOwn(themes, preset.theme) ? themes[preset.theme] : themes.aurora;
  const back = paint(preset.background, bg);
  const fore = paint(preset.foreground, fg);
  const mute = paint(preset.muted, dim);
  const stroke = paint(preset.stroke, edge);
  const accents = preset.palette?.length ? preset.palette.slice(0, 8).map(color => paint(color, palette[0])) : palette;
  const backStops = preset.gradient?.length ? preset.gradient.slice(0, 8).map(color => paint(color, back)) : [];
  const label = value => bridge(value, locale, precision, preset.unit || 'auto');
  const settingsProjects = preset.projects || [];
  const all = settingsProjects.length ? view.projects.filter(project => settingsProjects.includes(project.name)) : view.projects;
  const focus = all[0];
  let summary = view.summary;
  if (kind === 'spotlight') summary = { ...(focus || { lines: 0 }), projects: Number(!!focus) };
  else if (settingsProjects.length) summary = {
    lines: all.reduce((sum, row) => sum + row.lines, 0), projects: all.length,
    files: all.length && all.every(row => row.files != null) ? all.reduce((sum, row) => sum + row.files, 0) : undefined,
  };
  const title = preset.title || (kind === 'spotlight' && focus ? focus.name : tr(en, ru));
  const legend = preset.legend || 'below';
  const body = [];
  let y = pad;
  const text = (x, py, value, size = 14, fill = fore, weight = 400, alignment = 'start') =>
    body.push(`<text x="${x}" y="${py}" fill="${fill}" font-size="${size}" font-weight="${weight}" text-anchor="${alignment}">${escapeXML(value)}</text>`);
  const rule = py => body.push(`<path d="M ${pad} ${py} H ${right}" stroke="${stroke}"/>`);
  const rect = (x, py, w, h, color, rounding = 2.5) => body.push(`<rect x="${x}" y="${py}" width="${w}" height="${h}" rx="${rounding}" fill="${color}"/>`);
  text(pad, y + 16, cut(title, inner / 12), 21, fore, 700);
  y += 31;
  if (preset.subtitle) { text(pad, y + 8, cut(preset.subtitle, inner / 8), 14, mute); y += 21; }
  rule(y);
  y += gap;
  for (const block of new Set(preset.sections || blocks)) {
    if (block === 'hero') {
      text(pad, y + 49, label(summary.lines), Math.min(56, inner / 5), fore, 700);
      y += 65;
    }
    if (block === 'metrics') {
      const selected = (preset.metrics || Object.keys(metrics).slice(0, 3)).filter(key => Object.hasOwn(metrics, key) && summary[key] != null);
      const columns = Math.min(3, Math.max(1, Math.floor(inner / 103)), Math.max(1, selected.length));
      selected.forEach((key, index) => {
        const x = pad + index % columns * inner / columns;
        const pos = y + Math.floor(index / columns) * 48;
        text(x, pos + 15, tr(...metrics[key]), 12, mute);
        text(x, pos + 38, cut(number(summary[key], locale), Math.max(6, inner / columns / 10)), 19, fore, 700);
      });
      y += Math.ceil(selected.length / columns) * 48;
    }
    if (['projects', 'languages', 'categories'].includes(block)) {
      const selection = block === 'projects' ? all.map(row => [row.name, row.lines, row.color]) :
        Object.entries(block === 'languages' ? (focus && settingsProjects.length ? focus.languages || {} : view.languages) :
          (summary.categories || view.categories || {})).map(([key, value]) => [key, typeof value === 'number' ? value : value.code])
          .filter(([key, value]) => value > 0 && key !== 'patch').sort((a, b) => b[1] - a[1]);
      const items = selection.slice(0, clamp(preset.limit, 6, 1, 20));
      const heading = block === 'projects' ? tr('Projects', 'Проекты') : block === 'languages' ? tr('Languages by code lines', 'Языки по строкам кода') : tr('Line categories', 'Категории строк');
      text(pad, y + 15, heading, 14, fore, 700);
      y += 28;
      if (!items.length) { text(pad, y + 14, tr('No measurements to show', 'Нет измерений для отображения'), 14, mute); y += 23; }
      const max = Math.max(1, ...items.map(entry => entry[1]));
      items.forEach(([name, value, shade], index) => {
        if (legend !== 'hidden') {
          text(pad, y + 12, cut(name, Math.max(10, (inner - 125) / 8)), 13);
          text(right, y + 12, block === 'projects' ? label(value) : number(value, locale), 13, mute, 400, 'end');
        }
        const pos = legend === 'hidden' ? y : y + 18;
        rect(pad, pos, inner, 5, stroke);
        rect(pad, pos, value / max * inner, 5, paint(shade, accents[index % accents.length]));
        y += legend === 'hidden' ? 14 : 35;
      });
    }
    if (block === 'growth') {
      const points = ((kind === 'spotlight' || settingsProjects.length) && focus ? focus.history || [] : view.history || []).slice(-120);
      text(pad, y + 16, tr('Measured growth', 'Динамика измерений'), 14, fore, 700);
      y += 32;
      if (!points.length) { text(pad, y + 15, tr('No historical measurements', 'Исторических измерений пока нет'), 14, mute); y += 28; }
      else {
        if (legend === 'above') { text(pad, y + 12, label(points.at(-1).lines), 12, mute); y += 25; }
        const height = clamp(preset.chart_height, 95, 55, 250);
        for (let index = 0; index < 3; index++) rule(y + index * height / 2);
        const xy = pointsXY(points, pad, y + 4, inner, height - 8);
        if (preset.chart === 'bar') {
          const bar = Math.max(2, Math.min(18, inner / points.length * .4));
          xy.forEach(([x, py]) => rect(x - bar / 2, py, bar, y + height - py, accents[0]));
        } else {
          const path = xy.map(([x, py], index) => `${!index || points[index].composition_changed ? 'M' : 'L'} ${x} ${py}`).join(' ');
          body.push(`<path d="${path}" fill="none" stroke="url(#accent)" stroke-width="2.5"/>`);
          xy.forEach(([x, py], index) => {
            if (xy.length < 12 || points[index].composition_changed) body.push(`<circle cx="${x}" cy="${py}" r="3" fill="${accents.at(-1)}"/>`);
          });
        }
        y += height + 12;
        if (legend !== 'hidden') { text(pad, y + 11, points[0].at.slice(0, 10), 11, mute); text(right, y + 11, points.at(-1).at.slice(0, 10), 11, mute, 400, 'end'); y += 18; }
      }
    }
    if (block === 'si') {
      text(pad, y + 22, '1 Br = 90,000 ' + tr('lines', 'строк'), 21, fore, 700);
      text(pad, y + 43, 'ExpertBridge 3.0.0 · ExpertSI/1', 12, mute);
      y += 51;
    }
    y += gap;
  }
  const methodLabel = method === 'source' ? tr('Source lines', 'Строки исходного кода') : tr('Physical lines', 'Физические строки');
  rule(y);
  text(pad, y + 19, methodLabel + ' · ExpertSI/1', 11, mute);
  text(right, y + 19, 'ExpertBr', 11, mute, 400, 'end');
  const height = y + 32;
  const glow = preset.effect === 'glow' ?
    `<ellipse cx="${width * .76}" cy="0" rx="${width * .46}" ry="${height * .57}" fill="url(#glow)" opacity=".3"/>` : '';
  const shadow = preset.effect === 'shadow' ?
    `<rect x="7" y="9" width="${width - 14}" height="${height - 16}" rx="${radius}" fill="#080911" opacity=".8" filter="url(#soft-shadow)"/>` : '';
  const transform = shadow ? ` transform="translate(7 5) scale(${(width - 14) / width} ${(height - 15) / height})"` : '';
  return `<svg xmlns="http://www.w3.org/2000/svg" width="${width}" height="${height}" viewBox="0 0 ${width} ${height}" role="img"><title>${escapeXML(title)} · ${methodLabel}</title><defs>${gradient(accents, 'accent')}${gradient(backStops.length ? backStops : [back], 'back')}<radialGradient id="glow"><stop stop-color="${accents.at(-1)}"/><stop offset="1" stop-color="${accents.at(-1)}" stop-opacity="0"/></radialGradient><filter id="soft-shadow"><feGaussianBlur stdDeviation="3"/></filter><clipPath id="frame"><rect width="${width}" height="${height}" rx="${radius}"/></clipPath></defs>${shadow}<g${transform}><g clip-path="url(#frame)"><rect width="${width}" height="${height}" fill="${backStops.length ? 'url(#back)' : back}" opacity="${opacity}"/>${glow}<rect x="${border / 2}" y="${border / 2}" width="${width - border}" height="${height - border}" rx="${radius}" fill="none" stroke="${stroke}" stroke-width="${border}"/><rect x="${pad}" width="${Math.min(72,inner)}" height="3" rx="1.5" fill="url(#accent)"/><g font-family="${fontFamilies[preset.font] || fontFamilies.sans}">${body.join('')}</g></g></g></svg>`;
}

export function drawBadge(view, kind, style, project, days) {
  const { method, locale, precision } = view;
  const row = project && view.projects.find(item => item.name === project);
  const summary = row || view.summary;
  const history = row ? row.history || [] : view.history;
  const marker = method === 'source' ? 'SLOC' : 'physical';
  let delta = history?.at(-1)?.delta_lines;
  if (days) {
    const since = Date.parse(history?.at(-1)?.at) - days * 86400000;
    const recent = history.filter(point => Date.parse(point.at) >= since);
    delta = recent.length > 1 && !recent.slice(1).some(point => point.composition_changed) ?
      recent.at(-1).lines - recent[0].lines : null;
  }
  const values = {
    br: [`size · ${marker}`, bridge(summary.lines, locale, precision, 'Br')],
    mbr: [`size · ${marker}`, bridge(summary.lines, locale, precision, 'mBr')],
    lines: [`lines · ${marker}`, number(summary.lines, locale)],
    change: [`change${days ? ` ${days}d` : ''} · ${marker}`, delta == null ? '—' : bridge(delta, locale, precision)],
    files: ['files', number(summary.files, locale)],
    powered: ['powered by', 'ExpertBr'],
  };
  const [key, value] = values[kind];
  const left = Math.max(42, key.length * 7 + 16);
  const width = left + Math.max(40, value.length * 7 + 16);
  const radius = { aurora: 9, classic: 3, flat: 0 }[style];
  return `<svg xmlns="http://www.w3.org/2000/svg" width="${width}" height="24" role="img"><title>${escapeXML(key + ' ' + value)}</title><defs>${gradient(['#8ddcff','#d7b6ff'], 'badge')}<clipPath id="edge"><rect width="${width}" height="24" rx="${radius}"/></clipPath></defs><g clip-path="url(#edge)"><rect width="${width}" height="24" fill="#25293a"/><rect x="${left}" width="${width-left}" height="24" fill="${style === 'aurora' ? 'url(#badge)' : '#255a91'}"/></g><g font-family="Arial,sans-serif" font-size="12" font-weight="600" text-anchor="middle"><text x="${left / 2}" y="16" fill="#f3f5ff">${escapeXML(key)}</text><text x="${(left + width)/2}" y="16" fill="${style === 'aurora' ? '#15152a' : 'white'}">${escapeXML(value)}</text></g></svg>`;
}
