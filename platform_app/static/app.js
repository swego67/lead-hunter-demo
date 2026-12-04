'use strict';

const paths = {
  companies: ['Компании', 'grid'], research: ['Исследование', 'compass'], messages: ['Сообщения', 'message'],
  demos: ['Демо-сайты', 'window'], jobs: ['Задания', 'activity'], ai:['ИИ','sparkle'], settings: ['Настройки', 'settings']
};
const shapes = {
  grid: '<rect x="3" y="3" width="7" height="7" rx="1.5"/><rect x="14" y="3" width="7" height="7" rx="1.5"/><rect x="3" y="14" width="7" height="7" rx="1.5"/><rect x="14" y="14" width="7" height="7" rx="1.5"/>',
  compass: '<circle cx="12" cy="12" r="9"/><path d="m16 8-2.5 5.5L8 16l2.5-5.5Z"/>',
  message: '<path d="M21 11.5a8.5 8.5 0 0 1-8.5 8.5H4l-2 2V11.5a9.5 9.5 0 0 1 19 0Z"/><path d="M7 9h9M7 13h6"/>',
  window: '<rect x="3" y="4" width="18" height="16" rx="2"/><path d="M3 9h18M7 6.5h.01M10 6.5h.01"/>',
  activity: '<path d="M3 12h4l3-8 4 16 3-8h4"/>',
  settings: '<path d="M4 7h16M4 17h16"/><circle cx="9" cy="7" r="3"/><circle cx="15" cy="17" r="3"/>',
  arrow: '<path d="M5 12h14m-5-5 5 5-5 5"/>', search: '<circle cx="10.5" cy="10.5" r="6.5"/><path d="m16 16 4 4"/>',
  plus: '<path d="M12 5v14M5 12h14"/>', close: '<path d="m6 6 12 12M6 18 18 6"/>',
  upload: '<path d="M12 16V3m-5 5 5-5 5 5M4 15v5h16v-5"/>', download: '<path d="M12 3v13m-5-5 5 5 5-5M4 17v4h16v-4"/>',
  pin: '<path d="M19 10c0 5-7 11-7 11S5 15 5 10a7 7 0 0 1 14 0Z"/><circle cx="12" cy="10" r="2"/>',
  globe: '<circle cx="12" cy="12" r="9"/><ellipse cx="12" cy="12" rx="4" ry="9"/><path d="M3 12h18"/>',
  check: '<path d="m5 12 4 4L19 6"/>', list: '<path d="M8 6h13M8 12h13M8 18h13M3 6h.01M3 12h.01M3 18h.01"/>',
  shield: '<path d="M12 3 4 6v6c0 5 8 9 8 9s8-4 8-9V6Z"/><path d="m8 12 3 3 5-6"/>',
  clock: '<circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/>', copy: '<rect x="8" y="8" width="12" height="13" rx="2"/><path d="M16 8V3H3v13h5"/>',
  sparkle: '<path d="m12 3 2.5 6.5L21 12l-6.5 2.5L12 21l-2.5-6.5L3 12l6.5-2.5Z"/>',
  leaf: '<path d="M20 4C8 2 2 8 6 15s14 3 14-11ZM6 18 16 8"/>', info: '<circle cx="12" cy="12" r="9"/><path d="M12 11v6M12 7h.01"/>'
};
const icon = (name, cls = '') => `<svg class="icon ${cls}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${shapes[name] || shapes.info}</svg>`;
const esc = value => String(value ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;', '<':'&lt;', '>':'&gt;', '"':'&quot;', "'":'&#39;'}[c]));
const date = value => value ? new Intl.DateTimeFormat('ru', {dateStyle:'short', timeStyle:'short'}).format(new Date(value)) : '—';
const $ = selector => document.querySelector(selector);
const main = $('#main');
const state = {page:'companies', companies:[], jobs:[], preferences:{}, statuses:[], presence:{}, search:'', filter:'all', city:'', type:'', direction:'', view:'grid', lifecycle:'active', crmStatus:'', tag:'', reminder:'', sort:'new', checked:[], selected:null, tab:'info'};
let previousFocus = null, toastTimer, drawerRequest = 0;
const demoDrafts=new Map();
let demoPreviewRequest=0, demoPreviewTimer;
let pendingMediaDeletion=null;
const activeJob = job => ['queued','running','stopping'].includes(job.status);
const byteSize = value => value>=1048576?`${(value/1048576).toFixed(1)} МБ`:`${Math.ceil(value/1024)} КБ`;
function cancelControl(job) {
  return job && ['fixture-analysis','site-analysis'].includes(job.kind) && activeJob(job)?`<button class="button secondary" data-cancel-job="${job.id}" ${job.status==='stopping'?'disabled':''}>${job.status==='stopping'?'Останавливается…':'Остановить анализ'}</button>`:'';
}
function screenshotControls(c) {
  const s=c.screenshot_storage;
  return s?`<section class="media-storage"><h3>Снимки компании</h3><p>${s.count} PNG · ${byteSize(s.bytes)}</p><p class="caption">Удаление снимков сохраняет измерения, оценки и историю. Восстановить PNG можно новым анализом.</p><button class="button secondary" data-clean-media="company" ${!s.count || state.jobs.some(activeJob)?'disabled':''}>Удалить снимки компании</button></section>`:'';
}
function storagePanel() {
  const s=state.screenshot_storage;if(!s)return '';
  return `<section class="surface media-storage"><h2>Хранилище снимков</h2><p>${s.all.count} PNG · ${byteSize(s.all.bytes)}</p><p class="caption">Очистка выполняется вручную. Оценки и история проверок сохраняются. Во время анализа очистка недоступна.</p>${[['older','Старше 30 дней','Удалить снимки старше 30 дней'],['orphans','Неиспользуемые снимки','Удалить неиспользуемые снимки']].map(([key,label,action])=>`<div class="media-row"><div><strong>${label}</strong><p>${s[key].count} PNG · ${byteSize(s[key].bytes)}</p></div><button class="button secondary" data-clean-media="${key}" ${!s[key].count || state.jobs.some(activeJob)?'disabled':''}>${action}</button></div>`).join('')}<p class="caption">Неиспользуемые — PNG без ссылок из сохранённых измерений и заданий, включая остатки остановленных попыток. Очистка затрагивает только PNG установленного формата в каталоге анализатора этой версии.</p></section>`;
}

function labelControls(root = document) {
  // Keep option values, help text and existing textarea content out of field names.
  root.querySelectorAll('label').forEach(label => {
    const field = label.querySelector('input,select,textarea');
    if (!field || field.hasAttribute('aria-label')) return;
    const direct = [...label.childNodes].filter(node => node.nodeType === Node.TEXT_NODE).map(node => node.textContent).join(' ').trim();
    const name = direct || label.querySelector('.sr-only')?.textContent.trim();
    if (name) field.setAttribute('aria-label', name);
  });
}

async function api(path, payload) {
  const response = await fetch(path, payload === undefined ? {} : {method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify(payload)});
  const result = await response.json();
  if (!response.ok || result.ok === false) throw new Error(result.error || 'Не удалось выполнить действие');
  return result;
}
function toast(message) {
  $('#toast').textContent = message; $('#toast').hidden = false;
  clearTimeout(toastTimer); toastTimer = setTimeout(() => { $('#toast').hidden = true; }, 5500);
}
async function refresh(redraw = true) {
  const data = await api('/api/state');
  const changedJobs=JSON.stringify(state.jobs)!==JSON.stringify(data.jobs);
  Object.assign(state, data);
  document.documentElement.dataset.theme = state.preferences.theme || 'light';
  $('#connection-label').textContent = 'Локально';
  if (redraw) render();
  else if (state.page === 'jobs' && changedJobs) {
    const opened=[...main.querySelectorAll('.job-card:has(details[open])')].map(card=>card.dataset.job);
    const focused=document.activeElement?.dataset.cancelJob;
    main.innerHTML=jobsPage();
    opened.forEach(id=>main.querySelector(`[data-job="${id}"] details`)?.setAttribute('open',''));
    if(focused){const button=main.querySelector(`[data-cancel-job="${focused}"]`);(button&&!button.disabled?button:main.querySelector(`[data-job="${focused}"]`))?.focus();}
  }
}
function pageHeading(kicker, title, subtitle, action = '') {
  return `<div class="page-heading"><div><p class="eyebrow">${kicker}</p><h1>${title}</h1><p class="page-subtitle">${subtitle}</p></div>${action}</div>`;
}
function empty(title, description, action = '', glyph = 'compass') {
  return `<div class="empty-state"><div class="empty-orbit">${icon(glyph)}</div><h2>${title}</h2><p>${description}</p>${action}</div>`;
}
function demoBadge(company) { return company.is_demo ? '<span class="source-badge">DEMO</span>' : '<span class="source-badge own">СВОИ ДАННЫЕ</span>'; }
function presenceClass(company) {
  return ({OWN_SITE_VERIFIED:'green', SITE_CANDIDATE:'blue', SOCIAL_ONLY_OBSERVED:'violet', SERVICE_PAGE_OBSERVED:'amber', NOT_FOUND_IN_CHECKED_SOURCES:'rose', UNKNOWN:'neutral'})[company.presence] || 'neutral';
}
function statusBadge(company) { return `<span class="presence ${presenceClass(company)}"><i></i>${esc(company.presence_label)}</span>`; }
function render() {
  $('#navigation').innerHTML = Object.entries(paths).map(([key,[label,glyph]]) => `<button class="nav-item ${key === 'settings' ? 'mobile-settings' : ''} ${state.page === key ? 'active' : ''}" data-page="${key}" aria-label="${label}" title="${label}" ${state.page === key ? 'aria-current="page"' : ''}>${icon(glyph)}<span class="nav-text">${label}</span>${key === 'companies' ? `<span class="nav-count">${state.companies.filter(c=>c.lifecycle==='active').length}</span>` : ''}</button>`).join('');
  $('#breadcrumb-page').textContent = paths[state.page][0];
  document.title = `${paths[state.page][0]} — Lead Hunter`;
  main.innerHTML = ({companies:companiesPage, research:researchPage, messages:messagesPage, demos:demosPage, jobs:jobsPage, ai:aiPage, settings:settingsPage})[state.page]();
  labelControls(main);
  if (state.page === 'companies') renderResults();
}
function localToday() {
  const d=new Date(); return `${d.getFullYear()}-${String(d.getMonth()+1).padStart(2,'0')}-${String(d.getDate()).padStart(2,'0')}`;
}
function reminderActive(c) { return c.lifecycle==='active' && c.next_contact && !['Отказ','Завершено'].includes(c.status); }
function due(c) { return reminderActive(c) && c.next_contact<=localToday(); }
function crmBadges(c) {
  return `${c.opportunity?`<span class="offer-badge ${esc(c.opportunity.direction)}">${esc(c.opportunity.label)}</span>`:''}${c.lead_assessment?.state==='ready'?`<span class="lead-card-badge">Lead Score <strong>${c.lead_assessment.score}</strong> / 100</span>`:''}<span class="crm-tags">${c.tags.map(t=>`<span>${esc(t)}</span>`).join('')}</span>${reminderActive(c)?`<span class="reminder-badge ${due(c)?'due':''}">${icon('clock')} ${c.next_contact<localToday()?'Просрочено · ':c.next_contact===localToday()?'Сегодня · ':''}${esc(c.next_contact)}</span>`:''}`;
}
function opportunityPanel(c) {
  const o=c.opportunity; if(!o)return '';
  return `<section class="offer-panel"><p class="eyebrow">НАПРАВЛЕНИЕ ПРЕДЛОЖЕНИЯ${o.is_demo?' · DEMO':''}</p><h3>${esc(o.label)}</h3><strong>${esc(o.stage_label)}</strong><p>${esc(o.reason)}</p><details><summary>Чем отличаются оценки</summary><p>Website Score: качество измеренного сайта — выше лучше. Lead Score: основания проверить редизайн — выше больше измеренных признаков. Это не вероятность продажи.</p><p>Для нового сайта числовой балл не рассчитывается: сначала уточните, есть ли отдельный сайт и какие задачи он должен решать. Любой из трёх демо-шаблонов можно использовать для обоих направлений.</p></details></section>`;
}
function filtered() {
  return state.companies.filter(c => c.lifecycle===state.lifecycle && (state.filter === 'all' || (state.filter === 'demo') === c.is_demo)
    && (!state.type || c.presence === state.type) && (!state.city || c.city === state.city)
    && (!state.direction || c.opportunity?.direction === state.direction)
    && (!state.crmStatus || c.status===state.crmStatus) && (!state.tag || c.tags.includes(state.tag))
    && (!state.reminder || (state.reminder==='due'?due(c):state.reminder==='overdue'?reminderActive(c)&&c.next_contact<localToday():reminderActive(c)))
    && (!state.search || `${c.name} ${c.city} ${c.category} ${c.tags.join(' ')}`.toLocaleLowerCase().includes(state.search.toLocaleLowerCase())))
    .sort((a,b)=>state.sort==='lead'?(b.lead_assessment?.score ?? -1)-(a.lead_assessment?.score ?? -1)||b.id-a.id:state.sort==='name'?a.name.localeCompare(b.name,'ru'):state.sort==='date'?(a.next_contact||'9999').localeCompare(b.next_contact||'9999')||b.id-a.id:b.id-a.id);
}
function crmToolbar() {
  const select=(id,label,value,options)=>`<label>${label}<select id="${id}">${options.map(([k,v])=>`<option value="${esc(k)}" ${value===k?'selected':''}>${esc(v)}</option>`).join('')}</select></label>`;
  return `<div class="crm-folders" aria-label="Раздел базы">${[['active','В работе'],['archive','Архив'],['trash','Корзина']].map(([key,label])=>`<button class="button ${state.lifecycle===key?'primary':'secondary'}" data-lifecycle="${key}" aria-pressed="${state.lifecycle===key}">${label} <span>${state.companies.filter(c=>c.lifecycle===key).length}</span></button>`).join('')}</div><div class="crm-filters">
  ${select('crm-status','Фильтр статуса',state.crmStatus,[['','Все статусы'],...state.statuses.map(s=>[s,s])])}
  ${select('crm-tag','Тег',state.tag,[['','Все теги'],...[...new Set(state.companies.flatMap(c=>c.tags))].sort().map(t=>[t,t])])}
  ${select('crm-reminder','Следующее действие',state.reminder,[['','Все записи'],['due','Сегодня и просроченные'],['overdue','Только просроченные'],['planned','Все запланированные']])}
  ${select('crm-direction','Направление предложения',state.direction,[['','Все направления'],['new_site','Новый сайт · уточнить наличие'],['improve_site','Улучшение сайта'],['clarify','Направление не определено']])}
  ${select('crm-sort','Сортировка',state.sort,[['new','Сначала новые'],['name','По названию'],['date','По дате действия'],['lead','По Lead Score · редизайн']])}</div>
  <p class="caption">Архив и корзина сохраняют историю, тексты и демо. Восстановление возвращает запись в работу. Напоминания видны здесь; внешних уведомлений нет.</p>`;
}
function renderBulk() {
  const box=$('#bulk-actions'); if(!box)return;
  const visible=new Set(filtered().map(c=>c.id)); state.checked=state.checked.filter(id=>visible.has(id));
  box.innerHTML=`<label class="select-all"><input type="checkbox" id="select-all" ${visible.size&&state.checked.length===visible.size?'checked':''} ${!visible.size?'disabled':''}>Выбрать показанные (до 100)</label><span role="status">Выбрано: ${state.checked.length}</span>${(state.lifecycle==='active'?[['archive','В архив'],['trash','В корзину']]:[['restore','Восстановить'],...(state.lifecycle==='archive'?[['trash','В корзину']]:[])]).map(([k,v])=>`<button class="button secondary" data-bulk="${k}" ${!state.checked.length?'disabled':''}>${v}</button>`).join('')}`;
}
function companiesPage() {
  const active = state.companies.filter(c=>c.lifecycle==='active');
  const count = active.length, demos = active.filter(c => c.is_demo).length;
  const verified = active.filter(c => c.presence === 'OWN_SITE_VERIFIED').length;
  return pageHeading('Компании и возможности', 'База компаний', 'От первого исследования до предложения — с фактами на каждом шаге.', `<div class="heading-actions"><button class="button secondary" data-action="add-company">${icon('plus')} Добавить компанию</button><button class="button secondary" data-action="import">${icon('upload')} Импорт</button><button class="button primary" data-page="research">${icon('plus')} Исследовать</button></div>`)
    + `<div class="stats-grid" aria-label="Обзор активной базы">${[
      ['grid','Компаний в базе',count,`${count-demos} своих · ${demos} учебных`], ['globe','Сайт подтверждён',verified,'Подтверждение источника указано'],
      ['clock','Требуют действия',active.filter(due).length,'Сегодня и просроченные даты'], ['message','Заинтересованы',active.filter(c=>c.status==='Заинтересован').length,'Следующий шаг — в истории карточки']
    ].map(([glyph,label,value,note])=>`<article class="stat-card"><span class="stat-icon">${icon(glyph)}</span><span class="stat-label">${label}</span><strong>${value}</strong><small>${note}</small></article>`).join('')}</div>`
    + `<div class="workspace-note">${icon('info')}<span><strong>Сначала факты, затем выводы.</strong> «Сайт не найден» и «проверка не завершена» — разные состояния. Учебные записи всегда отмечены DEMO.</span><button class="text-link" data-action="load-demo">Открыть тестовый набор ${icon('arrow')}</button></div>`
    + `<section class="company-workspace">${crmToolbar()}<div class="workspace-toolbar"><div class="segmented" aria-label="Источник записей">${[['all','Все записи'],['own','Мои данные'],['demo','Тестовые']].map(([key,label])=>`<button data-filter="${key}" class="${state.filter===key?'active':''}" aria-pressed="${state.filter===key}">${label}</button>`).join('')}</div><div class="toolbar-right"><a class="icon-button" href="/export.csv" aria-label="Экспортировать компании в CSV" title="Экспорт всех активных компаний; фильтры не применяются">${icon('download')}</a><span class="toolbar-separator"></span><button class="icon-button ${state.view==='grid'?'selected':''}" data-view="grid" aria-label="Карточки" aria-pressed="${state.view==='grid'}">${icon('grid')}</button><button class="icon-button ${state.view==='list'?'selected':''}" data-view="list" aria-label="Таблица" aria-pressed="${state.view==='list'}">${icon('list')}</button></div></div>
    <div class="filter-toolbar"><label class="search-field">${icon('search')}<input id="company-search" value="${esc(state.search)}" placeholder="Название, город или категория" aria-label="Поиск по компаниям"><kbd>/</kbd></label><label class="select-field"><span class="sr-only">Состояние сайта</span><select id="presence-filter"><option value="">Все состояния сайта</option>${Object.entries(state.presence).map(([key,label])=>`<option value="${key}" ${state.type===key?'selected':''}>${esc(label)}</option>`).join('')}</select></label><label class="select-field"><span class="sr-only">Город</span><select id="city-filter"><option value="">Все города</option>${[...new Set(state.companies.map(c=>c.city))].sort().map(city=>`<option ${state.city===city?'selected':''}>${esc(city)}</option>`).join('')}</select></label></div>
    <div class="results-meta"><span id="results-count"></span><span>CSV: все записи в работе</span></div><div id="bulk-actions" class="bulk-actions"></div><div id="company-results"></div></section>`;
}
function renderResults() {
  const rows = filtered();
  renderBulk();
  $('#results-count').textContent = `Показано ${rows.length} из ${state.companies.filter(c=>c.lifecycle===state.lifecycle).length}`;
  if (!rows.length) {
    $('#company-results').innerHTML = state.companies.length ? empty('По этим фильтрам ничего не найдено', 'Измените запрос или сбросьте выбранные условия.', '<button class="button secondary" data-action="reset-filters">Сбросить фильтры</button>', 'search') : empty('Здесь начинается исследование', 'Добавьте собственные компании или откройте вымышленный набор, чтобы изучить интерфейс без запросов к внешним источникам.', '<div class="empty-actions"><button class="button primary" data-action="load-demo">Открыть тестовый набор</button><button class="button secondary" data-action="add-company">Добавить компанию</button></div>');
    return;
  }
  if (state.view === 'list') {
    $('#company-results').innerHTML = `<div class="table-scroll"><table><thead><tr><th>Выбор</th><th>Компания</th><th>Город</th><th>Присутствие в интернете</th><th>Обращение</th><th>Источник</th></tr></thead><tbody>${rows.map(c=>`<tr><td><input class="company-check" type="checkbox" data-select="${c.id}" aria-label="Выбрать ${esc(c.name)}" ${state.checked.includes(c.id)?'checked':''}></td><td><button class="table-company" data-company="${c.id}">${esc(c.name)}<small>${esc(c.category)}</small>${crmBadges(c)}</button></td><td>${esc(c.city)}</td><td>${statusBadge(c)}</td><td>${esc(c.status)}</td><td>${demoBadge(c)}</td></tr>`).join('')}</tbody></table></div>`;
  } else {
    $('#company-results').innerHTML = `<div class="company-grid">${rows.map((c)=>`<article class="company-tile"><input class="company-check" type="checkbox" data-select="${c.id}" aria-label="Выбрать ${esc(c.name)}" ${state.checked.includes(c.id)?'checked':''}><button class="company-card" data-company="${c.id}"><span class="card-top"><span class="company-avatar ${c.category.includes('Дизайн')?'lavender':'mint'}">${icon(c.category.includes('Дизайн')?'window':'leaf')}</span>${demoBadge(c)}<span class="card-arrow">${icon('arrow')}</span></span><span class="card-category">${esc(c.category || 'Категория не указана')}</span><strong class="card-name">${esc(c.name)}</strong><span class="card-location">${icon('pin')}${esc(c.city)}<span>·</span>${esc(c.country || 'Страна не указана')}</span>${statusBadge(c)}${crmBadges(c)}<span class="card-divider"></span><span class="card-next"><span>Следующий шаг</span><strong>${esc(c.next_action)}</strong></span><span class="card-bottom"><span class="contact-dot"></span>${esc(c.status)}<span>${c.analysis ? (c.analysis.scope==='external_url'?'Есть проверка URL':'Есть тест анализа') : 'Анализ не выполнялся'}</span></span></button></article>`).join('')}</div>`;
  }
}
function researchPage() {
  const live = state.researchSource === 'google';
  const google = live || state.researchSource === 'google-test';
  const ready = state.google?.live_enabled;
  const usage = state.google?.usage || {};
  const exhausted = live && (usage.day_remaining===0 || usage.month_remaining===0);
  const v = state.researchValues || {};
  return pageHeading('ОТ ПАРАМЕТРОВ К ПРОВЕРЯЕМОМУ РЕЗУЛЬТАТУ', 'Исследование компаний', 'Поиск Google Places для личного просмотра, тест адаптера и собственные данные для CRM.')
    + `<div class="research-grid"><section class="surface"><div class="section-title">${icon('compass')}<h2>Новый поиск</h2></div>
    <form id="research-form"><label>Источник<select name="source" id="research-source"><option value="demo" ${!google?'selected':''}>DEMO · набор для CRM</option><option value="google-test" ${google&&!live?'selected':''}>Google · тест адаптера без сети</option><option value="google" ${live?'selected':''}>Google Places · ${ready?'личный просмотр':'нужно подключение'}</option></select></label>
    <div class="notice amber-note">${live?'Результаты Google доступны для временного просмотра. Они не сохраняются в CRM и CSV. Отсутствие сайта в ответе не означает, что сайта нет.':google?'Ответы вымышлены и проверяют работу адаптера. Параметры формируют запрос, но не меняют тестовые организации. Карточки не сохраняются в CRM или CSV.':'Источник не обращается к картам. Все компании вымышлены и сохраняются в тестовую CRM.'}</div>
    <div class="form-row"><label>Страна<input name="country" value="${esc(v.country || '')}" placeholder="${google?'Например, Казахстан':'Все страны'}" ${google?'required':''} maxlength="160"></label><label>Город<input name="city" value="${esc(v.city || '')}" placeholder="Например, Алматы" ${google?'required':''} maxlength="160"></label></div>
    <label>Название или категория<input name="query" value="${esc(v.query || '')}" placeholder="Клининг, дизайн интерьера…" ${google?'required':''} maxlength="160"></label>
    <label>Лимит записей<input name="limit" type="number" value="${google?Math.min(Number(v.limit)||3,20):12}" min="1" max="${google?20:50}" required></label>
    ${google&&!live?`<label>Тестовый сценарий<select name="scenario">${Object.entries(state.google?.scenarios || {}).map(([key,label])=>`<option value="${esc(key)}" ${v.scenario===key?'selected':''}>${esc(label)}</option>`).join('')}</select></label><p class="caption">Локальный предел тестов: 20 запусков в день, 100 в месяц (UTC). Повторов и автоматической загрузки страниц нет.</p>`:''}
    ${live?`<div class="google-quota ${usage.warning?'quota-warning':''}"><strong>Лимиты Google в Lead Hunter</strong><p>Сегодня: ${usage.day_used || 0}/${usage.daily_limit || 30} · В этом месяце: ${usage.month_used || 0}/${usage.monthly_limit || 900}</p><p>Осталось за месяц: ${usage.month_remaining ?? 900}. Период UTC.</p>${exhausted?'<p>Локальный лимит исчерпан. Новые запросы остановлены.</p>':usage.warning?'<p>Вы приближаетесь к локальному лимиту. После исчерпания поиск остановится.</p>':''}</div><p class="caption">Бесплатный объём Google общий для платёжного аккаунта. Фактические расходы проверяются в Google Cloud; эти счётчики учитывают только данную базу Lead Hunter.</p>${ready?'<label class="google-confirm"><input name="confirm_external_request" type="checkbox" required>Разрешаю один внешний запрос Google</label>':'<p class="notice amber-note">Подключение не настроено: нужны серверный ключ и проверенные условия использования. Запросов к Google сейчас не будет.</p>'}`:''}<div class="form-summary"><span>Внешние запросы <strong>${live?'1 при запуске':'Не выполняются'}</strong></span><span>${live?'Оценка без бесплатного объёма':'Расход'} <strong>${live?'$0,035':'0 ₽'}</strong></span></div>
    <button class="button primary full" type="submit" ${live&&(!ready||exhausted)?'disabled':''}>${icon('search')} ${live?'Найти в Google Places':google?'Проверить адаптер Google':'Выполнить тестовый поиск'}</button></form></section>
    <div><section class="guide-panel"><p class="eyebrow">ПРОЗРАЧНЫЙ ПРОЦЕСС</p><h2>${google?'Поиск под<br>вашим контролем':'Откуда взялась<br>каждая карточка?'}</h2><p>${live?'Каждый запуск выполняет один запрос. Результаты показаны отдельно от вашей CRM; сохраняются только параметры и история выполнения.':google?'Подготовлены запрос Places, проверка полей ответа и понятные ошибки. В тестовом режиме Google не вызывается.':'У записи сохраняются источник, дата и основание классификации. Повторный запуск различает новые и уже известные компании.'}</p><ol class="steps"><li><span>01</span><div><strong>Параметры</strong><small>Страна, город, категория и лимит</small></div></li><li><span>02</span><div><strong>${google?'Ответ и ошибки':'Проверка сведений'}</strong><small>${google?'Успех, пустая выдача, доступ, квота, тайм-аут':'Разные состояния сайта без догадок'}</small></div></li><li><span>03</span><div><strong>${google?'История запуска':'Сохранённый результат'}</strong><small>${google?'Параметры и счётчики; без карточек провайдера':'SQLite, история задания и экспорт'}</small></div></li></ol></section><button class="import-callout" data-action="import">${icon('upload')}<span><strong>Уже есть свои данные?</strong><small>Импортируйте CSV или добавьте запись вручную</small></span>${icon('arrow')}</button></div></div>${google?googleResults():''}`;
}
function googleResults() {
  const r = state.googlePreview;
  const live = state.researchSource === 'google';
  if (!r || r.source !== state.researchSource) return `<section class="surface google-results"><h2>${live?'Результаты Google Places':'Результаты теста'}</h2><p class="muted">${live?'Результаты появятся после вашего запроса. Поиск автоматически не запускается.':'Выберите сценарий и запустите проверку. Здесь появится ответ адаптера.'}</p></section>`;
  const title = r.search_status==='failed'?(live?'Поиск остановлен':'Тест завершился ошибкой'):r.search_status==='empty'?'По запросу ничего не найдено':live?'Результаты Google Places':'Ответ адаптера получен';
  const attribution = live?'<span class="google-attribution" translate="no">Google Maps</span>':'<span class="source-badge">DEMO · НЕ GOOGLE DATA</span>';
  return `<section class="surface google-results" aria-live="polite"><div class="section-title"><h2>${title}</h2>${attribution}</div>
    <p>${esc(r.error || (r.search_status==='empty'?'Сервис вернул корректный пустой ответ. Это не ошибка доступа.':live?`Найдено: ${r.results.length}. Результаты временные, в CRM не сохранены.`:`${r.results.length} тестовых карточки. Организации вымышлены; в базу не сохранены.`))}</p>
    <p class="caption">Задание #${r.job_id} · ${live?`Попыток внешнего запроса: ${r.request_attempts}. ${r.cost===0?'Расход: 0 ₽':'Фактический расход — в Google Cloud; оценка без бесплатного объёма: $0,035.'}`:`Внешних запросов: 0 · Расход: 0 ₽${r.quota?` · Тестов сегодня: ${r.quota.day_used}/${r.quota.daily_limit}`:''}`}</p>
    <div class="google-preview-grid">${r.results.map(c=>`<article class="google-preview-card">${live?'':'<span class="source-badge">ВЫМЫШЛЕННАЯ КОМПАНИЯ</span>'}<h3>${esc(c.name)}</h3><p>${esc(c.address || 'Адрес не указан')}</p><p class="caption">${esc(c.website_state)}</p>${c.website?`<p class="google-preview-url">${esc(c.website)}</p>`:''}${c.phone?`<p>${esc(c.phone)}</p>`:''}${live&&c.maps_url?`<a class="button secondary" href="${esc(c.maps_url)}" target="_blank" rel="noopener noreferrer">Открыть в Google Maps</a>`:''}${c.attributions.map(a=>`<p class="caption">${live&&a.url?`<a href="${esc(a.url)}" target="_blank" rel="noopener noreferrer">${esc(a.name)}</a>`:esc(a.name)}</p>`).join('')}</article>`).join('')}</div>
    <button class="button" data-page="jobs">Открыть историю заданий</button><button class="button" data-action="clear-google">Очистить результаты</button></section>`;
}
function messagesPage() {
  const rows = state.companies.filter(c=>c.has_draft && c.lifecycle==='active');
  return pageHeading('ТЕКСТ ПОД ВАШИМ КОНТРОЛЕМ', 'Черновики сообщений', 'Локальные редактируемые шаблоны. ИИ и отправка сообщений в этой сборке не подключены.')
    + (rows.length ? `<div class="document-grid">${rows.map(c=>`<button class="document-card" data-company="${c.id}" data-tab="message">${icon('message')}<strong>${esc(c.name)}</strong><span>${esc(c.city)} · ${esc(c.category)}</span><small>Открыть и отредактировать ${icon('arrow')}</small></button>`).join('')}</div>` : empty('Начните с проверенных фактов', 'Откройте карточку компании и создайте черновик во вкладке «Сообщение». Текст можно изменить, сохранить и скопировать.', '<button class="button primary" data-page="companies">Перейти к компаниям</button>', 'message'));
}
function templateCover(t) {
  return `<span class="template-cover cover-${t.id}"><span class="cover-nav">${esc(t.name)}<i>↗</i></span><span class="cover-layout"><span class="cover-copy"><small>${esc(t.eyebrow)}</small><strong>${esc(t.headline)}</strong><i>Познакомиться ближе ↗</i></span><img src="${esc(t.image_url)}" alt="" loading="lazy"></span><span class="cover-foot">СОБСТВЕННАЯ КОЛЛЕКЦИЯ <span>LEAD HUNTER</span></span></span>`;
}
function demosPage() {
  const rows=state.companies.filter(c=>c.has_demo && c.lifecycle==='active');
  return pageHeading('ДИЗАЙН, КОТОРЫЙ ПОМОГАЕТ ПОКАЗАТЬ ИДЕЮ', 'Демо-сайты', 'Выберите характер будущего сайта. Подготовьте содержание, сравните варианты и сохраните лучший.')
    + `<section class="template-collection"><div class="collection-heading"><div><p class="eyebrow">КОЛЛЕКЦИЯ 01 / ТРИ НАПРАВЛЕНИЯ</p><h2>Выберите настроение<br>будущего сайта.</h2></div><p>Три самостоятельных дизайна.<br>Локальный предпросмотр, без публикации.</p></div><div class="template-grid">${(state.demo_templates||[]).filter(t=>!t.family).map((t,i)=>`<article class="template-card">${templateCover(t)}<div class="template-card-body"><div class="template-title"><h3>${esc(t.name)}</h3><span>0${i+1}</span></div><p class="template-category">${esc(t.category)}</p><p>${esc(t.description)}</p><div class="form-actions"><button class="button primary" data-template="${t.id}">Посмотреть шаблон ${icon('arrow')}</button></div></div></article>`).join('')}</div></section>`
    + `<section class="saved-demos"><div class="section-title"><h2>Ваши проекты</h2><span class="count-label">${rows.length}</span></div>${rows.length?`<div class="document-grid">${rows.map(c=>`<button class="document-card demo-document" data-company="${c.id}" data-tab="demo">${icon('window')}<strong>${esc(c.name)}</strong><span>Локальный макет · ${esc(c.city)}</span><small>Открыть редактор и версии ${icon('arrow')}</small></button>`).join('')}</div>`:empty('Первый проект начинается с шаблона','Посмотрите дизайн выше и выберите компанию. Или откройте вкладку «Демо» в её карточке.','<button class="button secondary" data-page="companies">Выбрать компанию</button>','window')}</section>`;
}
function jobsPage() {
  const labels = {completed:'Завершено', partial:'Неполная проверка', running:'Выполняется', queued:'В очереди', failed:'Ошибка', interrupted:'Прервано', stopping:'Останавливается', cancelled:'Остановлено'};
  return pageHeading('НИ ОДНОГО СКРЫТОГО ШАГА', 'Задания и результаты', 'Здесь видно, что выполнялось, какие записи появились и почему процесс остановился.')
    + (state.jobs.length ? `<div class="job-list">${state.jobs.map(job=>`<article class="job-card" data-job="${job.id}" tabindex="-1"><span class="job-icon">${icon(job.kind==='fixture-analysis'?'activity':'compass')}</span><div class="job-main"><div><h2>${esc(job.title)}</h2><span class="job-status ${esc(job.status)}">${esc(labels[job.status] || job.status)}</span></div><p>${date(job.created_at)} <span>·</span> #${job.id}</p>${job.details.error?`<p class="error-text">${esc(job.details.error)}</p>`:''}<div class="job-metrics">${job.details.processed!==undefined?`<span><strong>${job.details.new || 0}</strong> новых</span><span><strong>${job.details.existing || 0}</strong> повторных</span><span><strong>${job.details.changed || 0}</strong> изменённых</span>`:''}<span>Внешняя сеть: <strong>${job.details.network_activity_unknown?'неизвестно · остановлено':job.details.external_network_requested || job.details.network_requested ? 'да' : 'нет'}</strong></span><span>Расход: <strong>${job.details.cost===0?'0 ₽':'Проверяется в Google Cloud'}</strong></span></div>${cancelControl(job)}<details><summary>Сведения о выполнении</summary><ul class="job-events">${(job.details.events || []).map(event=>`<li>${icon('check')}${esc(event)}</li>`).join('')}</ul><pre>${esc(JSON.stringify(job.details,null,2))}</pre></details></div></article>`).join('')}</div>` : empty('История пока пуста', 'Запустите тестовый поиск или импортируйте компании. Результат и счётчики появятся здесь.', '<button class="button primary" data-page="research">Начать исследование</button>', 'activity'));
}
function backupPanel() {
  return `<section class="surface backup-panel"><span class="backup-emblem">${icon('shield')}</span><div><h2>Резервная копия</h2><p>Компании, история, тексты, версии демо и снимки — в одном ZIP. До 64 МиБ и 510 снимков. Созданные копии остаются на этом компьютере в папке данных.</p><p class="caption">Восстановление создаёт отдельную папку и не заменяет текущую базу. Ключи, конфиги и подключения Codex в архив не входят.</p><button class="button primary" data-action="create-backup">${icon('download')} Создать резервную копию</button><div id="backup-result" role="status" aria-live="polite"></div><details class="restore-help"><summary>Как восстановить данные</summary><p>Из папки проекта выполните команду, указав скачанный ZIP и новую папку:</p><pre>.\\.venv\\Scripts\\python.exe restore_workspace.py "C:/путь/копия.zip" --destination "C:/путь/восстановлено"</pre><p>После проверки архив будет распакован. Команда выведет строку запуска восстановленного пространства.</p></details></div></section>`;
}
function settingsPage() {
  return pageHeading('НАСТРОЙТЕ ПОД СВОЙ ПОДХОД', 'Настройки пространства', 'Изменения сохраняются в собственной базе этой версии приложения.')
    + `<div class="settings-grid"><section class="surface"><h2>Профиль и оформление</h2><form id="settings-form"><label>Ваша услуга<input name="service" value="${esc(state.preferences.service)}" required maxlength="120"></label><label>Лимит новых расходов в месяц, ₽<input name="monthly_budget" type="number" min="0" max="3000" value="${state.preferences.monthly_budget}" required><small>Это плановый бюджет. При подключении Google расходы контролируются отдельными лимитами запросов и квотами Google Cloud.</small></label><label>Оформление<select name="theme"><option value="light" ${state.preferences.theme==='light'?'selected':''}>Светлый рабочий стол</option><option value="dark" ${state.preferences.theme==='dark'?'selected':''}>Тёмный рабочий стол</option></select></label><button class="button primary" type="submit">Сохранить настройки</button></form></section><section class="surface integration-state"><h2>Подключения</h2>${[['База данных','Локальная SQLite','ready'],['Поиск Google',state.google?.live_enabled?'Личный просмотр включён':'Отложен по плану разработки',state.google?.live_enabled?'ready':'pending'],['Анализатор','Собственные URL и локальный образец · Chromium','ready'],['ИИ-провайдер','Не подключён','pending'],['Публикация демо','Не подключена','pending'],['Переписки и аккаунты','Следующие этапы разработки','pending']].map(([label,value,status])=>`<div><span>${label}</span><strong class="${status}">${value}</strong></div>`).join('')}<p class="muted">Этот сервер предназначен для локальной разработки. Удалённый доступ и пользовательская авторизация ещё не реализованы.</p></section>${backupPanel()}${storagePanel()}</div>`;
}
function aiPage() {
  return pageHeading('ПОДГОТОВКА ИИ-СЦЕНАРИЕВ','ИИ-помощник','Будущий раздел подготовки предложений и содержания демо.')+empty('ИИ-провайдер ещё не подключён','Сейчас сообщения создаются локальным шаблоном. Выбор провайдера, состав передаваемых данных и лимиты расходов предстоит согласовать. Внешние ИИ-запросы отсюда не выполняются.','<button class="button secondary" data-page="messages">Открыть локальные черновики</button>','sparkle');
}

function setMobileMenu(open) {
  const sidebar=$('#sidebar'),mobile=matchMedia('(max-width:680px)').matches;
  open=Boolean(open&&mobile);document.body.classList.toggle('mobile-nav-open',open);
  $('#nav-backdrop').hidden=!open;$('#mobile-menu-toggle').setAttribute('aria-expanded',String(open));
  $('.app-shell').inert=open;
  if(open){sidebar.setAttribute('role','dialog');sidebar.setAttribute('aria-modal','true');$('#sidebar-close').focus();}
  else{sidebar.removeAttribute('role');sidebar.removeAttribute('aria-modal');}
}
function setSidebarPinned(pinned) {
  document.documentElement.classList.toggle('sidebar-pinned',pinned);
  $('#sidebar-pin').setAttribute('aria-pressed',String(pinned));$('#sidebar-pin').setAttribute('aria-label',pinned?'Открепить меню':'Закрепить меню');
  try{localStorage.setItem('leadhunter.sidebarPinned',String(pinned));}catch{}
}
$('#sidebar-pin').addEventListener('click',()=>setSidebarPinned(!document.documentElement.classList.contains('sidebar-pinned')));
$('#mobile-menu-toggle').addEventListener('click',()=>setMobileMenu(!document.body.classList.contains('mobile-nav-open')));
$('#sidebar-close').addEventListener('click',()=>{setMobileMenu(false);$('#mobile-menu-toggle').focus();});
$('#nav-backdrop').addEventListener('click',()=>{setMobileMenu(false);$('#mobile-menu-toggle').focus();});
matchMedia('(max-width:680px)').addEventListener('change',()=>setMobileMenu(false));
try{setSidebarPinned(localStorage.getItem('leadhunter.sidebarPinned')==='true');}catch{}
document.addEventListener('keydown',event=>{
  if(!document.body.classList.contains('mobile-nav-open'))return;
  if(event.key==='Escape'){event.preventDefault();setMobileMenu(false);$('#mobile-menu-toggle').focus();}
  if(event.key==='Tab'){
    const controls=[...$('#sidebar').querySelectorAll('button,a[href]')].filter(node=>node.getClientRects().length && !node.disabled);
    const first=controls[0],last=controls.at(-1);
    if(event.shiftKey&&document.activeElement===first){event.preventDefault();last.focus();}
    else if(!event.shiftKey&&document.activeElement===last){event.preventDefault();first.focus();}
  }
});

async function openCompany(id, tab = 'info', focus = true) {
  const request = ++drawerRequest;
  const data = await api(`/api/companies/${id}`);
  if (request !== drawerRequest) return;
  if (focus) previousFocus = document.activeElement;
  state.selected = data.company; state.tab = tab;
  renderDrawer();
  $('#drawer').hidden = false; $('#drawer-backdrop').hidden = false; document.body.classList.add('has-overlay');
  if (focus) $('#drawer [data-action="close-drawer"]').focus();
}
function closeDrawer() {
  drawerRequest++;demoPreviewRequest++;clearTimeout(demoPreviewTimer); $('#drawer').hidden = true; $('#drawer-backdrop').hidden = true; state.selected = null;
  document.body.classList.remove('has-overlay');
  const url=new URL(location.href);
  if(url.searchParams.has('company')){url.searchParams.delete('company');url.searchParams.delete('tab');history.replaceState(null,'',url.pathname+url.search+url.hash);}
  if (previousFocus?.isConnected) previousFocus.focus();
}
function renderDrawer() {
  const c = state.selected;
  $('#drawer').classList.toggle('demo-editor',state.tab==='demo');
  $('#drawer').classList.toggle('analysis-editor',state.tab==='analysis');
  const tabs = [['info','Сведения'],['analysis','Анализ'],['history','История'],['message','Сообщение'],['demo','Демо']];
  $('#drawer').innerHTML = `<div class="drawer-head"><div>${demoBadge(c)}<button class="icon-button" data-action="close-drawer" aria-label="Закрыть карточку">${icon('close')}</button></div><h2 id="drawer-title">${esc(c.name)}</h2><p>${esc(c.category || 'Без категории')} <span>·</span> ${esc(c.city)}</p></div><div class="drawer-tabs" role="tablist" aria-label="Раздел карточки">${tabs.map(([key,label])=>`<button id="tab-${key}" role="tab" aria-controls="drawer-panel" aria-selected="${state.tab===key}" tabindex="${state.tab===key?'0':'-1'}" class="${state.tab===key?'active':''}" data-drawer-tab="${key}">${label}</button>`).join('')}</div><div id="drawer-panel" class="drawer-body" role="tabpanel" aria-labelledby="tab-${state.tab}">${({info:infoTab,analysis:analysisTab,history:historyTab,message:messageTab,demo:demoTab})[state.tab](c)}</div>`;
  labelControls($('#drawer'));
  if(state.tab==='demo' && (!c.demo || demoDrafts.has(c.id))) queueMicrotask(()=>updateDemoPreview());
}
function infoTab(c) {
  return `${opportunityPanel(c)}<section class="crm-editor"><h3>Организация работы</h3>${crmBadges(c)}<form id="tags-form"><label>Теги через запятую<input name="tags" value="${esc(c.tags.join(', '))}" maxlength="318" placeholder="Например: приоритет, уточнить сайт"></label><p class="caption">До 10 тегов, до 30 символов каждый.</p><button class="button secondary" type="submit">Сохранить теги</button></form><div class="form-actions">${(c.lifecycle==='active'?[['archive','В архив'],['trash','В корзину']]:[['restore','Восстановить']]).map(([k,v])=>`<button class="button secondary" data-move="${k}">${v}</button>`).join('')}</div><p class="caption">${c.lifecycle==='active'?'Запись в работе':c.lifecycle==='archive'?'Запись в архиве':'Запись в корзине'}. Все данные сохраняются при перемещении.</p></section>${statusBadge(c)}<p class="evidence-reason">${esc(c.presence_reason)}</p><div class="next-action-box">${icon('compass')}<div><span>Следующий шаг</span><strong>${esc(c.next_action)}</strong><p>${esc(c.next_reason)}</p></div></div><h3>Сведения компании</h3><dl class="facts">${[['Город',`${c.city}${c.country?', '+c.country:''}`],['Адрес',c.address || 'Не указан'],['Телефон',c.phone || 'Не указан'],['Сайт / страница',c.website || 'Не указан'],['Добавлено',date(c.created_at)],['Статус работы',c.status]].map(([key,value])=>`<div><dt>${key}</dt><dd>${esc(value)}</dd></div>`).join('')}</dl><h3>Происхождение и проверка</h3><div class="evidence-box"><strong>${c.is_demo?'Вымышленные учебные сведения':'Ручной ввод / импорт'}</strong><p>${esc(c.source_note || 'Дополнительное описание источника не указано.')}</p>${c.checked_sources?`<p><strong>Проверено:</strong> ${esc(c.checked_sources)}</p>`:''}</div>${c.is_demo?'<p class="caption">Тестовая запись не является реальной организацией. Контактные действия не отправляют сообщения.</p>':''}`;
}
function verificationPanel(c) {
  const v=c.site_verification, active=v?.status==='confirmed', history=c.verification_history || [];
  const suggested=c.analysis?.final_url || c.analysis?.analyzed_url || c.website || '';
  return `<section class="site-verification"><div class="verification-heading">${icon('shield')}<div><h3>Связь сайта с компанией</h3><p>${active?'Подтверждена вручную':v?'Подтверждение отменено':'Требует проверки'}</p></div></div><p class="caption">Сопоставьте название и контакты на сайте с компанией или получите подтверждение её представителя. Разрешение на анализ само по себе не подтверждает эту связь.</p>
  ${active?`<div class="verification-current"><strong>Проверено пользователем · ${date(v.created_at)}</strong><p>${esc(v.url)}</p><p>${esc(v.evidence_note)}</p><button class="text-link" data-action="revoke-site">Отменить подтверждение</button></div>`:''}
  <details ${!active && c.analysis?.state==='completed'?'open':''}><summary>${active?'Обновить основание или URL':'Записать результат ручной проверки'}</summary><form id="verification-form"><input type="hidden" name="expected_revision" value="${v?.id || 0}"><label>Подтверждаемый URL<input name="url" type="url" value="${esc(v?.url || suggested)}" required maxlength="1500" placeholder="https://example.com/"></label>${c.analysis?.final_url?'<button type="button" class="text-link" data-action="verification-final-url">Использовать конечный URL анализа</button>':''}<label>Как установлена связь<select name="method" id="verification-method">${Object.entries(state.verification_methods || {}).map(([k,label])=>`<option value="${k}" ${v?.method===k?'selected':''}>${esc(label)}</option>`).join('')}</select></label><label>Основание подтверждения<textarea name="evidence_note" rows="3" required minlength="10" maxlength="2000" placeholder="Что именно совпало или кто подтвердил связь?">${esc(active?v.evidence_note:'')}</textarea></label><label>Источник подтверждения — ссылка<input name="source_url" type="url" maxlength="1500" ${v?.method==='official_source'?'required':''} value="${esc(v?.source_url || '')}" placeholder="Для официального источника обязательно"></label><label class="verification-confirm"><input name="confirm_reviewed" type="checkbox" required>Я проверил связь этого сайта с выбранной компанией</label><p class="caption">Подтверждение относится к этому точному URL. Если анализ перенаправит на другой адрес, проверьте его отдельно. Сервер не открывает ссылку при сохранении основания.</p><button class="button primary full" type="submit">Сохранить подтверждение</button></form></details>
  ${history.length?`<details class="verification-history"><summary>История подтверждений · ${history.length}</summary>${history.map(h=>`<article><strong>${h.status==='confirmed'?'Подтверждено вручную':'Отменено'} · ${date(h.created_at)}</strong><p>${esc(h.url)}</p><small>${esc(state.verification_methods?.[h.method] || h.method)}</small><p>${esc(h.evidence_note)}</p>${h.source_url?`<p>Источник: ${esc(h.source_url)}</p>`:''}</article>`).join('')}</details>`:''}</section>`;
}
function leadExplanation(lead) {
  if(lead.state!=='ready')return `<div class="lead-pending">${icon('info')}<p>${esc(lead.reasons.join(' '))}</p></div>`;
  const labels={HIGH:'Высокий приоритет проверки',MEDIUM:'Средний приоритет проверки',LOW:'Низкий приоритет проверки'};
  const status={RECOMMENDED:'Есть основания рассмотреть редизайн',REVIEW:'Нужен просмотр снимков',NOT_NEEDED:'Полный редизайн не обоснован'};
  return `<section class="lead-explanation"><p class="presence neutral">${esc(labels[lead.priority])}</p><h3>${esc(status[lead.redesign_status])}</h3><p class="caption">${esc(lead.explanation)} Измерения: ${date(lead.measured_at)}. Подтверждение #${lead.verification_id}.</p><details><summary>Как получена оценка ${lead.score} / 100</summary><div class="lead-checks">${lead.checks.map(check=>`<article class="${check.triggered?'triggered':''}"><div><strong>${esc(check.label)}</strong><p>${esc(check.evidence)}</p></div><span>${check.triggered?'+':''}${check.points}<small>из ${check.weight}</small></span></article>`).join('')}</div><p class="caption">Сумма признаков: ${lead.raw_points}. Ограничение для этого сочетания: ${lead.cap}. Итог: ${lead.score}. Высокий приоритет от 70, средний от 30. Версия формулы: ${esc(lead.ruleset)}; измерений: ${lead.measurement_version}.</p><ul class="issue-list">${lead.reasons.map(r=>`<li>${icon('info')}${esc(r)}</li>`).join('')}</ul></details></section>`;
}
function analysisTab(c) {
  const a = c.analysis;
  const demo = c.is_demo;
  const busy = state.jobs.some(j=>['fixture-analysis','site-analysis'].includes(j.kind) && activeJob(j));
  const history = c.analysis_history || [];
  const labels = {completed:'Измерено', partial:'Неполная проверка', failed:'Ошибка', cancelled:'Остановлено'};
  const yes = v=>v===true?'Да':v===false?'Нет':'—';
  const lead=c.lead_assessment || {score:null,reasons:['Lead Score не рассчитан: принадлежность сайта компании не подтверждена']};
  const info = demo?'Настоящий браузерный анализ встроенного учебного образца. Его оценки не относятся к сайту выбранной компании.':'Техническая проверка собственного или разрешённого сайта. Связь с компанией подтверждается отдельно, вручную. Google API не используется.';
  return `<div class="notice">${icon('info')}<span>${info}</span></div>
    ${opportunityPanel(c)}${!demo?verificationPanel(c):''}
    ${history[0]?.analysis.state==='failed' && a?.state!=='failed'?'<p class="notice amber-note">Последняя попытка завершилась ошибкой. Ниже сохранён предыдущий результат; причина новой ошибки — в истории проверок и заданиях.</p>':''}
    ${a?`<div class="score-grid"><div><span>Website Score${demo?' образца':''}</span><strong>${a.website_score ?? '—'}<small>/ 100</small></strong></div><div><span>Lead Score${demo?' образца':''}</span><strong>${(demo?a.lead_score:lead.score) ?? '—'}<small>/ 100</small></strong></div></div>
    <p class="caption">${date(a.measured_at)} · ${esc(a.label)}</p>${a.screenshots_removed?'<p class="caption">Часть снимков удалена или недоступна. Измерения и оценки сохранены.</p>':''}${a.state?`<p class="presence neutral">${esc(labels[a.state] || a.state)}</p>`:''}${a.error?`<p class="notice amber-note">${esc(a.error)}</p>`:''}
    ${!demo?`<dl class="facts"><div><dt>Проверенный URL</dt><dd>${esc(a.analyzed_url)}</dd></div><div><dt>Конечный URL</dt><dd>${esc(a.final_url || 'Не получен')}</dd></div>${a.metrics?[['HTTPS',yes(a.metrics.https_enabled)],['Мобильные измерения',yes(a.mobile_measured)],['Адаптация',yes(a.metrics.responsive)],['HTTP-статус',a.metrics.status_code ?? '—'],['Измерено страниц',a.metrics.page_count ?? '—']].map(([k,v])=>`<div><dt>${esc(k)}</dt><dd>${esc(v)}</dd></div>`).join(''):''}</dl>`:''}
    ${!demo?leadExplanation(lead):''}<h3>Наблюдаемые признаки</h3><ul class="issue-list">${(a.problems || []).map(p=>`<li>${icon('info')}${esc(p)}</li>`).join('') || `<li>${a.website_score===null?'Полных измерений недостаточно для оценки.':'По выполненным измерениям проблемы не выявлены.'}</li>`}</ul>
    <div class="screenshot-grid">${Object.entries(a.screenshots || {}).map(([kind,file])=>`<a href="/screenshots/${encodeURIComponent(file)}" target="_blank" rel="noopener"><span>${kind==='mobile'?'Телефон':'Компьютер'}</span><img src="/screenshots/${encodeURIComponent(file)}" alt="Снимок ${demo?'учебного образца':'проверенного URL'}: ${esc(kind)}" loading="lazy"></a>`).join('')}</div>`:'<div class="mini-empty">Измерения пока не выполнялись. Оценка отсутствует, а не равна нулю.</div>'}${!a&&!demo?leadExplanation(lead):''}
    ${history.length?`<details class="analysis-history"><summary>История проверок · ${history.length}</summary><ul class="issue-list">${history.map(h=>`<li><div><strong>${esc(labels[h.analysis.state] || h.analysis.state)}</strong><p class="caption">${date(h.created_at)} · Задание #${h.job_id}</p>${h.analysis.error?`<p>${esc(h.analysis.error)}</p>`:''}<p class="caption">${esc(h.analysis.analyzed_url)} · Website Score: ${h.analysis.website_score ?? '—'}</p></div></li>`).join('')}</ul></details>`:''}
    ${screenshotControls(c)}${cancelControl(state.jobs.find(j=>activeJob(j)&&j.details.company_id===c.id))}
    ${busy?'<p class="notice" role="status">Анализ выполняется. Результат обновится автоматически; ход работы — в разделе «Задания».</p>':''}
    ${demo?`<button class="button primary full" data-action="analyze" ${busy?'disabled':''}>${icon('activity')} Прогнать локальный тест анализатора</button>`:`<form id="site-analysis-form"><label>URL для анализа<input name="url" type="url" value="${esc(c.site_verification?.status==='confirmed'?c.site_verification.url:a?.analyzed_url || c.website || '')}" placeholder="https://example.com" required maxlength="1500"></label><label class="site-confirm"><input name="confirm_authorized" type="checkbox" required>Это мой сайт или у меня есть разрешение на его проверку</label><p class="caption">Публичные HTTP/HTTPS, до 2 страниц, 40 запросов, 12 МБ сетевых данных. Проверка до 110 секунд; локальная сеть, формы и WebSocket недоступны. Ограниченные ресурсы могут дать неполный результат.</p><button class="button primary full" type="submit" ${busy?'disabled':''}>${icon('activity')} Проверить сайт</button></form>`}`;
}
function historyTab(c) {
  return `<form id="contact-form"><label>Статус работы<select name="status">${state.statuses.map(s=>`<option ${c.status===s?'selected':''}>${esc(s)}</option>`).join('')}</select></label><label>Комментарий<textarea name="note" rows="3" maxlength="4000" placeholder="Что важно сохранить об этой компании?"></textarea></label><label>Дата следующего действия<input type="date" name="next_contact" value="${esc(c.next_contact)}"></label><button class="button primary" type="submit">Сохранить в истории</button></form><p class="caption">Пустая дата снимает напоминание. Для статусов «Отказ» и «Завершено» оно не показывается; дата остаётся в истории.</p><h3>Все изменения <span class="count-label">${c.history.length}</span></h3>${c.history.length?`<div class="timeline">${c.history.map(h=>`<article><span class="timeline-dot"></span><strong>${esc(h.status)}</strong><time>${date(h.created_at)}</time>${h.note?`<p>${esc(h.note)}</p>`:''}${h.next_contact?`<small>Следующее действие: ${esc(h.next_contact)}</small>`:''}</article>`).join('')}</div>`:'<p class="muted">История пока пуста. Сохраните первое наблюдение.</p>'}`;
}
function messageTab(c) {
  return `<div class="notice">${icon('message')}<span><strong>Локальный шаблон, без ИИ.</strong> Текст опирается на состояние карточки. Сообщения никому не отправляются.</span></div>${c.draft?`<form id="draft-form"><label>Черновик<textarea aria-label="Черновик" name="body" id="draft-body" rows="11" maxlength="6000" required>${esc(c.draft.body)}</textarea></label><p class="caption">Проверьте все сведения перед использованием текста. Если черновик изменился в другом окне, скопируйте свой ввод и откройте карточку заново.</p><div class="form-actions"><button class="button primary" type="submit">Сохранить</button><button class="button secondary" type="button" data-action="copy-draft">${icon('copy')} Скопировать</button></div></form>`:`<div class="mini-empty">Создайте текст, затем отредактируйте его под свою задачу.</div><button class="button primary full" data-action="generate-draft">${icon('message')} Подготовить черновик</button>`}`;
}
function demoValues(c) {
  const suggested=/клин|уборк|сервис/i.test(c.category)?'care':/каф|коф|рестор/i.test(c.category)?'bistro':'atelier';
  const d=demoDrafts.get(c.id) || c.demo || {};
  return {base_version:d.base_version ?? c.demo?.version ?? 0,template:d.template || suggested,title:d.title ?? c.name,description:d.description || '',about:d.about || '',eyebrow:d.eyebrow || '',services:Array.isArray(d.services)?d.services.join('\n'):(d.services||''),phone:d.phone ?? c.phone ?? '',address:d.address ?? c.address ?? '',hours:d.hours || '',image_style:d.image_style || 'stock',photo_data:d.photo_data || '',logo_data:d.logo_data || '',photo_alt:d.photo_alt || '',photo_caption:d.photo_caption || '',photo_position:d.photo_position || 'center'};
}
function demoMediaFields(d) {
  return `<details class="demo-media-fields" ${d.photo_data||d.logo_data?'open':''}><summary>Свои фотографии и логотип</summary><p class="caption">JPEG, PNG или WebP до 5 МБ и 20 мегапикселей. Обработка локальная: уменьшаем размер и удаляем метаданные. SVG и анимация не поддерживаются.</p><label class="verification-confirm"><input type="checkbox" id="demo-image-rights">Я имею право использовать эти изображения в макете</label>${['photo','logo'].map(role=>`<div class="demo-upload"><input type="hidden" name="${role}_data" value="${esc(d[role+'_data'])}"><label>${role==='photo'?'Загрузить фото':'Загрузить логотип'}<input type="file" accept="image/jpeg,image/png,image/webp" data-upload-role="${role}"></label>${d[role+'_data']?`<img class="upload-thumb ${role}" src="${d[role+'_data']}" alt="${role==='photo'?'Загруженное фото':'Загруженный логотип'}"><button type="button" class="text-link" data-remove-image="${role}">${role==='photo'?'Убрать своё фото':'Убрать логотип'}</button>`:''}</div>`).join('')}<p id="demo-upload-status" role="status" class="caption"></p><label>Описание фото для доступности<input name="photo_alt" value="${esc(d.photo_alt)}" maxlength="200"></label><label>Подпись к собственному фото<input name="photo_caption" value="${esc(d.photo_caption)}" maxlength="200"></label><label>Кадрирование фото<select name="photo_position">${[['top','Верх'],['center','Центр'],['bottom','Низ']].map(([key,label])=>`<option value="${key}" ${d.photo_position===key?'selected':''}>${label}</option>`).join('')}</select></label><p class="caption">До сохранения фото находятся только в черновике вкладки. Каждая сохранённая версия содержит свои изображения. Удаление из редактора не меняет прошлые версии.</p></details>`;
}
async function uploadDemoImage(input) {
  const file=input.files[0],form=$('#demo-form'),id=state.selected?.id,role=input.dataset.uploadRole;
  if(!file||!form)return;
  const status=$('#demo-upload-status');
  if(!$('#demo-image-rights').checked){status.textContent='Сначала подтвердите право использовать изображение.';input.value='';return;}
  if(file.size>5000000 || !['image/jpeg','image/png','image/webp'].includes(file.type)){status.textContent='Выберите JPEG, PNG или WebP до 5 МБ.';input.value='';return;}
  const controls=[...form.querySelectorAll('[data-upload-role],button[type="submit"]')];controls.forEach(c=>c.disabled=true);status.textContent='Обрабатываем изображение локально…';
  try {
    const data=await new Promise((resolve,reject)=>{const reader=new FileReader();reader.onload=()=>resolve(reader.result);reader.onerror=()=>reject(new Error('Не удалось прочитать файл'));reader.readAsDataURL(file);});
    const result=await api('/api/demo-images/normalize',{role,data,confirm_rights:true});
    if(!form.isConnected||state.selected?.id!==id)return;
    form.elements[role+'_data'].value=result.data_url;
    if(role==='photo'){const option=form.elements.image_style.querySelector('[value="custom"]');option.disabled=false;form.elements.image_style.value='custom';}
    rememberDemoDraft();renderDrawer();$(`[data-upload-role="${role}"]`)?.focus();$('#demo-upload-status').textContent=`Готово: ${result.width} × ${result.height} · ${byteSize(result.bytes)}. Сохраните версию макета.`;
  } catch(error){if(status.isConnected)status.textContent=error.message;}
  finally{controls.forEach(c=>{if(c.isConnected)c.disabled=false;});if(input.isConnected)input.value='';}
}
function demoTab(c) {
  const d=demoValues(c), versions=c.demo_versions || [];
  const selected=(state.demo_templates||[]).find(t=>t.id===d.template);
  return `<div class="demo-studio"><section class="demo-fields"><div class="studio-heading"><span class="studio-number">01</span><div><h3>Содержание и стиль</h3><p>Ваши сведения. Ваш вариант.</p></div></div><form id="demo-form"><input type="hidden" name="base_version" value="${d.base_version}"><label>Шаблон сайта<select name="template" id="demo-template">${d.template==='classic'?'<option value="classic">Classic · прежний макет</option>':''}${(state.demo_templates||[]).map(t=>`<option value="${t.id}" ${d.template===t.id?'selected':''}>${esc(t.name)} · ${esc(t.category)}</option>`).join('')}</select></label><p id="template-description" class="caption">${esc(selected?.description || 'Сохранённый макет предыдущей версии приложения.')}</p>
    <label>Надпись над заголовком<input name="eyebrow" value="${esc(d.eyebrow)}" maxlength="80" placeholder="Короткая мысль о вашем подходе"></label><label>Заголовок страницы<input name="title" value="${esc(d.title)}" required maxlength="200"></label><label>Подтверждённое описание<textarea aria-label="Подтверждённое описание" name="description" rows="4" required maxlength="2000" placeholder="Расскажите о компании, используя проверенные сведения…">${esc(d.description)}</textarea></label><label>О компании<textarea name="about" rows="3" maxlength="2000" placeholder="Подход, история и другие подтверждённые сведения">${esc(d.about)}</textarea></label><label>Услуги — по одной на строку<textarea name="services" rows="3" maxlength="725" placeholder="До 6 услуг, до 120 символов каждая">${esc(d.services)}</textarea></label>
    <details class="demo-contact-fields"><summary>Контакты и фотография</summary><label>Телефон в демо<input name="phone" value="${esc(d.phone)}" maxlength="100"></label><label>Адрес в демо<input name="address" value="${esc(d.address)}" maxlength="300"></label><label>Часы работы<input name="hours" value="${esc(d.hours)}" maxlength="150"></label><label>Оформление изображения<select name="image_style"><option value="stock" ${d.image_style==='stock'?'selected':''}>Иллюстративное фото Unsplash</option><option value="custom" ${d.image_style==='custom'?'selected':''} ${!d.photo_data?'disabled':''}>Собственное фото</option><option value="none" ${d.image_style==='none'?'selected':''}>Декоративная композиция без фото</option></select></label><p class="caption">Фото показывает настроение, а не компанию. Контакты отображаются текстом; обращения и бронирования не отправляются.</p></details>
    ${demoMediaFields(d)}
    <button class="button primary full" type="submit">${icon('check')} ${c.demo?'Сохранить новую версию':'Создать локальный макет'}</button><p class="caption">Каждое сохранение — отдельная версия. Без сохранения изменения останутся только до перезагрузки вкладки.</p></form>
    <div class="studio-heading"><span class="studio-number">02</span><div><h3>История версий</h3><p>Предыдущий вариант всегда рядом.</p></div></div>${versions.length?`<div class="demo-version-list">${versions.map((v,i)=>`<article><div><strong>Версия ${v.version}${i===0?' · текущая':''}</strong><span>${esc((state.demo_templates||[]).find(t=>t.id===v.config.template)?.name || 'Classic')} · ${date(v.created_at)}</span>${v.restored_from?`<small>Восстановлена из версии ${v.restored_from}</small>`:''}</div><div><button class="text-link" data-version-open="${v.version}">Открыть</button>${i!==0?`<button class="text-link" data-version-restore="${v.version}">Вернуть</button>`:''}</div></article>`).join('')}</div>${versions.length>1?'<button class="button secondary full" data-action="compare-demos">Сравнить сохранённые версии</button>':''}`:'<p class="caption">Сохраните первый вариант — он появится здесь.</p>'}</section>
    <section class="demo-canvas"><div class="preview-tools"><div><span class="eyebrow">ВАШ БУДУЩИЙ САЙТ</span><strong>Предпросмотр</strong></div><button class="button secondary" data-action="preview-width" aria-pressed="false">Ширина телефона</button><button class="icon-button" data-action="refresh-demo-preview" aria-label="Обновить предпросмотр">${icon('activity')}</button>${c.demo?`<a class="text-link" href="/preview/${c.id}" target="_blank" rel="noopener">Сохранённый ↗</a>`:''}</div><div id="demo-preview-state" class="preview-state" role="status">${demoDrafts.has(c.id)?'Есть несохранённые изменения':c.demo?`Сохранена версия ${c.demo.version}`:'Предпросмотр без сохранения'}</div><div class="preview-wrap"><iframe title="Локальный демонстрационный макет" ${c.demo&&!demoDrafts.has(c.id)?`src="/preview/${c.id}?version=${c.demo.version}"`:''} sandbox></iframe></div><div class="preview-footnote">${icon('shield')} Только локально. Макет не опубликован; источник фото выбран в редакторе, данные проверяете вы.</div></section></div>`;
}
async function updateDemoPreview() {
  const form=$('#demo-form'); if(!form || state.tab!=='demo' || !state.selected)return;
  const id=state.selected.id, ticket=++demoPreviewRequest, values=Object.fromEntries(new FormData(form));
  if(!demoDrafts.has(id) && state.selected.demo) {
    $('.demo-canvas iframe').src=`/preview/${id}?version=${state.selected.demo.version}`;
    $('#demo-preview-state').textContent=`Сохранена версия ${state.selected.demo.version}`;
    return;
  }
  const status=$('#demo-preview-state');status.textContent='Обновляем предпросмотр…';
  try {
    const result=await api(`/api/companies/${id}/demo-preview`,values);
    if(ticket!==demoPreviewRequest || state.selected?.id!==id || state.tab!=='demo')return;
    $('.demo-canvas iframe').src=result.preview_url;
    status.textContent=demoDrafts.has(id)?'Есть несохранённые изменения':'Предпросмотр без сохранения';
  } catch(error) {if(ticket===demoPreviewRequest && status.isConnected)status.textContent=error.message;}
}
function rememberDemoDraft() {
  const form=$('#demo-form');if(!form || !state.selected)return;
  demoDrafts.set(state.selected.id,Object.fromEntries(new FormData(form)));
  clearTimeout(demoPreviewTimer);demoPreviewRequest++;
  $('#demo-preview-state').textContent='Есть несохранённые изменения';
  if($('#template-description'))$('#template-description').textContent=(state.demo_templates||[]).find(t=>t.id===form.elements.template.value)?.description || 'Прежний макет';
  demoPreviewTimer=setTimeout(updateDemoPreview,450);
}
function templateDialog(template) {
  const t=(state.demo_templates||[]).find(t=>t.id===template);if(!t)return;
  const rows=state.companies.filter(c=>c.lifecycle==='active');
  showDialog(`${esc(t.name)} — ${esc(t.category)}`,`<p class="caption">${esc(t.description)} Пример содержит вымышленные тексты и иллюстративное фото.</p><div class="template-modal-preview"><iframe src="${esc(t.preview_url)}" title="Пример шаблона ${esc(t.name)}" sandbox></iframe></div><div class="template-use"><label>Компания для демо<select id="template-company">${rows.map(c=>`<option value="${c.id}">${esc(c.name)}${c.is_demo?' · DEMO':''}</option>`).join('') || '<option>Сначала добавьте компанию</option>'}</select></label><button class="button primary" data-use-template="${t.id}" ${rows.length?'':'disabled'}>Открыть редактор ${icon('arrow')}</button></div>`);
  $('#dialog').classList.add('wide-modal');
}
function versionDialog(version) {
  const c=state.selected, v=c.demo_versions.find(v=>v.version===version);if(!v)return;
  showDialog(`Сохранённая версия ${version}`,`<p class="caption">${date(v.created_at)} · Сохранённый вариант; изменения редактора сюда не попадают.</p><div class="template-modal-preview"><iframe src="/preview/${c.id}?version=${version}" title="Демо версия ${version}" sandbox></iframe></div>`);
  $('#dialog').classList.add('wide-modal');
}
function compareDemos() {
  const c=state.selected, versions=c.demo_versions;
  const picker=(side,selected)=>`<label>Версия ${side}<select class="compare-picker" data-side="${side}">${versions.map(v=>`<option value="${v.version}" ${v.version===selected?'selected':''}>Версия ${v.version} · ${esc(v.config.template)}</option>`).join('')}</select></label>`;
  showDialog('Сравнение сохранённых версий',`<p class="caption">Оба варианта — сохранённые демо. Просмотр не меняет текущую версию. На телефоне варианты расположены друг под другом.</p><div class="demo-comparison">${[['A',versions[1].version],['B',versions[0].version]].map(([side,v])=>`<section>${picker(side,v)}<iframe id="compare-${side}" title="Сравнение: версия ${side}" src="/preview/${c.id}?version=${v}" sandbox></iframe></section>`).join('')}</div><div id="demo-diff"></div>`);
  $('#dialog').classList.add('wide-modal'); renderDemoDiff();
}
function renderDemoDiff() {
  const versions=state.selected.demo_versions;
  const get=side=>versions.find(v=>v.version===Number($(`.compare-picker[data-side="${side}"]`).value)).config;
  const a=get('A'),b=get('B'), names={template:'Шаблон',eyebrow:'Надпись',title:'Заголовок',description:'Описание',about:'О компании',services:'Услуги',phone:'Телефон',address:'Адрес',hours:'Часы работы',image_style:'Изображение',photo_fingerprint:'Собственное фото',logo_fingerprint:'Логотип',photo_alt:'Описание фото',photo_caption:'Подпись фото',photo_position:'Кадрирование'};
  const changes=Object.keys(names).filter(k=>JSON.stringify(a[k])!==JSON.stringify(b[k]));
  $('#demo-diff').innerHTML=`<h3>Различия · ${changes.length}</h3>${changes.length?`<dl class="demo-diff-list">${changes.map(k=>`<div><dt>${names[k]}</dt><dd><span>A</span>${esc(k.endsWith('_fingerprint')?(a[k]?'Загруженное изображение':'Без изображения'):Array.isArray(a[k])?a[k].join(', '):a[k] || 'Не указано')}</dd><dd><span>B</span>${esc(k.endsWith('_fingerprint')?(b[k]?'Загруженное изображение':'Без изображения'):Array.isArray(b[k])?b[k].join(', '):b[k] || 'Не указано')}</dd></div>`).join('')}</dl>`:'<p class="caption">Содержание вариантов одинаковое.</p>'}`;
}
async function restoreDemoVersion(version) {
  const c=state.selected;
  await api(`/api/companies/${c.id}/demo-restore`,{version,base_version:c.demo.version});
  demoPreviewRequest++;clearTimeout(demoPreviewTimer);
  demoDrafts.delete(c.id);await refresh();await openCompany(c.id,'demo',false);toast(`Версия ${version} восстановлена новым сохранением. История сохранена.`);
}
function showDialog(title, content) {
  $('#dialog').classList.remove('wide-modal');
  previousFocus = document.activeElement;
  $('#dialog-content').innerHTML = `<div class="dialog-heading"><h2 id="dialog-title">${title}</h2><button class="icon-button" data-action="close-dialog" aria-label="Закрыть">${icon('close')}</button></div>${content}`;
  labelControls($('#dialog'));
  $('#dialog').showModal();
}
function importDialog() {
  showDialog('Импорт своих компаний', `<p class="muted">До 200 строк за один импорт. Данные сохраняются как ручной импорт, без подтверждения принадлежности сайта.</p><form id="import-form"><label class="file-zone">${icon('upload')}<strong>Выберите CSV-файл</strong><small>UTF-8 · запятая, точка с запятой или табуляция</small><input type="file" id="csv-file" accept=".csv,text/csv"></label><label>Или вставьте CSV<textarea name="csv_text" id="csv-text" rows="7" required placeholder="name,city,country,category,website,phone,source_note"></textarea></label><p class="caption">Обязательные колонки: name и city. Остальные: country, category, website, phone, address, source_note, checked_sources. Используйте сведения, которые вам разрешено хранить.</p><div class="form-actions"><button class="button primary" type="submit">Импортировать</button><button class="button secondary" type="button" data-action="add-company">Добавить одну запись</button></div></form>`);
}
function addDialog() {
  if ($('#dialog').open) $('#dialog').close();
  showDialog('Добавить компанию', `<form id="company-form"><label>Название<input name="name" required maxlength="200"></label><div class="form-row"><label>Город<input name="city" required maxlength="120"></label><label>Страна<input name="country" maxlength="120"></label></div><label>Категория<input name="category" maxlength="160"></label><label>Сайт или страница<input name="website" placeholder="https://example.com"></label><label>Телефон<input name="phone" maxlength="100"></label><label>Откуда сведения<textarea name="source_note" rows="2" maxlength="1000" placeholder="Укажите источник и основание использования данных"></textarea></label><button class="button primary full" type="submit">Сохранить компанию</button></form>`);
}
async function submitForm(event) {
  const form = event.target;
  if (!form.matches('form')) return;
  event.preventDefault();
  const button = form.querySelector('[type="submit"]');
  button.disabled = true;
  const values = Object.fromEntries(new FormData(form));
  if(form.id==='demo-form') values.base_version=Number(values.base_version);
  try {
    if (form.id === 'research-form') {
      const result = await api('/api/search', {...values, limit:Number(values.limit), confirm_external_request:values.confirm_external_request==='on'});
      state.researchValues = values;
      await refresh(false);
      if (['google','google-test'].includes(values.source)) {
        state.googlePreview = result; state.researchSource = values.source; render();
        $('.google-results').scrollIntoView({block:'start', behavior:'smooth'});
        toast(result.error || (result.search_status==='empty'?'Корректный пустой ответ.':values.source==='google'?'Ответ Google получен. Компании не сохранены в CRM.':'Тест адаптера завершён. Компании не сохранены в базу.'));
      } else { navigate('companies'); toast(`Сохранено: ${result.new} новых, ${result.existing} повторных. Внешних запросов не было.`); }
    } else if (form.id === 'site-analysis-form') {
      const id = state.selected.id;
      await api(`/api/companies/${id}/analyze`, {scope:'external_url',url:values.url,confirm_authorized:values.confirm_authorized==='on'});
      await refresh(false); await openCompany(id,'analysis',false); toast('Проверка сайта запущена. Google API не используется.');
    } else if (['import-form','company-form'].includes(form.id)) {
      const result = await api('/api/import', form.id==='import-form'?values:{records:[values]});
      $('#dialog').close(); await refresh(); navigate('companies'); toast(`Импорт завершён: ${result.new} новых, ${result.existing} повторных.`);
    } else if (['verification-form','revoke-verification-form'].includes(form.id)) {
      const id=state.selected.id;
      await api(`/api/companies/${id}/verify-site`,{...values,action:form.id==='verification-form'?'confirm':'revoke',expected_revision:Number(values.expected_revision),confirm_reviewed:values.confirm_reviewed==='on'});
      if($('#dialog').open)$('#dialog').close();await refresh();await openCompany(id,'analysis',false);toast('Результат проверки связи сохранён');
    } else if (form.id === 'tags-form') {
      const id=state.selected.id; await api(`/api/companies/${id}/metadata`,{tags:values.tags.split(',').map(t=>t.trim()).filter(Boolean)}); await refresh(); await openCompany(id,'info',false); toast('Теги сохранены');
    } else if (form.id === 'settings-form') {
      await api('/api/preferences', {...values, monthly_budget:Number(values.monthly_budget)}); await refresh(); toast('Настройки сохранены');
    } else {
      const action = { 'contact-form':'contact', 'draft-form':'draft', 'demo-form':'demo' }[form.id];
      const id = state.selected.id, tab = state.tab;
      await api(`/api/companies/${id}/${action}`, action==='draft'?{...values,expected_revision:state.selected.draft?.revision??0}:values); if(action==='demo'){demoDrafts.delete(id);demoPreviewRequest++;clearTimeout(demoPreviewTimer);} await refresh(); await openCompany(id, tab, false); toast('Изменения сохранены');
    }
  } catch (error) { toast(error.message); }
  finally { if (button.isConnected) button.disabled = false; }
}
function navigate(page) {
  if (!paths[page]) page = 'companies';
  setMobileMenu(false);state.page = page; location.hash = page; render();
}
document.addEventListener('submit', submitForm);
document.addEventListener('click', async event => {
  const button = event.target.closest('button,a');
  if (!button) return;
  try {
    if(button.dataset.action==='create-backup'){
      button.disabled=true;const label=button.innerHTML;button.textContent='Создаём копию…';
      try {const result=await api('/api/backups',{confirm_backup:true});
        const box=$('#backup-result');
        if(box)box.innerHTML=`<p class="backup-success">${icon('check')} Копия готова · ${byteSize(result.bytes)} · снимков: ${result.images}</p><a class="button secondary" href="${esc(result.download_url)}" download>${icon('download')} Скачать ZIP</a><p class="caption">Сохраните ZIP отдельно от папки приложения. Каждая копия занимает место; старые архивы удаляются вручную.</p>`;
        toast('Резервная копия готова');
      } finally {if(button.isConnected){button.disabled=false;button.innerHTML=label;}}
      return;
    }
    if(button.dataset.cancelJob){
      button.disabled=true;
      try{await api(`/api/jobs/${button.dataset.cancelJob}/cancel`,{});await refresh(false);if(state.selected && state.tab==='analysis')await openCompany(state.selected.id,'analysis',false);toast('Остановка запрошена. Ожидается завершение процесса анализа.');}
      finally{if(button.isConnected)button.disabled=false;}return;
    }
    if(button.dataset.cleanMedia){
      const scope=button.dataset.cleanMedia;
      const stats=scope==='company'?state.selected.screenshot_storage:state.screenshot_storage[scope];
      pendingMediaDeletion={scope,companyId:scope==='company'?state.selected.id:null,token:stats.token};
      showDialog('Удалить сохранённые снимки?',`<p class="caption">${scope==='company'?'Все снимки выбранной компании, включая прошлые проверки':scope==='older'?'Снимки старше 30 дней во всём рабочем пространстве':'Неиспользуемые снимки во всём рабочем пространстве'}: ${stats.count} PNG, ${byteSize(stats.bytes)}. Удаление необратимо. Измерения, оценки, история и демо останутся.</p><div class="form-actions"><button class="button secondary" data-action="close-dialog">Оставить снимки</button><button class="button primary" data-action="confirm-media-delete">Удалить PNG</button></div>`);return;
    }
    if(button.dataset.action==='confirm-media-delete' && pendingMediaDeletion){
      const selection=pendingMediaDeletion;button.disabled=true;
      let result;
      try{result=await api(selection.companyId?`/api/companies/${selection.companyId}/screenshots/delete`:'/api/screenshots/delete',{scope:selection.scope,expected_token:selection.token,confirm_delete:true});}
      catch(error){$('#dialog').close();pendingMediaDeletion=null;await refresh();if(selection.companyId)await openCompany(selection.companyId,'analysis',false);throw error;}
      $('#dialog').close();pendingMediaDeletion=null;await refresh();
      if(selection.companyId)await openCompany(selection.companyId,'analysis',false);
      toast(`Удалено PNG: ${result.removed}.${result.failed?' Не удалось удалить часть файлов; они скрыты и доступны для повторной очистки.':''}`);return;
    }
    if(button.dataset.removeImage){const role=button.dataset.removeImage;const form=$('#demo-form');form.elements[role+'_data'].value='';if(role==='photo'&&form.elements.image_style.value==='custom')form.elements.image_style.value='stock';rememberDemoDraft();renderDrawer();return;}
    if(button.dataset.template)return templateDialog(button.dataset.template);
    if(button.dataset.useTemplate){const id=Number($('#template-company').value);$('#dialog').close();await openCompany(id,'demo');demoDrafts.set(id,{...demoValues(state.selected),template:button.dataset.useTemplate});renderDrawer();return;}
    if(button.dataset.versionOpen)return versionDialog(Number(button.dataset.versionOpen));
    if(button.dataset.versionRestore){const version=Number(button.dataset.versionRestore);if(demoDrafts.has(state.selected.id)){showDialog('Вернуться к сохранённому варианту?',`<p class="caption">Несохранённые изменения редактора будут заменены. Сохранённые версии останутся в истории.</p><button class="button primary" data-confirm-restore="${version}">Восстановить версию ${version}</button>`);return;}return await restoreDemoVersion(version);}
    if(button.dataset.confirmRestore){$('#dialog').close();return await restoreDemoVersion(Number(button.dataset.confirmRestore));}
    if (button.dataset.page) return navigate(button.dataset.page);
    if (button.dataset.company) return await openCompany(Number(button.dataset.company), button.dataset.tab || 'info');
    if (button.dataset.drawerTab) { state.tab=button.dataset.drawerTab; renderDrawer(); $(`#tab-${state.tab}`).focus(); return; }
    if (button.dataset.lifecycle) {state.lifecycle=button.dataset.lifecycle;state.checked=[];render();return;}
    if (button.dataset.bulk || button.dataset.move) {
      const ids=button.dataset.move?[state.selected.id]:state.checked.slice();
      button.disabled=true; await api('/api/companies/bulk',{ids,action:button.dataset.bulk || button.dataset.move});
      if(button.dataset.move)closeDrawer();state.checked=[];await refresh();toast('Записи перемещены. Их можно восстановить.');return;
    }
    if (button.dataset.filter) {state.checked=[]; state.filter=button.dataset.filter; render(); return; }
    if (button.dataset.view) { state.view=button.dataset.view; render(); return; }
    const action = button.dataset.action;
    if(action==='verification-final-url'){$('#verification-form').elements.url.value=state.selected.analysis.final_url;$('#verification-form').elements.url.focus();return;}
    if(action==='revoke-site'){const v=state.selected.site_verification;showDialog('Отменить подтверждение сайта',`<p class="caption">Измерения и история останутся. Lead Score станет недоступен до нового подтверждения.</p><form id="revoke-verification-form"><input type="hidden" name="expected_revision" value="${v.id}"><label>Причина отмены<textarea name="reason" rows="3" required maxlength="2000"></textarea></label><button class="button primary" type="submit">Подтвердить отмену</button></form>`);return;}
    if(action==='compare-demos')return compareDemos();
    if(action==='refresh-demo-preview')return await updateDemoPreview();
    if (action === 'close-drawer') return closeDrawer();
    if (action === 'close-dialog') return $('#dialog').close();
    if (action === 'clear-google') { state.googlePreview=null; render(); return; }
    if (action === 'import') return importDialog();
    if (action === 'add-company') return addDialog();
    if (action === 'reset-filters') { state.search='';state.type='';state.city='';state.filter='all';state.crmStatus='';state.tag='';state.reminder='';state.direction='';state.checked=[];render();return; }
    if (action === 'load-demo') {
      button.disabled = true;
      try { const r=await api('/api/search', {source:'demo',limit:12}); await refresh(false); state.filter='all'; navigate('companies'); toast(`Тестовый набор открыт: ${r.new} новых, ${r.existing} повторных. Все записи вымышлены.`); }
      finally { if(button.isConnected) button.disabled=false; }
    }
    if (action === 'generate-draft') { await api(`/api/companies/${state.selected.id}/draft`,{expected_revision:state.selected.draft?.revision??0}); await refresh(); await openCompany(state.selected.id,'message',false); }
    if (action === 'copy-draft') {
      try { await navigator.clipboard.writeText($('#draft-body').value); toast('Текст скопирован. Ничего не отправлено.'); }
      catch { $('#draft-body').select(); toast('Буфер обмена недоступен. Скопируйте выделенный текст вручную.'); }
    }
    if (action === 'analyze') { button.disabled=true; const id=state.selected.id;await api(`/api/companies/${id}/analyze`,{}); await refresh(false);await openCompany(id,'analysis',false); toast('Локальный браузерный тест запущен. Ход работы — в разделе «Задания».'); }
    if (action === 'preview-width') { const wrap=$('.preview-wrap'); wrap.classList.toggle('phone-width'); button.textContent=wrap.classList.contains('phone-width')?'Ширина компьютера':'Ширина телефона';button.setAttribute('aria-pressed',String(wrap.classList.contains('phone-width'))); }
  } catch (error) { if (button.isConnected) button.disabled=false; toast(error.message); }
});
document.addEventListener('input', event => { if(event.target.closest('#demo-form'))rememberDemoDraft(); if(event.target.id==='company-search') {state.search=event.target.value;state.checked=[];renderResults();} });
document.addEventListener('change', async event => {
  if(event.target.dataset.uploadRole){await uploadDemoImage(event.target);return;}
  if(event.target.id==='verification-method')$('#verification-form').elements.source_url.required=event.target.value==='official_source';
  if(event.target.closest('#demo-form'))rememberDemoDraft();
  if(event.target.matches('.compare-picker')){const side=event.target.dataset.side;$(`#compare-${side}`).src=`/preview/${state.selected.id}?version=${event.target.value}`;renderDemoDiff();}

  if (event.target.id==='research-source') { state.researchValues=Object.fromEntries(new FormData($('#research-form'))); state.researchSource=event.target.value; state.googlePreview=null; render(); $('#research-source').focus(); }
  const crmKey={'crm-status':'crmStatus','crm-tag':'tag','crm-reminder':'reminder','crm-sort':'sort','crm-direction':'direction'}[event.target.id];
  if(crmKey){state[crmKey]=event.target.value;state.checked=[];renderResults();}
  if(event.target.id==='select-all'){state.checked=event.target.checked?filtered().slice(0,100).map(c=>c.id):[];renderResults();$('#select-all').focus();}
  if(event.target.dataset.select){const id=Number(event.target.dataset.select);if(event.target.checked && state.checked.length>=100){event.target.checked=false;toast('За один раз можно выбрать до 100 компаний');return;} state.checked=event.target.checked?[...new Set([...state.checked,id])]:state.checked.filter(i=>i!==id);renderBulk();}
  if (event.target.id==='presence-filter') {state.type=event.target.value;state.checked=[];renderResults();}
  if (event.target.id==='city-filter') {state.city=event.target.value;state.checked=[];renderResults();}
  if (event.target.id==='csv-file') {
    const file=event.target.files[0];
    if(file) { if(file.size>900000) return toast('Файл слишком большой. Разделите его на части до 200 записей.'); $('#csv-text').value=await file.text(); }
  }
});
$('#drawer-backdrop').addEventListener('click',closeDrawer);
$('#dialog').addEventListener('close',()=>{ if(previousFocus?.isConnected) previousFocus.focus(); });
document.addEventListener('keydown',event=>{
  if(event.key==='Escape' && !$('#dialog').open && !$('#drawer').hidden) closeDrawer();
  if(event.key==='/' && !['INPUT','TEXTAREA','SELECT'].includes(document.activeElement.tagName) && $('#drawer').hidden && !$('#dialog').open) {event.preventDefault();$('#company-search')?.focus();}
  if(!$('#drawer').hidden && !$('#dialog').open) {
    if(event.target.matches('[role="tab"]') && ['ArrowLeft','ArrowRight','Home','End'].includes(event.key)) {
      const tabs=[...$('#drawer').querySelectorAll('[role="tab"]')], index=tabs.indexOf(event.target);
      const next=event.key==='Home'?0:event.key==='End'?tabs.length-1:(index+(event.key==='ArrowRight'?1:-1)+tabs.length)%tabs.length;
      event.preventDefault();tabs[next].click();return;
    }
    if(event.key==='Tab') {
      const items=[...$('#drawer').querySelectorAll('button:not([disabled]):not([tabindex="-1"]),input,select,textarea,a[href],iframe')].filter(e=>e.offsetParent!==null);
      if(event.shiftKey && document.activeElement===items[0]) {event.preventDefault();items.at(-1)?.focus();}
      else if(!event.shiftKey && document.activeElement===items.at(-1)) {event.preventDefault();items[0]?.focus();}
    }
  }
});
window.addEventListener('hashchange',()=>{const page=location.hash.slice(1);if(paths[page] && page!==state.page){state.page=page;render();}});
state.page = paths[location.hash.slice(1)] ? location.hash.slice(1) : 'companies';
refresh().then(async()=>{
  const query=new URLSearchParams(location.search);
  const id=query.get('company'),tab=query.get('tab')||'info';
  if(id && /^[1-9][0-9]{0,8}$/.test(id) && ['info','analysis','history','message','demo'].includes(tab)) {
    try {await openCompany(Number(id),tab);}catch(error){toast(error.message);}
  }
}).catch(error=>{
  $('#connection-label').textContent='Нет соединения';
  main.innerHTML=empty('Не удалось загрузить пространство',esc(error.message),'<button class="button primary" data-action="retry">Повторить</button>');
});
document.addEventListener('click',event=>{if(event.target.closest('[data-action="retry"]'))refresh().catch(error=>toast(error.message));});
setInterval(async()=>{
  if(!state.jobs.some(j=>activeJob(j)))return;
  try {
    const old=state.jobs.filter(j=>activeJob(j)).map(j=>j.id);
    await refresh(false);
    if(old.some(id=>state.jobs.some(j=>j.id===id&&!activeJob(j)))) {
      if(state.page!=='jobs')render();
      if(state.selected && state.tab==='analysis')await openCompany(state.selected.id,'analysis',false);
      const finished=state.jobs.filter(j=>old.includes(j.id) && !activeJob(j));
      const message=finished.some(j=>j.status==='cancelled')?'Анализ остановлен. Прежние измерения сохранены.':finished.some(j=>j.status==='failed')?'Проверка завершилась ошибкой. Причина сохранена в заданиях.':finished.some(j=>j.status==='partial')?'Проверка завершена не полностью. Посмотрите ограничения результата.':finished.some(j=>j.kind==='site-analysis')?'Проверка сайта завершена. Результат сохранён.':'Локальный тест анализатора завершён. Результат сохранён.';
      toast(message);
    }
  } catch { $('#connection-label').textContent='Нет соединения'; }
},1800);
