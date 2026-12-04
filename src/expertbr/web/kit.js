export const units = { lines: 1, 'μBr': .09, mBr: 90, Br: 90000, kBr: 90000000, MBr: 90000000000 };
export const themes = {
  aurora: ['Expert Aurora', '#101320', '#eff0ff', '#a9afcb', '#23283d', '#8ddcff', '#c5a5ff', '#fa9bc9'],
  'github-dark': ['GitHub Dark', '#0d1117', '#f0f6fc', '#a9b5c3', '#30363d', '#79c0ff', '#7ee787', '#d2a8ff'],
  'github-light': ['GitHub Light', '#ffffff', '#1f2328', '#526074', '#d0d7de', '#0969da', '#8250df', '#a82e66'],
  monochrome: ['Monochrome', '#171717', '#fafafa', '#bfbfbf', '#414141', '#f5f5f5', '#b9b9b9', '#919191'],
  cyberpunk: ['Cyberpunk', '#180d28', '#f6f1ff', '#c4acd8', '#3b2755', '#f8f478', '#fa99ef', '#6ffce3'],
  minimal: ['Minimal', '#f5f4f0', '#212a29', '#505d5d', '#d0d4cf', '#26655b', '#446099', '#934a57'],
};
export const cards = {
  overview: ['Overview', 'Обзор', ['hero', 'metrics']],
  projects: ['Projects', 'Проекты', ['projects']],
  growth: ['Growth', 'История', ['growth']],
  languages: ['Languages', 'Языки', ['languages']],
  spotlight: ['Project spotlight', 'О проекте', ['hero', 'metrics', 'categories']],
  expertsi: ['ExpertSI', 'ExpertSI', ['si']],
  compact: ['Code size', 'Размер кода', ['hero']],
  ultimate: ['Ecosystem overview', 'Обзор экосистемы', ['hero', 'metrics', 'projects', 'growth', 'si']],
};
export const sections = {
  hero: ['Featured size', 'Размер'], metrics: ['Metrics', 'Метрики'], projects: ['Projects', 'Проекты'],
  growth: ['Growth', 'Рост'], languages: ['Languages', 'Языки'], categories: ['Categories', 'Категории'], si: ['ExpertSI note', 'Подпись ExpertSI'],
};
export const metrics = {
  lines: ['Lines', 'Строки'], projects: ['Projects', 'Проекты'], files: ['Files', 'Файлы'],
  largest_lines: ['Largest', 'Крупнейший'], mean_lines: ['Mean', 'Средний'],
};
export const fields = {
  files: metrics.files, languages: sections.languages, categories: sections.categories,
  history: ['History', 'История'], patches: ['Patches', 'Патчи'],
  freshness: ['Last measured', 'Дата измерения'], appearance: ['Appearance and group', 'Оформление и группа'],
};
export const categoryNames = {
  source: ['Source', 'Исходники'], tests: ['Tests', 'Тесты'], docs: ['Documentation', 'Документация'],
  config: ['Configuration', 'Конфигурация'], build: ['Build scripts', 'Сборка'], patch: ['Patches (separate)', 'Патчи (отдельно)'],
};
export const palette = ['#89ddff', '#b7a3ff', '#f5a1cb', '#93e4bd', '#ffcd88', '#90a4e7'];
export const catalog = Object.fromEntries([
  ...['ExpertBridge', 'ExpertMagic', 'ExpertPvP', 'ExpertIDLE', 'ExpertChat'].map(name => [name, 'ExpertXDA/' + name]),
  ['WorldEdit', 'EngineHub/WorldEdit'], ['Paper', 'PaperMC/Paper'], ['Leaf', 'Winds-Studio/Leaf'],
]);

export function number(value, locale, precision = 0, fixed = false) {
  return value == null ? '—' : new Intl.NumberFormat(locale, {
    maximumFractionDigits: precision, minimumFractionDigits: fixed ? precision : 0,
  }).format(value);
}

export function bridge(value, locale = 'en', precision = 2, unit = 'auto') {
  if (value == null) return '— Br';
  const choices = Object.keys(units).slice(1);
  let actual = unit === 'auto' ? choices.findLast(key => Math.abs(value) >= units[key]) || (value ? 'μBr' : 'Br') : unit;
  if (unit === 'auto' && actual !== 'MBr' && Math.abs(value) / units[actual] >= 1000 - .5 * 10 ** -precision)
    actual = choices[choices.indexOf(actual) + 1];
  return number(value / units[actual], locale, precision, true) + ' ' + actual;
}

export function escapeXML(value) {
  return String(value ?? '').replace(/[\u0000-\u001f\ufffe\uffff]/g, ' ')
    .replace(/[&<>"']/g, character => ({ '&':'&amp;', '<':'&lt;', '>':'&gt;', '"':'&quot;', "'":'&apos;' })[character]);
}

export function paint(value, fallback = '#8ddcff') {
  if (typeof value !== 'string') return fallback;
  const raw = value.trim();
  if (/^#(?:[\da-f]{3}|[\da-f]{6})$/i.test(raw)) return raw;
  const rgb = /^rgb\(\s*(\d{1,3})\s*,\s*(\d{1,3})\s*,\s*(\d{1,3})\s*\)$/i.exec(raw)?.slice(1).map(Number);
  const hsl = /^hsl\(\s*(-?\d{1,5})\s*,\s*(\d{1,3})%\s*,\s*(\d{1,3})%\s*\)$/i.exec(raw)?.slice(1).map(Number);
  if (rgb?.every(component => component <= 255) || hsl && hsl[1] <= 100 && hsl[2] <= 100) return raw;
  return fallback;
}

export function repoName(value) {
  let path = value.trim();
  if (path.includes('://')) {
    const url = new URL(path);
    if (url.origin !== 'https://github.com' || url.username || url.password || url.search || url.hash) throw new Error('Expected a GitHub URL.');
    path = url.pathname.replace(/^\/+|\/+$/g, '');
  }
  path = path.replace(/\.git$/, '');
  if (!/^[\da-z][\da-z-]{0,38}\/(?!\.{1,2}$)[\da-z_.-]{1,100}$/i.test(path)) throw new Error('Expected GitHub owner/repository.');
  return path;
}

export function pointsXY(points, x, y, width, height) {
  const dates = points.map(point => Date.parse(point.at));
  const counts = points.map(point => point.lines);
  const bottom = Math.min(...counts);
  const span = Math.max(...counts) - bottom;
  const duration = dates.at(-1) - dates[0];
  return points.map((point, index) => [
    x + (duration ? (dates[index] - dates[0]) / duration : .5) * width,
    y + (span ? 1 - (point.lines - bottom) / span : .5) * height,
  ]);
}

export function cleanReport(input) {
  if (input?.schema !== 'expertbr.public/1' || input.standard !== 'ExpertSI/1' || !['physical', 'source'].includes(input.method) ||
      !Array.isArray(input.projects) || input.projects.length > 2000) throw new Error('Expected an ExpertBr public export.');
  const count = value => {
    if (!Number.isSafeInteger(value) || value < 0) throw new Error('Invalid public count.');
    return value;
  };
  const groups = value => Object.fromEntries(Object.entries(value || {}).slice(0, 200).map(([key, amount]) => [key.slice(0, 80), count(amount)]));
  const history = (items = []) => items.slice(-1000).map(item => {
    const lines = count(item.lines);
    const at = new Date(item.at).toISOString();
    return { at, lines, br: lines / 90000, composition_changed: item.composition_changed === true };
  }).sort((a, b) => a.at.localeCompare(b.at)).map((item, index, list) => {
    if (index && !item.composition_changed) item.delta_lines = item.lines - list[index - 1].lines;
    return item;
  });
  const projects = input.projects.map(item => {
    const entry = { name: String(item.name).slice(0, 180), lines: count(item.lines), history: history(item.history) };
    if (item.files != null) entry.files = count(item.files);
    if (item.source_files != null) entry.source_files = count(item.source_files);
    if (item.at) entry.at = new Date(item.at).toISOString();
    if (item.link) {
      try { entry.link = 'https://github.com/' + repoName(item.link); } catch { /* Invalid public links are omitted. */ }
    }
    if (item.color) entry.color = paint(item.color);
    if (item.icon) entry.icon = String(item.icon).slice(0, 4);
    if (item.category) entry.category = String(item.category).slice(0, 100);
    if (item.categories) entry.categories = groups(item.categories);
    if (item.patches) entry.patches = groups(item.patches);
    if (item.languages) entry.languages = Object.fromEntries(Object.entries(item.languages).map(([name, stats]) => [
      name, { code: count(stats.code) },
    ]));
    return entry;
  });
  const lines = count(input.summary?.lines);
  if (lines < projects.reduce((total, item) => total + item.lines, 0)) throw new Error('Public sum is smaller than the listed projects.');
  const summary = { lines, projects: projects.length };
  for (const field of ['files', 'source_files', 'largest_lines', 'mean_lines']) {
    const value = input.summary[field];
    if (typeof value === 'number' && Number.isFinite(value) && value >= 0) summary[field] = value;
  }
  return { schema: input.schema, standard: input.standard, method: input.method, summary, projects,
    locale: input.locale === 'ru' ? 'ru' : 'en', precision: Number.isInteger(input.precision) && input.precision >= 0 && input.precision <= 8 ? input.precision : 2,
    languages: groups(input.languages), categories: groups(input.categories), history: history(input.history) };
}

const demoPoints = [285640, 310450, 323035, 351210, 343512, 395002, 412936, 435610, 473584];
export const demo = {
  schema: 'expertbr.public/1', standard: 'ExpertSI/1', method: 'physical', locale: 'en', precision: 2,
  summary: { lines: 473584, projects: 4, files: 6842, source_files: 5124, largest_lines: 179643, mean_lines: 118396 },
  projects: [
    { name: 'Atlas', lines: 179643, color: palette[0], category: 'Libraries', icon: 'A' },
    { name: 'Signal', lines: 145627, color: palette[1], category: 'Desktop Software', icon: 'S' },
    { name: 'Canopy', lines: 98221, color: palette[2], category: 'Tools', icon: 'C' },
    { name: 'Parallax', lines: 50093, color: palette[3], category: 'Experimental', icon: 'P' },
  ],
  languages: { Java: 172869, TypeScript: 94628, Kotlin: 65109, Python: 59401, Rust: 27710, CSS: 10392 },
  categories: { source: 333165, tests: 86620, docs: 20506, config: 24771, build: 8522 },
  history: demoPoints.map((lines, index) => ({ at: new Date(Date.UTC(2026, 0, 1 + index * 19)).toISOString(),
    lines, delta_lines: index ? lines - demoPoints[index - 1] : undefined, record_lines: Math.max(...demoPoints.slice(0, index + 1)),
  })),
};
