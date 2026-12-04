import { useCallback, useEffect, useRef, useState } from 'react';
import { request, workspace } from './api';
import type { WorkspaceState } from './types';

export function useWorkspace() {
  const [data,setData]=useState<WorkspaceState|null>(null);
  const [error,setError]=useState('');
  const [loading,setLoading]=useState(true);
  const [busy,setBusy]=useState(false);
  const controller=useRef<AbortController|null>(null);
  const alive=useRef(false), mutating=useRef(false);
  const refresh=useCallback(async()=>{
    controller.current?.abort();
    const current=new AbortController();controller.current=current;
    try {
      const result=workspace(await request('/api/state',undefined,current.signal));
      if(alive.current && !current.signal.aborted){setData(result);setError('');setLoading(false);}
    } catch(e) {
      if(alive.current && !current.signal.aborted){setError(e instanceof Error?e.message:'Нет соединения с сервером');setLoading(false);}
    }
  },[]);
  useEffect(()=>{
    alive.current=true;void refresh();
    const focus=()=>{if(document.visibilityState==='visible' && !mutating.current)void refresh();};
    const pageshow=(event:PageTransitionEvent)=>{if(event.persisted)focus();};
    window.addEventListener('focus',focus);
    window.addEventListener('pageshow',pageshow);document.addEventListener('visibilitychange',focus);
    return ()=>{alive.current=false;controller.current?.abort();window.removeEventListener('focus',focus);window.removeEventListener('pageshow',pageshow);document.removeEventListener('visibilitychange',focus);};
  },[refresh]);
  const active=Boolean(data?.jobs.some(j=>['queued','running','stopping'].includes(j.status)));
  useEffect(()=>{
    if(!active)return;
    const timer=setInterval(()=>{if(document.visibilityState==='visible' && !mutating.current)void refresh();},2500);
    return ()=>clearInterval(timer);
  },[active,refresh]);
  const mutate=useCallback(async(path:string,payload:unknown)=>{
    if(mutating.current)throw new Error('Дождитесь завершения текущего действия');
    mutating.current=true;setBusy(true);setError('');
    try {const result=await request(path,payload);await refresh();return result;}
    finally {mutating.current=false;if(alive.current)setBusy(false);}
  },[refresh]);
  return {data,error,loading,busy,refresh,mutate};
}
