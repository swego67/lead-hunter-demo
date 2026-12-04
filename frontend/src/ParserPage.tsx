import {serverMode} from './serverSession';
import {RemoteBrowserPanel} from './RemoteBrowserPanel';
import {MapRating} from './MapRating';
import {FilterPanel} from './FilterPanel';
import {validQuality} from './SourceQuality';
import type {SourceQuality} from './SourceQuality';
import {validSearch} from './workspaceSettings';
import type {SearchDefaults} from './workspaceSettings';
import {ResultMap} from './ResultMap';
import {ContactLinks,contactsOf,contactMatches,contactOptions,contactsFirst} from './ContactLinks';
import {useCallback,useEffect,useMemo,useRef,useState} from 'react';
import type {RefObject} from 'react';
import {record,request,RequestError} from './api';
import type {Mutation} from './navigation';
import {priorityOptions,PriorityScore,PriorityDetails,validProspect} from './PriorityScore';
import type {ProspectAssessment} from './PriorityScore';
import {historyLink,jobLink,messageOf} from './navigation';
import {companyLink,matchesWebsite,websiteFilterOptions} from './types';
import type {Company} from './types';

type City={id:string;name:string;lat:number;lon:number};
type Category={id:string;name:string;group:string};
type Params={source:'osm'|'demo'|'2gis'|'2gis-browser';server?:string;connection?:'direct'|'system';fallback?:boolean;cities:City[];categories:string[];radius:number;per_pair?:number;total_limit?:number;enrich_contacts?:boolean;browser_visible?:boolean;website_filter?:string;crosscheck_osm?:boolean;browser_radius?:boolean;site_check?:{run_id:string;candidate_id:string;website:string}};
type Server={id:string;name:string;endpoint:string;terms:string};
type Candidate={contact_crawl?:{status:string;outcome?:string;checked_at?:string;issues?:string[]};id:string;coordinates?:{lat:number;lon:number}|null;company:Pick<Company,'name'|'city'|'category'|'phone'|'website'|'presence'|'presence_label'|'parser_data'> & {address:string};prospect_assessment?:ProspectAssessment|null;is_demo:boolean;source_url:string;fetched_at:string;company_id:number|null};
type Run={contacts?:{total:number;processed:number;failed:number;running:number};quality?:SourceQuality;resume_revision?:number;id:string;job_id:number;status:string;parameters:Params;error:string;created_at:string;progress:{city:string;category:string;status:string;count:number;cached:boolean;from_previous_batch?:boolean;radius_excluded?:number;manual_verification?:boolean;error?:string;server?:string;attempts?:{server:string;status:string;error?:string}[]}[];candidates:Candidate[]};
type State={history_ids?:string[];defaults?:SearchDefaults;run:Run|null;active_id:string|null;history:{id:string;status:string;created_at:string;parameters:Params;candidate_count?:number}[];cities:City[];categories:Category[];servers:Server[];cached_pairs:number;usage:{day_used:number;daily_limit:number|null;month_used:number;monthly_limit:number|null};limits?:{cities:number;total:number;interval_seconds:number}};
const searchWebsiteOptions=[['first-site','Сайт не найден'],...websiteFilterOptions.filter(([key])=>key!=='site-missing')];
const active=(v:string)=>['queued','running','stopping'].includes(v);
const labels:Record<string,string>={queued:'В очереди',running:'Идёт поиск',waiting:'Ожидает интервал',stopping:'Останавливается',paused:'Очередь приостановлена',limited:'Набран заданный объём',completed:'Готово',partial:'Частично выполнен',failed:'Ошибка',cancelled:'Остановлен',interrupted:'Прерван',skipped:'Пропущено'};
const cityKey=(c:City)=>c.id==='custom'?`custom-${c.lat}-${c.lon}`:c.id;
const op=()=>crypto.randomUUID().replaceAll('-','');
function readState(v:Record<string,unknown>):State{
  const validRun=(r:unknown)=>record(r)&&typeof r.id==='string'&&typeof r.status==='string'&&(r.quality===undefined||validQuality(r.quality))&&record(r.parameters)&&Array.isArray(r.progress)&&r.progress.every(p=>record(p)&&['city','category','status'].every(k=>typeof p[k]==='string')&&typeof p.count==='number'&&(p.error===undefined||typeof p.error==='string'))&&Array.isArray(r.candidates)&&r.candidates.every(c=>{if(!record(c)||typeof c.id!=='string'||typeof c.is_demo!=='boolean'||!validProspect(c.prospect_assessment)||!record(c.company))return false;const company=c.company;return ['name','city','category','phone','address','website','presence_label'].every(k=>typeof company[k]==='string');});
  if(!Array.isArray(v.cities)||!Array.isArray(v.categories)||!Array.isArray(v.servers)||!v.servers.every(s=>record(s)&&['id','name','endpoint','terms'].every(k=>typeof s[k]==='string'))||!Array.isArray(v.history)||!record(v.usage)||v.run!==null&&!validRun(v.run))throw new Error('Результат поиска не прочитан. Перечитайте состояние перед повтором.');
  if(v.defaults!==undefined&&!validSearch(v.defaults))throw new Error('Параметры поиска не прочитаны.');
  return v as unknown as State;
}

function savedList<T>(key:string):T[]{try{const v=JSON.parse(localStorage.getItem(key)||'[]');return Array.isArray(v)?v.slice(0,100):[];}catch{return [];}}
export function ParserPage({visible,mutate,refresh,guard}:{visible:boolean;mutate:Mutation;refresh:()=>Promise<void>;guard:RefObject<()=>boolean>}){
  const [state,setState]=useState<State|null>(null),[viewId,setViewId]=useState(''),[source,setSource]=useState<'osm'|'demo'|'2gis'|'2gis-browser'>('2gis-browser');
  const [browserVisible,setBrowserVisible]=useState(true);
  const [crosscheckOsm,setCrosscheckOsm]=useState(false),[browserRadius,setBrowserRadius]=useState(false);
  const [formWebsiteFilter,setFormWebsiteFilter]=useState('first-site');
  const connection='direct';
  const [cities,setCities]=useState<string[]>(['krasnodar']),[categories,setCategories]=useState<string[]>([]),[radius,setRadius]=useState(1500);
  const [cityQuery,setCityQuery]=useState(''),[categoryQuery,setCategoryQuery]=useState(''),[extras,setExtras]=useState<City[]>(()=>savedList<City>('lh.custom.cities').filter(c=>c&&typeof c.name==='string'&&Number.isFinite(c.lat)&&Number.isFinite(c.lon))),[perPair,setPerPair]=useState(20),[totalLimit,setTotalLimit]=useState(1000),[page,setPage]=useState(0);
  const [extraCategories,setExtraCategories]=useState<Category[]>(()=>savedList<Category>('lh.custom.categories').filter(c=>c&&typeof c.id==='string'&&c.id.startsWith('custom:')&&typeof c.name==='string'));
  const [customCategory,setCustomCategory]=useState('');
  useEffect(()=>{try{localStorage.setItem('lh.custom.cities',JSON.stringify(extras));localStorage.setItem('lh.custom.categories',JSON.stringify(extraCategories));}catch{setNotice('Браузер не разрешил сохранить каталог. В этой сессии варианты доступны.');}},[extras,extraCategories]);
  function addCategory(){const name=customCategory.trim();if(!name||name.length>120)return;const id='custom:'+name;setExtraCategories(old=>old.some(c=>c.id===id)?old:[...old,{id,name,group:'Мои категории'}]);setCategories(old=>old.includes(id)?old:[...old,id]);setCustomCategory('');setCategoryQuery('');}
  const [custom,setCustom]=useState(false),[customName,setCustomName]=useState(''),[lat,setLat]=useState(''),[lon,setLon]=useState('');
  const [contactFilter,setContactFilter]=useState(''),[q,setQ]=useState(''),[cityFilter,setCityFilter]=useState(''),[categoryFilter,setCategoryFilter]=useState(''),[priorityFilter,setPriorityFilter]=useState(''),[websiteFilter,setWebsiteFilter]=useState(''),[savedFilter,setSavedFilter]=useState(''),[sort,setSort]=useState('lead'),[view,setView]=useState<'grid'|'list'|'map'>('grid');
  const [selected,setSelected]=useState<Set<string>>(new Set()),[error,setError]=useState(''),[notice,setNotice]=useState(''),[busy,setBusy]=useState(false),[uncertain,setUncertain]=useState<'start'|'import'|'control'|'batch'|null>(null);
  const activeRun=useRef<string|null>(null),defaultsRead=useRef(false),formTouched=useRef(false);
  const [pollError,setPollError]=useState('');
  function applyDefaults(p:SearchDefaults){setRadius(p.radius);setPerPair(p.per_pair);setTotalLimit(p.total_limit);}
  useEffect(()=>{if(state&&!defaultsRead.current){defaultsRead.current=true;if(state.defaults&&!formTouched.current)applyDefaults(state.defaults);}},[state]);
  const lock=useRef(false),anchor=useRef<string|null>(null),pendingStart=useRef<Record<string,unknown>|null>(null),pendingControl=useRef<{id:string;payload:Record<string,unknown>}|null>(null),pendingBatch=useRef<{id:string;payload:{operation_id:string}}|null>(null),pendingImport=useRef<Record<string,unknown>|null>(null),alive=useRef(false),errorNode=useRef<HTMLParagraphElement>(null),readSerial=useRef(0);
  const load=useCallback(async(id?:string)=>{const serial=++readSerial.current;const v=readState(await request('/api/parser'+(id?'?run_id='+id:'')));if(alive.current&&serial===readSerial.current){setState(v);activeRun.current=v.active_id;}return v;},[]);
  const updateSearchState=useCallback(()=>{const pending=load(viewId),serial=readSerial.current;return pending.then(()=>{if(alive.current&&serial===readSerial.current)setPollError('');}).catch(e=>{if(alive.current&&serial===readSerial.current)setPollError(messageOf(e));});},[load,viewId]);
  useEffect(()=>{alive.current=true;return()=>{alive.current=false;};},[]);
  useEffect(()=>{if(!visible)return;guard.current=()=>!lock.current&&(!uncertain||confirm('Исход операции поиска ещё не проверен. Покинуть раздел? Результаты можно будет найти в истории.'));return()=>{guard.current=()=>true;};},[visible,guard,uncertain]);
  useEffect(()=>{if(!visible)return;const prevent=(e:BeforeUnloadEvent)=>{if(lock.current||uncertain)e.preventDefault();};window.addEventListener('beforeunload',prevent);return()=>window.removeEventListener('beforeunload',prevent);},[visible,uncertain]);
  useEffect(()=>{if(!visible)return;let cancelled=false,timer:number|undefined;
    const poll=async(first=false)=>{if(cancelled)return;if(first||activeRun.current)await updateSearchState();if(!cancelled)timer=window.setTimeout(()=>void poll(),2500);};
    void poll(true);return()=>{cancelled=true;++readSerial.current;clearTimeout(timer);};
  },[visible,updateSearchState]);
  useEffect(()=>{setSelected(new Set());anchor.current=null;},[state?.run?.id]);
  useEffect(()=>{if(error)errorNode.current?.focus();},[error]);
  const run=state?.run;
  useEffect(()=>setWebsiteFilter(run?.parameters.website_filter==='site-missing'?'first-site':run?.parameters.website_filter==='site-builder'?'':run?.parameters.website_filter??''),[run?.id,run?.parameters.website_filter]);
  const cityOptions=useMemo(()=>{
    const all=[...(state?.cities??[]),...(state?.history.flatMap(h=>h.parameters.cities.filter(c=>c.id==='custom'))??[]),...extras];
    return [...new Map(all.map(c=>[`${c.lat}|${c.lon}`,{...c,id:cityKey(c)}])).values()];
  },[state?.cities,state?.history,extras]);
  const visibleCities=cityOptions.filter(c=>c.name.toLocaleLowerCase('ru').includes(cityQuery.trim().toLocaleLowerCase('ru')));
  const visibleCategories=[...(state?.categories??[]),...extraCategories,...(state?.history.flatMap(h=>h.parameters.categories.filter(c=>c.startsWith('custom:')).map(id=>({id,name:id.slice(7),group:'Мои категории'})))??[])].filter((c,i,all)=>all.findIndex(v=>v.id===c.id)===i).filter(c=>`${c.name} ${c.group}`.toLocaleLowerCase('ru').includes(categoryQuery.trim().toLocaleLowerCase('ru')));
  const processed=run?.progress.filter(p=>['completed','failed'].includes(p.status)).length??0;
  useEffect(()=>setPage(0),[q,contactFilter,cityFilter,priorityFilter,categoryFilter,websiteFilter,savedFilter,sort,run?.id]);
  function addCenter(){
    const latitude=Number(lat),longitude=Number(lon);
    if(!customName.trim()||!lat.trim()||!lon.trim()||!Number.isFinite(latitude)||!Number.isFinite(longitude)||Math.abs(latitude)>85||Math.abs(longitude)>180){setError('Укажите название и корректные координаты центра.');return;}
    const existing=cityOptions.find(c=>Math.abs(c.lat-latitude)<.000001&&Math.abs(c.lon-longitude)<.000001);
    const c={id:'custom',name:customName.trim(),lat:Number(latitude.toFixed(6)),lon:Number(longitude.toFixed(6))};
    if(!existing)setExtras(old=>[...old,c]);
    const id=existing?.id??cityKey(c);setCities(old=>old.includes(id)?old:[...old,id]);setLat('');setLon('');setCustomName('');setCustom(false);setCityQuery('');setError('');
  }
  async function continueRun(mode:'remaining'|'failed'='remaining',reconcile=false){
    if(!run&&!pendingControl.current)return;
    await action(async()=>{
      const control=reconcile?pendingControl.current:{id:run!.id,payload:{processed,revision:run!.resume_revision??0,mode}};
      if(!control)return;pendingControl.current=control;
      try{const result=await request(`/api/parser/${control.id}/continue`,control.payload);await load(control.id);setViewId(String(result.run_id));pendingControl.current=null;setUncertain(null);setNotice(result.replayed?'Операция уже учтена; текущее состояние перечитано.':control.payload.mode==='failed'?'Повторяются только неудачные пары. Успешные результаты и добавление в базу сохранены.':'Очередь продолжена. Завершённые и отказавшие пары не запрашиваются повторно.');}
      catch(e){if(!(e instanceof RequestError)||e.uncertain)setUncertain('control');else pendingControl.current=null;throw e;}
    });
  }
  async function nextBatch(reconcile=false){await action(async()=>{
    const control=reconcile?pendingBatch.current:run?{id:run.id,payload:{operation_id:op()}}:null;
    if(!control)return;pendingBatch.current=control;
    try{const result=await request(`/api/parser/${control.id}/next-batch`,control.payload);if(typeof result.run_id!=='string')throw new Error('ID партии не прочитан');await load(result.run_id);setViewId(result.run_id);pendingBatch.current=null;setUncertain(null);setNotice('Открыта следующая партия. Предыдущие результаты доступны в истории; завершённые направления не запрашиваются повторно.');}
    catch(e){if(!(e instanceof RequestError)||e.uncertain)setUncertain('batch');else pendingBatch.current=null;throw e;}
  });}
  function restoreParams(){if(!run)return;const p=run.parameters;setSource(p.source);setCrosscheckOsm(!!p.crosscheck_osm);setBrowserRadius(!!p.browser_radius);setBrowserVisible(p.browser_visible??false);setFormWebsiteFilter(p.website_filter==='site-missing'?'first-site':p.website_filter==='site-builder'?'':p.website_filter??'');setCities(p.cities.map(cityKey));setCategories(p.categories);setRadius(p.radius);setPerPair(p.per_pair??20);setTotalLimit(p.total_limit??1000);setCityQuery('');setCategoryQuery('');setNotice('Параметры перенесены в форму. Можно изменить область и объём и запустить поиск.');}
  async function repeatRun(){if(!run)return;await action(async()=>{
    if(run.parameters.site_check){const v=await request(`/api/parser/${run.id}/check-site`,{operation_id:op(),candidate_id:run.parameters.site_check.candidate_id,website:run.parameters.site_check.website});setViewId(String(v.run_id));await load(String(v.run_id));return;}
    const payload={...run.parameters,server:'vk',fallback:false,connection,cities:run.parameters.cities.map(c=>c.id==='custom'?{name:c.name,lat:c.lat,lon:c.lon}:c.id),operation_id:op(),confirm_external_request:true,enrich_contacts:run.parameters.source!=='demo'};
    pendingStart.current=payload;
    try{const result=await request('/api/parser/start',payload);setViewId(String(result.run_id));await load(String(result.run_id));pendingStart.current=null;setNotice('Создан новый поиск с прежними параметрами. Свежие успешные ответы берутся из кэша.');}
    catch(e){if(!(e instanceof RequestError)||e.uncertain)setUncertain('start');else pendingStart.current=null;throw e;}
  });}

  const crawling=!!run?.parameters.enrich_contacts&&active(run.status);
  const rows=useMemo(()=>{
    const needle=q.trim().toLocaleLowerCase('ru');
    const list=(run?.candidates??[]).filter(c=>(!needle||[c.company.name,c.company.address,c.company.phone,...contactsOf(c.company).map(x=>x.value??x.url)].join(' ').toLocaleLowerCase('ru').includes(needle))&&contactMatches(c.company,contactFilter)&&(!cityFilter||c.company.city===cityFilter)&&(!categoryFilter||c.company.category===categoryFilter)&&(!priorityFilter||c.prospect_assessment?.priority===priorityFilter)&&matchesWebsite({...c.company,is_demo:c.is_demo},websiteFilter)&&(!savedFilter||(savedFilter==='saved'?!!c.company_id:!c.company_id)));
    list.sort((a,b)=>sort==='quality'?(b.prospect_assessment?.quality_score??-1)-(a.prospect_assessment?.quality_score??-1)||a.company.name.localeCompare(b.company.name,'ru'):sort==='lead'?(b.prospect_assessment?.priority_rank??0)-(a.prospect_assessment?.priority_rank??0)||(b.prospect_assessment?.score??-1)-(a.prospect_assessment?.score??-1)||a.company.name.localeCompare(b.company.name,'ru'):sort==='rating'?(b.company.parser_data?.rating??-1)-(a.company.parser_data?.rating??-1):sort==='reviews'?(b.company.parser_data?.reviews_count??-1)-(a.company.parser_data?.reviews_count??-1):sort==='city'?a.company.city.localeCompare(b.company.city,'ru')||a.company.name.localeCompare(b.company.name,'ru'):a.company.name.localeCompare(b.company.name,'ru'));
    return contactsFirst(list,c=>c.company);
  },[run,q,contactFilter,cityFilter,priorityFilter,categoryFilter,websiteFilter,savedFilter,sort]);
  const chosen=rows.filter(c=>selected.has(c.id)&&!c.company_id);
  function select(id:string,range:boolean){const previous=anchor.current;anchor.current=id;setSelected(old=>{const next=new Set(old),a=rows.findIndex(c=>c.id===previous),b=rows.findIndex(c=>c.id===id);if(range&&a>=0){const add=!old.has(id);for(const c of rows.slice(Math.min(a,b),Math.max(a,b)+1))if(!c.company_id){if(add)next.add(c.id);else next.delete(c.id);}}else if(next.has(id))next.delete(id);else next.add(id);return next;});}
  async function action(fn:()=>Promise<void>){if(lock.current)return;lock.current=true;setBusy(true);setError('');setNotice('');try{await fn();}catch(e){if(alive.current)setError(messageOf(e));}finally{lock.current=false;if(alive.current)setBusy(false);}}
  async function start(){
    if(uncertain)return;
    await action(async()=>{
      if(!pendingStart.current)pendingStart.current={operation_id:op(),source,server:'vk',connection,fallback:false,website_filter:formWebsiteFilter,cities:cities.map(id=>{const c=cityOptions.find(c=>c.id===id);return c?.id.startsWith('custom-')?{name:c.name,lat:c.lat,lon:c.lon}:id;}),categories,radius,per_pair:perPair,total_limit:totalLimit,confirm_external_request:source!=='demo',enrich_contacts:source!=='demo',...(source==='2gis-browser'||source==='2gis'?{crosscheck_osm:crosscheckOsm}:{}),...(source==='2gis-browser'?{browser_radius:browserRadius}:{}),...(source==='2gis-browser'&&browserVisible?{browser_visible:true}:{})};
      const payload=pendingStart.current;
      try{setSort('lead');const result=await request('/api/parser/start',payload);if(typeof result.run_id!=='string')throw new Error('ID поиска не прочитан');setViewId(result.run_id);setCityFilter('');setCategoryFilter('');await load(result.run_id);pendingStart.current=null;setNotice('Поиск принят. Полученные записи появятся здесь, отдельно от базы.');void refresh();}
      catch(e){if(!(e instanceof RequestError)||e.uncertain){setUncertain('start');throw new Error('Исход запуска неизвестен. Проверьте операцию; повтор с тем же ID безопасен.');}pendingStart.current=null;throw e;}
    });
  }
  async function reconcileStart(){await action(async()=>{
    const result=await request('/api/parser/start',pendingStart.current);if(typeof result.run_id!=='string')throw new Error('ID запуска не прочитан');await load(result.run_id);setViewId(result.run_id);pendingStart.current=null;setUncertain(null);setNotice('Запуск проверен по тому же ID. Дублирующий поиск не создан.');
  });}
  async function addCandidate(c:Candidate,demo=false){
    if(lock.current||uncertain||!run||crawling)return;let target=c.company_id;
    if(!target)await action(async()=>{
      const payload={operation_id:op(),run_id:run.id,ids:[c.id]};pendingImport.current=payload;
      try{const result=await mutate('/api/parser/import',payload);await load(run.id);pendingImport.current=null;setNotice('Компания добавлена в общую базу.');if(Array.isArray(result.company_ids)&&result.company_ids.length===1&&Number.isSafeInteger(result.company_ids[0]))target=Number(result.company_ids[0]);}
      catch(e){if(!(e instanceof RequestError)||e.uncertain)setUncertain('import');throw e;}
    });
    if(demo&&target&&alive.current&&!pendingImport.current)window.dispatchEvent(new CustomEvent('leadhunter:open-company',{detail:{id:target,tab:'demo'}}));
  }
  async function save(replay=false){await action(async()=>{
    if(!replay)pendingImport.current={operation_id:op(),run_id:run?.id,ids:chosen.map(c=>c.id)};
    try{const result=await mutate('/api/parser/import',pendingImport.current);if(typeof result.new!=='number'||typeof result.existing!=='number')throw new Error('Результат добавления не прочитан');await load(run?.id);setSelected(new Set());setUncertain(null);pendingImport.current=null;setNotice(`В базу: ${result.new} новых, ${result.existing} уже сохранённых. Существующие карточки не переписаны.`);}
    catch(e){if(!(e instanceof RequestError)||e.uncertain){setUncertain('import');throw new Error('Исход добавления неизвестен. Проверьте по тому же ID — дубли не создаются.');}pendingImport.current=null;setUncertain(null);throw e;}
  });}
  const groups=[...new Set(visibleCategories.map(c=>c.group))];
  const currentPage=Math.min(page,Math.max(0,Math.ceil(rows.length/24)-1));
  const pageRows=rows.slice(currentPage*24,currentPage*24+24);
  const emptyResult=run?.candidates.length
    ?{title:'Нет записей по текущим фильтрам',detail:'Смените фильтр сайта, чтобы посмотреть все найденные компании.'}
    :run&&active(run.status)
      ?{title:'Ожидаем первые результаты',detail:'Поиск ещё выполняется. Полученные записи появятся здесь.'}
      :run&&run.status!=='completed'
        ?{title:'Поиск не завершён',detail:'Нет принятых результатов. По этому запуску нельзя судить, есть ли компании в выбранной области.'}
        :{title:'Источник не вернул записей',detail:'В выбранном радиусе и категориях записей не получено. Это не означает, что компаний в городе нет.'};
  return <section className="parser-workspace" aria-label="Поиск компаний"><RemoteBrowserPanel/><div className="page-heading"><h1>Исследование компаний</h1><a className="button secondary" href={historyLink()}>История поисков</a></div>
    {error?<p className="react-error" role="alert" tabIndex={-1} ref={errorNode}>{error}</p>:null}<p className="react-feedback" role="status">{notice}</p>
    {pollError?<div className="workspace-note amber-note" role="status"><div><strong>Не удалось обновить состояние поиска</strong><p>{pollError}</p><p>Последние результаты и ваш выбор сохранены на экране. Поиск мог продолжиться; новый запуск не выполняется.</p></div><button type="button" className="button secondary" disabled={busy} onClick={()=>void updateSearchState()}>Обновить состояние поиска</button></div>:null}
    {uncertain?<div className="workspace-note"><span>Есть операция с неизвестным исходом. Параметры сохранены до проверки.</span><button className="button secondary" disabled={busy} onClick={()=>void (uncertain==='start'?reconcileStart():uncertain==='control'?continueRun('remaining',true):uncertain==='batch'?nextBatch(true):save(true))}>Проверить операцию</button></div>:null}
    <div className="parser-layout parser-layout-compact"><div className="search-criteria-bar"><FilterPanel attention={visible&&!state?.active_id&&!state?.run} disabled={busy||!!state?.active_id||!!uncertain} title="Где искать клиентов" closeSignal={viewId+error} buttonLabel="Начать поиск компаний" count={cities.length+categories.length} footerAction={<button className="button primary" type="submit" form="parser-search-form" disabled={!state||!categories.length||!cities.length||busy||!!state?.active_id||!!uncertain}>Найти клиентов</button>}><aside className="surface parser-filters" aria-label="Фильтры нового поиска" onChangeCapture={()=>{formTouched.current=true;}}><h2>Где искать</h2>{state?.defaults?<button type="button" className="text-link" disabled={busy||!!state.active_id||!!uncertain} onClick={()=>{formTouched.current=true;void action(async()=>{const next=await load(viewId);if(next.defaults)applyDefaults(next.defaults);setNotice('Настройки поиска применены. Города и категории сохранены.');});}}>Применить настройки поиска</button>:null}<form id="parser-search-form" onSubmit={e=>{e.preventDefault();void start();}}><fieldset disabled={busy||!!state?.active_id||!!uncertain}>
      <label>Источник<select aria-label="Источник" value={source} onChange={e=>{setSource(e.target.value as 'osm'|'demo'|'2gis'|'2gis-browser');if(e.target.value==='demo')setFormWebsiteFilter('');else if(source==='demo')setFormWebsiteFilter('first-site');}}><option value="osm">OpenStreetMap</option><option value="2gis">2ГИС API</option><option value="2gis-browser">2ГИС · без ключа (рекомендуется)</option><option value="demo">Демо · офлайн</option></select></label>
      {source==='2gis-browser'||source==='2gis'?<label className="select-all"><input type="checkbox" checked={crosscheckOsm} onChange={e=>setCrosscheckOsm(e.target.checked)}/>Сверять с OpenStreetMap</label>:null}
      {source==='2gis-browser'?<label className="select-all"><input type="checkbox" checked={browserVisible} onChange={e=>{setBrowserVisible(e.target.checked);}}/>{serverMode()?'Ручная проверка появится на этой странице':'Показывать браузер для ручной CAPTCHA'}</label>:null}
      <label>Состояние сайта<select aria-label="Состояние сайта" value={formWebsiteFilter} onChange={e=>setFormWebsiteFilter(e.target.value)}>
        {searchWebsiteOptions.map(([value,label])=><option key={value} value={value}>{label}</option>)}
      </select></label>
      <div className="parser-section"><div className="parser-run-heading"><span className="stat-label">Населённые пункты · выбрано {cities.length}</span><button type="button" className="text-link" onClick={()=>setCities([])}>Снять выбор городов</button></div>
        <label>Найти город в каталоге<input aria-label="Найти город в каталоге" value={cityQuery} onChange={e=>setCityQuery(e.target.value)} placeholder="Начните вводить название"/></label>
        <div className="parser-chips parser-city-options">{visibleCities.map(c=><label key={c.id} className={cities.includes(c.id)?'chosen':''}><input type="checkbox" checked={cities.includes(c.id)} disabled={!cities.includes(c.id)&&cities.length>=100} onChange={()=>setCities(old=>old.includes(c.id)?old.filter(v=>v!==c.id):[...old,c.id])}/>{c.name}</label>)}</div>
        {!visibleCities.length?<p className="caption">Города нет в локальном каталоге. Добавьте свой центр ниже.</p>:null}
        <label className="select-all"><input type="checkbox" checked={custom} onChange={e=>setCustom(e.target.checked)}/>Добавить населённый пункт</label>
        {custom?<><label>Название населённого пункта<input aria-label="Название города" value={customName} maxLength={120} onChange={e=>setCustomName(e.target.value)}/></label><div className="parser-coordinates"><label>Широта<input aria-label="Широта" type="number" step="any" min={-85} max={85} value={lat} onChange={e=>setLat(e.target.value)}/></label><label>Долгота<input aria-label="Долгота" type="number" step="any" min={-180} max={180} value={lon} onChange={e=>setLon(e.target.value)}/></label></div><button className="button secondary" type="button" disabled={cities.length>=100} onClick={addCenter}>Добавить центр</button></>:null}
        </div>
      <div className="parser-coordinates"><label>Радиус<select aria-label="Радиус" value={source==='2gis-browser'&&!browserRadius?0:radius} onChange={e=>{const value=Number(e.target.value);if(value)setRadius(value);setBrowserRadius(!!value);}}>{[...(source==='2gis-browser'?[[0,'Весь город']]:[]),[500,'500 м'],[1500,'1,5 км'],[3000,'3 км'],[5000,'5 км'],[10000,'10 км'],[20000,'20 км'],...(![500,1500,3000,5000,10000,20000].includes(radius)?[[radius,String(radius)+' м']]:[])].map(([v,l])=><option key={v} value={v}>{l}</option>)}</select></label>
      <label>На категорию<select aria-label="На категорию" value={perPair} onChange={e=>setPerPair(Number(e.target.value))}>{[20,50,100,200].map(n=><option key={n} value={n}>До {n}</option>)}</select></label></div>
      {source==='2gis-browser'&&browserRadius?<small className="caption">Радиус применяется к карточкам, где 2ГИС публикует координаты.</small>:null}
      <label>Всего компаний<input aria-label="Всего компаний" type="number" min={1} max={5000} required value={totalLimit||''} onChange={e=>setTotalLimit(e.target.value===''?0:Number(e.target.value))} onFocus={e=>e.currentTarget.select()}/></label>
      <div className="parser-section"><div className="parser-run-heading"><span className="stat-label">Категории · выбрано {categories.length}</span><button type="button" className="text-link" onClick={()=>setCategories([])}>Снять выбор категорий</button></div>
        <label>Найти категорию<input aria-label="Найти категорию" value={categoryQuery} onChange={e=>setCategoryQuery(e.target.value)}/></label>
        <div className="custom-category"><label>Своя категория<input aria-label="Своя категория" maxLength={120} value={customCategory} onChange={e=>setCustomCategory(e.target.value)} placeholder="Например, ремонт часов"/></label><button className="button secondary" type="button" disabled={!customCategory.trim()||extraCategories.length>=100} onClick={addCategory}>Добавить категорию</button></div>
        {groups.map(group=><details key={group} open={!!categoryQuery||state?.categories.some(c=>c.group===group&&categories.includes(c.id))}><summary>{group}</summary><div className="parser-chips">{visibleCategories.filter(c=>c.group===group).map(c=><label key={c.id} className={categories.includes(c.id)?'chosen':''}><input type="checkbox" checked={categories.includes(c.id)} onChange={()=>setCategories(old=>old.includes(c.id)?old.filter(v=>v!==c.id):[...old,c.id])}/>{c.name}</label>)}</div></details>)}</div>
      {source==='demo'?<p className="react-local-badge">Вымышленные компании DEMO, внешней сети нет.</p>:null}
    </fieldset></form>
    </aside></FilterPanel></div><div className="parser-main"><section className="surface parser-run"><div className="parser-run-heading"><h2>Найденные компании</h2>{state?.active_id?<button className="button secondary" disabled={busy} onClick={()=>void action(async()=>{await request(`/api/parser/${state.active_id}/cancel`,{});await load(viewId);setNotice('Запрошена остановка. Ожидание ответа будет прервано; начальное соединение или DNS могут завершаться дольше. Полученные строки сохранены.');})}>Остановить поиск</button>:null}</div>
      {run?<div className="search-progress" role="status"><div><strong>{active(run.status)?(run.contacts?.running?'Сверяем сайты и контакты':'Ищем организации'):labels[run.status]??run.status}</strong><span>{processed}/{run.progress.length} направлений · {run.candidates.length} компаний</span></div><progress aria-label="Общий ход поиска" max={Math.max(1,run.progress.length+(run.parameters.enrich_contacts?(run.contacts?.total??0):0))} value={processed+(run.contacts?.processed??0)}/>{active(run.status)?<span className="progress-shimmer"/>:null}{run.parameters.enrich_contacts&&run.contacts?<small>Проверено карточек: {run.contacts.processed} из {run.contacts.total}</small>:null}</div>:null}
      <div className="run-control-actions">
      {run&&!state?.active_id?<div className="form-actions">{['paused','cancelled','interrupted','partial','failed'].includes(run.status)&&(run.progress.some(p=>!['completed','failed'].includes(p.status))||!!run.parameters.enrich_contacts&&(run.contacts?.processed??0)<(run.contacts?.total??0))?<button className="button primary" disabled={busy||!!uncertain||crawling} onClick={()=>void continueRun()}>Продолжить очередь</button>:null}{['partial','failed','paused','cancelled','interrupted'].includes(run.status)&&run.progress.some(p=>p.status==='failed')&&run.candidates.length<(run.parameters.total_limit??1000)?<button className="button primary" disabled={busy||!!uncertain||crawling} onClick={()=>void continueRun('failed')}>Повторить неудачные пары · {run.progress.filter(p=>p.status==='failed').length}</button>:null}<button className="button secondary" disabled={busy||!!uncertain||crawling} onClick={restoreParams}>Изменить параметры</button><button className="button secondary" disabled={busy||!!uncertain||crawling} onClick={()=>void repeatRun()}>Повторить поиск</button></div>:null}
      <button className="button secondary clear-search-history" disabled={busy||!!uncertain||!!state?.active_id||!state?.history.length} onClick={()=>{const ids=state?.history_ids??state?.history.map(h=>h.id)??[];if(!ids.length||!confirm('Очистить всю историю запросов и их результаты? Компании, уже добавленные в базу, сохранятся.'))return;void action(async()=>{for(let i=0;i<ids.length;i+=1000)await request('/api/parser/clear-history',{ids:ids.slice(i,i+1000),confirm:true});setViewId('');setSelected(new Set());await load();await refresh();setNotice('История запросов очищена. Сохранённые компании остались в базе.');});}}>Очистить историю запросов</button>
      </div>
      <label>История поисков<select aria-label="История поисков" value={run?.id??''} onChange={e=>{setViewId(e.target.value);setCityFilter('');setCategoryFilter('');setError('');}}><option value="" disabled>Ещё нет запусков</option>{state?.history.map(h=><option key={h.id} value={h.id}>{new Date(h.created_at).toLocaleString('ru-RU')} · {h.parameters.source==='demo'?'DEMO':h.parameters.source==='2gis-browser'?'2ГИС · браузер':h.parameters.source==='2gis'?'2ГИС':'OSM'} · {h.parameters.cities.map(c=>c.name).join(', ')} · {labels[h.status]??h.status} · Компаний: {h.candidate_count??(run?.id===h.id?run.candidates.length:'—')}</option>)}</select></label>
      {run?<>{run.parameters.site_check?<p className="caption">Проверка указанного сайта · {labels[run.status]??run.status}. Запрос к картам не повторялся. <a href={jobLink(run.job_id)}>Журнал задания</a></p>:<><details className="search-run-details" open={run.progress.some(p=>p.status==='failed'||p.manual_verification)}><summary>Направления и подробности</summary>{run.parameters.source==='osm'?<p className="caption" aria-label="Сервер этого поиска">{state?.servers.find(s=>s.id===(run.parameters.server??'main'))?.name??'Overpass'}</p>:null}
        <p className="caption" aria-label="Общий прогресс">Обработано {processed} из {run.progress.length} пар · сохранено {run.candidates.length} компаний</p>
        <a className="text-link" href={jobLink(run.job_id)}>Журнал задания</a>
        <div className="parser-progress">{run.progress.map((p,i)=>({...p,pairIndex:i})).filter(p=>['running','waiting'].includes(p.status)||p.pairIndex>=Math.max(0,processed-3)&&p.pairIndex<processed+8).map((p,i)=><div key={i}><span>{p.city} × {p.category}</span><strong>{labels[p.status]??p.status} · {p.count}{p.from_previous_batch?' · предыдущая партия':p.cached?' · из кэша':''}</strong><progress value={p.status==='completed'?1:0} max={1} aria-label={`${p.city} ${p.category}`}/>{p.radius_excluded?<p className="caption">Вне радиуса или без координат: {p.radius_excluded}</p>:null}{p.attempts?.length?<p className="caption">Серверы: {p.attempts.map(a=>`${a.server}: ${a.status==='completed'?'ответ получен':a.status==='failed'?'сбой':'ожидаем'}`).join(' · ')}</p>:null}{p.manual_verification?<p className="workspace-note" role="status">{serverMode()?'Пройдите ручную проверку в блоке 2ГИС выше. После подтверждения поиск продолжится.':'Пройдите CAPTCHA вручную в открытом окне Chromium. После подтверждения поиск продолжится автоматически. Ожидание до 3 минут; можно остановить поиск.'}</p>:null}{p.error?<p className="caption" aria-label={`Ошибка: ${p.city} ${p.category}`}>{p.error}</p>:null}</div>)}</div>{(run.parameters.source==='osm'||run.parameters.crosscheck_osm)?<a className="text-link" href="https://www.openstreetmap.org/copyright" target="_blank" rel="noreferrer">© OpenStreetMap contributors · ODbL</a>:null}</details></>}{run.error&&run.status!=='limited'?<p className={run.status==='partial'?'workspace-note amber-note':'react-error'} role={run.status==='partial'?'status':'alert'}>{run.error} Уже полученные записи доступны ниже.</p>:null}{run.parameters.source==='demo'?<p className="react-local-badge">DEMO · Все результаты этого запуска вымышлены.</p>:null}</>:<div className="empty-state"><h3>Выберите города и категории</h3><p>Первый запуск покажет найденное здесь. Ничего не добавится в базу без вашего выбора.</p></div>}
    </section>{run?<section aria-label="Результаты поиска"><div className="surface parser-result-tools"><label>Поиск в найденных<input aria-label="Поиск в найденных" value={q} onChange={e=>setQ(e.target.value)} placeholder="Название, адрес, телефон"/></label><FilterPanel title="Фильтры результатов" count={[contactFilter,cityFilter,priorityFilter,categoryFilter,websiteFilter,savedFilter].filter(Boolean).length} onReset={()=>{setPriorityFilter('');setContactFilter('');setCityFilter('');setCategoryFilter('');setWebsiteFilter('');setSavedFilter('');setSort('lead');}}><div className="parser-filter-row"><label>Канал связи<select aria-label="Канал связи результатов" value={contactFilter} onChange={e=>setContactFilter(e.target.value)}>{contactOptions.map(([key,label])=><option key={key} value={key}>{label}</option>)}</select></label><label>Город<select aria-label="Город" value={cityFilter} onChange={e=>setCityFilter(e.target.value)}><option value="">Все города</option>{[...new Set(run.candidates.map(c=>c.company.city))].map(v=><option key={v}>{v}</option>)}</select></label><label>Приоритет<select value={priorityFilter} onChange={e=>setPriorityFilter(e.target.value)}>{priorityOptions.map(([value,label])=><option key={value} value={value}>{label}</option>)}</select></label><label>Категория<select aria-label="Категория" value={categoryFilter} onChange={e=>setCategoryFilter(e.target.value)}><option value="">Все категории</option>{[...new Set(run.candidates.map(c=>c.company.category))].map(v=><option key={v}>{v}</option>)}</select></label><label>Сведения о сайте<select aria-label="Сведения о сайте" value={websiteFilter} onChange={e=>setWebsiteFilter(e.target.value)}>{searchWebsiteOptions.map(([value,label])=><option key={value} value={value}>{label}</option>)}</select></label><label>Сохранение<select aria-label="Сохранение" value={savedFilter} onChange={e=>setSavedFilter(e.target.value)}><option value="">Все записи</option><option value="new">Не добавлены</option><option value="saved">Уже в базе</option></select></label><label>Сортировать<select aria-label="Сортировать" value={sort} onChange={e=>setSort(e.target.value)}><option value="lead">По приоритету</option><option value="rating">Выше рейтинг карт</option><option value="reviews">Больше отзывов</option><option value="name">По названию</option><option value="city">По городу</option></select></label></div></FilterPanel><div className="parser-run-heading"><span>Показано {rows.length} из {run.candidates.length} · выбрано {chosen.length}</span><div className="form-actions"><button className="button secondary" aria-pressed={view==='grid'} onClick={()=>setView('grid')}>Карточки</button><button className="button secondary" aria-pressed={view==='list'} onClick={()=>setView('list')}>Список</button><button className="button secondary" aria-pressed={view==='map'} onClick={()=>setView('map')}>Карта</button></div></div><div className="bulk-actions"><label className="select-all"><input type="checkbox" checked={rows.some(c=>!c.company_id)&&rows.filter(c=>!c.company_id).every(c=>selected.has(c.id))} onChange={e=>setSelected(e.target.checked?new Set(rows.filter(c=>!c.company_id).map(c=>c.id)):new Set())}/>Все показанные</label><button className="button primary" disabled={!chosen.length||chosen.length>5000||busy||!!uncertain||crawling} onClick={()=>void save()}>Добавить выбранные в базу</button><button className="text-link" disabled={busy} onClick={()=>void action(async()=>{await load(run.id);setNotice('Состояние поиска перечитано.');})}>Обновить результаты</button></div></div>
      {view==='map'?<ResultMap points={rows.map(c=>({id:c.id,name:c.company.name,city:c.company.city,coordinates:c.coordinates,is_demo:c.is_demo}))} renderSelection={id=>{const c=rows.find(c=>c.id===id)!;return <><ContactLinks company={{...c.company,is_demo:c.is_demo,parser_source:{url:c.source_url}}}/>{c.company_id?<a className="button secondary" href={companyLink(c.company_id)}>Открыть в базе</a>:<button className="button secondary" disabled={busy||!!uncertain||crawling} onClick={()=>void addCandidate(c)}>В базу</button>}</>;}}/>:null}<div hidden={view==='map'}><p className="caption"></p><div className="parser-pagination" aria-label="Страницы результатов"><button className="button secondary" disabled={!currentPage} onClick={()=>setPage(currentPage-1)}>Назад</button><span>Страница {currentPage+1} из {Math.max(1,Math.ceil(rows.length/24))}</span><button className="button secondary" disabled={(currentPage+1)*24>=rows.length} onClick={()=>setPage(currentPage+1)}>Далее</button></div><div className={`parser-results parser-${view}`}>{pageRows.map(c=>{
        const pick=<label className="select-all"><input
          type="checkbox" aria-label={`Выбрать ${c.company.name}`}
          checked={selected.has(c.id)&&!c.company_id} disabled={!!c.company_id||busy||!!uncertain}
          onChange={()=>{}} onClick={e=>select(c.id,e.shiftKey)}
        />{c.is_demo?'DEMO':c.id.startsWith('2gis/')?'2ГИС':'OSM'}</label>;
        const identity=<><h3>{c.company.name}</h3><p>{c.company.city} · {c.company.category}</p></>;
        const rating=<MapRating data={c.company.parser_data} demo={c.is_demo}/>;
        const score=<PriorityScore assessment={c.prospect_assessment}/>;
        const contacts=<ContactLinks company={{...c.company,is_demo:c.is_demo,parser_source:{url:c.source_url}}} card/>;
        const address=<details className="candidate-location"><summary>Адрес</summary><p>{c.company.address||'Адрес не указан'}</p></details>;
        const priority=<PriorityDetails assessment={c.prospect_assessment}/>;
        const extra=<>
          {c.company.parser_data?.opening_hours?<p className="caption">Режим: {c.company.parser_data.opening_hours}</p>:null}
          {c.company.parser_data?.district?<p className="caption">Район: {c.company.parser_data.district}</p>:null}
          <p className="caption">Получено {new Date(c.fetched_at).toLocaleDateString('ru-RU')}{c.source_url?<> · <a className="text-link" href={c.source_url} target="_blank" rel="noreferrer">{c.id.startsWith('2gis/')?'Объект 2ГИС':'Объект OSM'}</a></>:null}</p>
        </>;
        const actions=<>
          {c.company_id?<a className="button secondary" href={companyLink(c.company_id)}>Открыть в базе</a>:<button className="button secondary" disabled={busy||!!uncertain||crawling} onClick={()=>void addCandidate(c)}>В базу</button>}
          <button className="button primary candidate-demo-button" disabled={busy||!!uncertain||crawling} onClick={()=>void addCandidate(c,true)}>Создать демо</button>
        </>;
        return <article className="surface parser-candidate" key={c.id} tabIndex={0} aria-label={c.company.name} onKeyDown={e=>{
          if(e.ctrlKey||e.metaKey||e.altKey||e.target instanceof Element&&e.target.closest('input,textarea,select,button,a,summary,[contenteditable=true]'))return;
          if(['b','d'].includes(e.key.toLowerCase())){e.preventDefault();void addCandidate(c,e.key.toLowerCase()==='d');}
        }}>
          {view==='list'?<>
            <div className="candidate-list-identity">
              <div className="candidate-list-pick">{pick}{score}</div>
              {identity}
            </div>
            <div className="candidate-list-information">
              {contacts}
              <details className="candidate-list-details"><summary>Подробнее</summary>
                {rating}{address}{priority}{extra}
              </details>
            </div>
            <div className="candidate-list-actions">{actions}</div>
          </>:<>
            <div className="parser-run-heading">{pick}<span className="source-badge">{c.company.website?'Ссылка из источника':matchesWebsite(c.company,'first-site')?'Сайт не найден':'Сайт неизвестен'}</span></div>
            {rating}{score}{identity}{contacts}{address}{priority}{extra}{actions}
          </>}
        </article>;
      })}</div>{!rows.length?<div className="empty-state"><h3>{emptyResult.title}</h3><p>{emptyResult.detail}</p></div>:null}
    </div></section>:null}</div></div>
  </section>;
}
