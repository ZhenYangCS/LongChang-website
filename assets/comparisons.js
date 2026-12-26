(() => {
  'use strict';
  const data = window.LONGCHANG;
  if (!data) return;
  const esc = value => String(value).replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
  const fields = [
    {key:'D', label:'Discovery'},
    {key:'C', label:'Correct law'},
    {key:'S', label:'Evidence support'},
    {key:'L', label:'Mean turns'}
  ];
  const groups = [
    {id:'goal', title:'Explicit research goal', variant:'Explicit research goal', labels:['Free','Goal given'], setup:'Search for at most one hidden law · 100 turns'},
    {id:'apparatus', title:'Apparatus construction', variant:'No apparatus', labels:['Enabled','Disabled'], setup:'Apparatus construction · 100 turns'},
    {id:'budget', title:'Turn budget', variant:'500 turns', labels:['100 turns','500 turns'], setup:'Turn budget · free exploration'}
  ];
  const byName = new Map(data.controlled.map(row => [row.name, row]));
  const conditionsFor = group => [byName.get('Free exploration'), byName.get(group.variant)];
  const target = document.querySelector('#controlled-comparisons');
  if (target) target.innerHTML = groups.map(group => {
    const conditions = conditionsFor(group);
    return `<article class="controlled-finding" data-comparison="${group.id}" data-primary-metric="D">
      <h4>${group.title}</h4>
      <div class="controlled-pair">${conditions.map((row, index) => `${index ? '<span class="controlled-arrow" aria-hidden="true">→</span>' : ''}<div><span class="controlled-condition">${group.labels[index]}</span><strong data-condition="${esc(row.name)}" data-metric="D">${row.D.toFixed(1)}<small>%</small></strong></div>`).join('')}</div>
      <p>Mean discovery rate</p>
    </article>`;
  }).join('');

  const tables = document.querySelector('#controlled-tables');
  if (tables) tables.innerHTML = groups.map(group => {
    const conditions = conditionsFor(group);
    return `<table class="controlled-table"><caption>${group.setup}</caption><thead><tr><th scope="col">Metric</th>${group.labels.map(label => `<th scope="col">${label}</th>`).join('')}</tr></thead><tbody>${fields.map(({key, label}) => `<tr><th scope="row">${label}</th>${conditions.map(row => `<td data-condition="${esc(row.name)}" data-metric="${key}">${row[key].toFixed(1)}${key === 'L' ? '' : '%'}</td>`).join('')}</tr>`).join('')}</tbody></table>`;
  }).join('');

})();
