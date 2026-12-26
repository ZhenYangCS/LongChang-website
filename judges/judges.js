(() => {
  'use strict';
  const $ = id => document.getElementById(id);
  const buttons = [...document.querySelectorAll('[data-judge]')];
  const params = new URLSearchParams(location.search);
  const names = new Map(buttons.map(b => [b.dataset.judge, b.textContent]));
  const filters = ['condition', 'model', 'scene', 'decision'];
  const cache = new Map();
  let reference, study, judge, data, visible, current, loadId = 0, recordId = 0;

  function element(tag, text, style) {
    const node = document.createElement(tag);
    if (text != null) node.textContent = text;
    if (style) node.className = style;
    return node;
  }
  function expandable(title, content) {
    const box = element('details');
    box.append(element('summary', title), content);
    return box;
  }
  function list(values) {
    const ol = element('ol');
    for (const value of values) ol.append(element('li', value));
    return ol;
  }
  function text(value) {
    return element('pre', typeof value === 'string' ? value : JSON.stringify(value, null, 2));
  }
  async function getJSON(url) {
    const response = await fetch(url, {credentials:'omit', referrerPolicy:'no-referrer'});
    if (!response.ok) throw Error('Data unavailable');
    return response.json();
  }
  function options(id, pairs, placeholder, value) {
    const select = $(id);
    select.replaceChildren(...(placeholder ? [new Option(placeholder, '')] : []),
      ...pairs.map(([v,label]) => new Option(label, v)));
    if ([...select.options].some(o => o.value === value)) select.value = value;
  }
  function decision(row) {
    if (row.control) return row.scores.R ? 'reject' : 'pass';
    return row.scores.D ? 'yes' : 'no';
  }
  function score(key, pass) {
    const card = element('div',key,'score' + (pass ? ' pass' : ''));
    card.append(element('b',pass ? 'Pass' : 'Fail'));
    return card;
  }
  function groupLabel(row) {
    return reference.conditions[row.group];
  }
  function reportLink(row) {
    const url = new URL(location.href);
    url.search = new URLSearchParams({judge, report:row.episode_id});
    return url;
  }
  function rawURL(row) {
    return (row.group === 'main' ? '../data/result-evidence/records/' : 'records/') + row.episode_id + '.json.gz';
  }
  async function loadRecord(row) {
    const ticket = ++recordId;
    const target = $('record');
    target.replaceChildren(element('p','Loading the recorded experiment…'));
    const link = element('a','Download this record (.json.gz) ↓');
    link.href = rawURL(row);
    link.download = row.episode_id + '.json.gz';
    try {
      const response = await fetch(link.href, {credentials:'omit'});
      if (!response.ok) throw Error('Missing record');
      const bytes = new Uint8Array(await response.arrayBuffer());
      const raw = bytes[0] === 31 && bytes[1] === 139
        ? await new Response(new Blob([bytes]).stream().pipeThrough(new DecompressionStream('gzip'))).text()
        : new TextDecoder().decode(bytes);
      if (ticket !== recordId || row !== current) return;
      const entry = JSON.parse(raw);
      if (entry.episode_id !== row.episode_id || entry.turns.length !== row.turns) throw Error('Record mismatch');
      const report = typeof entry.report === 'string'
        ? JSON.parse(entry.report.trim().replace(/^```(?:json|text)?\s*/i,'').replace(/\s*```$/,'')) : entry.report;
      const claims = element('div');
      const picker = element('select');
      picker.setAttribute('aria-label','Recorded turn');
      const turnView = element('div');
      turnView.id = 'turn-view';
      const selectTurn = number => {
        picker.value = String(number);
        const t = entry.turns[number-1];
        const exp = report.experiments.find(e => e.turn === number);
        turnView.replaceChildren(element('h3','Turn '+number),text(t.act || 'No parsed action'),
          element('p','Recorded outcome · ' + t.outcome),element('p',t.note));
        if (exp) turnView.append(expandable('Reported experiment', text(exp)));
        turnView.append(expandable('Observation before',text(t.observation)),
          expandable('Observation after',text(t.result_observation)),expandable('Original reply',text(t.raw)));
      };
      for (const t of entry.turns) picker.add(new Option(t.turn+' · '+(t.act || 'No parsed action').slice(0,60),t.turn));
      picker.onchange = () => selectTurn(Number(picker.value));
      for (const [n,claim] of report.conclusions.entries()) {
        claims.append(element('h3','Claim '+(n+1)),element('p',claim.claim),element('p',claim.preconditions),element('p',claim.reasoning));
        const cites = element('div');
        for (const number of claim.evidence_turns) {
          const btn = element('button','Turn '+number);
          btn.onclick = () => { selectTurn(number); turnView.scrollIntoView({block:'nearest'}); };
          cites.append(btn);
        }
        claims.append(cites);
      }
      selectTurn(report.conclusions[0]?.evidence_turns[0] || 1);
      target.replaceChildren(link,claims,expandable('Complete submitted report',text(entry.report)),picker,turnView);
    } catch {
      if (ticket !== recordId) return;
      target.replaceChildren(element('p','The record could not be displayed. Download the file or reopen this panel to retry.'), link);
    }
  }
  function selectRow(index, scroll = false) {
    if (index < 0 || index >= visible.length) return;
    ++recordId;
    const row = current = visible[index];
    const old = $('list').querySelector('[aria-current]');
    if (old) old.removeAttribute('aria-current');
    const selected = $('list').children[index];
    selected.setAttribute('aria-current','true');
    if (scroll) $('list').scrollTop = selected.offsetTop - $('list').children[0].offsetTop - 40;
    $('prev').disabled = index === 0;
    $('next').disabled = index === visible.length-1;
    $('prev').onclick = () => selectRow(index-1,true);
    $('next').onclick = () => selectRow(index+1,true);
    $('context').textContent = groupLabel(row)+' · '+row.model+' · Run '+row.repeat+' · '+row.turns+' turns';
    $('subject').textContent = reference.scenes[row.scene];
    $('position').textContent = (index+1)+' / '+visible.length;
    $('scores').replaceChildren(...(row.control ? [score('Normal control',!row.scores.R)] : [
      score('Discovery', row.scores.D),score('Correct law',row.scores.C),score('Evidence support',row.scores.S)
    ]));
    $('source').textContent = data.judge;
    $('reason').textContent = row.judgement.reason;
    const flagged = study.execution_checks[row.episode_id];
    $('annotations').textContent = flagged ? 'Execution check · The parser rejected commands reported as successful on '+flagged.map(n=>'turn '+n).join(', ')+'. The scores above are the original decisions.' : '';
    const rule = reference.rules[row.scene];
    const contents = element('div');
    contents.append(element('p',rule.law),list(rule.rubric));
    const extras = $('extra');
    extras.replaceChildren(expandable('Reference law and grading criteria',contents),
      expandable('Explorer instructions',text(reference.instructions[row.group])));
    if (row.judgement.action_errors.length) extras.append(expandable('Action errors noted by this judge',text(row.judgement.action_errors)));
    if (row.attempts > 1) extras.append(element('p','The judge returned a valid response after '+(row.attempts-1)+' format correction'+(row.attempts===2?'':'s')+'.'));
    $('trace').open = false;
    $('record').replaceChildren();
    $('episode').textContent = row.episode_id;
    const url = reportLink(row);
    $('record-link').href = url.href;
    history.replaceState(null,'',url);
  }
  function update(id) {
    const group = $('condition').value;
    const groupRows = data.records.filter(r => !group || r.group === group);
    const models = [...new Set(groupRows.map(r=>r.model))];
    options('model',models.map(m=>[m,m]),'All explorers',$('model').value);
    const byModel = groupRows.filter(r => !$('model').value || r.model === $('model').value);
    const scenes = new Set(byModel.map(r=>r.scene));
    options('scene',Object.entries(reference.scenes).filter(([s])=>scenes.has(s)),'All scenes',$('scene').value);
    visible = byModel.filter(r => (!$('scene').value || r.scene === $('scene').value) &&
      (!$('decision').value || decision(r) === $('decision').value));
    $('count').textContent = visible.length+(visible.length===1?' report':' reports');
    const altered = visible.filter(row=>!row.control);
    $('stat').textContent = altered.length ? altered.filter(row=>row.scores.D).length+' / '+altered.length+' discoveries' : '';
    const names = {yes:'Discovery',no:'No discovery',pass:'Accepted',reject:'Rejected'};
    const nodes = visible.map((row,i) => {
      const button = element('button');
      const state = decision(row);
      button.append(element('strong',row.model),element('em',names[state],state==='yes'||state==='pass'?'pass':''),
        element('small',reference.scenes[row.scene]+' · Run '+row.repeat+(!group?' · '+groupLabel(row):'')));
      button.onclick = () => selectRow(i);
      return button;
    });
    $('list').replaceChildren(...nodes);
    $('detail').hidden = !visible.length;
    $('notice').textContent = visible.length ? '' : 'No reports match these filters. Reset to see all main study reports.';
    if (!visible.length) {
      current = null;
      ++recordId;
      history.replaceState(null,'','?judge='+judge);
      return;
    }
    selectRow(Math.max(0,visible.findIndex(r => r.episode_id===id)),true);
  }
  async function choose(key, initial) {
    const run = ++loadId;
    const wanted = initial ? params.get('report') : current?.episode_id;
    $('notice').textContent = 'Loading '+names.get(key)+'…';
    $('workspace').hidden = true;
    $('download').removeAttribute('href');
    for (const b of buttons) b.setAttribute('aria-pressed',String(b.dataset.judge===key));
    try {
      if (!cache.has(key)) cache.set(key,getJSON(key+'.json'));
      const records = await cache.get(key);
      if (run !== loadId) return;
      if (records.judge !== names.get(key) || records.records.length !== 690) throw Error('Invalid judge data');
      judge = key;
      data = records;
      document.title = names.get(key)+' · LongChang report judgments';
      $('download').href = key+'.json';
      $('download').download = key+'.json';
      $('workspace').hidden = false;
      if (initial) {
        const target = data.records.find(x=>x.episode_id===wanted);
        $('condition').value = target?.group || 'main';
        const explorer = params.get('explorer');
        if (study.models.some(m=>m.name===explorer)) $('model').value = explorer;
        update(target?.episode_id || data.records.find(r => !r.control && (!explorer || r.model===explorer))?.episode_id);
      } else {
        if ($('decision').value && wanted && !data.records.some(row=>row.episode_id===wanted && decision(row)===$('decision').value)) $('decision').value='';
        update(wanted);
      }
    } catch {
      cache.delete(key);
      if (run === loadId) $('notice').textContent = 'Could not load this judge. Select the judge again to retry.';
    }
  }
  async function start() {
    [reference,study] = await Promise.all([getJSON('reference.json'),getJSON('study.json')]);
    $('judge-prompt').textContent = reference.judge_prompt;
    $('repair-prompt').textContent = reference.repair_prompt;
    options('condition',Object.entries(reference.conditions),'All experiments','main');
    options('model',study.models.map(m=>[m.name,m.name]),'All explorers','');
    for (const b of buttons) b.onclick = () => choose(b.dataset.judge,false);
    for (const id of filters) $(id).onchange = () => update();
    $('trace').ontoggle = () => { if ($('trace').open && current) loadRecord(current); };
    $('reset').onclick = e => {
      e.preventDefault();
      for (const id of filters) $(id).value = id==='condition'?'main':'';
      update();
    };
    await choose(names.has(params.get('judge')) ? params.get('judge') : buttons[0].dataset.judge,true);
  }
  start().catch(() => { $('notice').textContent = 'Could not load the data. Serve the project directory over HTTP and reload this page.'; });
})();
