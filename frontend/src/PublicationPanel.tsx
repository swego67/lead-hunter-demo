import {HostedDemoPanel} from './HostedDemoPanel';
import {writeClipboard} from './clipboard';
import { useEffect, useRef, useState } from 'react';
import type { RefObject } from 'react';
import { request, RequestError } from './api';
import type { CompanyDetail } from './types';
import type { Mutation } from './navigation';
import { messageOf } from './navigation';
import type { EditorActivity } from './navigation';
import { formatTime } from './formatting';
import { DemoPreview } from './DemoPreview';
import { linkStateLabels, operationId, publication, publicationWrite } from './publicationTypes';
import type { Publication } from './publicationTypes';
import {ExternalDemoPanel} from './ExternalDemoPanel';

function savedDisclosure(key:string){try{return localStorage.getItem(key)==='1';}catch{return false;}}
export function PublicationPanel({company:c,visible,workspaceBusy,mutate,activity,onBusy,onDemo,onLinksChanged,draftDirty}:{company:CompanyDetail;visible:boolean;workspaceBusy:boolean;mutate:Mutation;activity:RefObject<EditorActivity>;onBusy:(busy:boolean)=>void;onDemo:()=>void;onLinksChanged:()=>void;draftDirty:boolean}){
  const [hostedActivity,setHostedActivity]=useState({dirty:false,busy:false});
  const [exportReviewed,setExportReviewed]=useState(false);
  const [advancedOpen,setAdvancedOpen]=useState(()=>savedDisclosure('lh:access-advanced')),[localOpen,setLocalOpen]=useState(()=>savedDisclosure('lh:access-local'));
  function disclosure(key:string,value:boolean,set:(value:boolean)=>void){set(value);try{localStorage.setItem(key,value?'1':'0');}catch{/* UI preferences may be unavailable in private mode. */}}
  const [externalActivity,setExternalActivity]=useState({dirty:false,busy:false});
  const [data,setData]=useState<Publication|null>(null),[version,setVersion]=useState(c.demo_versions[0]?.version??0),[hours,setHours]=useState('24'),[reviewed,setReviewed]=useState(false);
  const [writing,setWriting]=useState(false),[reading,setReading]=useState(false),[uncertain,setUncertain]=useState(false),[needsRead,setNeedsRead]=useState(false),[error,setError]=useState(''),[message,setMessage]=useState('');
  const base=useRef({version,hours}),locked=useRef(false),pending=useRef<AbortController|null>(null),alive=useRef(false),lastOperation=useRef<string|undefined>(undefined),errorNode=useRef<HTMLParagraphElement>(null),linkInput=useRef<HTMLInputElement>(null);
  const dirty=version!==base.current.version||hours!==base.current.hours||reviewed||needsRead;
  const draftRef=useRef(dirty),dataRef=useRef(data);draftRef.current=dirty;dataRef.current=data;
  useEffect(()=>{setExportReviewed(false);},[version]);
  const selected=c.demo_versions.find(v=>v.version===version);
  useEffect(()=>{if(!version&&c.demo_versions[0]){base.current.version=c.demo_versions[0].version;setVersion(c.demo_versions[0].version);}},[version,c.demo_versions]);
  useEffect(()=>{activity.current={dirty:dirty||externalActivity.dirty||hostedActivity.dirty,busy:writing||externalActivity.busy||hostedActivity.busy};return()=>{activity.current={dirty:false,busy:false};};},[activity,dirty,writing,externalActivity,hostedActivity]);
  useEffect(()=>{alive.current=true;return()=>{alive.current=false;pending.current?.abort();};},[]);
  useEffect(()=>{if(error&&visible)errorNode.current?.focus();},[error,visible]);
  async function read(explicit=false){
    if(locked.current||!explicit&&needsRead)return;
    pending.current?.abort();const controller=new AbortController();pending.current=controller;setReading(true);setError('');
    try{
      const key=lastOperation.current,next=publication(await request(`/api/companies/${c.id}/publication`+(key?'?operation_id='+key:''),undefined,controller.signal),c.id,key);
      if(controller.signal.aborted||!alive.current)return;
      if(!explicit&&draftRef.current&&dataRef.current&&next.revision!==dataRef.current.revision){setNeedsRead(true);setMessage('Доступ изменился в другом окне. Ваш выбор сохранён. Прочитайте состояние и подтвердите действие заново.');return;}
      setData(next);if(explicit){setReviewed(false);setNeedsRead(false);}
      if(uncertain){setUncertain(false);setMessage(next.operation?'Операция найдена в журнале. Показан текущий доступ; повтор не выполнялся.':'Ответ прежнего действия пока не подтверждён. Показано текущее состояние. Новое действие потребует нового подтверждения.');}
      else setMessage('Состояние доступа прочитано. Другие редакторы не изменены.');
    }catch(e){if(!controller.signal.aborted&&alive.current)setError(messageOf(e));}
    finally{if(!controller.signal.aborted&&alive.current)setReading(false);}
  }
  useEffect(()=>{if(visible)void read();else{pending.current?.abort();setReading(false);}return()=>pending.current?.abort();},[visible,c.id]);
  async function write(action:'activate'|'revoke'|'delete'){
    if(locked.current||workspaceBusy||reading||needsRead||!data)return;
    if(action==='activate'&&(!selected||!reviewed)){setError('Выберите сохранённую версию и подтвердите проверку материалов.');return;}
    if(action==='activate'&&(!/^\d{1,3}$/.test(hours)||Number(hours)<1||Number(hours)>720)){setError('Укажите срок от 1 до 720 часов.');return;}
    if(action!=='activate'&&!confirm(action==='delete'?'Удалить все созданные ссылки этой компании? Прежние адреса останутся недоступны. Сохранённые версии демо и CRM останутся.':'Снять локальный доступ? Для нового доступа потребуется новая ссылка.'))return;
    if(action==='activate'&&data.current?.state==='active'&&!confirm('Заменить действующую локальную ссылку выбранной версией? Прежний адрес перестанет открываться.'))return;
    let key:string;try{key=operationId();}catch{setError('Не удалось подготовить ключ операции. Обновите браузер; запись не запускалась.');return;}
    locked.current=true;activity.current={dirty,busy:true};setWriting(true);onBusy(true);setError('');setMessage('');pending.current?.abort();lastOperation.current=key;
    const payload={action,expected_revision:data.revision,operation_id:key,confirm:true,...(action==='activate'?{version,hours:Number(hours)}:{})};
    try{
      const next=publicationWrite(await mutate(`/api/companies/${c.id}/publication`,payload),c.id,key);
      if(!alive.current)return;
      setData(next);setReviewed(false);if(action==='activate')base.current={version,hours};
      setMessage(next.operation?.applied_revision!==next.revision?'Действие выполнено, затем доступ изменился. Показано текущее состояние.':action==='activate'?'Локальная ссылка включена. В интернете демо не публиковалось.':action==='revoke'?'Локальный доступ снят.':'Все локальные ссылки удалены. Сохранённые версии демо остались.');
    }catch(e){if(!alive.current)return;const unknown=!(e instanceof RequestError)||e.uncertain;setUncertain(unknown);setNeedsRead(true);setError(unknown?'Исход действия не подтверждён: оно могло сохраниться. Перечитайте состояние; автоматического повтора нет. '+messageOf(e):messageOf(e)+' Перечитайте состояние перед новым действием.');}
    finally{locked.current=false;if(alive.current){activity.current={dirty,busy:false};setWriting(false);onBusy(false);}}
  }
  async function copy(){if(!data?.url)return;try{await writeClipboard(data.url);setMessage('Локальная ссылка скопирована. Она доступна только на этом компьютере.');}catch{linkInput.current?.focus();linkInput.current?.select();setMessage('Буфер недоступен. Скопируйте выделенную локальную ссылку вручную.');}}
  const disabled=writing||workspaceBusy||reading||externalActivity.busy||hostedActivity.busy;
  return <section className="react-publication-panel" aria-label="Доступ к демо">
    <HostedDemoPanel company={c} visible={visible} blocked={writing||reading||workspaceBusy||externalActivity.busy} onActivity={setHostedActivity} onBusy={onBusy} onLinksChanged={onLinksChanged} publishBlocked={draftDirty}/><details className="access-advanced" open={advancedOpen} onToggle={e=>{if(e.target===e.currentTarget)disclosure('lh:access-advanced',e.currentTarget.open,setAdvancedOpen);}}><summary>ZIP, внешний хостинг и локальная ссылка</summary>
    <section className="surface" aria-label="Внешний хостинг"><h3>Разместить демо в интернете</h3><p className="caption">Скачайте точную сохранённую версию с фотографиями внутри HTML. Архив подходит для ручной загрузки на статический хостинг. Скачивание не публикует сайт.</p>{c.demo_versions.length?<><label>Версия для выгрузки<select aria-label="Версия для выгрузки" value={version} onChange={e=>setVersion(Number(e.target.value))}>{c.demo_versions.map(v=><option key={v.version} value={v.version}>Версия {v.version} · {v.config.title}</option>)}</select></label><label className="react-publication-consent"><input type="checkbox" checked={exportReviewed} onChange={e=>setExportReviewed(e.target.checked)}/>Я проверил выбранную версию и права на материалы для внешнего размещения.</label><a className="button primary" aria-disabled={!exportReviewed} tabIndex={exportReviewed?0:-1} href={exportReviewed?`/demo-export/${c.id}?version=${version}`:undefined} download>Скачать сайт для хостинга · ZIP</a></>:<button className="button secondary" onClick={onDemo}>Открыть редактор и сохранить демо</button>}<p className="caption">Внутри: index.html, защитные заголовки, контрольная сумма и инструкция Netlify/Cloudflare. Vercel Hobby предназначен для личного некоммерческого использования. Доступность площадки и её условия проверяются отдельно.</p><p className="notice amber-note">Внешняя публикация — отдельная копия. Срок и отключение локальной ссылки не удаляют её: обновляйте и снимайте сайт в панели хостинга.</p></section>
<ExternalDemoPanel company={c} visible={visible} blocked={writing||reading||workspaceBusy||hostedActivity.busy} mutate={mutate} onActivity={setExternalActivity} onBusy={onBusy}/>
    <details className="demo-local-tools" open={localOpen} onToggle={e=>{if(e.target===e.currentTarget)disclosure('lh:access-local',e.currentTarget.open,setLocalOpen);}}><summary>Локальная проверка на этом компьютере</summary>
    <h4>Доступ к сохранённой версии</h4>
    <p className="react-local-badge">Локальная ссылка работает только на этом компьютере, пока запущен Lead Hunter. Для отправки клиенту создайте публичную ссылку с таймером выше или укажите адрес своего хостинга.</p>
    <div className="form-actions"><button className="button secondary" disabled={writing||workspaceBusy} onClick={()=>void read(true)}>{reading?'Читаем состояние…':'Прочитать состояние доступа'}</button></div>
    <p className="react-feedback" role="status">{writing?'Сохраняем доступ…':dirty?'Есть неподтверждённые изменения доступа. ':''}{message}</p>
    {error?<p ref={errorNode} tabIndex={-1} className="react-error" role="alert">{error}</p>:null}
    {data?<p className="caption">Состояние на {formatTime(data.checked_at)}. Срок проверяется сервером при каждом открытии.</p>:null}
    {data?.current?<div className="react-publication-current"><h4>{linkStateLabels[data.current.state]}</h4><dl className="facts"><div><dt>Версия</dt><dd>{data.current.version??'Связь с версией удалена'}</dd></div><div><dt>Срок до</dt><dd>{formatTime(data.current.expires_at)}</dd></div></dl>
      {data.url?<><label>Локальный адрес<input ref={linkInput} aria-label="Локальный адрес" name="local_demo_url" autoComplete="off" readOnly value={data.url}/></label><div className="form-actions">{!needsRead?<a className="button secondary" href={data.url} target="_blank" rel="noopener noreferrer">Открыть локальное демо ↗</a>:<span className="caption">Доступ по прежнему адресу требует проверки.</span>}<button className="button secondary" disabled={disabled||needsRead} onClick={()=>void copy()}>Скопировать локальную ссылку</button></div></>:null}
      <div className="form-actions"><button className="button secondary" disabled={disabled||needsRead||data.current.state==='deleted'} onClick={()=>void write('revoke')}>Снять локальный доступ</button><button className="button danger" disabled={disabled||needsRead||data.current.state==='deleted'} onClick={()=>void write('delete')}>Удалить локальные ссылки</button></div>
    </div>:data?<p className="caption">Для этой компании локальная ссылка ещё не создавалась.</p>:<p className="caption">{reading?'Загружаем доступ…':'Состояние доступа ещё не прочитано.'}</p>}
    {c.demo_versions.length?<form className="react-crm-form" onSubmit={e=>{e.preventDefault();void write('activate');}}>
      <label>Версия для доступа<select aria-label="Версия для доступа" name="publication_version" autoComplete="off" disabled={disabled||needsRead} value={version} onChange={e=>{setVersion(Number(e.target.value));setReviewed(false);}}>{c.demo_versions.map(v=><option key={v.version} value={v.version}>Версия {v.version} · {formatTime(v.created_at)} · {v.config.title}</option>)}</select></label>
      <div className="duration-presets" aria-label="Быстрый срок доступа">{[[1,'1 час'],[3,'3 часа'],[24,'1 день'],[168,'Неделя']].map(([value,label])=><button type="button" className="button secondary" key={value} aria-pressed={hours===String(value)} disabled={disabled||needsRead} onClick={()=>{setHours(String(value));setReviewed(false);}}>{label}</button>)}</div><label>Срок доступа в часах<input aria-label="Срок доступа в часах" name="publication_hours" autoComplete="off" type="number" min="1" max="720" step="1" required value={hours} disabled={disabled||needsRead} onChange={e=>{setHours(e.target.value);setReviewed(false);}}/></label>
      <p className="caption">От 1 часа до 30 дней. Срок задаётся сервером. Адрес локального теста может измениться после перезапуска.</p>
      {selected?<details className="react-publication-review"><summary>Проверить содержимое версии {selected.version}</summary><p>{selected.company.name} · {selected.company.city}</p><h4>{selected.config.title}</h4><p>{selected.config.description}</p><p className="caption">Контакты: {selected.config.phone||'телефон не указан'}; {selected.config.address||'адрес не указан'}. Услуг: {selected.config.services.length}. Внутренние заметки и черновики сюда не входят.</p>{visible?<DemoPreview url={`/preview/${c.id}?version=${selected.version}`} title="Версия перед включением доступа"/>:null}</details>:null}
      <label className="react-publication-consent"><input name="publication_reviewed" type="checkbox" required checked={reviewed} disabled={disabled||needsRead} onChange={e=>setReviewed(e.target.checked)}/>Я проверил выбранную версию и разрешённые материалы для демонстрации.</label>
      <button className="button primary" disabled={disabled||needsRead||!data||c.lifecycle!=='active'}>Включить локальную ссылку</button>
      {c.lifecycle!=='active'?<p className="caption">Сначала верните компанию в работу. Архив и корзина снимают доступ к её ссылкам.</p>:null}
    </form>:<p className="caption">Сначала сохраните демо в редакторе. Несохранённый макет не получает ссылку.</p>}
    {data?.history.length?<details><summary>Последние локальные ссылки · {data.history.length}</summary><ol className="react-publication-history">{data.history.map(item=><li key={item.token}><strong>{linkStateLabels[item.state]}</strong><p>Версия {item.version??'удалена'} · создано {formatTime(item.created_at)} · срок до {formatTime(item.expires_at)}</p></li>)}</ol></details>:null}
    <p className="caption">Снятие локального доступа прекращает новые открытия локальной ссылки. Уже открытые страницы и полученные копии отозвать нельзя.</p>
    </details>
  </details>
  </section>;
}
