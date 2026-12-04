import {useEffect,useRef,useState} from 'react';
import type {RefObject} from 'react';
import {companyDetail,request,RequestError} from './api';
import type {CompanyDetail} from './types';
import {ContactLinks,contactLabels,socialKinds} from './ContactLinks';
type Form={links:{kind:string;url:string}[];email:string;phones:string};
const fields=(c:CompanyDetail):Form=>({links:(c.parser_data?.contacts??[]).map(x=>({kind:x.kind,url:x.url})),email:c.parser_data?.email??'',phones:c.phone});
export function ContactEditor({company:c,locked,onUpdate,activity,onBusy,mutate}:{company:CompanyDetail;locked:boolean;onUpdate:(c:CompanyDetail)=>void;activity:RefObject<{dirty:boolean;busy:boolean}>;onBusy:(b:boolean)=>void;mutate:(path:string,payload:unknown)=>Promise<Record<string,unknown>>}){
  const [open,setOpen]=useState(false),[form,setForm]=useState(()=>fields(c)),[busy,setBusy]=useState(false),[error,setError]=useState(''),[notice,setNotice]=useState(''),[uncertain,setUncertain]=useState(false),[observed,setObserved]=useState<CompanyDetail|null>(null);
  const base=useRef(JSON.stringify(fields(c))),revision=useRef(c.contact_revision??''),pending=useRef<Record<string,unknown>|null>(null),alive=useRef(true),lock=useRef(false);
  const dirty=JSON.stringify(form)!==base.current;
  useEffect(()=>{alive.current=true;return()=>{alive.current=false;};},[]);
  useEffect(()=>{activity.current={dirty:dirty||uncertain,busy};onBusy(busy);return()=>{activity.current={dirty:false,busy:false};};},[dirty,uncertain,busy,activity,onBusy]);
  useEffect(()=>{if(!dirty&&!lock.current&&!uncertain){const next=fields(c);base.current=JSON.stringify(next);revision.current=c.contact_revision??'';setForm(next);}},[c.contact_revision]);
  function adopt(next:CompanyDetail){const f=fields(next);base.current=JSON.stringify(f);revision.current=next.contact_revision??'';setForm(f);pending.current=null;setUncertain(false);setObserved(null);onUpdate(next);}
  async function save(){
    if(lock.current||locked||!revision.current)return;lock.current=true;setBusy(true);setError('');
    pending.current??={...form,revision:revision.current,operation_id:crypto.randomUUID().replaceAll('-','')};
    try{const result=await mutate(`/api/companies/${c.id}/contacts`,pending.current);if(alive.current){adopt(companyDetail(result,c.id));setNotice('Контакты сохранены. Поиск, база и сообщения используют одну карточку.');}}
    catch(e){if(alive.current){const unknown=!(e instanceof RequestError)||e.uncertain;setUncertain(unknown);if(!unknown)pending.current=null;setError(e instanceof Error?e.message:'Не удалось сохранить контакты');}}
    finally{lock.current=false;if(alive.current)setBusy(false);}
  }
  async function inspect(){if(lock.current)return;lock.current=true;setBusy(true);setError('');try{const result=companyDetail(await request(`/api/companies/${c.id}`),c.id);if(alive.current)setObserved(result);}catch(e){if(alive.current)setError(e instanceof Error?e.message:'Не удалось прочитать контакты');}finally{lock.current=false;if(alive.current)setBusy(false);}}
  const disabled=busy||locked||uncertain;
  return <section className="contact-workspace" aria-label="Контакты компании"><div className="parser-run-heading"><div><p className="eyebrow">Каналы связи</p><h3>Все доступные контакты</h3></div><button className="button secondary" aria-expanded={open} onClick={()=>setOpen(v=>!v)}>{open?'Свернуть редактор':'Редактировать контакты'}</button></div>
    <ContactLinks company={c} expanded/>
    <p className="caption">VK · MAX · Instagram · Telegram · WhatsApp · почта · телефон и другие опубликованные каналы.</p>
    {open?<div className="contact-editor"><fieldset disabled={disabled}><legend>Укажите найденные вами контакты</legend><label>Телефоны через точку с запятой<input aria-label="Телефоны компании" value={form.phones} maxLength={100} onChange={e=>setForm({...form,phones:e.target.value})}/></label><label>Электронная почта<input aria-label="Почта компании" value={form.email} maxLength={1000} onChange={e=>setForm({...form,email:e.target.value})}/></label>
      {form.links.map((link,i)=><div className="contact-editor-row" key={i}><select aria-label={`Сеть контакта ${i+1}`} value={link.kind} onChange={e=>setForm({...form,links:form.links.map((v,n)=>n===i?{...v,kind:e.target.value}:v)})}>{socialKinds.map(k=><option key={k} value={k}>{contactLabels[k]}</option>)}</select><input aria-label={`Ссылка контакта ${i+1}`} type="url" placeholder="https://…" value={link.url} maxLength={1500} onChange={e=>setForm({...form,links:form.links.map((v,n)=>n===i?{...v,url:e.target.value}:v)})}/><button className="icon-button" aria-label={`Удалить контакт ${i+1}`} onClick={()=>setForm({...form,links:form.links.filter((_,n)=>n!==i)})}>×</button></div>)}
      <button className="button secondary" disabled={form.links.length>=40} onClick={()=>setForm({...form,links:[...form.links,{kind:'vk',url:''}]})}>Добавить ссылку</button></fieldset>
      <p className="caption">Ссылку скопируйте из профиля компании. Ручной ввод не подтверждает её принадлежность. Изменение не затрагивает историю и версии демо.</p>
      <div className="form-actions"><button className="button primary" disabled={busy||locked||(!dirty&&!uncertain)} onClick={()=>void save()}>{uncertain?'Проверить операцию сохранения':'Сохранить контакты'}</button><button className="button secondary" disabled={busy} onClick={()=>void inspect()}>Перечитать сохранённые контакты</button></div>
      {observed?<div className="evidence-box"><h4>Сохранено сейчас</h4><ContactLinks company={observed} expanded/><button className="button secondary" onClick={()=>{if(dirty&&!confirm('Заменить ваш ввод сохранёнными контактами?'))return;adopt(observed);setNotice('Загружены сохранённые контакты.');}}>Загрузить сохранённые контакты в редактор</button></div>:null}
    </div>:null}{error?<p className="react-error" role="alert">{error}{uncertain?' Ответ потерян: повторяется только та же операция; новые правки временно заблокированы.':''}</p>:null}<p className="react-feedback" role="status">{dirty?'Контакты изменены, но ещё не сохранены. ':''}{notice}</p>
    {c.fact_sources?.['parser_data.contacts']?<p className="caption">{c.fact_sources['parser_data.contacts'].method} · {new Date(c.fact_sources['parser_data.contacts'].fetched_at).toLocaleString('ru-RU')}</p>:null}
  </section>;
}
