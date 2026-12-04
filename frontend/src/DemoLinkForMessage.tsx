import {serverMode} from './serverSession';
import {publication} from './publicationTypes';
import {useEffect,useState} from 'react';
import {request,record} from './api';
export function DemoLinkForMessage({companyId,visible,disabled,apply}:{companyId:number;visible:boolean;disabled:boolean;apply:(url:string)=>void}){
 const [link,setLink]=useState<{url:string;expires:string}|null>(null);
 useEffect(()=>{if(!visible)return;let alive=true;setLink(null);void request(`/api/companies/${companyId}/${serverMode()?'publication':'hosted-demos'}`).then(r=>{if(!alive)return;if(serverMode()){const p=publication(r,companyId);if(p.url&&p.current?.state==='active')setLink({url:p.url,expires:p.current.expires_at});return;}if(!Array.isArray(r.links))return;const found=r.links.find(v=>record(v)&&v.status==='published'&&typeof v.url==='string'&&/^https:\/\/[^/?#]+\/d\/[a-f0-9]{48}$/.test(v.url)&&typeof v.expires_at==='string'&&Date.parse(v.expires_at)>Date.now());if(record(found))setLink({url:String(found.url),expires:String(found.expires_at)});}).catch(()=>{});return()=>{alive=false;};},[companyId,visible]);
 if(!link)return null;
 return <div className="message-demo-link"><div><strong>Предложение с готовым результатом</strong><p className="caption">Сохранённая публичная ссылка · срок до {new Date(link.expires).toLocaleString('ru-RU')}</p></div><button className="button secondary" disabled={disabled||Date.parse(link.expires)<=Date.now()} onClick={()=>apply(link.url)}>Добавить ссылку на демо в текст</button></div>;
}
