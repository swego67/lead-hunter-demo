import {SearchLaunch} from './SearchLaunch';
import {DraftPreparationDialog} from './DraftPreparationDialog';
import {ProfilePage} from './ProfilePage';
import {AppearancePage} from './AppearancePage';
import {applyAppearance,appearanceOf} from './appearance';
import { useEffect, useMemo, useRef, useState } from 'react';
import { useWorkspace } from './useWorkspace';
import { companyLink, defaults, due, initialFilters, persistFilters, selectCompanies, selectedCompany } from './types';
import type { Filters as FilterState } from './types';
import { Layout } from './Layout';
import { Filters } from './Filters';
import { CompanyResults } from './CompanyResults';
import { ImportDialog } from './ImportDialog';
import { Icon } from './Icon';
import { CompanyDialog } from './CompanyDialog';
import { clearComparison, initialPage, pageLabels } from './navigation';
import { JobsPage } from './JobsPage';
import { MessagesPage } from './MessagesPage';
import { SettingsPage } from './SettingsPage';
import { StudioOverview } from './StudioOverview';
import { PipelinePage, AnalyticsPage, HelpPage } from './SalesPages';
import { ParserPage } from './ParserPage';
import { PortfolioPage } from './PortfolioPage';
import {BulkCRMDialog} from './BulkCRMDialog';
import type {Company} from './types';

export function App(){
  const {data,error,loading,busy,refresh,mutate}=useWorkspace();
  const [filters,setFilters]=useState(initialFilters),[checked,setChecked]=useState<Set<number>>(()=>new Set());
  const [draftCompanies,setDraftCompanies]=useState<Company[]|null>(null);
  const [dialog,setDialog]=useState<'add'|'csv'|null>(null),[message,setMessage]=useState(''),[actionError,setActionError]=useState('');
  const [companyId,setCompanyId]=useState(selectedCompany),guard=useRef<()=>boolean>(()=>true),acceptedHash=useRef(location.hash),settingsGuard=useRef<()=>boolean>(()=>true);
  const appearanceNavigation=useRef<((proceed:()=>void)=>void)|null>(null);
  const bulkGuard=useRef<()=>boolean>(()=>true),[bulkCompanies,setBulkCompanies]=useState<Company[]|null>(null);
  function canLeave(){return guard.current()&&settingsGuard.current()&&bulkGuard.current();}
  const [routeRevision,setRouteRevision]=useState(0);
  const [page,setPage]=useState(initialPage);
  const settingsSection=new URLSearchParams(location.hash.slice(1)).get('section')==='appearance'?'appearance':'general';
  const researchHistory=new URLSearchParams(location.hash.slice(1)).get('history')==='1';
  useEffect(()=>{window.scrollTo({top:0,left:0,behavior:'instant'});},[page,settingsSection,researchHistory]);
  const [systemDark,setSystemDark]=useState(()=>matchMedia('(prefers-color-scheme: dark)').matches);
  useEffect(()=>{const media=matchMedia('(prefers-color-scheme: dark)'),change=()=>setSystemDark(media.matches);media.addEventListener('change',change);return()=>media.removeEventListener('change',change);},[]);
  const preferredTheme=data?.interface_mode==='system'?(systemDark?'dark':'light'):(data?.interface_mode??data?.preferences.theme??'light');

  useEffect(()=>{if(!companyId)document.title=`${pageLabels[page]} · Lead Hunter`;},[page,companyId]);
  function openCompany(id:number){if(!canLeave())return;history.pushState(null,'',companyLink(id));acceptedHash.current=location.hash;setCompanyId(id);}
  function closeCompany(){if(!canLeave())return;const query=new URLSearchParams(location.hash.slice(1));clearComparison(query);query.delete('company');query.delete('tab');query.delete('demo_template');history.replaceState(null,'',location.pathname+(query.size?'#'+query:''));acceptedHash.current=location.hash;setCompanyId(null);void refresh();}
  const rows=useMemo(()=>selectCompanies(data?.companies??[],filters),[data,filters]);
  const visible=useMemo(()=>new Set(rows.map(c=>c.id)),[rows]);
  const selected=new Set([...checked].filter(id=>visible.has(id)));
  const lastSelected=useRef<number|null>(null);
  const active=data?.companies.filter(c=>c.lifecycle==='active')??[];
  function change(next:FilterState){lastSelected.current=null;const ids=new Set(selectCompanies(data?.companies??[],next).map(c=>c.id));setFilters(next);setChecked(old=>new Set([...old].filter(id=>ids.has(id))));persistFilters(next);acceptedHash.current=location.hash;}
  function toggle(id:number,range=false){const anchor=lastSelected.current;lastSelected.current=id;setChecked(old=>{const next=new Set([...old].filter(id=>visible.has(id))),a=rows.findIndex(c=>c.id===anchor),b=rows.findIndex(c=>c.id===id);if(range&&a>=0&&b>=0){const add=!old.has(id);for(const c of rows.slice(Math.min(a,b),Math.max(a,b)+1)){if(add&&next.size<100)next.add(c.id);else if(!add)next.delete(c.id);}}else if(next.has(id))next.delete(id);else if(next.size<100)next.add(id);return next;});}
  useEffect(()=>{if(data&&!((page==='appearance'||page==='settings'&&settingsSection==='appearance')))applyAppearance(appearanceOf(data.appearance),preferredTheme);},[preferredTheme,data?.appearance,page,settingsSection]);
  useEffect(()=>{
    const adopt=()=>{setMessage('');setActionError('');lastSelected.current=null;setBulkCompanies(null);acceptedHash.current=location.hash;setCompanyId(selectedCompany());setRouteRevision(n=>n+1);setPage(initialPage());setFilters(initialFilters());setChecked(new Set());void refresh();};
    const read=()=>{if(!canLeave()){const requested=location.pathname+location.search+location.hash;if((page==='appearance'||page==='settings'&&settingsSection==='appearance')&&appearanceNavigation.current)appearanceNavigation.current(()=>{history.pushState(null,'',requested);adopt();});history.replaceState(null,'',location.pathname+acceptedHash.current);return;}adopt();};
    const follow=(event:MouseEvent)=>{
      if(event.defaultPrevented||event.button!==0||event.ctrlKey||event.metaKey||event.shiftKey||event.altKey)return;
      const link=event.target instanceof Element?event.target.closest<HTMLAnchorElement>('a[href]'):null;
      if(!link||link.hasAttribute('download')||link.target&&link.target!=='_self')return;
      const url=new URL(link.href);
      if(url.origin!==location.origin||url.pathname!=='/react/'||url.search)return;
      event.preventDefault();if(url.hash===location.hash)return;
      const proceed=()=>{history.pushState(null,'',url.pathname+url.hash);adopt();};
      if((page==='appearance'||page==='settings'&&settingsSection==='appearance')&&appearanceNavigation.current){appearanceNavigation.current(proceed);return;}
      if(canLeave())proceed();
    };
    const openRequested=(event:Event)=>{const {id,tab}=(event as CustomEvent).detail??{};if(Number.isSafeInteger(id)&&id>0){const query=new URLSearchParams(location.hash.slice(1));if(!query.has('page'))query.set('page',page);query.set('company',String(id));if(tab==='demo')query.set('tab','demo');history.pushState(null,'',location.pathname+'#'+query);acceptedHash.current=location.hash;setCompanyId(id);setRouteRevision(n=>n+1);}};
    window.addEventListener('hashchange',read);window.addEventListener('leadhunter:open-company',openRequested);document.addEventListener('click',follow);
    return()=>{window.removeEventListener('hashchange',read);window.removeEventListener('leadhunter:open-company',openRequested);document.removeEventListener('click',follow);};
  },[page,settingsSection]);
  useEffect(()=>{const keys=(e:KeyboardEvent)=>{const tag=(e.target as HTMLElement)?.tagName;if((e.key==='/' && !['INPUT','TEXTAREA','SELECT'].includes(tag)||(e.ctrlKey||e.metaKey)&&e.key.toLowerCase()==='f') && !dialog && !bulkCompanies && !companyId && page==='companies' && !document.body.classList.contains('mobile-nav-open')){e.preventDefault();document.getElementById('company-search')?.focus();}};document.addEventListener('keydown',keys);return()=>document.removeEventListener('keydown',keys);},[dialog,bulkCompanies,companyId,page]);
  async function run(path:string,payload:unknown,success:string){setActionError('');setMessage('');try{const result=await mutate(path,payload);setMessage(success);return result;}catch(e){setActionError(e instanceof Error?e.message:'Не удалось выполнить действие');throw e;}}
  async function move(action:string){try{await run('/api/companies/bulk',{ids:[...selected],action},'Записи перемещены. Их можно восстановить.');setChecked(new Set());}catch{/* Error is rendered below. */}}
  return <Layout count={active.length} version={data?.version??'Подключение…'} page={page}>
    <div hidden={page!=='companies'} className="react-page"><div className="page-heading"><h1>База компаний</h1><div className="heading-actions"><SearchLaunch visible={page==='companies'&&!companyId}/><button className="button secondary" disabled={busy||loading} onClick={()=>setDialog('add')}><Icon name="plus"/>Добавить компанию</button><button className="button secondary" disabled={busy||loading} onClick={()=>setDialog('csv')}>Импорт</button></div></div></div>
    {error?<section className="react-error" role="alert"><p>{error}</p>{data?<p>Показаны последние полученные данные.</p>:null}<button className="button secondary" onClick={()=>void refresh()}>Повторить загрузку</button></section>:null}
    {actionError?<p className="react-error" role="alert">{actionError}</p>:null}
    <p className="react-feedback" role="status" aria-live="polite">{message}</p>
    {loading?<div className="loading-page" role="status">Загружаем рабочее пространство…</div>:data?<>{page==='overview'?<div className="overview-content"><StudioOverview data={data} visible/><AnalyticsPage data={data} compact/></div>:null}<div hidden={page!=='companies'} className="react-page">
      <div className="stats-grid base-stats" aria-label="Обзор активной базы">{[
        ['Компаний в базе',active.length,`${active.filter(c=>!c.is_demo).length} своих · ${active.filter(c=>c.is_demo).length} учебных`],
        ['Есть канал связи',active.filter(c=>c.contact_methods?.some(x=>x.kind!=='website')).length,'Явно указан в карточке компании'],
        ['Требуют действия',active.filter(due).length,'Сегодня и просроченные даты'],
        ['Заинтересованы',active.filter(c=>c.status==='Заинтересован').length,'Следующий шаг — в истории карточки'],
      ].map(([label,value,note])=><article className="stat-card" key={label}><span className="stat-label">{label}</span><strong>{value}</strong><small>{note}</small></article>)}</div>
      <div className="workspace-note"><span><strong>Сначала факты, затем выводы.</strong> Не найденный сайт ещё не означает, что его нет. Учебные записи отмечены DEMO.</span></div>
      <section className="company-workspace" aria-label="Компании"><Filters data={data} value={filters} change={change}/>
        <div className="results-meta"><span>Показано {rows.length} из {data.companies.filter(c=>c.lifecycle===filters.lifecycle&&!c.is_demo).length}</span><button className="text-link" disabled={busy} onClick={()=>void refresh()}>Обновить</button></div>
        <div className={`bulk-actions ${selected.size?'has-selection':''}`}><label className="select-all"><input type="checkbox" checked={rows.length>0 && selected.size===Math.min(rows.length,100)} disabled={!rows.length||busy} onChange={()=>setChecked(selected.size===Math.min(rows.length,100)?new Set():new Set(rows.slice(0,100).map(c=>c.id)))}/>Выбрать показанные (до 100)</label><span role="status">Выбрано: {selected.size}</span>{filters.lifecycle==='active'?<button className="button primary"
          disabled={busy||!selected.size||selected.size>10}
          onClick={()=>setDraftCompanies(rows.filter(c=>selected.has(c.id)))}>Написать</button>:null}{(filters.lifecycle==='active'?[['archive','В архив'],['trash','В корзину']]:[['restore','Восстановить'],...(filters.lifecycle==='archive'?[['trash','В корзину']]:[])]).map(([action,label])=><button className="button secondary" key={action} disabled={busy||!selected.size} onClick={()=>void move(action)}>{label}</button>)}</div>
        {rows.length?<CompanyResults rows={rows} view={filters.view} selected={selected} toggle={toggle} open={openCompany} busy={busy} quickAction={(id,action)=>{if(action==='trash'&&!confirm('Переместить компанию в корзину? Её можно восстановить из базы.'))return;void run('/api/companies/bulk',{ids:[id],action},action==='archive'?'Компания перенесена в архив.':'Компания перенесена в корзину.').catch(()=>{});}}/>:<div className="empty-state"><h2>{data.companies.length?'По этим фильтрам ничего не найдено':'Здесь начинается исследование'}</h2><p>{data.companies.length?'Измените запрос или сбросьте выбранные условия.':'Добавьте компанию вручную или измените фильтры.'}</p>{data.companies.length?<button className="button secondary" onClick={()=>change({...defaults})}>Сбросить фильтры</button>:null}</div>}
      </section>
    </div><div hidden={page!=='research'||researchHistory} className="react-page"><ParserPage visible={page==='research'&&!researchHistory} mutate={mutate} refresh={refresh} guard={settingsGuard}/></div>{page==='research'&&researchHistory?<div className="react-page"><JobsPage jobs={data.jobs} companies={data.companies} busy={busy} mutate={mutate} routeRevision={routeRevision} rememberRoute={()=>{acceptedHash.current=location.hash;}}/></div>:null}<div hidden={page!=='messages'} className="react-page">{page==='messages'?<MessagesPage companies={data.companies} guard={settingsGuard} libraryVisible={!companyId} onSaved={()=>void refresh()}/>:null}</div>{page==='portfolio'||page==='demos'?<PortfolioPage companies={data.companies} templates={data.demo_templates}/>:null}{page==='settings'&&!companyId?<div className="react-page">{settingsSection==='general'?<SettingsPage data={data} workspaceBusy={busy} mutate={mutate} guard={settingsGuard}/>:<AppearancePage initial={appearanceOf(data.appearance)} preferred={preferredTheme} mutate={mutate} guard={settingsGuard} onRegisterNavigation={handler=>{appearanceNavigation.current=handler;}}/>}</div>:null}</>:null}
    {data&&page==='pipeline'?<div className="react-page"><PipelinePage data={data} busy={busy} mutate={mutate} refresh={refresh} onBulk={setBulkCompanies}/></div>:null}
    {data&&page==='analytics'?<div className="react-page"><AnalyticsPage data={data}/></div>:null}
    {data&&page==='appearance'?<div className="react-page"><AppearancePage initial={appearanceOf(data.appearance)} preferred={preferredTheme} mutate={mutate} guard={settingsGuard} onRegisterNavigation={handler=>{appearanceNavigation.current=handler;}}/></div>:null}
    {page==='profile'?<ProfilePage/>:null}
    {data&&page==='help'?<div className="react-page"><HelpPage/></div>:null}
    {dialog?<ImportDialog mode={dialog} onClose={()=>setDialog(null)} onSubmit={async payload=>{const result=await run('/api/import',payload,'Импорт завершён.');setMessage(`Импорт: ${String(result.new??0)} новых, ${String(result.existing??0)} повторных.`);}}/>:null}
    {draftCompanies?<DraftPreparationDialog companies={draftCompanies} initialService={data?.preferences.service} onSaved={()=>void refresh()} onClose={()=>setDraftCompanies(null)}/>:null}
    {bulkCompanies?<BulkCRMDialog companies={bulkCompanies} mutate={mutate} refresh={refresh} guard={bulkGuard} onClose={()=>{setBulkCompanies(null);setChecked(new Set());void refresh();}}/>:null}
    {companyId?<CompanyDialog key={`${companyId}:${routeRevision}`} id={companyId} statuses={data?.statuses??[]} templates={data?.demo_templates??[]} guard={guard} onClose={closeCompany} mutate={mutate} rememberRoute={()=>{acceptedHash.current=location.hash;}} workspaceBusy={busy} onLinksChanged={()=>void refresh()}/>:null}
  </Layout>;
}
