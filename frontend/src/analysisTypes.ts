export interface Analysis {
  scope:string;state:string;website_score:number|null;lead_score?:number|null;
  label?:string;measured_at?:string|null;analyzed_url?:string;final_url?:string;error?:string;
  problems:string[];screenshots:Record<string,string>;screenshots_removed?:Record<string,unknown>;
  metrics?:Record<string,unknown>;mobile_measured?:boolean;rendered?:boolean;
}
export interface Verification {id:number;status:string;url:string;method:string;evidence_note:string;source_url:string;created_at:string}
export interface LeadAssessment {
  state:string;score:number|null;reasons:string[];ruleset:string;measurement_version:number;
  priority?:string|null;redesign_status?:string;explanation?:string;measured_at?:string|null;verification_id?:number;raw_points?:number;cap?:number;
  checks:{key:string;label:string;evidence:string;triggered:boolean;points:number;weight:number}[];
}
export interface AnalysisDetail {
  analysis?:Analysis;site_verification:Verification|null;verification_history:Verification[];
  analysis_history:{id:number;job_id:number|null;created_at:string;analysis:Analysis}[];
  screenshot_storage?:{count:number;bytes:number;token:string};lead_assessment:LeadAssessment;
}
const object=(v:unknown):v is Record<string,unknown>=>typeof v==='object'&&v!==null&&!Array.isArray(v);
const number=(v:unknown)=>typeof v==='number'&&Number.isFinite(v)&&v>=0;
const strings=(v:unknown)=>Array.isArray(v)&&v.every(s=>typeof s==='string');
// Early local-fixture results predate explicit terminal states. Do not infer
// completion for external URLs or incomplete records, and never rewrite the DB.
export function normalizeAnalysisDetail(c:Record<string,unknown>):Record<string,unknown>{
  const normalize=(v:unknown)=>object(v)&&v.scope==='local_fixture'&&v.state===undefined&&v.external_network_requested===false&&number(v.website_score)
    ? {...v,state:'completed'}:v;
  return {...c,analysis:normalize(c.analysis),analysis_history:Array.isArray(c.analysis_history)?c.analysis_history.map(h=>object(h)?{...h,analysis:normalize(h.analysis)}:h):c.analysis_history};
}
export const pngName=(name:unknown):name is string=>typeof name==='string'&&/^[a-f0-9]{32}-(desktop|mobile)\.png$/.test(name);
function measurement(v:unknown):boolean {
  return object(v)&&typeof v.scope==='string'&&typeof v.state==='string'&&(v.website_score===null||number(v.website_score)&&Number(v.website_score)<=100)
    && (v.lead_score===undefined||v.lead_score===null||number(v.lead_score)&&Number(v.lead_score)<=100)
    && ['label','analyzed_url','final_url','error'].every(k=>v[k]===undefined||typeof v[k]==='string')
    && (v.measured_at===undefined||v.measured_at===null||typeof v.measured_at==='string')
    && strings(v.problems)&&object(v.screenshots)&&Object.entries(v.screenshots).every(([key,name])=>['desktop','mobile'].includes(key)&&pngName(name)&&name.endsWith(`-${key}.png`))
    && (v.screenshots_removed===undefined||object(v.screenshots_removed))
    && (v.metrics===undefined||object(v.metrics))
    && ['mobile_measured','rendered'].every(k=>v[k]===undefined||typeof v[k]==='boolean');
}
function verification(v:unknown):boolean{return object(v)&&Number.isSafeInteger(v.id)&&Number(v.id)>0&&['status','url','method','evidence_note','source_url','created_at'].every(k=>typeof v[k]==='string');}
export function validAnalysisDetail(c:Record<string,unknown>):boolean {
  const lead=c.lead_assessment,storage=c.screenshot_storage;
  return (c.analysis===undefined||measurement(c.analysis)) && (c.site_verification===null||verification(c.site_verification))
    && Array.isArray(c.verification_history)&&c.verification_history.every(verification)
    && Array.isArray(c.analysis_history)&&c.analysis_history.every(h=>object(h)&&Number.isSafeInteger(h.id)&&Number(h.id)>0&&(h.job_id===null||Number.isSafeInteger(h.job_id))&&typeof h.created_at==='string'&&measurement(h.analysis))
    && new Set(c.analysis_history.map(h=>h.id)).size===c.analysis_history.length
    && (storage===undefined||object(storage)&&Number.isSafeInteger(storage.count)&&Number(storage.count)>=0&&Number.isSafeInteger(storage.bytes)&&Number(storage.bytes)>=0&&typeof storage.token==='string'&&/^[a-f0-9]{64}$/.test(storage.token))
    && object(lead)&&(lead.score===null||number(lead.score)&&Number(lead.score)<=100)&&strings(lead.reasons)&&typeof lead.ruleset==='string'&&number(lead.measurement_version)
    && (lead.priority===undefined||lead.priority===null||typeof lead.priority==='string')
    && ['redesign_status','explanation'].every(k=>lead[k]===undefined||typeof lead[k]==='string')
    && (lead.measured_at===undefined||lead.measured_at===null||typeof lead.measured_at==='string')
    && ['verification_id','raw_points','cap'].every(k=>lead[k]===undefined||number(lead[k]))
    && Array.isArray(lead.checks)&&lead.checks.every(check=>object(check)&&['key','label','evidence'].every(k=>typeof check[k]==='string')&&typeof check.triggered==='boolean'&&number(check.points)&&number(check.weight));
}
