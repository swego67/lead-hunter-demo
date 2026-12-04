import {useEffect,useRef,useState} from 'react';
import type {RefObject} from 'react';
import {request,RequestError} from './api';
import {publication,publicationWrite,operationId} from './publicationTypes';
import type {Publication} from './publicationTypes';
import type {CompanyDetail} from './types';
import type {EditorActivity,Mutation} from './navigation';
import {AccessTimer} from './ClientLinks';
import {writeClipboard} from './clipboard';

export function ServerPublicationPanel({company:c,visible,workspaceBusy,mutate,activity,onBusy,onDemo,onLinksChanged,draftDirty}:{company:CompanyDetail;visible:boolean;workspaceBusy:boolean;mutate:Mutation;activity:RefObject<EditorActivity>;onBusy:(busy:boolean)=>void;onDemo:()=>void;onLinksChanged:()=>void;draftDirty:boolean}){
  const [data,setData]=useState<Publication|null>(null),[version,setVersion]=useState(c.demo?.version??0),[hours,setHours]=useState(24),[reviewed,setReviewed]=useState(false),[busy,setBusy]=useState(false),[error,setError]=useState(''),[notice,setNotice]=useState(''),[needsRead,setNeedsRead]=useState(false);
  const latest=useRef(c.demo?.version??0);
  const alive=useRef(true),lock=useRef(false),link=useRef<HTMLInputElement>(null);
  useEffect(()=>{alive.current=true;return()=>{alive.current=false;};},[]);
  useEffect(()=>{
    const previous=latest.current;
    latest.current=c.demo?.version??0;
    if(latest.current!==previous){
      setVersion(current=>!current||current===previous?latest.current:current);
      setReviewed(false);
    }
  },[c.demo?.version]);
  useEffect(()=>{activity.current={dirty:reviewed,busy};return()=>{activity.current={dirty:false,busy:false};};},[activity,reviewed,busy]);
  useEffect(()=>{if(!visible||lock.current)return;const pending=new AbortController();void request(`/api/companies/${c.id}/publication`,undefined,pending.signal).then(result=>{if(!pending.signal.aborted){setData(publication(result,c.id));setNeedsRead(false);}}).catch(e=>{if(!pending.signal.aborted)setError(String(e.message));});return()=>pending.abort();},[visible,c.id]);
  async function read(){if(lock.current)return;lock.current=true;setBusy(true);onBusy(true);try{const next=publication(await request(`/api/companies/${c.id}/publication`),c.id);if(alive.current){setData(next);setNeedsRead(false);setError('');setNotice('Показано сохранённое состояние доступа.');}}catch(e){if(alive.current)setError(e instanceof Error?e.message:'Не удалось прочитать доступ');}finally{lock.current=false;if(alive.current){setBusy(false);onBusy(false);}}}
  async function write(action:'activate'|'revoke'){
    if(lock.current||workspaceBusy||needsRead||!data||action==='activate'&&(draftDirty||!reviewed||!version||!Number.isInteger(hours)||hours<1||hours>720))return;
    if(action==='revoke'&&!confirm('Закрыть доступ по ссылке для клиента?'))return;
    if(action==='activate'&&data.current?.state==='active'&&!confirm('Заменить действующую ссылку? Предыдущий адрес перестанет открываться.'))return;
    lock.current=true;activity.current={dirty:reviewed,busy:true};setBusy(true);onBusy(true);setError('');setNotice('');
    const id=operationId();
    try{const next=publicationWrite(await mutate(`/api/companies/${c.id}/publication`,{action,expected_revision:data.revision,operation_id:id,confirm:true,...(action==='activate'?{version,hours}:{})}),c.id,id);onLinksChanged();if(alive.current){setData(next);setReviewed(false);setNotice(action==='activate'?'Публичная ссылка готова. Отправьте её клиенту.':'Доступ к демо закрыт.');}}
    catch(e){if(alive.current){setNeedsRead(true);setError((e instanceof RequestError&&!e.uncertain?'':'Действие могло сохраниться. ')+(e instanceof Error?e.message:'Не удалось подтвердить действие')+' Проверьте состояние перед повтором.');}}
    finally{lock.current=false;if(alive.current){setBusy(false);onBusy(false);}}
  }
  const disabled=busy||workspaceBusy;
  return <section className="surface server-publication" aria-label="Публичная ссылка с таймером"><h3>Ссылка для клиента</h3><p className="caption">Ссылка действует, пока включён компьютер с сервером.</p>{error?<p role="alert" className="react-error">{error}</p>:null}<p role="status" className="react-feedback">{notice}</p>
    {data?.url&&data.current?<div className="client-current-link"><AccessTimer expiresAt={data.current.expires_at}><label>Ссылка для клиента<input ref={link} readOnly value={data.url}/></label><div className="form-actions"><a className="button secondary" href={data.url} target="_blank" rel="noreferrer">Посмотреть демо ↗</a><button className="button secondary" disabled={disabled||needsRead} onClick={()=>void writeClipboard(data.url!).then(()=>setNotice('Ссылка скопирована.')).catch(()=>{link.current?.select();setNotice('Скопируйте выделенную ссылку вручную.');})}>Скопировать ссылку</button><button className="text-link" disabled={disabled||needsRead} onClick={()=>void write('revoke')}>Закрыть доступ</button></div></AccessTimer></div>:data?.current?<p>Доступ закрыт или срок просмотра завершён.</p>:null}
    {c.demo_versions.length?<div className="react-crm-form"><label>Версия для публикации<select value={version} disabled={disabled} onChange={e=>{setVersion(Number(e.target.value));setReviewed(false);}}>{c.demo_versions.map(v=><option key={v.version} value={v.version}>Версия {v.version} · {v.config.title}</option>)}</select></label><div className="duration-presets">{[[1,'1 час'],[3,'3 часа'],[24,'1 день'],[168,'Неделя']].map(([value,label])=><button className="button secondary" type="button" key={value} aria-pressed={hours===value} disabled={disabled} onClick={()=>{setHours(Number(value));setReviewed(false);}}>{label}</button>)}</div><label>Срок просмотра, часов<input type="number" min={1} max={720} value={hours} disabled={disabled} onChange={e=>{setHours(Number(e.target.value));setReviewed(false);}}/></label><label className="select-all"><input type="checkbox" checked={reviewed} disabled={disabled} onChange={e=>setReviewed(e.target.checked)}/>Материалы проверены, можно показать клиенту</label><button className="button primary" disabled={disabled||draftDirty||!data||needsRead||!reviewed||!version||c.is_demo||c.lifecycle!=='active'||!Number.isInteger(hours)||hours<1||hours>720} onClick={()=>void write('activate')}>Создать публичную ссылку</button><a className="button secondary" href={`/demo-export/${c.id}?version=${version}`} download>Скачать сайт · ZIP</a></div>:<button className="button secondary" onClick={onDemo}>Сначала сохранить демо</button>}
    <div className="form-actions"><button className="text-link" disabled={disabled} onClick={()=>void read()}>Проверить состояние доступа</button><button className="text-link" disabled={disabled} onClick={onDemo}>К макету</button></div>
  </section>;
}
