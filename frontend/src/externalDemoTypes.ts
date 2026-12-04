import {record} from './api';
export interface ExternalAddress {url:string;version:number;html_sha256:string;confirmed_at:string}
export interface ExternalDemo {company_id:number;revision:number;current:ExternalAddress|null;available:boolean;latest_version:number;history:(Partial<ExternalAddress>&{revision:number;action:'set'|'remove';confirmed_at:string})[];operation:{operation_id:string;applied_revision:number}|null}
export function publicDemoUrl(value:string):boolean{
  if(!value||value.length>2048||/[\s\x00-\x1f\x7f\\]/.test(value)||/%(?:0[ad]|20)/i.test(value))return false;
  try{const u=new URL(value),parts=u.hostname.split('.');return u.protocol==='https:'&&!u.username&&!u.password&&!u.port&&parts.length>1&&parts.every(p=>/^[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?$/i.test(p))&&/[a-z]/i.test(parts.at(-1)!)&&!['local','localhost','internal','lan','home','test','invalid','example','onion','arpa'].includes(parts.at(-1)!.toLowerCase());}catch{return false;}
}
const positive=(v:unknown)=>Number.isSafeInteger(v)&&Number(v)>0;
const address=(v:unknown):v is ExternalAddress=>record(v)&&typeof v.url==='string'&&publicDemoUrl(v.url)&&positive(v.version)&&typeof v.html_sha256==='string'&&/^[a-f0-9]{64}$/.test(v.html_sha256)&&typeof v.confirmed_at==='string'&&Number.isFinite(Date.parse(v.confirmed_at));
export function externalDemo(v:Record<string,unknown>,id:number,key?:string):ExternalDemo{
  const d=v.external_demo;
  if(v.ok!==true||!record(d)||d.company_id!==id||!Number.isSafeInteger(d.revision)||Number(d.revision)<0||typeof d.available!=='boolean'||!Number.isSafeInteger(d.latest_version)||Number(d.latest_version)<0||d.current!==null&&!address(d.current)||d.available&&d.current===null||record(d.current)&&Number(d.current.version)>Number(d.latest_version)||!Array.isArray(d.history)||d.history.length>10||!d.history.every(h=>record(h)&&positive(h.revision)&&Number(h.revision)<=Number(d.revision)&&typeof h.confirmed_at==='string'&&Number.isFinite(Date.parse(h.confirmed_at))&&(h.action==='set'?address(h):h.action==='remove'&&h.url===null&&h.version===null&&h.html_sha256===null))||d.operation!==null&&(!record(d.operation)||typeof d.operation.operation_id!=='string'||!/^[a-f0-9]{32}$/.test(d.operation.operation_id)||key!==undefined&&d.operation.operation_id!==key||!positive(d.operation.applied_revision)||Number(d.operation.applied_revision)>Number(d.revision)))throw new Error('Не удалось подтвердить внешнюю версию демо. Перечитайте состояние.');
  return d as unknown as ExternalDemo;
}
export function externalWrite(v:Record<string,unknown>,id:number,key:string):ExternalDemo{
  const d=externalDemo(v,id,key);
  if(!record(v.operation)||v.operation.operation_id!==key||typeof v.operation.replayed!=='boolean'||!d.operation||v.operation.applied_revision!==d.operation.applied_revision)throw new Error('Результат записи внешнего демо не подтверждён. Перечитайте состояние.');
  return d;
}
