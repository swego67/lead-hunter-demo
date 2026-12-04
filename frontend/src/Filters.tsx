import {websiteFilterOptions} from './types';
import type { Filters as FilterState, WorkspaceState } from './types';
import {priorityOptions} from './PriorityScore';
import { Icon } from './Icon';

function Select({label,value,options,onChange}:{label:string;value:string;options:[string,string][];onChange:(value:string)=>void}) {
  return <label>{label}<select aria-label={label} name={label} autoComplete="off" value={value} onChange={event=>onChange(event.target.value)}>{options.map(([key,text])=><option key={key} value={key}>{text}</option>)}</select></label>;
}
export function Filters({data,value,change}:{data:WorkspaceState;value:FilterState;change:(value:FilterState)=>void}) {
  function field<K extends keyof FilterState>(key:K,next:FilterState[K]){change({...value,[key]:next});}
  const cities=[...new Set(data.companies.filter(c=>!c.is_demo).map(c=>c.city))].sort((a,b)=>a.localeCompare(b,'ru'));
  const categories=[...new Set(data.companies.filter(c=>!c.is_demo).map(c=>c.category).filter(Boolean))].sort((a,b)=>a.localeCompare(b,'ru'));
  const retained=(values:string[],current:string)=>current && !values.includes(current)?[current,...values]:values;
  return <>
    <div className="crm-folders" aria-label="Раздел базы">{(['active','archive','trash'] as const).map((key,index)=><button key={key} className={`button ${value.lifecycle===key?'primary':'secondary'}`} aria-pressed={value.lifecycle===key} onClick={()=>field('lifecycle',key)}>{['База','Архив','Корзина'][index]} <span>{data.companies.filter(c=>c.lifecycle===key&&!c.is_demo).length}</span></button>)}</div>
    <div className="base-filter-panel">
    <div className="crm-filters">
      <Select label="Приоритет" value={value.priority} options={priorityOptions} onChange={v=>field('priority',v)}/>
      <Select label="Категория" value={value.category} options={[["","Все категории"],...retained(categories,value.category).map((s):[string,string]=>[s,s])]} onChange={v=>field('category',v)}/>
      <Select label="Фильтр статуса" value={value.status} options={[["","Все статусы"],...data.statuses.map((s):[string,string]=>[s,s])]} onChange={v=>field('status',v)}/>
      <Select label="Состояние сайта" value={value.presence} options={websiteFilterOptions} onChange={v=>field('presence',v)}/>
      <Select label="Город" value={value.city} options={[["","Все города"],...retained(cities,value.city).map((s):[string,string]=>[s,s])]} onChange={v=>field('city',v)}/>
      <div className="toolbar-right" role="group" aria-label="Вид базы">
        {([['grid','Карточки','grid'],['list','Таблица','list'],['map','Карта','pin']] as const).map(([view,label,icon])=>(
          <button key={view} className={`icon-button ${value.view===view?'selected':''}`} aria-label={label}
            aria-pressed={value.view===view} onClick={()=>field('view',view)}><Icon name={icon}/></button>
        ))}
      </div>
    </div>
    </div>
    <div className="filter-toolbar"><button className="button secondary" onClick={()=>change({...value,q:'',city:'',priority:'',category:'',presence:'',status:''})}>Сбросить</button>
      <label className="search-field"><Icon name="search"/><input id="company-search" maxLength={300} type="search" autoComplete="off" name="company-search" aria-label="Поиск по компаниям" value={value.q} onChange={event=>field('q',event.target.value)} placeholder="Например, студия или Москва…"/><kbd>/</kbd></label>
    </div>
  </>;
}
