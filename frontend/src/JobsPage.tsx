import {request,record} from './api';
import { useEffect, useRef, useState } from 'react';
import type { Company, Job } from './types';
import { analysisLink, companyLink } from './types';
import { activeStatus, jobLink, messageOf } from './navigation';
import type { Mutation } from './navigation';

export const jobStatuses:Record<string,string>={queued:'В очереди',running:'Выполняется',stopping:'Останавливается',completed:'Завершено',partial:'Неполная проверка',failed:'Ошибка',cancelled:'Остановлено',interrupted:'Прервано'};
export const statusLabel=(status:string)=>Object.hasOwn(jobStatuses,status)?jobStatuses[status]:status;
const kinds:Record<string,string>={'map-reviews':'Отзывы одной компании','facts-enrichment':'Дополнение сведений','osm-search':'Поиск OpenStreetMap','2gis-search':'Поиск 2ГИС API','2gis-browser-search':'Поиск 2ГИС в браузере',import:'Импорт','google-test':'Тест адаптера',google:'Google · личный просмотр','fixture-analysis':'Анализ локального образца','site-analysis':'Анализ разрешённого URL'};
const kindLabel=(kind:string)=>Object.hasOwn(kinds,kind)?kinds[kind]:kind;
export const analysisJob=(job:Job)=>['fixture-analysis','site-analysis'].includes(job.kind);
function filters(){const q=new URLSearchParams(location.hash.slice(1));return {status:q.get('job_status')??'',kind:q.get('job_kind')??'',job:q.get('job')??''};}
const number=(v:unknown)=>typeof v==='number' && Number.isFinite(v)?v:null;
const timestamp=(s:string)=>{const date=new Date(s);return Number.isNaN(date.valueOf())?s:date.toLocaleString('ru-RU');};

export function JobsPage({jobs,companies,busy,mutate,rememberRoute,routeRevision}:{jobs:Job[];companies:Company[];busy:boolean;mutate:Mutation;rememberRoute:()=>void;routeRevision:number}){
  const [value,setValue]=useState(filters),[error,setError]=useState(''),[message,setMessage]=useState('');
  const saving=useRef(false),errorNode=useRef<HTMLParagraphElement>(null);
  useEffect(()=>{setValue(filters());},[routeRevision]);
  useEffect(()=>{if(error)errorNode.current?.focus();},[error]);
  function change(next:ReturnType<typeof filters>){setValue(next);const q=new URLSearchParams(location.hash.slice(1));q.set('page','jobs');for(const [key,v] of [['job_status',next.status],['job_kind',next.kind],['job',next.job]]){if(v)q.set(key,v);else q.delete(key);}history.replaceState(null,'',location.pathname+'#'+q);rememberRoute();}
  async function cancel(job:Job){
    if(saving.current||busy)return;saving.current=true;setError('');setMessage('');
    try{await mutate(job.kind==='facts-enrichment'?`/api/facts/${job.id}/cancel`:`/api/jobs/${job.id}/cancel`,{});setMessage(`Остановка задания #${job.id} запрошена. Дождитесь завершения процесса.`);}
    catch(e){setError(messageOf(e));}finally{saving.current=false;}
  }
  const visibleJobs=jobs.filter(j=>!['parser-demo','demo-search','fixture-analysis','google-test'].includes(j.kind));
  const rows=visibleJobs.filter(j=>(!value.status||j.status===value.status)&&(!value.kind||j.kind===value.kind));
  const selected=value.job?visibleJobs.find(j=>String(j.id)===value.job):undefined;
  async function supportReport(job:Job){try{const r=await request('/api/diagnostics');if(!record(r.report))throw Error('Неверный формат отчёта');const report={...r.report,selected_run:{id:job.id,kind:job.kind,status:job.status,created_at:job.created_at,updated_at:job.updated_at}};const url=URL.createObjectURL(new Blob([JSON.stringify(report,null,2)],{type:'application/json'}));const link=document.createElement('a');link.href=url;link.download=`lead-hunter-run-${job.id}.json`;link.click();setTimeout(()=>URL.revokeObjectURL(url),1000);setMessage('Отчёт сохранён. Приложите его к обращению в поддержку.');}catch{setError('Не удалось подготовить отчёт. Повторите в настройках.');}}
  return <>
    <div className="page-heading"><div><p className="eyebrow">Ход работы и результаты</p><h1>История поиска</h1><p className="page-subtitle">Статусы, журнал выполнения и причины остановки.</p></div></div>
    <p className="caption">Показаны последние {visibleJobs.length} заданий (до 100). Пока есть активный процесс, сведения обновляются каждые 2,5 секунды в открытой вкладке.</p>
    <div className="react-job-filters"><label>Статус задания<select name="job_status" aria-label="Статус задания" autoComplete="off" value={value.status} onChange={e=>change({...value,status:e.target.value})}><option value="">Все статусы</option>{[...new Set([...Object.keys(jobStatuses),...visibleJobs.map(j=>j.status),...(value.status?[value.status]:[])])].map(s=><option key={s} value={s}>{statusLabel(s)}</option>)}</select></label><label>Тип задания<select name="job_kind" aria-label="Тип задания" autoComplete="off" value={value.kind} onChange={e=>change({...value,kind:e.target.value})}><option value="">Все типы</option>{[...new Set([...visibleJobs.map(j=>j.kind),...(value.kind?[value.kind]:[])])].map(k=><option key={k} value={k}>{kindLabel(k)}</option>)}</select></label><button className="button secondary" onClick={()=>change({status:'',kind:'',job:''})}>Сбросить условия</button></div>
    {error?<p ref={errorNode} className="react-error" role="alert" tabIndex={-1}>{error}</p>:null}<p className="react-feedback" role="status">{message}</p>
    {value.job && !selected?<p className="react-error" role="status">Задание #{value.job.slice(0,12)} отсутствует среди последних 100 записей. Возможно, оно находится в более ранней истории.</p>:null}
    {selected && !rows.includes(selected)?<p className="workspace-note">Выбранное задание скрыто условиями. <button className="text-link" onClick={()=>change({...value,status:'',kind:''})}>Показать выбранное задание</button></p>:null}
    <div className="job-list react-job-list minimal-history">{rows.map(job=>{
      const c=companies.find(c=>c.id===job.details.company_id),expanded=value.job===String(job.id),d=job.details;
      const network=d.network_activity_unknown?'Неизвестно: процесс остановлен':d.external_network_requested===true||d.network_requested===true?'Запрашивалась':d.external_network_requested===false||d.network_requested===false?'Не запрашивалась':'Не указано';
      return <article className={`job-card ${expanded?'is-expanded':''}`} key={job.id} data-job={job.id}>
        <div className="job-main">{expanded?<button className="text-link job-report" onClick={()=>void supportReport(job)}>Отчёт для поддержки</button>:null}<div className="react-job-heading"><h2><a href={jobLink(job.id)}>#{job.id} · {job.title}</a></h2><span className={`job-status ${Object.hasOwn(jobStatuses,job.status)?job.status:''}`}>{statusLabel(job.status)}</span></div><p>{kindLabel(job.kind)} · <time dateTime={job.created_at}>{timestamp(job.created_at)}</time></p>
          {job.kind==='fixture-analysis'?<p className="react-local-badge">Измерения встроенного образца. Это не сайт компании.</p>:null}
          {d.error?<p className="error-text">{d.error}</p>:null}
          <div className={`job-metrics ${expanded?'is-expanded':''}`}>{number(d.processed)!==null?<span>Обработано: <strong>{String(d.processed)}</strong> · новых: {number(d.new)??0} · повторных: {number(d.existing)??0} · обновлённых: {number(d.changed)??0}</span>:null}{number(d.result_count)!==null?<span>Временных результатов: {String(d.result_count)}</span>:null}<span>Внешняя сеть: <strong>{network}</strong></span><span>Расход: <strong>{d.cost===0?'0 ₽':d.cost===undefined||d.cost===null?'Не указан':'Фактический расход здесь не подтверждён'}</strong></span></div>
          <div className="form-actions"><button className="button secondary" aria-expanded={expanded} aria-controls={`job-details-${job.id}`} onClick={()=>change({...value,job:expanded?'':String(job.id)})}>Сведения о задании #{job.id}</button>{(analysisJob(job)||job.kind==='facts-enrichment')&&activeStatus(job.status)?<button className="button secondary" disabled={busy||job.status==='stopping'} onClick={()=>void cancel(job)}>{job.status==='stopping'?'Ожидаем остановки…':`Остановить задание #${job.id}`}</button>:null}{c?<a className="text-link" href={companyLink(c.id)}>Карточка: {c.name}</a>:null}{analysisJob(job)&&c?<a className="text-link" href={analysisLink(c.id)}>Открыть результат анализа</a>:null}</div>
          {expanded?<section id={`job-details-${job.id}`} className="react-job-details" aria-label={`Сведения о задании #${job.id}`}><p className="caption">Обновлено: {timestamp(job.updated_at)}</p>{typeof d.label==='string'?<p>{d.label}</p>:null}{typeof d.analyzed_url==='string'?<p>Проверяемый URL: {d.analyzed_url}</p>:null}{number(d.website_score)!==null?<p>Website Score: <strong>{d.website_score}</strong> / 100</p>:null}<h3>Журнал выполнения</h3>{d.events?.length?<ol className="job-events">{d.events.map((event,index)=><li key={index}>{event}</li>)}</ol>:<p className="caption">События ещё не записаны.</p>}</section>:null}
        </div>
      </article>;
    })}</div>
    {!rows.length?<div className="empty-state"><h2>{visibleJobs.length?'Нет заданий по выбранным условиям':'История пока пуста'}</h2><p>Запустите поиск или импорт компаний. Задания появятся здесь.</p></div>:null}
  </>;
}
