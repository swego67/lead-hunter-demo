export interface ProspectAssessment {
  priority?:'high'|'medium'|'low';priority_rank?:number;confidence?:number;source_url?:string;quality_score?:number;activity?:{score:number;state:string;label:string;signals:string[];explanation:string};score:number;ruleset:string;measured_at:string;explanation:string;open_now:boolean|null;
  checks:{key:string;weight:number;triggered:boolean;points:number;label:string}[];
}
export function validProspect(v:unknown):boolean {
  if(v===null||v===undefined)return true;
  if(typeof v!=='object'||Array.isArray(v))return false;
  const a=v as Record<string,unknown>;
  return typeof a.score==='number'&&Number.isFinite(a.score)&&a.score>=0&&a.score<=100
    &&['ruleset','measured_at','explanation'].every(k=>typeof a[k]==='string')
    &&(a.open_now===null||typeof a.open_now==='boolean')&&Array.isArray(a.checks)&&a.checks.every(c=>c&&typeof c==='object'&&typeof c.label==='string'&&typeof c.key==='string'&&typeof c.triggered==='boolean'&&typeof c.points==='number'&&typeof c.weight==='number');
}
const labels={high:'Высокий',medium:'Средний',low:'Низкий'};
export const priorityOptions: [string,string][]=[['','Все приоритеты'],...Object.entries(labels)];
export function PriorityScore({assessment:a}:{assessment?:ProspectAssessment|null}){
  if(!a?.priority)return null;
  const label=labels[a.priority];
  return <span className={'priority-score priority-'+a.priority} title={a.checks.map(item=>item.label).join('\n')} aria-label={label+' приоритет'}>{label}</span>;
}
export function PriorityDetails({assessment:a}:{assessment?:ProspectAssessment|null}){
  if(!a?.priority)return null;
  return <details className="priority-details"><summary>Почему {labels[a.priority].toLowerCase()} приоритет</summary>
    <ul>{a.checks.filter(check=>check.triggered).map(check=><li key={check.key}>{check.label}</li>)}</ul>
  </details>;
}
