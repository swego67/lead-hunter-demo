import {useEffect,useState} from 'react';
declare global {interface Window {leadHunterDesktop?:{openFolder?:(kind:'data'|'logs')=>Promise<void>;info:()=>Promise<{version:string;packaged:boolean;platform:string;mode:string}>;minimize:()=>Promise<void>;maximize:()=>Promise<void>;close:()=>Promise<void>;writeClipboard?:(value:string)=>Promise<void>;readClipboard?:()=>Promise<string>;setMapLayer?:(enabled:boolean)=>Promise<void>;printDemoCard?:(value:{companyId:number;revision:number})=>Promise<{status:"submitted"|"cancelled"}>}}}
export function DesktopBar(){
  const desktop=window.leadHunterDesktop,[version,setVersion]=useState('');
  useEffect(()=>{if(!desktop)return;document.documentElement.dataset.desktop='true';void desktop.info().then(v=>setVersion(v.version)).catch(()=>{});return()=>{delete document.documentElement.dataset.desktop;};},[desktop]);
  if(!desktop)return null;
  return <div className="desktop-titlebar"><span><img src="/brand.svg" alt="" width="20" height="20"/>Lead Hunter <small>{version} · На этом компьютере</small></span><div><button aria-label="Свернуть окно" onClick={()=>void desktop.minimize()}>−</button><button aria-label="Развернуть окно" onClick={()=>void desktop.maximize()}>□</button><button className="desktop-close" aria-label="Закрыть приложение" onClick={()=>void desktop.close()}>×</button></div></div>;
}
