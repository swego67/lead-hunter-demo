import {DemoShareCard} from './DemoShareCard';
import {useEffect,useRef,useState} from 'react';
import {request,RequestError} from './api';
import type {CompanyDetail} from './types';
import type {Mutation} from './navigation';
import {messageOf} from './navigation';
import {writeClipboard} from './clipboard';
import {operationId} from './publicationTypes';
import {externalDemo,externalWrite,publicDemoUrl} from './externalDemoTypes';
import type {ExternalDemo} from './externalDemoTypes';
import {formatTime} from './formatting';

export function ExternalDemoPanel({company:c,visible,blocked,mutate,onActivity,onBusy}:{company:CompanyDetail;visible:boolean;blocked:boolean;mutate:Mutation;onActivity:(v:{dirty:boolean;busy:boolean})=>void;onBusy:(v:boolean)=>void}){
  const [data,setData]=useState<ExternalDemo|null>(null),[url,setUrl]=useState(''),[version,setVersion]=useState(c.demo_versions[0]?.version??0),[reviewed,setReviewed]=useState(false);
  const [reading,setReading]=useState(false),[writing,setWriting]=useState(false),[needsRead,setNeedsRead]=useState(false),[error,setError]=useState(''),[notice,setNotice]=useState('');
  const alive=useRef(false),lock=useRef(false),pending=useRef<AbortController|null>(null),lastKey=useRef<string|undefined>(undefined),base=useRef(JSON.stringify(['',version])),dirtyRef=useRef(false),input=useRef<HTMLInputElement>(null),err=useRef<HTMLParagraphElement>(null);
  const dirty=JSON.stringify([url,version])!==base.current||reviewed||needsRead;dirtyRef.current=dirty;
  useEffect(()=>{onActivity({dirty,busy:writing});},[dirty,writing,onActivity]);
  useEffect(()=>{alive.current=true;return()=>{alive.current=false;pending.current?.abort();onActivity({dirty:false,busy:false});};},[]);
  useEffect(()=>{if(error&&visible)err.current?.focus();},[error,visible]);
  function adopt(d:ExternalDemo){const u=d.current?.url??'',v=d.current?.version??c.demo_versions[0]?.version??0;setUrl(u);setVersion(v);base.current=JSON.stringify([u,v]);setReviewed(false);}
  async function read(explicit=false){
    if(lock.current)return;pending.current?.abort();const controller=new AbortController();pending.current=controller;setReading(true);setError('');
    try{const d=externalDemo(await request(`/api/companies/${c.id}/external-demo`+(lastKey.current?'?operation_id='+lastKey.current:''),undefined,controller.signal),c.id,lastKey.current);
      if(controller.signal.aborted||!alive.current)return;
      setData(d);setNeedsRead(false);setReviewed(false);
      if(!dirtyRef.current)adopt(d);
      if(explicit)setNotice(d.operation?'Прежняя операция найдена. Показан сохранённый адрес; ваш ввод оставлен для сравнения.':'Состояние прочитано. Ваш ввод оставлен; проверьте его и подтвердите перед сохранением.');
    }catch(e){if(!controller.signal.aborted&&alive.current)setError(messageOf(e));}
    finally{if(!controller.signal.aborted&&alive.current)setReading(false);}
  }
  useEffect(()=>{if(visible)void read();else{pending.current?.abort();setReading(false);}return()=>pending.current?.abort();},[visible,c.id]);
  async function save(action:'set'|'remove'){
    if(lock.current||blocked||reading||needsRead||!data)return;
    if(action==='set'&&(!reviewed||!publicDemoUrl(url.trim())||!c.demo_versions.some(v=>v.version===version))){setError('Выберите версию, публичный HTTPS-адрес и подтвердите проверку.');return;}
    if(action==='remove'&&!confirm('Убрать адрес из Lead Hunter и автоподстановки? Сам сайт останется на хостинге; удалить его можно в панели провайдера.'))return;
    let key:string;try{key=operationId();}catch{setError('Не удалось подготовить запись. Обновите окно.');return;}
    lock.current=true;setWriting(true);onBusy(true);setError('');setNotice('');pending.current?.abort();lastKey.current=key;
    try{const d=externalWrite(await mutate(`/api/companies/${c.id}/external-demo`,{action,expected_revision:data.revision,operation_id:key,confirm:true,...(action==='set'?{url:url.trim(),version}:{})}),c.id,key);
      if(!alive.current)return;setData(d);adopt(d);setNotice(action==='set'?'Внешний адрес версии записан. Он будет подставлен при выборе компании в сообщениях. Сайт не загружался и автоматически не проверялся.':'Адрес убран из автоподстановки. Внешний сайт не удалялся.');
    }catch(e){if(!alive.current)return;setNeedsRead(true);setError((!(e instanceof RequestError)||e.uncertain?'Ответ не подтверждён: запись могла сохраниться. ':'')+messageOf(e)+' Перечитайте состояние перед следующим действием.');}
    finally{lock.current=false;if(alive.current){setWriting(false);onBusy(false);}}
  }
  async function copy(){if(!data?.current)return;try{await writeClipboard(data.current.url);setNotice('Внешний адрес скопирован. Сообщение не отправлено.');}catch{setNotice('Буфер недоступен. Скопируйте сохранённый адрес из ссылки выше.');}}
  const disabled=blocked||reading||writing;
  return <section className="surface external-demo-panel" aria-label="Опубликованная версия"><h3>Ссылка на размещённое демо</h3><p className="caption">После загрузки сайта на выбранный хостинг откройте его с другого устройства. Затем запишите адрес и именно ту версию, которую загрузили.</p>
    <p role="status" className="react-feedback">{writing?'Записываем адрес…':notice}</p>{error?<p role="alert" className="react-error" ref={err} tabIndex={-1}>{error}</p>:null}
    {data?.current?<div className="workspace-note"><strong>Записана версия {data.current.version}</strong><p><a className="text-link" href={data.current.url} target="_blank" rel="noreferrer">{data.current.url}</a></p><p className="caption">Подтверждено вами {formatTime(data.current.confirmed_at)}. Автоматической проверки доступности нет.</p>{data.latest_version>data.current.version?<p className="notice amber-note">В Lead Hunter уже есть версия {data.latest_version}. На хостинге записана версия {data.current.version}; новая версия не загружается автоматически.</p>:null}{!data.available?<p className="notice amber-note">Компания вне работы. Ссылка не подставляется в сообщения, но сайт может оставаться в интернете.</p>:null}<div className="form-actions"><button className="button secondary" disabled={disabled||needsRead} onClick={()=>void copy()}>Скопировать внешний адрес</button><button className="button danger" disabled={disabled||needsRead} onClick={()=>void save('remove')}>Убрать запись адреса</button></div></div>:data?<p className="caption">Опубликованный адрес пока не записан.</p>:null}
    {c.demo_versions.length?<form className="react-crm-form" onSubmit={e=>{e.preventDefault();void save('set');}}><fieldset disabled={disabled||needsRead||c.lifecycle!=='active'}><label>Внешний HTTPS-адрес<input ref={input} aria-label="Внешний HTTPS-адрес" type="url" autoComplete="off" maxLength={2048} placeholder="https://your-demo.netlify.app/" value={url} onChange={e=>{setUrl(e.target.value);setReviewed(false);}}/></label><label>Размещённая версия<select aria-label="Размещённая версия" value={version} onChange={e=>{setVersion(Number(e.target.value));setReviewed(false);}}>{c.demo_versions.map(v=><option key={v.version} value={v.version}>Версия {v.version} · {v.config.title}</option>)}</select></label><label className="react-publication-consent"><input type="checkbox" checked={reviewed} onChange={e=>setReviewed(e.target.checked)}/>Я открыл внешний сайт и сверил его с выбранной версией.</label></fieldset><button className="button primary" disabled={disabled||needsRead||!data||!reviewed||!publicDemoUrl(url.trim())||c.lifecycle!=='active'}>Записать внешний адрес</button></form>:null}
    <div className="form-actions"><button className="button secondary" disabled={blocked||writing||reading} onClick={()=>void read(true)}>Перечитать внешний адрес</button>{data&&dirty?<button className="text-link" disabled={disabled} onClick={()=>{adopt(data);setNotice('Загружен последний прочитанный адрес.');}}>Загрузить записанный адрес</button>:null}</div>
    {data?.current&&data.available?<DemoShareCard key={`${c.id}:${data.revision}`} id={c.id} revision={data.revision} version={data.current.version} url={data.current.url} disabled={disabled||needsRead||!visible}/>:null}
    {data?.history.length?<details><summary>История адресов · {data.history.length}</summary><ol>{data.history.map(h=><li key={h.revision}>{h.action==='set'?`Версия ${h.version} · ${h.url}`:'Адрес убран'} · {formatTime(h.confirmed_at)}</li>)}</ol></details>:null}
    <p className="caption">Сохранение адреса не публикует, не обновляет и не удаляет сайт. Уже сохранённые черновики не меняются. Удаление внешней копии выполняется у провайдера.</p>
  </section>;
}
