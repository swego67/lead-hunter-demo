export const serverMode=()=>document.documentElement.dataset.serverMode==='1';
export type ServerSession={name:string;csrf:string;queue:{active:boolean;position:number}};
let cached:Promise<ServerSession>|null=null;
export function serverSession(refresh=false):Promise<ServerSession>{
  if(refresh)cached=null;
  return cached??=(async()=>{
    const response=await fetch('/server/session');const value=await response.json();
    if(!response.ok||value.ok!==true||typeof value.name!=='string'||typeof value.csrf!=='string'||typeof value.queue?.position!=='number')throw Error('Сессия истекла. Войдите по приглашению.');
    return value as ServerSession;
  })().catch(error=>{cached=null;throw error;});
}
