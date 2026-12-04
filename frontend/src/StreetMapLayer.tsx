import {useCallback,useEffect,useMemo,useRef,useState} from 'react';
import type {ReactNode} from 'react';
import {visibleTiles,MAP_W,MAP_H} from './mapTiles';

/** Opt-in imagery. Own result points and selection are rendered independently. */
export function StreetMapLayer({cx,cy,span,identity,children}:{cx:number;cy:number;span:number;identity:string;children:ReactNode}){
  const [enabled,setEnabled]=useState(false),[busy,setBusy]=useState(false),[visible,setVisible]=useState(false),[foreground,setForeground]=useState(document.visibilityState==='visible');
  const [error,setError]=useState(''),[loaded,setLoaded]=useState<string[]>([]),[settled,setSettled]=useState({cx,cy,span});
  const [pixelWidth,setPixelWidth]=useState(MAP_W);
  const stage=useRef<HTMLDivElement>(null),owns=useRef(false),alive=useRef(false),locked=useRef(false);
  const stop=useCallback(()=>{owns.current=false;setEnabled(false);setBusy(false);void window.leadHunterDesktop?.setMapLayer?.(false).catch(()=>{});},[]);
  useEffect(()=>{alive.current=true;return()=>{alive.current=false;if(owns.current)void window.leadHunterDesktop?.setMapLayer?.(false).catch(()=>{});};},[]);
  useEffect(()=>{
    const observer=new IntersectionObserver(entries=>setVisible(entries.some(e=>e.isIntersecting)),{threshold:0});
    if(stage.current)observer.observe(stage.current);
    const resize=new ResizeObserver(entries=>{const width=entries[0]?.contentRect.width;if(width&&width>0)setPixelWidth(width);});
    if(stage.current)resize.observe(stage.current);
    const change=()=>setForeground(document.visibilityState==='visible');document.addEventListener('visibilitychange',change);
    const hidden=new MutationObserver(()=>{if(owns.current&&stage.current?.closest('[hidden]'))stop();});
    hidden.observe(document.body,{attributes:true,attributeFilter:['hidden'],subtree:true});
    return()=>{observer.disconnect();resize.disconnect();hidden.disconnect();document.removeEventListener('visibilitychange',change);};
  },[stop]);
  useEffect(()=>{if(enabled&&!foreground)stop();},[enabled,foreground,stop]);
  useEffect(()=>{if(owns.current)stop();setError('');},[identity,stop]);
  useEffect(()=>{const timer=setTimeout(()=>setSettled({cx,cy,span}),250);return()=>clearTimeout(timer);},[cx,cy,span]);
  const tiles=useMemo(()=>visibleTiles(settled.cx,settled.cy,settled.span,pixelWidth),[settled,pixelWidth]);
  const tileSet=tiles.map(t=>t.key).join('|');
  useEffect(()=>{setLoaded([]);},[tileSet]);
  async function toggle(){
    if(enabled){stop();return;}if(locked.current)return;
    locked.current=true;setBusy(true);setError('');
    try{await window.leadHunterDesktop?.setMapLayer?.(true);if(!alive.current){void window.leadHunterDesktop?.setMapLayer?.(false);return;}
      owns.current=true;setSettled({cx,cy,span});setLoaded([]);setEnabled(true);
    }catch{setError('Не удалось включить уличную карту. Схема координат и компании доступны. Нажмите кнопку, чтобы попробовать ещё раз.');}
    finally{locked.current=false;if(alive.current)setBusy(false);}
  }
  function failed(){if(!owns.current)return;stop();setError('Уличная подложка недоступна. Схема координат и выбор компаний продолжают работать. Автоматического повтора нет.');}
  // Previously loaded tiles move with their geographic bounds while dragging;
  // request the new viewport only after interaction settles. No other zooms.
  return <><div className="map-network-controls"><button className="button secondary" aria-pressed={enabled} disabled={busy} onClick={()=>void toggle()}>{busy?'Включаем улицы…':enabled?'Выключить улицы':'Включить улицы · OpenStreetMap'}</button><p className="caption">Улицы загружаются из интернета только после включения. OSM получает ваш IP и область карты; названия компаний и контакты не отправляются. Уход со страницы или сворачивание окна выключает подложку.</p></div>
    {error?<p className="notice amber-note" role="status">{error}</p>:null}
    <div className={`map-stage${enabled?' with-streets':''}`} ref={stage}>
      {enabled&&visible&&foreground?<div className="map-tile-layer" aria-hidden="true">{tiles.map(t=>{
        const dx=(settled.cx-cx)/span*MAP_W,dy=(settled.cy-cy)/span*MAP_W,ratio=settled.span/span;
        const x=(t.x-MAP_W/2)*ratio+MAP_W/2+dx,y=(t.y-MAP_H/2)*ratio+MAP_H/2+dy;
        return <img key={t.key} src={t.url} alt="" referrerPolicy="origin" draggable={false} decoding="async" style={{left:x/MAP_W*100+'%',top:y/MAP_H*100+'%',width:t.size*ratio/MAP_W*100+'%',height:t.size*ratio/MAP_H*100+'%'}} onLoad={()=>setLoaded(old=>old.includes(t.key)?old:[...old,t.key])} onError={failed}/>;
      })}</div>:null}
      {children}
      <a className="map-attribution" href="https://www.openstreetmap.org/copyright" target="_blank" rel="noreferrer">© OpenStreetMap contributors</a>
    </div>
    <p className="caption" role="status">{enabled?!tiles.length?'Область за пределами карты. Нажмите «Показать все точки».':loaded.length>=tiles.length?'Уличная подложка загружена. Точки показаны по координатам источника.':'Загружаем видимую область карты…':'Схема координат · без сетевых запросов к подложке'}</p>
  </>;
}
