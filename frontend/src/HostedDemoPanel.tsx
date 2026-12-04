import {useEffect,useRef,useState} from 'react';
import type {CompanyDetail} from './types';
import {request} from './api';
import {AccessTimer} from './ClientLinks';
import {messageOf,pageLink} from './navigation';
import {writeClipboard} from './clipboard';
type Link={id:string;version:number;hours:number;status:string;url:string;expires_at:string};
export function HostedDemoPanel({company:c,visible,blocked,onActivity,onBusy,onLinksChanged,publishBlocked}:{company:CompanyDetail;visible:boolean;blocked:boolean;onActivity:(v:{dirty:boolean;busy:boolean})=>void;onBusy:(v:boolean)=>void;onLinksChanged:()=>void;publishBlocked:boolean}){
 const [configured,setConfigured]=useState<boolean|null>(null),[links,setLinks]=useState<Link[]>([]),[version,setVersion]=useState(c.demo_versions[0]?.version??0),[hours,setHours]=useState(24),[reviewed,setReviewed]=useState(false),[busy,setBusy]=useState(false),[error,setError]=useState(''),[notice,setNotice]=useState(''),[uncertain,setUncertain]=useState(false);
 const latest=useRef(c.demo?.version??0);
 const pending=useRef<{operation_id:string;version:number;hours:number;confirm:boolean}|null>(null),alive=useRef(false),lock=useRef(false);
 useEffect(()=>{alive.current=true;return()=>{alive.current=false;onActivity({dirty:false,busy:false});};},[]);
 useEffect(()=>{onActivity({dirty:reviewed||uncertain,busy});},[reviewed,uncertain,busy,onActivity]);
 useEffect(()=>{
  const previous=latest.current;
  latest.current=c.demo?.version??0;
  if(!pending.current&&latest.current!==previous){
   setVersion(current=>!current||current===previous?latest.current:current);
   setReviewed(false);
  }
 },[c.demo?.version]);
 async function load(){const r=await request(`/api/companies/${c.id}/hosted-demos`);if(alive.current){setConfigured(r.configured===true);const items=r.links as Link[];setLinks(items);const unfinished=items.find(v=>v.status==='pending');if(unfinished&&!pending.current){pending.current={operation_id:unfinished.id,version:unfinished.version,hours:unfinished.hours,confirm:true};setVersion(unfinished.version);setHours(unfinished.hours);setUncertain(true);setReviewed(false);setNotice('Проверьте результат предыдущей публикации.');}}}
 useEffect(()=>{if(visible)void load().catch(e=>{if(alive.current)setError(messageOf(e));});},[visible,c.id]);
 async function publish(){
  if(lock.current||blocked||publishBlocked&&!pending.current||!reviewed&&!pending.current)return;lock.current=true;setBusy(true);onBusy(true);setError('');
  try{
   pending.current??={operation_id:crypto.randomUUID().replaceAll('-',''),version,hours,confirm:true};
   await request('/api/companies/'+c.id+'/hosted-demos',pending.current);
   pending.current=null;
   onLinksChanged();
   if(alive.current){setNotice('Ссылка готова.');setReviewed(false);setUncertain(false);try{await load();}catch{setError('Ссылка создана. Не удалось обновить список; откройте вкладку ещё раз.');}}
  }catch(e){
   if(alive.current){setError(messageOf(e));
    try{const r=await request(`/api/companies/${c.id}/hosted-demos`);const items=r.links as Link[];setLinks(items);const saved=items.find(v=>v.id===pending.current?.operation_id);if(saved?.status==='published'){onLinksChanged();setNotice('Ссылка готова.');setReviewed(false);setUncertain(false);pending.current=null;}else if(saved?.status==='pending'){setUncertain(true);}else{pending.current=null;setUncertain(false);}}
    catch{setUncertain(true);}
   }
  }finally{lock.current=false;if(alive.current){setBusy(false);onBusy(false);}}
 }
 async function revoke(id:string){if(lock.current||blocked)return;lock.current=true;setBusy(true);onBusy(true);setError('');try{await request(`/api/companies/${c.id}/hosted-demos/${id}/revoke`,{confirm:true});onLinksChanged();await load();setNotice('Доступ закрыт.');}catch(e){setError(messageOf(e));}finally{lock.current=false;if(alive.current){setBusy(false);onBusy(false);}}}
 const disabled=busy||blocked;
 return <section className="surface hosted-demo-panel site-delivery" aria-label="Публичная ссылка с таймером">
  <h3>Ссылка для клиента</h3>
  {error?<p role="alert" className="react-error">{error}</p>:null}
  {notice?<p role="status" className="react-feedback">{notice}</p>:null}
  {configured===null?<small className="caption">Загружаем доступ…</small>:!configured?
    <p className="caption">Для публичной ссылки <a className="text-link" href={pageLink('settings')}>подключите хостинг в настройках</a>.</p>:
    c.demo_versions.length?<div className="site-delivery-form">
      <label>Версия<select value={version} disabled={disabled||uncertain} onChange={e=>{setVersion(Number(e.target.value));setReviewed(false);}}>{c.demo_versions.map(v=><option key={v.version} value={v.version}>Версия {v.version} · {v.config.title}</option>)}</select></label>
      <label>Срок просмотра, часов<input type="number" min={1} max={720} value={hours} disabled={disabled||uncertain} onChange={e=>{setHours(Number(e.target.value));setReviewed(false);}}/></label>
      <label className="select-all"><input type="checkbox" checked={reviewed} disabled={disabled||uncertain} onChange={e=>setReviewed(e.target.checked)}/>Материалы проверены, можно показать клиенту</label>
      <button className="button primary" disabled={disabled||publishBlocked&&!uncertain||!reviewed&&!uncertain||!version||!Number.isInteger(hours)||hours<1||hours>720||c.is_demo||c.lifecycle!=='active'}
        onClick={()=>void publish()}>{busy?'Публикуем…':uncertain?'Проверить публикацию':'Создать публичную ссылку'}</button>
    </div>:null}
  {links.map(link=><article className="hosted-link" key={link.id}>
    <strong>Версия {link.version} · {link.status==='failed'?'Публикация отклонена':link.status==='revoked'?'Доступ снят':link.status==='pending'?'Ожидает подтверждения':'Ссылка создана'}</strong>
    {link.status==='published'?<AccessTimer expiresAt={link.expires_at}>{link.url?<div className="form-actions">
      <a className="button secondary" href={link.url} target="_blank" rel="noreferrer">Открыть ссылку</a>
      <button className="button secondary" onClick={()=>void writeClipboard(link.url).then(()=>setNotice('Ссылка скопирована.')).catch(()=>setError('Не удалось скопировать ссылку'))}>Скопировать ссылку</button>
      <button className="text-link" disabled={disabled} onClick={()=>void revoke(link.id)}>Закрыть доступ</button>
    </div>:null}</AccessTimer>:null}
  </article>)}
 </section>;
}
