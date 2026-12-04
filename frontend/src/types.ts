import type {ClientLink} from './ClientLinks';
import type {MapReviews} from './MapRating';
import {contactsFirst,contactsOf} from './ContactLinks';
import type { AnalysisDetail } from './analysisTypes';
import type { DemoCurrent, DemoVersion, DemoTemplate } from './demoTypes';
import type { Preferences, MediaStorage } from './settingsTypes';
import { clearComparison } from './navigation';
import {priorityOptions} from './PriorityScore';
import type {ProspectAssessment} from './PriorityScore';
import type {ContactMethod} from './ContactLinks';
import type {Appearance} from './appearance';
export type Lifecycle = 'active' | 'archive' | 'trash';
export interface Job {
  id:number; kind:string; title:string; status:string; created_at:string; updated_at:string;
  details:Record<string,unknown> & {events?:string[];company_id?:number;error?:string;website_score?:number|null;cost?:number|null;network_activity_unknown?:boolean;external_network_requested?:boolean|null;network_requested?:boolean};
}
export interface Company {
  id: number; name: string; city: string; country: string; category: string;
  parser_source?:{url?:string;fetched_at?:string};
  phone: string; website: string; presence: string; presence_label: string;
  address?:string;coordinates?:{lat:number;lon:number}|null;
  is_demo: boolean; status: string; tags: string[]; next_contact: string;
  lifecycle: Lifecycle; next_action: string;
  has_draft?: boolean;
  has_demo?: boolean;
  client_links?: ClientLink[];
  pipeline?: {stage:string;revision:number;updated_at:string};
  crm_revision?:string;
  opportunity: { direction: string; label: string };
  lead_assessment: { state: string; score: number | null };
  prospect_assessment?:ProspectAssessment|null;
  contact_methods?:ContactMethod[];
  contact_revision?:string;
  parser_data?:MapReviews & {public_signals?:{cms:{label:string;evidence:string}[];booking:{label:string;evidence:string}[];integration:{label:string;evidence:string}[];explanation:string};website_check_status?:string;site_crosscheck?:{source:string;status:string};business_closed?:boolean;website_observations?:{url:string;source_url:string;observed_at:string;status:string;confidence:string;reason:string}[];contacts:{kind:string;url:string}[];opening_hours:string;email?:string;district?:string;description?:string};
}
export interface WorkspaceState {
  ok: true; companies: (Company & {has_draft:boolean;has_demo:boolean})[]; statuses: string[]; presence: Record<string, string>;
  demo_templates:DemoTemplate[];
  preferences:Preferences;screenshot_storage:MediaStorage;
  interface_mode?:'system'|'light'|'dark';
  jobs: Job[];
  google:{live_enabled:boolean;scenarios:Record<string,string>};
  verification_methods:Record<string,string>;
  version: string;
  appearance?:Appearance;
}
export interface CompanyDetail extends Company, AnalysisDetail {
  coordinates?:{lat:number;lon:number}|null;
  fact_sources?:Record<string,{url:string;method:string;fetched_at:string}>;
  fact_check?:{checked_at:string;added:string[];issues:string[]};
  demo:DemoCurrent|null;demo_versions:DemoVersion[];
  draft: {company_id:number;body:string;updated_at:string;revision:number} | null;
  lead_assessment:AnalysisDetail['lead_assessment'];
  address: string; created_at: string; updated_at: string;
  source_note: string; checked_sources: string; presence_reason: string; next_reason: string;
  history: {id:number; status:string; note:string; next_contact:string; created_at:string}[];
}
export const websiteFilterOptions: [string, string][] = [
  ['', 'Все состояния сайта'],
  ['site-present', 'Есть сайт'],
  ['site-missing', 'Нет сайта'],
];

export function matchesWebsite(company: Pick<Company, 'website'|'parser_data'> & {is_demo?:boolean} & {presence?:string}, filter: string) {
  if (!filter) return true;
  const hasWebsite = Boolean(company.website) &&
    ['OWN_SITE_VERIFIED', 'SITE_CANDIDATE'].includes(company.presence??'');
  if (filter === 'site-present') return hasWebsite;
  if (filter === 'first-site') return !hasWebsite && !company.is_demo && !company.parser_data?.business_closed &&
    (company.presence === 'NOT_FOUND_IN_CHECKED_SOURCES' || company.parser_data?.website_check_status === 'not_found_in_checked_sources');
  if (filter === 'site-missing') {
    return !company.website && (company.presence === 'NOT_FOUND_IN_CHECKED_SOURCES' ||
      company.parser_data?.website_check_status === 'not_found_in_checked_sources');
  }
  if (filter !== 'site-builder' || !hasWebsite) return false;

  if (company.parser_data?.public_signals?.cms.some(({label}) =>
    ['tilda', 'wix', 'webflow', 'readymag'].includes(label.toLowerCase()))) return true;
  try {
    const host = new URL(company.website).hostname;
    return ['tilda.ws', 'wixsite.com', 'webflow.io', 'readymag.website', 'wordpress.com', 'blogspot.com']
      .some(domain => host === domain || host.endsWith('.' + domain));
  } catch {
    return false;
  }
}

export interface Filters {
  priority:string; category:string; q: string; city: string; presence: string; origin: string; lifecycle: Lifecycle;
  status: string; direction: string;
  view: 'grid' | 'list' | 'map';
}
export const defaults: Filters = {priority:'',category:'',q:'',city:'',presence:'',origin:'all',lifecycle:'active',status:'',direction:'',view:'grid'};
export function initialFilters(): Filters {
  const query = new URLSearchParams(location.hash.slice(1));
  const result = {...defaults};
  for (const key of ['category','q','city','status','direction'] as const) result[key] = (query.get(key) ?? '').slice(0,300);
  if (['active','archive','trash'].includes(query.get('lifecycle') ?? '')) result.lifecycle = query.get('lifecycle') as Lifecycle;
  if (query.get('view') === 'list'||query.get('view') === 'map') result.view = query.get('view') as Filters['view'];
  if (['own','demo'].includes(query.get('origin') ?? '')) result.origin = query.get('origin')!;
  const priority=query.get('priority');
  if(priority&&priorityOptions.some(([value])=>value===priority))result.priority=priority;
  const websiteFilter = query.get('presence');
  if (websiteFilterOptions.some(([value]) => value === websiteFilter)) result.presence = websiteFilter ?? '';
  else if (websiteFilter === 'OWN_SITE_VERIFIED' || websiteFilter === 'SITE_CANDIDATE') result.presence = 'site-present';
  else if (websiteFilter === 'NOT_FOUND_IN_CHECKED_SOURCES') result.presence = 'site-missing';
  return result;
}
export function persistFilters(filters: Filters) {
  const query = new URLSearchParams({page:'companies'});
  for (const key of Object.keys(defaults) as (keyof Filters)[]) if (filters[key] !== defaults[key]) query.set(key,filters[key]);
  history.replaceState(null,'',location.pathname + (query.size ? '#'+query : ''));
}
export const companyLink = (id: number, page:'companies'|'messages'='companies') => {const query=new URLSearchParams(location.hash.slice(1));query.set('page',page);clearComparison(query);query.set('company',String(id));query.delete('tab');query.delete('demo_template');return '/react/#'+query;};
export const analysisLink = (id:number) => companyLink(id);
export function selectedCompany(){const id=new URLSearchParams(location.hash.slice(1)).get('company')??'';return /^[1-9][0-9]{0,8}$/.test(id)?Number(id):null;}
export function today() {
  const date = new Date();
  return `${date.getFullYear()}-${String(date.getMonth()+1).padStart(2,'0')}-${String(date.getDate()).padStart(2,'0')}`;
}
export const planned = (c: Company) => c.lifecycle==='active' && Boolean(c.next_contact) && !['Отказ','Завершено'].includes(c.status);
export const due = (c: Company) => planned(c) && c.next_contact <= today();
export function selectCompanies(companies: Company[], f: Filters) {
  const query = f.q.toLocaleLowerCase('ru');
  const rows=companies.filter(c => c.lifecycle === f.lifecycle
    && (!c.is_demo || f.origin==='demo')
    && (f.origin==='all' || (f.origin==='demo' ? c.is_demo : !c.is_demo))
    && (!f.city || c.city===f.city) && matchesWebsite(c,f.presence)
    && (!f.status || c.status===f.status)
    && (!f.direction || c.opportunity.direction===f.direction)
    && (!f.priority || c.prospect_assessment?.priority===f.priority)
    && (!f.category || c.category===f.category)
    && (!query || `${c.name} ${c.city} ${c.category} ${c.phone} ${'address' in c?c.address:''} ${c.tags.join(' ')} ${contactsOf(c).map(x=>x.value??x.url).join(' ')}`.toLocaleLowerCase('ru').includes(query)))
    .sort((a,b)=>b.id-a.id);
  return contactsFirst(rows,c=>c);
}
