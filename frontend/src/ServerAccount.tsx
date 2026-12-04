import {useEffect,useState} from 'react';
import {serverMode,serverSession} from './serverSession';
import type {ServerSession} from './serverSession';
import {request} from './api';

export function ServerAccount(){
  const [session,setSession]=useState<ServerSession|null>(null),[error,setError]=useState(''),[busy,setBusy]=useState(false);
  useEffect(()=>{if(!serverMode())return;let alive=true;void serverSession().then(value=>{if(alive)setSession(value);}).catch(e=>{if(alive)setError(String(e.message));});return()=>{alive=false;};},[]);
  if(!serverMode())return null;
  async function logout(){if(busy||!confirm('Выйти из серверного пространства? Проверьте, что ваши изменения сохранены.'))return;setBusy(true);try{await request('/server/logout',{});location.assign('/server/login');}catch(e){setError(e instanceof Error?e.message:'Не удалось выйти');setBusy(false);}}
  return <div className="server-account"><span>Сервер · {session?.name??'приглашённый участник'}</span>{error?<a href="/server/login">Войти снова</a>:<button className="text-link" disabled={busy} onClick={()=>void logout()}>Выйти</button>}</div>;
}
