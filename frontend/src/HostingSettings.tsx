import {useEffect,useRef,useState} from 'react';
import {request} from './api';
import {messageOf} from './navigation';
export function HostingSettings({disabled,onActivity}:{disabled:boolean;onActivity:(v:{dirty:boolean;busy:boolean})=>void}){
 const [url,setUrl]=useState(''),[key,setKey]=useState(''),[configured,setConfigured]=useState(false),[busy,setBusy]=useState(false),[confirmed,setConfirmed]=useState(false),[notice,setNotice]=useState(''),[error,setError]=useState(''),[ready,setReady]=useState(false);
 const base=useRef(''),alive=useRef(false),lock=useRef(false),edited=useRef(false);
 const dirty=ready&&(url!==base.current||!!key);
 useEffect(()=>{alive.current=true;void request('/api/hosting/settings').then(r=>{if(!alive.current||edited.current)return;base.current=String(r.url||'');setUrl(base.current);setConfigured(r.configured===true);setReady(true);}).catch(e=>{if(alive.current){setError(messageOf(e));setReady(true);}});return()=>{alive.current=false;};},[]);
 useEffect(()=>{onActivity({dirty,busy});return()=>onActivity({dirty:false,busy:false});},[dirty,busy,onActivity]);
 async function save(){
  if(disabled||lock.current||!confirmed)return;lock.current=true;setBusy(true);setError('');setNotice('');
  try{const r=await request('/api/hosting/settings',{url:url.trim(),key:key.trim(),confirm:true});if(alive.current){base.current=String(r.url);setUrl(base.current);setKey('');setConfigured(r.configured===true);setConfirmed(false);setNotice('Сервис подключён. Адрес проверен; ключ защищён средствами Windows. Доступ ключа проверяется при публикации.');}}
  catch(e){if(alive.current)setError(messageOf(e));}
  finally{lock.current=false;if(alive.current)setBusy(false);}
 }
 return <section className="hosting-settings" aria-label="Сервис публичных демо"><h2>Публичные демо-ссылки</h2><p>{configured?'Сервис публикации подключён.':'Подключите сервис для передачи демо клиенту по ссылке.'}</p><p className="caption">Текущий сервис поддерживает сроки и отзыв доступа. Для своего хостинга нужен совместимый Lead Hunter Worker; обычная страница Netlify или Vercel такой API не предоставляет.</p><details><summary>Подключить свой сервис</summary><label>Адрес сервиса публикации<input type="url" aria-label="Адрес сервиса публикации" value={url} disabled={disabled||busy||!ready} onChange={e=>{edited.current=true;setUrl(e.target.value);setConfirmed(false);}} placeholder="https://demo.example.com"/></label><label>Ключ публикации<input type="password" aria-label="Ключ публикации" autoComplete="off" value={key} disabled={disabled||busy||!ready} onChange={e=>{edited.current=true;setKey(e.target.value);setConfirmed(false);}} placeholder={configured?'Оставьте пустым, чтобы сохранить текущий ключ':'Ключ своего Worker'}/></label><label className="select-all"><input type="checkbox" checked={confirmed} disabled={disabled||busy} onChange={e=>setConfirmed(e.target.checked)}/>Это мой сервис. Разрешаю передать ему ключ для проверки и публикации выбранных демо.</label><button className="button secondary" disabled={disabled||busy||!confirmed||!url.trim()} onClick={()=>void save()}>{busy?'Проверяем сервис…':'Подключить сервис публикации'}</button></details>{error?<p role="alert" className="react-error">{error}</p>:null}<p role="status" className="react-feedback">{notice}</p></section>;
}
