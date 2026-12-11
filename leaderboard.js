const el = (tag, className, text) => {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (text !== undefined) node.textContent = text;
  return node;
};

const numeric = value => typeof value === 'number' && Number.isFinite(value);
const speed = value => numeric(value) ? `${value.toFixed(2)}×` : '—';
const score = value => numeric(value) ? value.toFixed(2) : '—';
function cell(record) {
  const badge = el('span', 'cell pass', speed(record.speedup));
  badge.title = `Historical PASS label · reported ${speed(record.speedup)}; independent artifacts not available for every entry`;
  badge.setAttribute('aria-label', badge.title);
  return badge;
}

function rankModels(data) {
  return data.models.map(model => ({
    ...model,
    records: data.records.filter(record => record.model === model.id)
  })).sort((a, b) => b.score - a.score);
}

function renderSummary(data) {
  const best = data.records.reduce((top, record) => record.speedup > top.speedup ? record : top);
  const task = data.tasks.find(item => item.id === best.task);
  const cards = [
    ['Historical labels', `${data.records.length}/${data.models.length * data.tasks.length} PASS`, 'Evidence scope varies by entry'],
    ['Peak reported speedup', speed(best.speedup), task.name]
  ];
  document.getElementById('summary').replaceChildren(...cards.map(([label, value, detail]) => {
    const card = el('div', 'stat');
    card.append(el('div', 'stat-label', label), el('div', 'stat-value', value), el('div', 'stat-sub', detail));
    return card;
  }));
}

function renderBars(models) {
  const target = document.getElementById('bars');
  target.replaceChildren(...models.map(model => {
    const row = el('div', 'bar-row');
    const label = el('div', 'bar-label', model.name);
    label.append(el('small', '', model.harness));
    const track = el('div', 'bar-track');
    const fill = el('div', 'bar-fill');
    fill.style.width = `${numeric(model.score) ? model.score * 2 : 0}%`;
    track.append(fill);
    row.append(label, track, el('div', 'bar-number', score(model.score)));
    return row;
  }));
}

function renderBoard(data, models) {
  const table = document.getElementById('board');
  const head = el('thead');
  const heading = el('tr');
  heading.append(el('th', '', 'Model · harness'), el('th', '', 'Score / 50'), el('th', '', 'PASS labels'));
  data.tasks.forEach(task => { const th = el('th', '', task.name); th.title = task.domain; heading.append(th); });
  head.append(heading);
  const body = el('tbody');
  models.forEach(model => {
    const row = el('tr');
    const modelCell = el('th');
    modelCell.scope = 'row';
    modelCell.append(el('div', 'model-name', model.name), el('div', 'model-harness', model.harness));
    row.append(modelCell, el('td', 'count-cell', score(model.score)), el('td', 'count-cell', `${model.records.length}/${data.tasks.length}`));
    data.tasks.forEach(task => {
      const td = el('td');
      td.dataset.model = model.id;
      td.dataset.task = task.id;
      const selected = model.records.find(record => record.task === task.id);
      td.append(cell(selected));
      row.append(td);
    });
    body.append(row);
  });
  table.replaceChildren(head, body);
}

function renderTask(data, models, taskId) {
  const task = data.tasks.find(item => item.id === taskId);
  const target = document.getElementById('task-detail');
  const header = el('div', 'task-head');
  const title = el('div');
  title.append(el('h3', '', task.name), el('p', '', task.domain + ' · historical reported result'));
  header.append(title, el('span', 'unit', 'REPORTED SPEEDUP'));
  const list = el('div', 'task-list');
  const max = Math.max(1, ...models.flatMap(model => model.records.filter(record => record.task === taskId && record.status === 'pass').map(record => record.speedup)));
  models.forEach(model => {
    const record = model.records.find(item => item.task === taskId);
    const row = el('div', 'task-item');
    const name = el('div', 'task-item-name', model.name);
    name.append(el('div', 'task-item-harness', model.harness));
    name.append(el('div', 'task-item-verification', 'Historical PASS label; evidence scope varies'));
    const meter = el('div', 'task-item-meter');
    const fill = el('span');
    fill.style.width = record.status === 'pass' ? `${Math.min(100, record.speedup / max * 100)}%` : '0%';
    meter.append(fill);
    const result = el('div', 'task-item-result');
    result.append(cell(record));
    row.append(name, meter, result);
    list.append(row);
  });
  target.replaceChildren(header, list);
}

async function main() {
  const response = await fetch('./data/results.json', { cache: 'no-store' });
  if (!response.ok) throw new Error(`Data request failed: ${response.status}`);
  const data = await response.json();
  const modelIds = new Set(data.models.map(model => model.id));
  const taskIds = new Set(data.tasks.map(task => task.id));
  const pairs = new Set(data.records.map(record => `${record.model}/${record.task}`));
  if (data.schema_version !== 4 || !modelIds.size || !taskIds.size ||
      pairs.size !== modelIds.size * taskIds.size || pairs.size !== data.records.length ||
      data.records.some(record => !modelIds.has(record.model) || !taskIds.has(record.task) ||
        record.status !== 'pass' || !numeric(record.speedup) || record.speedup <= 1)) {
    throw new Error('Invalid final results');
  }

  const models = rankModels(data);
  renderSummary(data);
  renderBars(models);
  renderBoard(data, models);
  const select = document.getElementById('task-select');
  data.tasks.forEach(task => {
    const option = el('option', '', task.name);
    option.value = task.id;
    select.append(option);
  });
  select.addEventListener('change', () => renderTask(data, models, select.value));
  select.value = data.tasks[0].id;
  renderTask(data, models, select.value);
}

main().catch(error => {
  document.getElementById('summary').textContent = `Could not load final results: ${error.message}`;
  console.error(error);
});
