import { bridge, cards, catalog, categoryNames, cleanReport, demo, fields, metrics, number, paint, palette,
  pointsXY, repoName, sections, themes, units } from './kit.js';
import { drawBadge, drawCard } from './cards.js';

const $ = id => document.getElementById(id);
const session = document.querySelector('meta[name=expertbr-session]').content;
const local = session !== 'EXPERTBR_LOCAL_SESSION';
let locale = navigator.language.startsWith('ru') ? 'ru' : 'en';
const tr = (en, ru) => locale === 'ru' ? ru : en;
const n = (value, digits = 0) => number(value, locale, digits);
const size = (value, precision = activeView().precision) => bridge(value, locale, precision);
const asText = (tag, text, className) => {
  const node = document.createElement(tag);
  if (text != null) node.textContent = text;
  if (className) node.className = className;
  return node;
};
const empty = (en, ru) => asText('p', tr(en, ru), 'empty');
const button = (text, action, className = 'button') => {
  const node = asText('button', text, className);
  node.type = 'button';
  node.addEventListener('click', action);
  return node;
};
const option = (value, title) => new Option(title, value);
const labelName = (list, key) => Object.hasOwn(list, key) ? tr(...list[key]) : key;
const value = id => $(id).value;
const checked = id => $(id).checked;
const place = (id, on) => { $(id).hidden = !on; };
const choose = (id, map, selected) => {
  const node = $(id);
  const old = selected ?? node.value;
  node.replaceChildren(...map);
  if (Array.from(node.options).some(entry => entry.value === old)) node.value = old;
};
const listFields = id => [...$(id).querySelectorAll('input:checked')].map(entry => entry.value);
const attach = (ids, event, handler) => ids.forEach(id => $(id).addEventListener(event, handler));
const initialConfig = { method: 'physical', locale, precision: 2, projects: [], cards: {}, public_history: false, profile_card: 'ultimate' };
const quietView = { ...demo, summary: { lines: 0, projects: 0 }, projects: [], languages: {}, categories: {}, history: [] };
let data = { config: initialConfig, view: quietView, public: quietView, statuses: {}, activity: {}, catalog };
let publicView = demo;
let dataKind = local ? 'local' : 'demo';
let activePage = 'dashboard';
let selectedProject = null;
let editingId = null;
let cardsDraft = {};
let sectionOrder = [];
let currentCard = 'ultimate';
let publicPreview = null;
let viewingImportedReport = false;
let pollTimer;
let renderTimer;
let renderId = 0;
const cardOptions = ['title', 'subtitle', 'width', 'padding', 'gap', 'chart_height', 'chart', 'legend', 'unit', 'limit'];
const colorOptions = ['background', 'foreground', 'muted', 'stroke', 'opacity', 'radius', 'border', 'effect', 'palette', 'gradient', 'font'];
const numbers = new Set(['width', 'padding', 'gap', 'chart_height', 'limit', 'opacity', 'radius', 'border']);
const presetKeys = new Set(['theme', 'sections', 'metrics', 'projects', ...cardOptions, ...colorOptions]);
const themeKeys = new Set(['theme', ...colorOptions]);

function activeView() { return local && !viewingImportedReport ? data.view : publicView; }
function cardView() { return local && !viewingImportedReport && value('card-audience') === 'public' ? data.public : activeView(); }
function toast(message, error = false) {
  $('notice').textContent = message;
  $('notice').toggleAttribute('data-error', error);
  place('notice', !!message);
}
function handle(error) { toast(error.message || String(error), true); }
function followPage(name) { if (location.hash === '#' + name) showPage(); else location.hash = name; }
function configureText() {
  document.documentElement.lang = locale;
  document.querySelectorAll('[data-en][data-ru]').forEach(node => { node.textContent = node.dataset[locale]; });
  $('locale').value = locale;
  $('context').textContent = local ? tr('LOCAL STUDIO', 'ЛОКАЛЬНАЯ STUDIO') : tr('PUBLIC WORKSPACE', 'ПУБЛИЧНОЕ ПРОСТРАНСТВО');
  choose('card-type', Object.entries(cards).map(([key, title]) => option(key, tr(title[0], title[1]))), currentCard);
  choose('setup-card', Object.entries(cards).map(([key, title]) => option(key, tr(title[0], title[1]))), value('setup-card') || 'ultimate');
  const names = Object.keys(units).map(unit => option(unit, unit === 'lines' ? tr('Lines', 'Строки') : unit));
  choose('calc-from', names, value('calc-from') || 'lines');
  choose('calc-to', names.map(entry => entry.cloneNode(true)), value('calc-to') || 'Br');
  $('unit-rows').replaceChildren(...Object.entries(units).slice(1).map(([unit, amount]) => {
    const row = asText('tr');
    row.append(asText('td', unit), asText('td', n(amount, 2)));
    return row;
  }));
}

async function api(path, body, raw = false) {
  const options = { headers: { 'X-ExpertBr-Session': session } };
  if (body !== undefined) {
    options.method = 'POST';
    options.headers['Content-Type'] = 'application/json';
    options.body = JSON.stringify(body);
  }
  const result = await fetch('/api/' + path, options);
  if (!result.ok) {
    const problem = await result.json().catch(() => ({}));
    throw new Error(problem.error || tr('Studio request failed.', 'Запрос к Studio завершился ошибкой.'));
  }
  return raw ? result : result.json();
}

function showPage() {
  const section = location.hash.slice(1);
  if (section === 'main') return;
  activePage = document.querySelector(`.page[id="${CSS.escape(section)}"]`) ? section : 'dashboard';
  document.querySelectorAll('.page').forEach(node => { node.hidden = node.id !== activePage; });
  document.querySelectorAll('[data-view]').forEach(node => {
    if (node.dataset.view === activePage) node.setAttribute('aria-current', 'page');
    else node.removeAttribute('aria-current');
  });
  document.title = (activePage === 'dashboard' ? 'ExpertBr — Measure your code in Bridges.' :
    document.querySelector(`a[data-view="${activePage}"] b`).textContent + ' · ExpertBr');
  fillPage();
}
function fillPage() {
  const running = data.activity.running;
  $('quick-action').textContent = local
    ? (running ? tr('Scanning…', 'Сканирую…') : data.config.projects.length ? tr('Scan projects', 'Сканировать проекты') : tr('Add project', 'Добавить проект'))
    : tr('Set up ExpertBr', 'Настроить ExpertBr');
  $('quick-action').disabled = !!running;
  if (activePage === 'dashboard') dashboard();
  if (activePage === 'projects') projects();
  if (activePage === 'compare') comparison();
  if (activePage === 'cards' || activePage === 'colors') fillPreset();
  if (activePage === 'setup') setup();
  if (activePage === 'guide') calculate();
}

function projectMark(item, index) {
  const icon = asText('span', item.icon || Array.from(item.name)[0] || '·', 'project-mark');
  icon.style.setProperty('--accent', paint(item.color, palette[index % palette.length]));
  icon.setAttribute('aria-hidden', 'true');
  return icon;
}
function goProject(item, index) {
  selectedProject = item.id ?? index;
  followPage('projects');
}
function gridStats(container, items) {
  const list = asText('dl', null, 'stat-grid');
  for (const [label, amount] of items) {
    const row = asText('div');
    row.append(asText('dt', label), asText('dd', amount));
    list.append(row);
  }
  container.append(list);
}

function seriesChart(container, details, points, chartId) {
  container.replaceChildren();
  details.textContent = '';
  if (!points.length) {
    container.append(asText('div', tr('History starts with a successful scan.', 'История начнётся с успешного сканирования.'), 'plot-key empty'));
    return;
  }
  const list = points.slice(-240);
  const ns = 'http://www.w3.org/2000/svg';
  const shape = (kind, attrs) => {
    const element = document.createElementNS(ns, kind);
    for (const [key, val] of Object.entries(attrs)) element.setAttribute(key, val);
    return element;
  };
  const width = Math.min(560, Math.max(315, container.clientWidth));
  const height = 180, start = 59, end = width - 15, top = 14, bottom = 146;
  const svg = shape('svg', { viewBox: `0 0 ${width} ${height}`, role: 'group', 'aria-label': tr('Growth measurements', 'Измерения роста') });
  const definitions = shape('defs', {});
  const line = shape('linearGradient', { id: chartId + '-stroke' });
  line.append(shape('stop', { 'stop-color': '#87dfff' }), shape('stop', { offset: 1, 'stop-color': '#d6a5ff' }));
  const area = shape('linearGradient', { id: chartId + '-fill', x2: 0, y2: 1 });
  area.append(shape('stop', { 'stop-color': '#839cfa', 'stop-opacity': '.27' }), shape('stop', { offset: 1, 'stop-color': '#7aa9ff', 'stop-opacity': '.01' }));
  definitions.append(line, area);
  svg.append(definitions);
  const high = Math.max(...list.map(point => point.lines));
  const low = Math.min(...list.map(point => point.lines));
  const [, axisUnit] = bridge(high || low, locale).split(/ (?=\S+$)/);
  const xy = pointsXY(list, start, top, end - start, bottom - top);
  const label = (x, y, text, align = 'start') => {
    const tick = shape('text', { x, y, fill: '#aab4ce', 'font-family': 'monospace', 'font-size': 12, 'text-anchor': align });
    tick.textContent = text;
    svg.append(tick);
  };
  for (let index = 0; index < 5; index++) {
    const y = top + index * (bottom - top) / 4;
    svg.append(shape('line', { x1: start, x2: end, y1: y, y2: y, stroke: '#313951', 'stroke-dasharray': index === 4 ? '0' : '3 5' }));
    if (index % 2 === 0 && (high !== low || index === 2)) label(start - 7, y + 4, n((high - index * (high - low) / 4) / units[axisUnit], 2), 'end');
  }
  label(4, 176, axisUnit);
  if (list.length > 1) {
    const groups = [[]];
    list.forEach((point, index) => {
      if (point.composition_changed && groups.at(-1).length) groups.push([]);
      groups.at(-1).push(xy[index]);
    });
    for (const group of groups) {
      if (group.length > 1) {
        const path = group.map(([x, y]) => `${x} ${y}`).join(' L ');
        svg.append(shape('path', { d: `M ${path} L ${group.at(-1)[0]} ${bottom} H ${group[0][0]} Z`, fill: `url(#${chartId}-fill)` }));
        svg.append(shape('path', { d: `M ${path}`, fill: 'none', stroke: `url(#${chartId}-stroke)`, 'stroke-width': 3, 'stroke-linecap': 'round', 'stroke-linejoin': 'round' }));
      }
    }
  }
  const formatDate = point => new Intl.DateTimeFormat(locale, { month: 'short', day: 'numeric', timeZone: 'UTC' }).format(new Date(point.at));
  label(start, 169, formatDate(list[0]));
  if (list.length > 1) label(end, 169, formatDate(list.at(-1)), 'end');
  function show(point) {
    const delta = point.delta_lines;
    let text = `${formatDate(point)} · ${size(point.lines)}`;
    if (point.method) text += ' · ' + (point.method === 'source' ? 'SLOC' : tr('physical', 'физические'));
    if (point.composition_changed) text += ' · ' + tr('Method or selection changed', 'Изменилась методика или состав');
    else if (delta != null) text += ' · ' + (delta >= 0 ? '+' : '') + n(delta) + ' ' + tr('lines', 'строк');
    if (point.milestones?.length) text += ' · ' + point.milestones.map(mark => mark + ' Br').join(', ');
    if (point.releases?.length) text += ' · ' + point.releases.join(', ');
    details.textContent = text;
    return text;
  }
  xy.forEach(([x, y], index) => {
    const point = list[index];
    const dot = shape('circle', { cx: x, cy: y, r: index === list.length - 1 ? 5 : 3.5,
      fill: point.composition_changed ? '#ffc579' : '#cbb4ff', stroke: '#171a2d', 'stroke-width': 1.4,
      tabindex: list.length <= 24 || index % Math.ceil(list.length / 24) === 0 || index === list.length - 1 ? 0 : -1 });
    dot.setAttribute('aria-label', show(point));
    ['mouseenter', 'focus', 'click'].forEach(event => dot.addEventListener(event, () => show(point)));
    svg.append(dot);
  });
  show(list.at(-1));
  container.append(svg);
}

function dashboard() {
  const view = activeView();
  const summary = view.summary;
  const included = view.projects.filter(project => project.included !== false);
  const activity = data.activity;
  const placeholder = local && !viewingImportedReport && !view.projects.length;
  $('data-badge').textContent = activity.running ? tr(`Scanning ${activity.project}/${activity.count} · ${n(activity.files)} files`, `Сканирование ${activity.project}/${activity.count} · ${n(activity.files)} файлов`) :
    dataKind === 'demo' ? tr('Illustrative demo', 'Демонстрационные данные') :
    dataKind === 'import' ? tr('Imported measurements', 'Импортированные измерения') :
    local ? tr('Local measurements', 'Локальные измерения') : tr('Published measurements', 'Опубликованные измерения');
  $('method-badge').textContent = view.method === 'physical' ? tr('PHYSICAL LINES', 'ФИЗИЧЕСКИЕ СТРОКИ') : 'SOURCE / SLOC';
  place('leave-import', local && viewingImportedReport);
  const [amount, unit] = size(placeholder ? null : summary.lines).split(/ (?=\S+$)/);
  const newAmount = asText('span', amount);
  $('hero-size').replaceChildren(newAmount, asText('em', unit));
  if (!placeholder && !matchMedia('(prefers-reduced-motion: reduce)').matches && value('motion') === 'system' &&
      $('hero-size').dataset.amount !== amount) newAmount.animate([{ opacity: '.35', transform: 'translateY(3px)' }, { opacity: '1' }], 280);
  $('hero-size').dataset.amount = amount;
  $('hero-detail').textContent = placeholder ? tr('Add a project and run a scan.', 'Добавь проект и запусти сканирование.') :
    n(summary.lines) + ' ' + tr('measured lines', 'учтённых строк');
  $('hero-counts').replaceChildren(...[
    [tr('Projects', 'Проекты'), n(summary.projects)],
    [summary.source_files == null ? tr('Measured files', 'Файлы') : tr('Source files', 'Исходные файлы'),
      n(summary.source_files ?? summary.files)],
    [tr('Largest project', 'Крупнейший'), summary.largest_lines == null ? '—' : size(summary.largest_lines)],
  ].map(([label, amount]) => { const node = asText('div'); node.append(asText('dt', label), asText('dd', amount)); return node; }));
  let history = view.history;
  if (value('period') !== 'all' && history.length) {
    const since = (dataKind === 'demo' ? Date.parse(history.at(-1).at) : Date.now()) - Number(value('period')) * 86400000;
    history = history.filter(point => Date.parse(point.at) >= since);
  }
  seriesChart($('chart'), $('chart-detail'), history, 'overview-chart');
  const comparable = history.length > 1 && !history.slice(1).some(point => point.composition_changed);
  place('chart-window', comparable && value('period') !== 'all');
  if (comparable) {
    const change = history.at(-1).lines - history[0].lines;
    $('chart-window').textContent = tr('Change over this period', 'Изменение за период') + ' · ' +
      (change >= 0 ? '+' : '') + n(change) + ' ' + tr('lines', 'строк') + ' · ' + size(change);
  }
  const max = Math.max(1, ...included.map(item => item.lines));
  $('overview-projects').replaceChildren(...included.slice(0, 5).map((item, index) => {
    const row = button(null, () => goProject(item, view.projects.indexOf(item)), 'measure-row');
    const track = asText('span', null, 'micro-track');
    const fill = asText('i');
    fill.style.width = `${item.lines / max * 100}%`;
    fill.style.setProperty('--accent', paint(item.color, palette[index % palette.length]));
    track.append(fill);
    row.append(projectMark(item, index), asText('span', item.name, 'row-name'), track, asText('span', size(item.lines), 'row-number'));
    return row;
  }));
  if (!included.length) $('overview-projects').append(empty('No included projects measured yet.', 'Включённые проекты ещё не измерены.'));
  composition();
}

function composition() {
  const kind = value('composition');
  const rows = Object.entries(activeView()[kind] || {}).filter(([key, count]) => count > 0 && key !== 'patch').sort((a,b) => b[1] - a[1]);
  const top = rows.slice(0, 5);
  if (rows.length > 5) top.push([tr('Other', 'Остальное'), rows.slice(5).reduce((sum, item) => sum + item[1], 0)]);
  const panel = $('composition-chart');
  panel.replaceChildren();
  if (!top.length) { panel.append(empty('No breakdown is available for this view.', 'В этом представлении нет детализации.')); return; }
  const bar = asText('div', null, 'stack-bar');
  bar.setAttribute('aria-hidden', 'true');
  const list = asText('ul', null, 'legend');
  const total = top.reduce((sum, row) => sum + row[1], 0);
  top.forEach(([key, count], index) => {
    const label = kind === 'categories' ? labelName(categoryNames, key) : key;
    const percent = count / total * 100;
    const stripe = asText('span');
    stripe.style.flexBasis = percent + '%';
    stripe.style.setProperty('--accent', palette[index]);
    bar.append(stripe);
    const item = asText('li');
    item.style.setProperty('--accent', palette[index]);
    item.title = n(count) + ' ' + tr('lines', 'строк');
    item.append(asText('i'), document.createTextNode(label), asText('span', n(percent, 1) + '%'));
    list.append(item);
  });
  panel.append(bar, list);
}

function projects() {
  place('new-project', local);
  place('publication', local);
  const view = activeView();
  const list = local && !viewingImportedReport ? data.config.projects.map(project => {
    const measured = view.projects.find(item => item.id === project.id);
    return { id: project.id, name: project.name, category: project.category, color: project.color,
      icon: project.icon, config: project, ...measured };
  }) : view.projects;
  const groups = [...new Set(list.map(item => item.category).filter(Boolean))].sort();
  choose('group-filter', [option('', tr('All groups', 'Все группы')), ...groups.map(group => option(group, group))]);
  place('category-filter', groups.length > 0);
  const group = value('group-filter');
  const tiles = $('project-list');
  tiles.replaceChildren(...list.map((item, index) => {
    if (group && item.category !== group) return null;
    const selected = (item.id ?? index) === selectedProject;
    const tile = button(null, () => goProject(item, index), 'panel project-tile' + (selected ? ' selected' : ''));
    tile.setAttribute('aria-pressed', selected);
    const header = asText('div', null, 'panel-head');
    header.append(projectMark(item, index), asText('span', item.name, 'project-name'));
    const meta = asText('div', null, 'project-statline');
    meta.append(asText('span', size(item.lines), 'size-number'), asText('span', item.category || ''));
    tile.append(header, meta);
    if (item.config) {
      const state = data.statuses[item.id];
      tile.append(asText('p', state?.failure ? tr('Last scan failed', 'Последнее сканирование не удалось') :
        item.at ? new Date(item.at).toLocaleString(locale) : tr('Awaiting first scan', 'Ждёт первого сканирования')));
    }
    return tile;
  }).filter(Boolean));
  if (!list.length) {
    const block = asText('article', null, 'panel project-list-empty');
    block.append(empty('Add a source to see measurements here.', 'Добавь источник, чтобы увидеть его измерения.'));
    if (!local) block.append(button(tr('Configure sources', 'Настроить источники'), () => followPage('setup')));
    tiles.append(block);
  }
  const current = list.find((item, index) => (item.id ?? index) === selectedProject && (!group || item.category === group));
  const detail = $('project-detail');
  detail.hidden = !current;
  detail.replaceChildren();
  if (!current) return;
  const header = asText('div', null, 'panel-head');
  header.append(asText('h2', current.name));
  if (current.link) {
    const link = asText('a', 'GitHub', 'button');
    link.href = current.link;
    link.rel = 'noopener noreferrer';
    header.append(link);
  }
  if (current.config) {
    const actions = asText('div', null, 'form-actions');
    actions.append(button(tr('Edit', 'Изменить'), () => openProject(current.config)),
      button(tr('Scan', 'Сканировать'), () => scan([current.id])));
    header.append(actions);
  }
  detail.append(header);
  if (current.config && current.at) {
    const interval = current.config.interval_minutes;
    detail.append(asText('p', tr('Last successful scan', 'Последнее успешное измерение') + ' · ' +
      new Date(current.at).toLocaleString(locale) + (interval ? ' · ' + tr(`Every ${interval} min`, `Каждые ${interval} мин`) : '')));
  }
  gridStats(detail, [[tr('Measured size', 'Размер'), size(current.lines)], [tr('Measured files', 'Файлы'), n(current.files)],
    ...(current.stats ? [[tr('Directories', 'Каталоги'), n(current.stats.totals.directories)],
      [tr('Code lines', 'Строки кода'), n(current.stats.totals.code)], [tr('Comments', 'Комментарии'), n(current.stats.totals.comments)],
      [tr('Blank lines', 'Пустые строки'), n(current.stats.totals.blank)]] : []),
    ...(current.categories ? Object.entries(current.categories).filter(([key]) => key !== 'patch').map(([key, amount]) => [labelName(categoryNames,key), n(amount)]) : []),
  ]);
  if (current.patches?.files) gridStats(detail, [[tr('Patch lines', 'Строки патчей'), n(current.patches.physical)],
    [tr('Added', 'Добавлено'), n(current.patches.added)], [tr('Removed', 'Удалено'), n(current.patches.removed)],
    [tr('Context', 'Контекст'), n(current.patches.context)]]);
  const holder = asText('div', null, 'plot');
  const output = asText('output', null, 'chart-details');
  detail.append(holder, output);
  seriesChart(holder, output, current.history || [], 'single-chart');
  if (current.config && !current.config.source.working) {
    const form = asText('form', null, 'field-grid spaced');
    const ref = asText('input'); ref.required = true; ref.placeholder = 'refs/tags/v1.0.0';
    const lbl = asText('label', tr('Backfill Git version', 'Добавить историческую версию'));
    lbl.append(ref);
    const release = asText('input');
    const releaseLabel = asText('label', tr('Release label (optional)', 'Отметка релиза (необязательно)'));
    releaseLabel.append(release);
    const submit = asText('button', tr('Measure historical version', 'Измерить историческую версию'), 'button');
    form.append(lbl, releaseLabel, submit);
    form.addEventListener('submit', event => { event.preventDefault(); scan([current.id], [ref.value], release.value); });
    detail.append(form);
  }
}

function comparison() {
  const rows = activeView().projects;
  const options = () => rows.map((row, index) => option(String(index), row.name));
  choose('compare-left', options(), value('compare-left') || '0');
  choose('compare-right', options(), value('compare-right') || '1');
  const result = $('compare-result');
  result.replaceChildren();
  if (rows.length < 2) { result.append(empty('Measure two projects before comparing them.', 'Для сравнения нужно измерить два проекта.')); return; }
  const left = rows[Number(value('compare-left'))], right = rows[Number(value('compare-right'))];
  const delta = right.lines - left.lines;
  const ratio = left.lines === 0 ? null : right.lines / left.lines;
  gridStats(result, [[tr('Difference', 'Разница'), `${delta >= 0 ? '+' : ''}${n(delta)} ${tr('lines', 'строк')}`],
    [tr('Difference in Br', 'Разница в Br'), size(delta)], [tr('Size ratio', 'Отношение'), ratio === null ? '—' : n(ratio, 4) + '×'],
    [tr('Relative change', 'Относительная разница'), ratio === null ? '—' : n((ratio - 1) * 100, 2) + '%']]);
  const pair = asText('div', null, 'compare-series');
  [left, right].forEach((row, index) => {
    const frame = asText('div', null, 'compare-chart');
    frame.append(asText('h3', row.name));
    const chart = asText('div', null, 'plot'), output = asText('output', null, 'chart-details');
    seriesChart(chart, output, row.history || [], 'compare-' + index);
    frame.append(chart, output);
    pair.append(frame);
  });
  result.append(pair);
}

function checkField(key, label, isChecked) {
  const box = asText('label', null, 'check');
  const input = asText('input');
  input.type = 'checkbox'; input.value = key; input.checked = !!isChecked;
  box.append(input, asText('span', label));
  return box;
}

function openProject(project = null, repo = '') {
  editingId = project?.id || null;
  const source = project?.source || { kind: 'github', location: repo, private: !repo };
  const settings = { name: repo.split('/').pop(), category: '', color: '', icon: '', order: data.config.projects.length,
    interval: 0, mode: 'hidden', alias: '', include: [], exclude: [], ...project };
  const formValues = { 'project-name': settings.name, 'source-kind': source.kind, 'source-location': source.location,
    'source-ref': source.ref, 'source-directory': source.directory, 'project-category': settings.category,
    'project-color': settings.color, 'project-icon': settings.icon, 'project-order': settings.order,
    'project-include': settings.include.join('\n'), 'project-exclude': settings.exclude.join('\n'),
    'project-interval': settings.interval_minutes ?? settings.interval, 'project-mode': settings.publication?.mode || 'hidden',
    'project-alias': settings.publication?.alias || '' };
  for (const [id, input] of Object.entries(formValues)) $(id).value = input ?? '';
  $('project-private').checked = source.private !== false;
  $('project-included').checked = project?.included !== false;
  $('project-working').checked = source.working === true;
  $('project-gitignore').checked = project?.gitignore !== false;
  $('catalog').replaceChildren(...Object.entries(data.catalog).map(([name, path]) => option(path, name)));
  $('project-allow').replaceChildren(...Object.entries(fields).map(([key, label]) => checkField(key, tr(...label), project?.publication?.fields?.includes(key))));
  place('project-error', false);
  place('remove-project', Boolean(project));
  sourceKind();
  $('project-dialog').showModal();
  $('project-name').focus();
}

function sourceKind() {
  const gitHub = value('source-kind') === 'github';
  $('location-label').textContent = gitHub ? 'GitHub owner/repository' : tr('Local directory', 'Локальная папка');
  if (gitHub) $('source-location').setAttribute('list', 'catalog');
  else $('source-location').removeAttribute('list');
  $('project-private').disabled = !gitHub;
  $('project-working').disabled = gitHub;
  $('project-gitignore').disabled = gitHub;
}

async function saveConfig(next, rerender = true) {
  publicPreview = null;
  place('public-preview', false); place('export-public', false);
  if (local) data = await api('config', next);
  else data.config = next;
  if (rerender) fillPage();
}

async function projectSubmit(event) {
  event.preventDefault();
  try {
    const name = value('project-name').trim();
    const kind = value('source-kind');
    const mode = value('project-mode');
    const alias = value('project-alias').trim();
    if (!name || mode === 'alias' && !alias) throw new Error(tr('Enter a display name and the requested alias.', 'Введи отображаемое имя и псевдоним.'));
    const id = editingId || (name.toLowerCase().replace(/[^a-z0-9]+/g,'-').replace(/^-|-$/g,'').slice(0, 35) || 'project') +
      '-' + crypto.getRandomValues(new Uint32Array(1))[0].toString(36);
    const source = { kind, location: kind === 'github' ? repoName(value('source-location')) : value('source-location').trim(),
      ref: value('source-ref').trim(), directory: value('source-directory').trim(),
      private: kind === 'local' || checked('project-private'), working: kind === 'local' && checked('project-working') };
    const project = { id, name, source, category: value('project-category'), color: paint(value('project-color'), ''),
      icon: value('project-icon'), order: Number(value('project-order')), interval_minutes: Number(value('project-interval')),
      include: value('project-include').split('\n').map(line => line.trim()).filter(Boolean),
      exclude: value('project-exclude').split('\n').map(line => line.trim()).filter(Boolean),
      included: checked('project-included'), gitignore: checked('project-gitignore'),
      publication: { mode, alias, fields: listFields('project-allow') } };
    selectedProject = id;
    await saveConfig({ ...data.config, projects: [...data.config.projects.filter(item => item.id !== id), project] });
    $('project-dialog').close();
    if (local && activePage === 'dashboard') followPage('projects');
  } catch (error) {
    $('project-error').textContent = error.message;
    place('project-error', true);
  }
}

async function refresh(force = false) {
  if (!local) return;
  const oldRunning = data.activity.running;
  const previous = JSON.stringify([data.activity, data.statuses, data.view.summary]);
  try {
    data = await api('state');
    const updated = previous !== JSON.stringify([data.activity, data.statuses, data.view.summary]);
    if (force || updated && !$('project-dialog').open) fillPage();
    if (oldRunning && !data.activity.running) toast(data.activity.failures ?
      tr('Some scans failed. The last successful measurements are still available.', 'Некоторые сканирования упали. Сохранены последние успешные измерения.') :
      tr('Measurements updated.', 'Измерения обновлены.'), !!data.activity.failures);
  } catch (error) { handle(error); }
  clearTimeout(pollTimer);
  pollTimer = setTimeout(refresh, data.activity.running ? 450 : 12000);
}

async function scan(ids, refs, release) {
  try {
    await api('scan', { ids, refs, release });
    data.activity = { running: true };
    await refresh(true);
  } catch (error) { handle(error); }
}

function readForm(prefix, keys) {
  const content = {};
  for (const key of keys) {
    const input = value(prefix + key);
    if (input === '') continue;
    content[key] = numbers.has(key) ? Number(input) : ['palette','gradient'].includes(key) ? input.split('|').map(color => color.trim()).filter(Boolean) : input;
  }
  return content;
}

function cleanPreset(input, allowed = presetKeys) {
  const choices = { theme: Object.keys(themes), font: ['sans','mono','serif'], chart: ['line','bar'],
    legend: ['above','below','hidden'], unit: ['auto', ...Object.keys(units).slice(1)], effect: ['glow','shadow'],
    sections: Object.keys(sections), metrics: Object.keys(metrics) };
  const preset = {};
  for (const [key, item] of Object.entries(input)) {
    if (!allowed.has(key)) continue;
    if (numbers.has(key)) { if (typeof item === 'number' && Number.isFinite(item)) preset[key] = item; continue; }
    if (['sections','metrics','projects','palette','gradient'].includes(key)) {
      if (Array.isArray(item)) preset[key] = item.filter(entry => typeof entry === 'string' && (!choices[key] || choices[key].includes(entry))).slice(0, 50).map(entry => entry.slice(0, 180));
      continue;
    }
    if (typeof item === 'string' && (!choices[key] || choices[key].includes(item))) preset[key] = item.slice(0, 240);
  }
  return preset;
}
function preset() { return cardsDraft[currentCard] || {}; }
function draft(next) { cardsDraft[currentCard] = cleanPreset(next); }
function fillPreset() {
  const selected = preset();
  const defaults = { width: currentCard === 'compact' ? 460 : 700, padding: 30, gap: 14, chart_height: 95,
    chart: 'line', legend: 'below', unit: 'auto', limit: 6, radius: 22, opacity: 100, border: 1, font: 'sans' };
  for (const key of cardOptions) $('card-' + key).value = selected[key] ?? defaults[key] ?? '';
  for (const key of colorOptions) {
    const entry = selected[key] ?? defaults[key] ?? '';
    $('color-' + key).value = Array.isArray(entry) ? entry.join(' | ') : entry;
  }
  $('theme').value = selected.theme || 'aurora';
  place('apply-preset', local);
  $('card-audience').disabled = !local;
  sectionOrder = [...new Set([...(selected.sections || cards[currentCard][2]), ...Object.keys(sections)])];
  fillSections(selected.sections || cards[currentCard][2]);
  $('card-metrics').replaceChildren(...Object.keys(metrics).map(key => checkField(key, labelName(metrics, key),
    (selected.metrics || Object.keys(metrics).slice(0, 3)).includes(key))));
  $('card-projects').replaceChildren(...cardView().projects.map(row => checkField(row.name, row.name, (selected.projects || []).includes(row.name))));
  choose('badge-project', [option('', tr('Whole ecosystem', 'Вся экосистема')),
    ...cardView().projects.map(row => option(row.name, row.name))]);
  if (!cardView().projects.length) $('card-projects').append(empty('No selectable projects.', 'Нет проектов для выбора.'));
  $('swatches').replaceChildren(...themes[value('theme')].slice(1).map(shade => {
    const swatch = asText('span'); swatch.style.background = shade; return swatch;
  }));
  draw();
}

function moveSection(from, to) {
  if (to < 0 || to >= sectionOrder.length || from < 0 || from === to) return;
  const active = listFields('card-sections');
  const [item] = sectionOrder.splice(from, 1);
  sectionOrder.splice(to, 0, item);
  fillSections(active);
  updateDraft();
  $('card-sections').children[to]?.querySelector('button').focus();
}

function fillSections(active) {
  $('card-sections').replaceChildren(...sectionOrder.map((key, index) => {
    const row = asText('div', null, 'sortable');
    row.draggable = true;
    row.addEventListener('dragstart', event => event.dataTransfer.setData('text/plain', key));
    row.addEventListener('dragover', event => event.preventDefault());
    row.addEventListener('drop', event => { event.preventDefault(); moveSection(sectionOrder.indexOf(event.dataTransfer.getData('text/plain')), index); });
    const up = button('↑', () => moveSection(index, index - 1), 'button icon-button');
    const down = button('↓', () => moveSection(index, index + 1), 'button icon-button');
    up.setAttribute('aria-label', tr('Move up', 'Поднять') + ': ' + labelName(sections, key));
    down.setAttribute('aria-label', tr('Move down', 'Опустить') + ': ' + labelName(sections, key));
    up.disabled = index === 0; down.disabled = index === sectionOrder.length - 1;
    row.append(checkField(key, labelName(sections,key), active.includes(key)), up, down);
    return row;
  }));
}

function updateDraft() {
  draft({ ...readForm('card-', cardOptions), ...readForm('color-', colorOptions),
    theme: value('theme'), sections: listFields('card-sections'), metrics: listFields('card-metrics'), projects: listFields('card-projects'),
  });
  clearTimeout(renderTimer);
  renderTimer = setTimeout(draw, 115);
}

function cardRequest() {
  return { type: currentCard, preset: preset(), audience: value('card-audience'), locale };
}
function viewForRender() { return { ...cardView(), locale }; }
function badgeRequest() { return { badge: value('badge-type'), style: value('badge-style').toLowerCase(), audience: value('card-audience'), locale,
  project: value('badge-project'), days: value('badge-type') === 'change' && value('badge-days') ? Number(value('badge-days')) : null }; }
const svgBlob = content => new Blob([content], { type: 'image/svg+xml;charset=utf-8' });
function replaceImage(target, blob) {
  const url = URL.createObjectURL(blob);
  const old = target.dataset.url;
  target.src = url;
  target.dataset.url = url;
  if (old) URL.revokeObjectURL(old);
}
async function draw() {
  const generation = ++renderId;
  place('badge-window', value('badge-type') === 'change');
  try {
    const card = cardRequest(), badge = badgeRequest();
    const [image, badgeImage] = local && !viewingImportedReport ? await Promise.all([
      api('render', card, true).then(response => response.blob()),
      api('render', badge, true).then(response => response.blob()),
    ]) : [svgBlob(drawCard(viewForRender(), card.type, card.preset)),
      svgBlob(drawBadge(viewForRender(), badge.badge, badge.style, badge.project, badge.days))];
    if (generation !== renderId) return;
    replaceImage($('card-preview'), image);
    replaceImage($('color-preview'), image);
    replaceImage($('badge-preview'), badgeImage);
  } catch (error) { if (generation === renderId) handle(error); }
}

function download(file, content, mime = 'text/plain;charset=utf-8') {
  const link = asText('a');
  const url = URL.createObjectURL(content instanceof Blob ? content : new Blob([content], { type: mime }));
  link.href = url; link.download = file; document.body.append(link); link.click(); link.remove();
  setTimeout(() => URL.revokeObjectURL(url), 3000);
}
const jsonDownload = (name, content) => download(name, JSON.stringify(content, null, 2) + '\n', 'application/json');
function markdown(type = currentCard) { return `![ExpertBr ${type}](expertbr/${type}.svg)`; }
async function copy(text) {
  try {
    await navigator.clipboard.writeText(text);
    toast(tr('Markdown copied.', 'Markdown скопирован.'));
  } catch { download('expertbr-embed.md', text); }
}
async function saveGraphic(format, badge = false) {
  try {
    const file = (badge ? 'badge-' + value('badge-type') : currentCard) + '.' + format;
    const request = badge ? badgeRequest() : cardRequest();
    if (local && !viewingImportedReport) {
      const result = await api('render', { ...request, format }, true);
      download(file, await result.blob());
    } else {
      const view = viewForRender();
      const graphic = svgBlob(badge ? drawBadge(view, request.badge, request.style, request.project, request.days) : drawCard(view, request.type, request.preset));
      if (format === 'svg') { download(file, graphic); return; }
      const url = URL.createObjectURL(graphic);
      try {
        const img = new Image(); img.src = url; await img.decode();
        const canvas = asText('canvas'); canvas.width = img.naturalWidth * 2; canvas.height = img.naturalHeight * 2;
        canvas.getContext('2d').drawImage(img, 0, 0, canvas.width, canvas.height);
        const image = await new Promise(resolve => canvas.toBlob(resolve, 'image/png'));
        if (!image) throw new Error(tr('PNG could not be generated.', 'Не удалось создать PNG.'));
        download(file, image);
      } finally { URL.revokeObjectURL(url); }
    }
  } catch (error) { handle(error); }
}

function setup() {
  const config = data.config;
  $('setup-method').value = config.method;
  $('setup-precision').value = config.precision;
  $('setup-public-history').checked = !!config.public_history;
  $('setup-card').value = config.profile_card || 'ultimate';
  $('setup-projects').replaceChildren(...config.projects.map(project => button(project.name, () => openProject(project))));
  if (!config.projects.length) $('setup-projects').append(empty('No sources added yet.', 'Источники ещё не добавлены.'));
}

async function settingsChanged() {
  try {
    const precision = Number(value('setup-precision'));
    if (!Number.isInteger(precision) || precision < 0 || precision > 8) throw new Error(tr('Choose 0–8 decimal places.', 'Выбери от 0 до 8 знаков.'));
    await saveConfig({ ...data.config, method: value('setup-method'), precision, public_history: checked('setup-public-history'),
      profile_card: value('setup-card'), locale }, false);
  } catch (error) { handle(error); }
}

async function fetchGitHub(path) {
  const response = await fetch('https://api.github.com/' + path, { headers: { Accept: 'application/vnd.github+json' } });
  if (!response.ok) throw new Error(response.status === 403 || response.status === 429 ?
    tr('GitHub API is temporarily limited. Try later or import a report.', 'GitHub ограничил API. Попробуй позже или импортируй отчёт.') :
    tr('Public GitHub data is unavailable.', 'Открытые данные GitHub недоступны.'));
  return response.json();
}
async function pickRepos() {
  try {
    const owner = value('repo-owner').trim();
    if (!/^[\da-z][\da-z-]{0,38}$/i.test(owner)) throw new Error(tr('Enter a GitHub login.', 'Введи логин GitHub.'));
    const list = await fetchGitHub(`users/${owner}/repos?sort=updated&per_page=50`);
    choose('repo-options', list.filter(repo => repo.private === false).map(repo => option(repo.full_name, repo.full_name)));
    place('repo-picker', list.length > 0);
    if (!list.length) toast(tr('No public repositories found.', 'Открытые репозитории не найдены.'));
  } catch (error) { handle(error); }
}

async function inspectRepo() {
  try {
    const selection = value('repo-options') || data.config.projects.find(p => p.source.kind === 'github' && p.source.private === false)?.source.location;
    if (!selection) throw new Error(tr('Select a public repository first.', 'Сначала выбери открытый репозиторий.'));
    const repo = repoName(selection);
    const metadata = await fetchGitHub('repos/' + repo);
    if (metadata.private !== false) throw new Error(tr('Public repositories only.', 'Здесь доступны открытые репозитории.'));
    const tree = await fetchGitHub(`repos/${repo}/git/trees/${encodeURIComponent(metadata.default_branch)}?recursive=1`);
    const candidates = tree.tree.filter(entry => entry.type === 'blob' && entry.mode !== '120000' && entry.size < 100000 &&
      /\.(java|kt|py|js|ts|c|h|cpp|cs|rs|go|glsl|html|css|sql|json|ya?ml|toml|xml|md|txt)$/i.test(entry.path) &&
      !/(^|\/)(vendor|node_modules|dist|build|target|generated|\.git)\/|\.min\./i.test(entry.path)).slice(0, 12);
    let lines = 0, files = 0;
    for (const entry of candidates) {
      const blob = await fetchGitHub(`repos/${repo}/git/blobs/${entry.sha}`);
      if (blob.encoding !== 'base64') continue;
      const bytes = Uint8Array.from(atob(blob.content), character => character.charCodeAt(0));
      try {
        const source = new TextDecoder('utf-8', { fatal: true }).decode(bytes).replace(/\r\n?/g, '\n');
        if (source.includes('\0')) continue;
        lines += source ? source.split('\n').length - Number(source.endsWith('\n')) : 0;
        files++;
      } catch { /* The public sample accepts UTF-8 text. */ }
    }
    toast(tr(`Public UTF-8 sample of ${repo}: ${n(lines)} physical lines across ${files} files. Run ExpertBr for a complete measurement.`,
      `Открытая UTF-8 выборка ${repo}: ${n(lines)} физических строк в ${files} файлах. Полное измерение доступно через ExpertBr.`));
  } catch (error) { handle(error); }
}

function calculate() {
  const input = Number(value('calc-value'));
  const from = value('calc-from'), to = value('calc-to');
  const digits = Math.max(0, Math.min(8, Number(value('calc-precision'))));
  const result = input * units[from] / units[to];
  $('calc-result').textContent = value('calc-value') === '' || !Number.isFinite(result) ? '—' :
    number(result, locale, digits, true) + ' ' + (to === 'lines' ? tr('lines', 'строк') : to);
}

async function upload(event, callback) {
  const [file] = event.target.files;
  if (!file) return;
  try {
    if (file.size > 3_000_000) throw new Error(tr('Use JSON files smaller than 3 MB.', 'Выбери JSON-файл меньше 3 МБ.'));
    await callback(JSON.parse(await file.text()));
  } catch (error) { handle(error); }
  finally { event.target.value = ''; }
}

function wire() {
  window.addEventListener('hashchange', showPage);
  $('quick-action').addEventListener('click', () => local ? (data.config.projects.length ? scan() : openProject()) : followPage('setup'));
  $('new-project').addEventListener('click', () => openProject());
  $('close-project').addEventListener('click', () => $('project-dialog').close());
  $('source-kind').addEventListener('change', sourceKind);
  $('project-form').addEventListener('submit', projectSubmit);
  $('remove-project').addEventListener('click', async () => {
    try {
      await saveConfig({ ...data.config, projects: data.config.projects.filter(project => project.id !== editingId) });
      selectedProject = null; $('project-dialog').close(); fillPage();
    } catch (error) { handle(error); }
  });
  $('period').addEventListener('change', dashboard);
  $('group-filter').addEventListener('change', projects);
  $('composition').addEventListener('change', composition);
  attach(['compare-left','compare-right'], 'change', comparison);
  $('locale').addEventListener('change', async () => {
    locale = value('locale');
    localStorage.setItem('expertbr-language', locale);
    if (local) {
      try { await saveConfig({ ...data.config, locale }, false); } catch (error) { handle(error); }
    }
    configureText(); showPage();
  });
  $('motion').addEventListener('change', () => {
    document.documentElement.dataset.motion = value('motion');
    localStorage.setItem('expertbr-motion', value('motion'));
  });
  $('card-type').addEventListener('change', () => { currentCard = value('card-type'); fillPreset(); });
  $('card-audience').addEventListener('change', fillPreset);
  $('card-form').addEventListener('input', event => {
    if (!['card-type','card-audience','load-preset'].includes(event.target.id)) updateDraft();
  });
  $('color-form').addEventListener('input', event => {
    if (!['theme','load-theme'].includes(event.target.id)) updateDraft();
  });
  $('theme').addEventListener('change', () => {
    const cleaned = { ...preset(), theme: value('theme') };
    for (const key of ['background','foreground','muted','stroke','palette','gradient']) delete cleaned[key];
    draft(cleaned); fillPreset();
  });
  attach(['card-form','color-form'], 'submit', event => event.preventDefault());
  $('preview-mode').addEventListener('change', () => { $('readme-preview').className = 'readme-preview ' + value('preview-mode'); });
  attach(['badge-type','badge-style','badge-project','badge-days'], 'change', draw);
  $('save-svg').addEventListener('click', () => saveGraphic('svg'));
  $('save-png').addEventListener('click', () => saveGraphic('png'));
  $('badge-svg').addEventListener('click', () => saveGraphic('svg', true));
  $('save-md').addEventListener('click', () => copy(markdown()));
  $('badge-md').addEventListener('click', () => copy(markdown('badge-' + value('badge-type'))));
  $('save-preset').addEventListener('click', () => jsonDownload('expertbr-preset.json', { card: currentCard, preset: preset() }));
  $('save-theme').addEventListener('click', () => jsonDownload('expertbr-theme.json', cleanPreset(preset(), themeKeys)));
  $('load-preset').addEventListener('change', event => upload(event, input => {
    if (Object.hasOwn(cards,input.card)) currentCard = input.card;
    $('card-type').value = currentCard; draft(input.preset || input); fillPreset();
  }));
  $('load-theme').addEventListener('change', event => upload(event, input => {
    draft({ ...preset(), ...cleanPreset(input, themeKeys) }); fillPreset();
  }));
  $('apply-preset').addEventListener('click', async () => {
    try {
      await saveConfig({ ...data.config, cards: { ...data.config.cards, ...cardsDraft } });
      toast(tr('Card settings saved.', 'Настройки карточки сохранены.'));
    } catch (error) { handle(error); }
  });
  $('preview-public').addEventListener('click', async () => {
    try {
      const report = await api('publish', {});
      publicPreview = report;
      $('public-preview').textContent = JSON.stringify(report.data, null, 2) +
        (Object.keys(report.card_text).length ? '\n\n' + tr('Card titles and subtitles', 'Заголовки и подзаголовки карточек') +
          '\n' + JSON.stringify(report.card_text, null, 2) : '');
      place('public-preview', true); place('export-public', true);
    } catch (error) { handle(error); }
  });
  $('export-public').addEventListener('click', async () => {
    try {
      await api('publish', { approve: true, preview: publicPreview.data, card_text: publicPreview.card_text });
      toast(tr('Public files exported to the workspace state folder under public/.', 'Публичные файлы сохранены в каталог состояния, папка public/.'));
    } catch (error) { handle(error); }
  });
  $('add-source').addEventListener('click', () => openProject(null, value('repo-options')));
  $('find-repos').addEventListener('click', pickRepos);
  $('inspect-repo').addEventListener('click', inspectRepo);
  attach(['setup-method','setup-precision','setup-public-history','setup-card'], 'change', settingsChanged);
  $('download-config').addEventListener('click', () => jsonDownload('expertbr.private.json', {
    ...data.config, locale, cards: { ...data.config.cards, ...cardsDraft },
  }));
  $('setup-markdown').addEventListener('click', () => copy('<!-- expertbr:start -->\n' + markdown(value('setup-card')) + '\n<!-- expertbr:end -->'));
  $('import-report').addEventListener('change', event => upload(event, input => {
    publicView = cleanReport(input); dataKind = 'import'; viewingImportedReport = local; followPage('dashboard');
    toast(tr('Public statistics imported into this preview.', 'Публичная статистика загружена в предпросмотр.'));
  }));
  $('leave-import').addEventListener('click', () => { viewingImportedReport = false; dataKind = 'local'; dashboard(); });
  attach(['calc-value','calc-from','calc-to','calc-precision'], 'input', calculate);
}

async function initialize() {
  locale = localStorage.getItem('expertbr-language') || locale;
  $('motion').value = localStorage.getItem('expertbr-motion') || 'system';
  document.documentElement.dataset.motion = value('motion');
  choose('theme', Object.entries(themes).map(([key, labels]) => option(key, labels[0])));
  try {
    if (local) {
      data = await api('state');
      locale = data.config.locale;
      cardsDraft = { ...data.config.cards };
    } else {
      const response = await fetch('statistics.json');
      if (response.ok) {
        const published = await response.json();
        if (published.example !== true) {
          publicView = cleanReport(published);
          dataKind = 'published';
          locale = localStorage.getItem('expertbr-language') || publicView.locale;
        }
      }
    }
  } catch (error) {
    if (local) handle(error);
  }
  configureText();
  wire();
  showPage();
  if (local) pollTimer = setTimeout(refresh, 12000);
}

initialize();
