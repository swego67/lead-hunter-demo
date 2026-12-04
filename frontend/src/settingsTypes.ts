export interface Preferences {service:string;monthly_budget:number;theme:'light'|'dark'}
export interface MediaSelection {count:number;bytes:number;token:string}
export interface MediaStorage {all:MediaSelection;older:MediaSelection;orphans:MediaSelection}
export interface Backup {filename:string;bytes:number;images:number;created_at:string;download_url:string}
const obj=(v:unknown):v is Record<string,unknown>=>typeof v==='object'&&v!==null&&!Array.isArray(v);
const natural=(v:unknown)=>Number.isSafeInteger(v)&&Number(v)>=0;
export function preferences(value:unknown):Preferences{
  if(!obj(value)||typeof value.service!=='string'||!value.service.trim()||Array.from(value.service).length>120||!Number.isSafeInteger(value.monthly_budget)||Number(value.monthly_budget)<0||Number(value.monthly_budget)>3000||!['light','dark'].includes(String(value.theme)))throw new Error('Не удалось прочитать сохранённые настройки.');
  return value as unknown as Preferences;
}
export function mediaStorage(value:unknown):MediaStorage{
  if(!obj(value)||!['all','older','orphans'].every(key=>{const s=value[key];return obj(s)&&natural(s.count)&&natural(s.bytes)&&typeof s.token==='string'&&/^[a-f0-9]{64}$/.test(s.token);}))throw new Error('Не удалось прочитать состав снимков. Обновите данные перед очисткой.');
  return value as unknown as MediaStorage;
}
export function backup(value:unknown):Backup{
  if(!obj(value)||typeof value.filename!=='string'||!/^lead-hunter-[a-f0-9]{32}\.zip$/.test(value.filename)||value.download_url!==`/backups/${value.filename}`||!natural(value.bytes)||Number(value.bytes)<1||Number(value.bytes)>64*1024*1024||!natural(value.images)||Number(value.images)>510||typeof value.created_at!=='string'||!Number.isFinite(Date.parse(value.created_at)))throw new Error('Не удалось проверить ответ создания копии. Ссылка не открывалась.');
  return value as unknown as Backup;
}
