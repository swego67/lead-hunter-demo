import {HunterMark} from './HunterMark';
import {ServerAccount} from './ServerAccount';
import {serverMode} from './serverSession';
import {WeatherClock} from './WeatherClock';
import { useEffect, useRef, useState } from 'react';
import type { KeyboardEvent, ReactNode } from 'react';
import { Icon } from './Icon';
import { pageLink } from './navigation';
import type { Page } from './navigation';
import { DesktopBar } from './DesktopBar';

const links=[['overview','Обзор','overview'],['research','Поиск клиентов','search'],['companies','База компаний','database'],['pipeline','Воронка','pipeline'],['portfolio','Мои проекты','folder'],['messages','Сообщения','message'],['appearance','Оформление','palette'],['settings','Настройки','gear'],['help','Помощь','help']];
const mobileLabels:Record<string,string>={research:'Поиск',companies:'База',portfolio:'Проекты'};
export function Layout({children,count,page}:{children:ReactNode;count:number;version:string;page:Page}) {
  const [menu,setMenu]=useState(false);
  const sidebar=useRef<HTMLElement>(null),toggle=useRef<HTMLButtonElement>(null),wasOpen=useRef(false);
  const opener=useRef<HTMLButtonElement|null>(null);
  useEffect(()=>{
    document.body.classList.toggle('mobile-nav-open',menu);
    if(menu){wasOpen.current=true;sidebar.current?.querySelector<HTMLButtonElement>('.sidebar-close')?.focus();}
    else if(wasOpen.current){(opener.current??toggle.current)?.focus();wasOpen.current=false;}
    return()=>document.body.classList.remove('mobile-nav-open');
  },[menu]);
  useEffect(()=>{const query=matchMedia('(max-width:680px)');const close=()=>setMenu(false);query.addEventListener('change',close);return()=>query.removeEventListener('change',close);},[]);
  useEffect(()=>{setMenu(false);},[page]);
  function keys(event:KeyboardEvent<HTMLElement>){
    if(!menu)return;
    if(event.key==='Escape'){event.preventDefault();setMenu(false);return;}
    if(event.key!=='Tab')return;
    const nodes=[...sidebar.current!.querySelectorAll<HTMLElement>('a[href],button:not([disabled])')].filter(el=>el.getClientRects().length);
    const first=nodes[0],last=nodes.at(-1);
    if(event.shiftKey && document.activeElement===first){event.preventDefault();last?.focus();}
    else if(!event.shiftKey && document.activeElement===last){event.preventDefault();first?.focus();}
  }
  return <>
    <DesktopBar/>
    <a className="skip-link" href="#main" onClick={event=>{event.preventDefault();document.getElementById('main')?.focus();}}>Перейти к содержимому</a>
    <aside className="sidebar" id="sidebar" ref={sidebar} aria-label="Рабочие инструменты Lead Hunter" role={menu?'dialog':undefined} aria-modal={menu?true:undefined} onKeyDown={keys}>
      <a className="brand" href="/react/" aria-label="Lead Hunter, обзор"><span className="brand-symbol"><HunterMark/></span><span className="brand-wordmark">Lead Hunter</span></a>
      <div className="sidebar-controls"><button className="sidebar-close" aria-label="Закрыть меню" onClick={()=>setMenu(false)}>×</button></div>
      <a className="workspace-label profile-link" href={pageLink('profile')}><span className="workspace-avatar">L</span><div>Профиль<small>{serverMode()?'Личное пространство':'Зарегистрироваться'}</small></div></a>
      <nav aria-label="Основная навигация">{links.map(([key,label,glyph])=><a key={key} className={`nav-item ${(key===page||key==='portfolio'&&page==='demos')?'active':''} ${key==='settings'?'mobile-settings':''}`} data-page={key} href={pageLink(key as Page)} onClick={()=>setMenu(false)} aria-label={label} aria-current={(key===page||key==='portfolio'&&page==='demos')?'page':undefined} title={label}><Icon name={glyph}/><span className="nav-text">{mobileLabels[key]?<><span className="nav-text-full">{label}</span><span className="nav-text-short">{mobileLabels[key]}</span></>:label}</span>{key==='companies'?<span className="nav-count">{count}</span>:null}</a>)}<button type="button" className={`mobile-more ${!['overview','research','companies','portfolio'].includes(page)?'active':''}`} aria-label="Все разделы" aria-controls="sidebar" aria-expanded={menu} onClick={e=>{opener.current=e.currentTarget;setMenu(true);}}><span aria-hidden="true">•••</span><span>Ещё</span></button></nav>
      <div className="sidebar-bottom"><ServerAccount/><WeatherClock/></div>
    </aside>
    <div className={`app-shell${page==='overview'?' overview-shell':''}`} inert={menu}>
      <header className="topbar compact-topbar" hidden={page==='overview'}><button ref={toggle} className="mobile-menu-toggle icon-button" aria-label="Открыть меню" aria-controls="sidebar" aria-expanded={menu} onClick={e=>{opener.current=e.currentTarget;setMenu(true);}}>☰</button><div className="topbar-status"><span className="connection-dot"/><span className="connection-label">{serverMode()?'На сервере':'Локально'}</span><span className="topbar-divider"/><img className="user-avatar" src="/brand.svg" width="32" height="32" alt="Lead Hunter"/></div></header>
      <main id="main" tabIndex={-1}>{children}</main>
    </div>
    {menu?<div className="nav-backdrop" aria-hidden="true" onClick={()=>setMenu(false)}/>:null}
  </>;
}
