import {record} from './api';
export type ThemeMode='system'|'light'|'dark';
export type Section='profile'|'interface'|'search'|'cache'|'gis';
export type SearchDefaults={server:string;fallback:boolean;radius:number;per_pair:number;total_limit:number};
export type Settings={profile:{sender_name:string;revision:string};interface:{theme_mode:ThemeMode;style_override:boolean;revision:string};search:SearchDefaults&{revision:string};gis:{configured:boolean;revision:string};cache:{entries:number;bytes:number;revision:string};search_active:boolean;servers:{id:string;name:string;terms:string}[];operation:null|{operation_id:string;section:Section;revision:string;removed?:number}};
export type Change={section:Section;revision:string;operation_id:string;values:Record<string,unknown>};
const hash=(v:unknown)=>typeof v==='string'&&/^[a-f0-9]{64}$/.test(v);
const integer=(v:unknown,min:number,max=Number.MAX_SAFE_INTEGER)=>Number.isSafeInteger(v)&&Number(v)>=min&&Number(v)<=max;
export function validSearch(v:unknown):v is SearchDefaults{return record(v)&&typeof v.server==='string'&&['vk','main','coffee'].includes(v.server)&&typeof v.fallback==='boolean'&&integer(v.radius,500,20000)&&integer(v.per_pair,20,200)&&[20,50,100,200].includes(Number(v.per_pair))&&integer(v.total_limit,1,5000);}
export function readSettings(v:unknown):Settings{
 if(!record(v)||!record(v.profile)||typeof v.profile.sender_name!=='string'||Array.from(v.profile.sender_name).length>80||!hash(v.profile.revision)||!record(v.interface)||!['system','light','dark'].includes(String(v.interface.theme_mode))||typeof v.interface.style_override!=='boolean'||!hash(v.interface.revision)||!validSearch(v.search)||!hash((v.search as unknown as Record<string,unknown>).revision)||!record(v.cache)||!integer(v.cache.entries,0)||!integer(v.cache.bytes,0)||!hash(v.cache.revision)||typeof v.search_active!=='boolean'||!Array.isArray(v.servers)||v.servers.length!==3||new Set(v.servers.map(s=>record(s)?s.id:null)).size!==3||!v.servers.every(s=>record(s)&&['vk','main','coffee'].includes(String(s.id))&&typeof s.name==='string'&&typeof s.terms==='string'&&/^https:\/\//.test(s.terms)))throw new Error('Не удалось прочитать настройки. Повторите загрузку.');
 if(!record(v.gis)||typeof v.gis.configured!=='boolean'||!hash(v.gis.revision))throw new Error('Не удалось проверить настройку 2ГИС.');
 if(v.operation!==null&&(!record(v.operation)||typeof v.operation.operation_id!=='string'||!/^[a-f0-9]{32}$/.test(v.operation.operation_id)||!['profile','interface','search','cache','gis'].includes(String(v.operation.section))||!hash(v.operation.revision)||(v.operation.removed!==undefined&&!integer(v.operation.removed,0))))throw new Error('Не удалось проверить сохранение. Повторите проверку операции.');
 return v as unknown as Settings;
}
