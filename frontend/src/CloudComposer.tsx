import {useEffect,useRef,useState} from 'react';
import {request,RequestError,record} from './api';
import {messageOf} from './navigation';
import {templateIds} from './demoTypes';
import type {DemoConfig} from './demoTypes';

type Pending={operation_id:string;service:string;tone:string;confirm:true;mode?:string};
export function CloudComposer({companyId,disabled,begin,finish,apply,onDemo,demoOnly=false,visible=true}:{companyId:number;disabled:boolean;begin:()=>boolean;finish:()=>void;apply:(body:string)=>void;onDemo?:(demo:Partial<DemoConfig>)=>void;demoOnly?:boolean;visible?:boolean}){
 const [service,setService]=useState('Разработка сайта для бизнеса'),[tone,setTone]=useState('friendly');
 const [proposal,setProposal]=useState(''),[operation,setOperation]=useState(''),[running,setRunning]=useState(false),[error,setError]=useState(''),[notice,setNotice]=useState('');
 const [bundle,setBundle]=useState(demoOnly),[extra,setExtra]=useState<Record<string,unknown>>({}),[retryAt,setRetryAt]=useState(0),[tick,setTick]=useState(Date.now());
 const remaining=Math.max(0,Math.ceil((retryAt-tick)/1000));
 useEffect(()=>{if(!retryAt)return;const t=setInterval(()=>setTick(Date.now()),1000);return()=>clearInterval(t);},[retryAt]);
 function waitFor(value:unknown){if(typeof value==='number'&&Number.isFinite(value)&&value>0){setRetryAt(Date.now()+value*1000);setTick(Date.now());}}
 function acceptExtra(value:unknown){if(record(value))setExtra(value);}
 const pending=useRef<Pending|null>(null),alive=useRef(false),serial=useRef(0);
 useEffect(()=>{
  if(!visible)return;alive.current=true;const ticket=serial.current;
  void request(`/api/companies/${companyId}/cloud-message/latest`).then(r=>{
   if(!alive.current||ticket!==serial.current||!record(r.operation))return;
   waitFor(r.retry_after);if(record(r.last_completed)&&typeof r.last_completed.body==='string'){setProposal(r.last_completed.body);acceptExtra(r.last_completed.proposal);}
   const op=r.operation;
   if(op.status==='completed'&&typeof op.body==='string'){setProposal(op.body);acceptExtra(op.proposal);setNotice('Предыдущее предложение восстановлено. Оно не заменяет ваш черновик.');}
   else if(['running','queued'].includes(String(op.status))&&typeof op.id==='string'){setOperation(op.id);setNotice('Есть незавершённая генерация. Проверьте её результат без нового запроса к модели.');}
   else if(typeof op.error==='string'&&op.error)setNotice(op.error);
  }).catch(()=>{});
  return()=>{alive.current=false;};
 },[companyId,visible]);
 async function generate(){
  if(disabled||running||!service.trim()||!begin())return;
  ++serial.current;setRunning(true);setError('');setNotice('');
  let id=operation;
  try{
   if(!id){
    const status=await request('/api/cloud-ai/status');
    waitFor(status.retry_after);if(typeof status.retry_after==='number'&&status.retry_after>0)throw Error('ИИ временно занят. Дождитесь окончания отсчёта; новый запрос не отправлен.');
    if(status.available!==true)throw Error(String(status.message));
    pending.current??={operation_id:crypto.randomUUID().replaceAll('-',''),service:service.trim(),tone,confirm:true,...(bundle?{mode:'offer'}:{})};
    id=pending.current.operation_id;setOperation(id);
    await request(`/api/companies/${companyId}/cloud-message`,pending.current);
   }else if(pending.current){
    // The original POST may have reached the server even when its reply was lost.
    try{await request(`/api/companies/${companyId}/cloud-message/${id}`);}
    catch(e){if(e instanceof RequestError&&e.status===404)await request(`/api/companies/${companyId}/cloud-message`,pending.current);else throw e;}
   }
   let completed=false;
   for(let i=0;i<100&&alive.current;i++){
    const r=await request(`/api/companies/${companyId}/cloud-message/${id}`);
    waitFor(r.retry_after);
    if(r.status==='completed'){
     if(typeof r.body!=='string')throw Error('Не удалось прочитать предложение. Проверьте результат ещё раз.');
     setProposal(r.body);acceptExtra(r.proposal);setOperation('');pending.current=null;completed=true;
     setNotice('Предложение готово. Сравните с вашим текстом и примените, если оно подходит.');break;
    }
    if(['failed','interrupted','rate_limited'].includes(String(r.status))){setOperation('');pending.current=null;throw Error(String(r.error||'Генерация остановлена'));}
    await new Promise(resolve=>setTimeout(resolve,800));
   }
   if(!completed&&alive.current)setNotice('Генерация ещё не подтверждена. Кнопка проверит эту же операцию; новый запрос к модели не создаётся.');
  }catch(e){
   if(alive.current){setError(messageOf(e));if(e instanceof RequestError&&!e.uncertain&&pending.current&&e.status!==404){setOperation('');pending.current=null;}}
  }finally{if(alive.current)setRunning(false);finish();}
 }
 return <section className="cloud-message-composer" aria-label="Облачное предложение">
  <h3>{demoOnly?'ИИ-концепт для этой компании':'Персональное предложение'}</h3>
  <p className="caption">ИИ-помощник использует сведения выбранной компании после вашего нажатия. Полученный вариант остаётся на проверку; отправку клиенту вы контролируете.</p>
  {!operation?<div className="parser-coordinates"><label>Что вы предлагаете<input aria-label="Услуга для ИИ" maxLength={300} disabled={disabled||!!operation} value={service} onChange={e=>setService(e.target.value)}/></label><label>Тон предложения<select aria-label="Тон ИИ-сообщения" disabled={disabled||!!operation} value={tone} onChange={e=>setTone(e.target.value)}><option value="friendly">Дружелюбный</option><option value="business">Деловой</option><option value="short">Коротко и по делу</option></select></label></div>:<p className="caption">Проверяем ранее запущенную операцию, без повторного запроса к модели.</p>}
  {!operation&&!demoOnly?<label className="select-all ai-bundle-choice"><input type="checkbox" checked={bundle} disabled={disabled||running} onChange={e=>setBundle(e.target.checked)}/><span>Сообщение + концепт сайта одним запросом</span></label>:null}
  <button className="button primary" disabled={disabled||!service.trim()||!!remaining} onClick={()=>void generate()}>{remaining?`Повтор через ${Math.floor(remaining/60)}:${String(remaining%60).padStart(2,'0')}`:running?'ИИ готовит предложение…':operation?'Проверить результат ИИ':'Подготовить с ИИ'}</button>
  {remaining?<p className="workspace-note" role="status">Это ограничение бесплатного сервиса. Приложение не повторяет запросы, пока идёт отсчёт. Можно работать с сохранённым текстом.</p>:null}{error?<p role="alert" className={remaining?"workspace-note":"react-error"}>{error}</p>:null}<p role="status" className="react-feedback">{notice}</p>
  {proposal?<section className="ai-proposal" aria-label="Предложение ИИ"><h4>Вариант ИИ</h4><p className="react-message-text">{proposal}</p>{!demoOnly?<button className="button secondary" disabled={disabled} onClick={()=>apply(proposal)}>Перенести в черновик</button>:<a className="button secondary" href={`/react/#company=${companyId}&tab=message`}>Открыть сообщение</a>}<p className="caption">Проверьте факты и тон. Сохранение черновика — отдельное действие.</p></section>:null}
  {record(extra.demo)?<section className="ai-demo-proposal" aria-label="Концепт сайта от ИИ"><h4>Концепт сайта</h4>{typeof extra.strategy==='string'?<p>{extra.strategy}</p>:null}<strong>{String(extra.demo.title||'')}</strong><p>{String(extra.demo.description||'')}</p><p className="caption">Это предложение, а не подтверждённые услуги компании. Проверьте тексты перед публикацией.</p>{onDemo?<button className="button primary" disabled={disabled} onClick={()=>{const d=extra.demo;if(record(d)&&typeof d.title==='string'&&typeof d.description==='string'&&typeof d.template==='string'&&templateIds.includes(d.template as typeof templateIds[number])&&Array.isArray(d.services)&&d.services.every(x=>typeof x==='string'))onDemo(d as Partial<DemoConfig>);}}>Применить концепт к демо</button>:<a className="button secondary" href={`/react/#company=${companyId}&tab=demo`}>Открыть концепт в демо-студии</a>}</section>:null}
 </section>;
}
