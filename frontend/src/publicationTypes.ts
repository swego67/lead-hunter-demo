export interface DemoLink {token:string;version:number|null;state:'active'|'expired'|'revoked'|'deleted';expires_at:string;created_at:string;updated_at:string}
export interface Publication {company_id:number;revision:number;mode:'local_only'|'server';checked_at:string;current:DemoLink|null;history:DemoLink[];reader_origin:string|null;url:string|null;operation:{operation_id:string;applied_revision:number}|null}
const obj=(v:unknown):v is Record<string,unknown>=>typeof v==='object'&&v!==null&&!Array.isArray(v);
const positive=(v:unknown):v is number=>Number.isSafeInteger(v)&&Number(v)>0;
const date=(v:unknown)=>typeof v==='string'&&/(?:Z|\+00:00)$/.test(v)&&Number.isFinite(Date.parse(v));
const token=(v:unknown)=>typeof v==='string'&&/^[a-f0-9]{48}$/.test(v);
const operation=(v:unknown):v is {operation_id:string;applied_revision:number;replayed?:boolean}=>obj(v)&&typeof v.operation_id==='string'&&/^[a-f0-9]{32}$/.test(v.operation_id)&&positive(v.applied_revision);
function link(v:unknown):boolean{return obj(v)&&token(v.token)&&['active','expired','revoked','deleted'].includes(String(v.state))&&(v.state==='deleted'?v.version===null:positive(v.version))&&['expires_at','created_at','updated_at'].every(k=>date(v[k]));}
export function publication(value:unknown,id:number,pending?:string):Publication{
  const error=()=>{throw new Error('Не удалось прочитать доступ выбранной компании. Ссылка не открывалась; перечитайте состояние.');};
  if(!obj(value)||value.ok!==true||!obj(value.publication))return error();
  const p=value.publication;
  if(p.company_id!==id||!['local_only','server'].includes(String(p.mode))||!date(p.checked_at)||!Number.isSafeInteger(p.revision)||Number(p.revision)<0||!Array.isArray(p.history)||p.history.length>10||!p.history.every(link)||new Set(p.history.map(l=>l.token)).size!==p.history.length
    ||p.current!==null&&!link(p.current)||p.operation!==null&&(!operation(p.operation)||pending!==undefined&&p.operation.operation_id!==pending||Number(p.operation.applied_revision)>Number(p.revision)))return error();
  if(p.current!==null){if(!obj(p.current)||!positive(p.revision)||!p.history.some(l=>JSON.stringify(l)===JSON.stringify(p.current)))return error();}
  else if(p.history.length||p.revision!==0)return error();
  if(obj(p.current)&&p.current.state==='active'){
    if(typeof p.reader_origin!=='string'||typeof p.url!=='string')return error();
    let origin:URL;try{origin=new URL(p.reader_origin);}catch{return error();}
    const remote=p.mode==='server'&&document.documentElement.dataset.serverMode==='1'&&origin.origin===location.origin&&/^\/shared\/[a-f0-9]{32}$/.test(origin.pathname)&&p.reader_origin===origin.origin+origin.pathname;
    const local=p.mode==='local_only'&&origin.protocol==='http:'&&origin.hostname==='127.0.0.1'&&!!origin.port&&origin.pathname==='/'&&origin.origin===p.reader_origin&&origin.origin!==location.origin;
    if((!remote&&!local)||origin.username||origin.password||origin.search||origin.hash||p.url!==p.reader_origin+'/d/'+p.current.token)return error();
  }else if(p.url!==null||p.reader_origin!==null)return error();
  return p as unknown as Publication;
}
export function publicationWrite(value:Record<string,unknown>,id:number,key:string):Publication{
  if(!operation(value.operation)||!obj(value.operation)||value.operation.operation_id!==key||typeof value.operation.replayed!=='boolean')throw new Error('Ответ действия доступа не подтверждён. Перечитайте состояние перед новым действием.');
  const next=publication(value,id,key);
  if(next.operation?.applied_revision!==value.operation.applied_revision)throw new Error('Результат операции не соответствует состоянию доступа. Перечитайте его.');
  return next;
}
export function operationId(){const bytes=crypto.getRandomValues(new Uint8Array(16));return [...bytes].map(b=>b.toString(16).padStart(2,'0')).join('');}
export const linkStateLabels:Record<DemoLink['state'],string>={active:'Локальная ссылка доступна',expired:'Срок локальной ссылки истёк',revoked:'Доступ снят',deleted:'Ссылки удалены'};
