// Separate, auditable v3 rerun track. Never mutates the historical 60-cell data.
(() => {
  const make = (tag, className, text) => {
    const node = document.createElement(tag);
    if (className) node.className = className;
    if (text !== undefined) node.textContent = text;
    return node;
  };
  const numeric = value => typeof value === 'number' && Number.isFinite(value);
  const speed = value => numeric(value) ? `${value.toFixed(2)}×` : '—';
  const score = value => numeric(value) ? value.toFixed(2) : '—';
  const dateLabel = value => new Intl.DateTimeFormat('en', {
    dateStyle: 'medium', timeStyle: 'short', timeZone: 'Asia/Shanghai'
  }).format(new Date(value)) + ' CST';

  function render(data) {
    if (data.schema_version !== 1 || data.track !== 'isolated_v3_single_attempt' ||
        data.models.length !== 2 || data.tasks.length !== 10 || data.records.length !== 20) {
      throw new Error('Incomplete isolated rerun snapshot');
    }
    const keys = new Set();
    data.records.forEach(record => {
      const key = `${record.model}/${record.task}`;
      if (keys.has(key) || !data.models.some(model => model.id === record.model) ||
          !data.tasks.some(task => task.id === record.task)) {
        throw new Error(`Invalid isolated cell: ${key}`);
      }
      keys.add(key);
    });
    const measured = data.records.filter(record => record.state === 'measured').length;
    const running = data.records.filter(record => record.state === 'running').length;
    const invalid = data.records.filter(record =>
      ['invalid', 'orphaned', 'workspace_missing'].includes(record.state)).length;
    const geminiUnavailable = data.gemini_provider_status === 'upstream_unavailable';
    const unavailable = geminiUnavailable ? data.records.filter(record =>
      record.model === 'gemini-4-neon' && record.state === 'not_started').length : 0;
    document.getElementById('isolated-status').textContent =
      `Remote audit ${dateLabel(data.audited_at)} · ${measured}/20 independently measured · ${running} running · ${invalid} infrastructure/integrity invalid · ${unavailable} upstream unavailable · ${20 - measured - running - invalid - unavailable} pending`;

    const table = document.getElementById('isolated-board');
    const head = make('thead');
    const heading = make('tr');
    ['Model · harness', 'Score / 50', 'Measured'].forEach(label => heading.append(make('th', '', label)));
    data.tasks.forEach(task => {
      const th = make('th', '', task.name);
      th.title = task.domain;
      heading.append(th);
    });
    head.append(heading);
    const body = make('tbody');
    data.models.forEach(model => {
      const row = make('tr');
      const modelCell = make('th');
      modelCell.scope = 'row';
      modelCell.append(make('div', 'model-name', model.name), make('div', 'model-harness', model.harness));
      const own = data.records.filter(record => record.model === model.id);
      row.append(modelCell, make('td', 'count-cell', score(data.scores?.[model.id])),
        make('td', 'count-cell', `${own.filter(record => record.state === 'measured').length}/10`));
      data.tasks.forEach(task => {
        const record = own.find(item => item.task === task.id);
        const td = make('td');
        let className = 'pending';
        let label = 'Pending';
        if (geminiUnavailable && model.id === 'gemini-4-neon' && record.state === 'not_started') label = 'Upstream unavailable';
        if (record.state === 'running') { className = 'running'; label = 'Running'; }
        else if (record.state === 'measured' && record.accepted === true) { className = 'pass'; label = speed(record.speedup); }
        else if (record.state === 'measured' && record.exact === false) {
          className = 'not_exact';
          label = numeric(record.speedup) ? `${speed(record.speedup)} · not exact` : 'Not exact';
        } else if (record.state === 'measured') {
          className = 'not_accepted';
          label = numeric(record.speedup) ? `${speed(record.speedup)} · below bar` : 'Not accepted';
        } else if (record.state !== 'not_started') { className = 'infrastructure'; label = 'Invalid run'; }
        const badge = make('span', `cell ${className}`, label);
        badge.title = record.state === 'measured'
          ? `Independent verifier: ${record.verifier_status}; accepted=${record.accepted}; exact=${record.exact}`
          : (geminiUnavailable && model.id === 'gemini-4-neon' && record.state === 'not_started'
            ? 'Gemini relay returned repeated HTTP 503; no formal trial or verifier result'
            : `Audit state: ${record.state}`);
        td.append(badge);
        row.append(td);
      });
      body.append(row);
    });
    table.replaceChildren(head, body);
  }

  async function main() {
    const url = new URL('./data/isolated_results.json', window.location.href);
    url.searchParams.set('v', String(Date.now()));
    const response = await fetch(url, { cache: 'no-store' });
    if (!response.ok) throw new Error(`Data request failed: ${response.status}`);
    render(await response.json());
  }
  main().catch(error => {
    document.getElementById('isolated-status').textContent =
      `Could not load isolated rerun snapshot: ${error.message}`;
    console.error(error);
  });
})();
