
import {useEffect,useState} from 'react';
import type {ReactNode} from 'react';
import {companyLink} from './types';
import type {Company} from './types';

export type ClientLink={version:number|null;state:'active'|'expired'|'revoked';expires_at:string};

export function timeLeft(expiresAt:string,now=Date.now()){
  const time=Date.parse(expiresAt);
  return Number.isFinite(time)?Math.max(0,Math.ceil((time-now)/1000)):0;
}

export function linkState(link:ClientLink,now=Date.now()){
  return link.state==='active'&&!timeLeft(link.expires_at,now)?'expired':link.state;
}

function clock(value:number){
  const days=Math.floor(value/86400);
  const hours=Math.floor(value/3600)%24;
  const minutes=Math.floor(value/60)%60;
  const seconds=value%60;
  return (days?days+' д. ':'')+[hours,minutes,seconds].map(part=>String(part).padStart(2,'0')).join(':');
}

export function AccessTimer({expiresAt,children}:{expiresAt:string;children?:ReactNode}){
  const [now,setNow]=useState(Date.now);
  const remaining=timeLeft(expiresAt,Math.max(now,Date.now()));
  useEffect(()=>{
    if(!remaining)return;
    const timer=setInterval(()=>setNow(Date.now()),1000);
    return()=>clearInterval(timer);
  },[expiresAt,remaining>0]);
  return <><time className="client-link-timer" dateTime={expiresAt} title={new Date(expiresAt).toLocaleString('ru-RU')}>
    {remaining?'Осталось '+clock(remaining):'Срок истёк'}
  </time>{remaining>0?children:null}</>;
}

export function ClientLinkBadge({links}:{links?:ClientLink[]}){
  const [now,setNow]=useState(Date.now);
  const active=links?.filter(link=>linkState(link,now)==='active')??[];
  const last=active.reduce((latest,link)=>Math.max(latest,Date.parse(link.expires_at)),0);
  useEffect(()=>{
    if(!last)return;
    const timer=setTimeout(()=>setNow(Date.now()),Math.max(0,Math.min(last-Date.now()+10,2_147_483_647)));
    return()=>clearTimeout(timer);
  },[last,now]);
  if(!links?.length)return null;
  const label=active.length?'Ссылка активна':links.some(link=>linkState(link,now)==='expired')?'Срок ссылки истёк':'Доступ закрыт';
  return <span className={'client-link-badge '+(active.length?'active':'')}>{label}</span>;
}

export function ClientLinksList({companies}:{companies:Company[]}){
  const rows=companies.flatMap(company=>(company.client_links??[]).map((link,index)=>({company,link,index})));
  rows.sort((a,b)=>Number(linkState(b.link)==='active')-Number(linkState(a.link)==='active')||Date.parse(a.link.expires_at)-Date.parse(b.link.expires_at));
  return <section className="client-links-list" aria-label="Ссылки клиентам">
    <h2>Ссылки клиентам</h2>
    {rows.length?<ul>{rows.map(({company,link,index})=><li className="surface" key={company.id+':'+index}>
      <div><strong>{company.name}</strong><small>{company.city}{link.version?' · Версия '+link.version:''}</small></div>
      {link.state==='revoked'?<span>Доступ закрыт</span>:<AccessTimer expiresAt={link.expires_at}/>}
      <a className="button secondary" href={companyLink(company.id)+'&tab=publication'}>Управление ссылкой</a>
    </li>)}</ul>:<p className="caption">Создайте первую ссылку в карточке компании во вкладке «Макет сайта».</p>}
  </section>;
}

