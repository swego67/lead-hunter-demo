import { useEffect, useRef, useState } from 'react';
import { safePreview } from './demoTypes';

// Probe the same-origin response before mounting an opaque sandbox frame: an
// iframe load event alone also fires for an expired preview's HTTP error page.
export function DemoPreview({url,title,phone=false,viewport}:{url:string;title:string;phone?:boolean;viewport?:{width:number;height:number}}){
  const [ready,setReady]=useState(''),[error,setError]=useState(''),[attempt,setAttempt]=useState(0);
  useEffect(()=>{const pending=new AbortController();setReady('');setError('');
    if(!safePreview(url)){setError('Неподдерживаемый адрес предпросмотра.');return;}
    void fetch(url,{signal:pending.signal}).then(response=>{if(!response.ok||!response.headers.get('Content-Type')?.includes('text/html'))throw new Error('Предпросмотр недоступен или срок его действия истёк.');if(!pending.signal.aborted)setReady(url);}).catch(e=>{if(!pending.signal.aborted)setError(e instanceof Error?e.message:'Не удалось открыть предпросмотр.');});
    return()=>pending.abort();
  },[url,attempt]);
  return <div className={`react-demo-preview ${phone?'phone':''}`}>
    {error?<div className="react-error" role="alert"><p>{error} Сохранённые версии и материалы не изменены.</p><button className="button secondary" onClick={()=>setAttempt(n=>n+1)}>Повторить открытие</button></div>:ready===url?viewport?<ScaledFrame key={url} url={ready} title={title} width={viewport.width} height={viewport.height} onError={()=>setError('Не удалось открыть предпросмотр.')}/>:<iframe title={title} src={ready} sandbox="" referrerPolicy="no-referrer" onError={()=>setError('Не удалось открыть предпросмотр.')}/>:<p role="status">Открываем предпросмотр…</p>}
  </div>;
}

// Keep the document's layout viewport independent of the workspace panel width.
// ResizeObserver also handles sidebar/zoom changes without window event listeners.
function ScaledFrame({url,title,width,height,onError}:{url:string;title:string;width:number;height:number;onError:()=>void}){
  const container=useRef<HTMLDivElement>(null),[available,setAvailable]=useState(0);
  useEffect(()=>{const node=container.current!;const observer=new ResizeObserver(entries=>{const entry=entries[0];if(entry)setAvailable(entry.contentRect.width);});observer.observe(node);return()=>observer.disconnect();},[]);
  const scale=Math.min(1,available/width);
  return <div ref={container} className="react-comparison-viewport" style={{height:available?height*scale:160}}>
    {available>0?<iframe title={title} src={url} sandbox="" referrerPolicy="no-referrer" width={width} height={height} style={{width,height,transform:`scale(${scale})`}} onError={onError}/>:null}
  </div>;
}
