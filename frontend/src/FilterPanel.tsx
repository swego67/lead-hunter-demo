import {useEffect,useId,useRef,useState} from 'react';
import type {ReactNode} from 'react';
import {createPortal} from 'react-dom';
let searchAccentShown=false;
try{searchAccentShown=sessionStorage.getItem('lh.searchAccent.v4')==='shown';}catch{}

/** Native modal supplies focus containment and Escape; fields stay mounted. */
export function FilterPanel({children,title='Фильтры',count=0,buttonLabel='Фильтры',onReset,closeSignal,footerAction,attention=false,disabled=false}:{attention?:boolean;disabled?:boolean;children:ReactNode;title?:string;count?:number;buttonLabel?:string;onReset?:()=>void;closeSignal?:unknown;footerAction?:ReactNode}){
  const id=useId(),dialog=useRef<HTMLDialogElement>(null),button=useRef<HTMLButtonElement>(null);
  const [open,setOpen]=useState(false);
  const [accent,setAccent]=useState(false);
  const searchTrigger = buttonLabel === 'Начать поиск компаний';
  useEffect(()=>{if(!attention||disabled||searchAccentShown||!button.current)return;let timer:number|undefined;const observer=new IntersectionObserver(entries=>{if(entries.some(e=>e.isIntersecting)&&document.visibilityState==='visible'&&!searchAccentShown){searchAccentShown=true;try{sessionStorage.setItem('lh.searchAccent.v4','shown');}catch{}setAccent(true);timer=window.setTimeout(()=>setAccent(false),1100);observer.disconnect();}},{threshold:1});observer.observe(button.current);return()=>{observer.disconnect();window.clearTimeout(timer);};},[attention,disabled]);
  useEffect(()=>{if(disabled||!attention)setAccent(false);},[disabled,attention]);
  useEffect(()=>{dialog.current?.close();},[closeSignal]);
  const close=()=>dialog.current?.close();
  const trigger = <button
    ref={button} type="button" disabled={disabled}
    className={`button secondary filter-trigger${searchTrigger?' search-attention-target':''}${accent?' search-attention-active':''}`}
    aria-haspopup="dialog" aria-expanded={open} aria-controls={id}
    onClick={()=>{dialog.current?.showModal();setOpen(true);}}>
    {attention?<span className="search-attention-wave" aria-hidden="true"/>:null}
    {buttonLabel}{count>0?<span className="filter-count">{count}</span>:null}
  </button>;
  return <>{searchTrigger?<span className="search-orbit">
    {trigger}
    <span className="search-orbit-magnifier" aria-hidden="true">
      <span className="search-orbit-handle"/>
      <span className="search-orbit-lens"/>
    </span>
  </span>:trigger}{createPortal(<dialog ref={dialog} id={id} className="filter-panel" onKeyDown={e=>{if(e.key!=='Tab')return;const nodes=[...e.currentTarget.querySelectorAll<HTMLElement>('button:not([disabled]),input:not([disabled]),select:not([disabled]),textarea:not([disabled]),a[href],summary')].filter(n=>n.getClientRects().length);const first=nodes[0],last=nodes.at(-1);if(e.shiftKey&&document.activeElement===first){e.preventDefault();last?.focus();}else if(!e.shiftKey&&document.activeElement===last){e.preventDefault();first?.focus();}}} aria-labelledby={id+'-title'} onClose={()=>{setOpen(false);button.current?.focus();}}>
    <header><h2 id={id+'-title'}>{title}</h2><button type="button" className="icon-button" aria-label="Закрыть фильтры" onClick={close}>×</button></header>
    <div className="filter-panel-content">{children}</div><footer>{onReset?<button type="button" className="button secondary" onClick={onReset}>Сбросить фильтры</button>:null}{footerAction}<button type="button" className="button secondary" onClick={close}>Показать результаты</button></footer>
  </dialog>,document.body)}</>;
}
