import {templateIds} from './demoTypes';
export type Page = 'profile' | 'appearance' | 'overview' | 'companies' | 'research' | 'analysis' | 'jobs' | 'messages' | 'demos' | 'portfolio' | 'ai' | 'settings' | 'pipeline' | 'analytics' | 'help';
export const pageLabels:Record<Page,string>={profile:'Профиль',appearance:'Оформление',overview:'Обзор',companies:'Компании',research:'Поиск клиентов',analysis:'Анализ',jobs:'История поиска',messages:'Сообщения',demos:'Мои проекты',portfolio:'Мои проекты',ai:'ИИ',settings:'Настройки',pipeline:'Воронка',analytics:'Статистика',help:'Помощь'};
const isPage=(value:string|null):value is Page=>value!==null&&Object.hasOwn(pageLabels,value);
export function initialPage():Page {const value=new URLSearchParams(location.hash.slice(1)).get('page');return value==='analysis'?'companies':value==='ai'?'demos':value==='jobs'?'research':isPage(value)?value:location.hash?'companies':'overview';}

/** Canonicalize old bookmarks once, before mounting any forms or requesting data. */
export function normalizeInitialRoute(){
  const old=new URL(location.href),fragment=old.hash.slice(1),hash=new URLSearchParams(fragment),next=new URLSearchParams();
  const legacy=isPage(fragment)?fragment:hash.get('page');
  const page=legacy==='analysis'?'companies':legacy==='ai'?'demos':legacy==='jobs'?'research':legacy;
  if(isPage(page))next.set('page',page);
  if(legacy==='appearance'||page==='settings'&&hash.get('section')==='appearance')next.set('section','appearance');
  if(legacy==='jobs'||page==='research'&&hash.get('history')==='1')next.set('history','1');
  if(!isPage(page)&&(fragment||old.searchParams.has('company')))next.set('page','companies');
  for(const key of ['priority','category','q','city','presence','status','tag','direction','contact','lifecycle','view','origin','reminder','sort','job_status','job_kind']){
    const value=hash.get(key);if(value)next.set(key,value.slice(0,300));
  }
  if(page==='portfolio'&&hash.get('folder')==='layouts')next.set('folder','layouts');
  for(const key of ['company','job']){
    const value=hash.get(key)??old.searchParams.get(key);if(value&&/^[1-9][0-9]{0,8}$/.test(value))next.set(key,value);
  }
  const tab=hash.get('tab')??old.searchParams.get('tab');
  if(next.has('company')&&tab&&['info','contacts','history','message','demo','publication'].includes(tab))next.set('tab',tab);
  const template=hash.get('demo_template');
  const step=hash.get('demo_step');
  if(next.has('company')&&step&&/^[1-4]$/.test(step))next.set('demo_step',step);
  if(next.has('company')&&template&&templateIds.includes(template as typeof templateIds[number]))next.set('demo_template',template);
  const target='/react/'+(next.size?'#'+next:'');
  if(old.pathname+old.search+old.hash!==target)history.replaceState(null,'',target);
}
export const clearComparison=(query:URLSearchParams)=>{for(const key of ['compare_analysis','compare_version','compare_view'])query.delete(key);};
export function pageLink(page:Page){const query=new URLSearchParams(location.hash.slice(1));clearComparison(query);query.delete('company');query.delete('tab');query.delete('job');query.delete('demo_template');query.delete('section');query.delete('history');query.delete('folder');query.set('page',page);return '/react/'+(query.size?'#'+query:'');}
export function historyLink(){return pageLink('research')+'&history=1';}
export function jobLink(id:number){const url=new URL(historyLink(),location.origin);const query=new URLSearchParams(url.hash.slice(1));query.set('job',String(id));query.delete('job_status');query.delete('job_kind');return '/react/#'+query;}
export type Mutation = (path:string,payload:unknown)=>Promise<Record<string,unknown>>;
export const messageOf=(e:unknown)=>e instanceof Error?e.message:'Не удалось выполнить действие. Повторите попытку.';
export const activeStatus=(status:string)=>['queued','running','stopping'].includes(status);

/** Shared dirty/busy state used by company editors and navigation guards. */
export interface EditorActivity {dirty:boolean;busy:boolean}
