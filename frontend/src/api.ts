import {validProspect} from './PriorityScore';
import {serverMode,serverSession} from './serverSession';
import {appearanceOf} from './appearance';
import type { Company, CompanyDetail, Job, WorkspaceState } from './types';
import { normalizeAnalysisDetail, validAnalysisDetail } from './analysisTypes';
import { demoCatalog, demoDetail } from './demoTypes';
import { preferences, mediaStorage } from './settingsTypes';

export const record = (v: unknown): v is Record<string, unknown> => typeof v==='object' && v!==null && !Array.isArray(v);
const strings = (v: unknown): v is string[] => Array.isArray(v) && v.every(x=>typeof x==='string');
function job(value:unknown):value is Job {
  if(!record(value) || !Number.isSafeInteger(value.id) || Number(value.id)<1 || !['kind','title','status','created_at','updated_at'].every(k=>typeof value[k]==='string') || !record(value.details))return false;
  const d=value.details;
  return (d.events===undefined || strings(d.events)) && (d.company_id===undefined || Number.isSafeInteger(d.company_id) && Number(d.company_id)>0)
    && (d.error===undefined || typeof d.error==='string')
    && ['cost','website_score'].every(k=>d[k]===undefined || d[k]===null || typeof d[k]==='number' && Number.isFinite(d[k]))
    && ['network_activity_unknown','network_requested'].every(k=>d[k]===undefined || typeof d[k]==='boolean')
    && (d.external_network_requested===undefined || d.external_network_requested===null || typeof d.external_network_requested==='boolean');
}
function company(value: unknown): value is Company {
  if (!record(value) || !Number.isSafeInteger(value.id) || Number(value.id)<1 || !strings(value.tags)) return false;
  if (!['name','city','country','category','phone','website','presence','presence_label','status','next_action','next_contact'].every(k=>typeof value[k]==='string')) return false;
  return (value.crm_revision===undefined||typeof value.crm_revision==='string'&&/^[a-f0-9]{64}$/.test(value.crm_revision))&&validProspect(value.prospect_assessment)&&typeof value.is_demo==='boolean' && ['active','archive','trash'].includes(String(value.lifecycle))
    && record(value.opportunity) && typeof value.opportunity.direction==='string' && typeof value.opportunity.label==='string'
    && record(value.lead_assessment) && typeof value.lead_assessment.state==='string'
    && (value.lead_assessment.score===null || typeof value.lead_assessment.score==='number');
}
export function workspace(value: unknown): WorkspaceState {
  if (!record(value) || value.ok!==true || !Array.isArray(value.companies) || !value.companies.every(c=>company(c) && typeof c.has_draft==='boolean' && typeof c.has_demo==='boolean')
      || !strings(value.statuses) || !record(value.presence) || !Object.values(value.presence).every(x=>typeof x==='string')
      || !record(value.preferences) || !['light','dark'].includes(String(value.preferences.theme))
      || typeof value.preferences.service!=='string' || typeof value.preferences.monthly_budget!=='number'
      || !Array.isArray(value.jobs) || !value.jobs.every(job)
      || !record(value.google) || typeof value.google.live_enabled!=='boolean' || !record(value.google.scenarios) || !Object.values(value.google.scenarios).every(x=>typeof x==='string')
      || !record(value.verification_methods) || !Object.values(value.verification_methods).every(x=>typeof x==='string')
      || value.interface_mode!==undefined&&!['system','light','dark'].includes(String(value.interface_mode))
      || typeof value.version!=='string') throw new Error('Не удалось прочитать данные компаний. Обновите страницу или обратитесь в поддержку.');
  return {...value,appearance:appearanceOf(value.appearance),preferences:preferences(value.preferences),screenshot_storage:mediaStorage(value.screenshot_storage),demo_templates:demoCatalog(value.demo_templates)} as unknown as WorkspaceState;
}
export function companyDetail(value: unknown, id:number): CompanyDetail {
  if(!record(value) || value.ok!==true || !company(value.company) || value.company.id!==id)throw new Error('Не удалось прочитать карточку компании. Повторите загрузку.');
  const c=normalizeAnalysisDetail(value.company as unknown as Record<string,unknown>);
  if(c.draft!==null && (!record(c.draft) || c.draft.company_id!==id || typeof c.draft.body!=='string' || typeof c.draft.updated_at!=='string' || !Number.isSafeInteger(c.draft.revision) || Number(c.draft.revision)<1))
    throw new Error('Не удалось прочитать черновик выбранной компании. Повторите загрузку.');
  if(!['created_at','updated_at','presence_reason','next_reason'].every(k=>typeof c[k]==='string')
    || !['address','source_note','checked_sources'].every(k=>c[k]===undefined || typeof c[k]==='string')
    || !Array.isArray(c.history) || !c.history.every(h=>record(h) && Number.isSafeInteger(h.id) && ['status','note','next_contact','created_at'].every(k=>typeof h[k]==='string')) || !validAnalysisDetail(c))
    throw new Error('Сервер вернул неподдерживаемые сведения компании. Повторите загрузку.');
  return {...c,...demoDetail(c,id),address:c.address??'',source_note:c.source_note??'',checked_sources:c.checked_sources??''} as unknown as CompanyDetail;
}
export class RequestError extends Error {
  constructor(message:string, public readonly uncertain:boolean, public readonly status?:number){super(message);}
}
export async function request(path: string, payload?: unknown, signal?: AbortSignal): Promise<Record<string, unknown>> {
  const csrf=payload!==undefined&&serverMode()?(await serverSession()).csrf:'';
  const response = await fetch(path, {signal, ...(payload===undefined ? {} : {method:'POST',headers:{'Content-Type':'application/json',...(csrf?{'X-LH-CSRF':csrf}:{})},body:JSON.stringify(payload)})});
  let value: unknown;
  try { value=await response.json(); } catch { throw new RequestError('Сервер вернул нечитаемый ответ. Проверьте состояние перед повтором действия.',true); }
  if (!record(value)) throw new RequestError('Сервер вернул неподдерживаемый ответ.',true);
  if (!response.ok || value.ok===false) throw new RequestError(typeof value.error==='string' ? value.error : 'Не удалось выполнить действие. Проверьте состояние перед повтором.',response.status>=500,response.status);
  return value;
}
