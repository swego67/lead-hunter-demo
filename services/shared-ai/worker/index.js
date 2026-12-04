import {handleAi} from './ai-gateway.js';
const PAGE_HEADERS={'content-type':'text/html; charset=utf-8','cache-control':'no-store, max-age=0','x-content-type-options':'nosniff','referrer-policy':'no-referrer','x-frame-options':'DENY','content-security-policy':"default-src 'none'; img-src data:; style-src 'unsafe-inline'; font-src data:; script-src 'none'; frame-src 'none'; object-src 'none'; base-uri 'none'; form-action 'none'; frame-ancestors 'none'; sandbox allow-same-origin"};
const json=(data,status=200)=>Response.json(data,{status,headers:{'cache-control':'no-store','x-content-type-options':'nosniff'}});
const notice=(text,status)=>new Response(`<!doctype html><html lang="ru"><meta charset="utf-8"><meta name="viewport" content="width=device-width"><title>Lead Hunter</title><style>body{margin:0;min-height:100vh;display:grid;place-content:center;background:#111c22;color:#e3f4ed;font:18px/1.7 system-ui;padding:24px}main{max-width:560px}small{color:#8cb5a7}</style><main><small>LEAD HUNTER · ДЕМОНСТРАЦИЯ</small><h1>${text}</h1><p>Свяжитесь с автором предложения, чтобы получить актуальный доступ.</p></main></html>`,{status,headers:PAGE_HEADERS});
async function authorized(request,env){const sent=request.headers.get('authorization')||'';if(!env.PUBLISH_TOKEN||!sent.startsWith('Bearer '))return false;const hash=async s=>new Uint8Array(await crypto.subtle.digest('SHA-256',new TextEncoder().encode(s)));const a=await hash(sent.slice(7)),b=await hash(env.PUBLISH_TOKEN);let diff=0;for(let i=0;i<a.length;i++)diff|=a[i]^b[i];return diff===0;}

const MAX_BYTES=3000000;
async function boundedBody(request){
 if(Number(request.headers.get('content-length'))>MAX_BYTES)throw new RangeError();
 const reader=request.body?.getReader();if(!reader)return '';
 let size=0;const chunks=[];
 try{while(true){const {done,value}=await reader.read();if(done)break;size+=value.byteLength;if(size>MAX_BYTES){await reader.cancel();throw new RangeError();}chunks.push(value);}}
 finally{reader.releaseLock();}
 const bytes=new Uint8Array(size);let offset=0;for(const chunk of chunks){bytes.set(chunk,offset);offset+=chunk.length;}
 return new TextDecoder('utf-8',{fatal:true}).decode(bytes);
}
function replay(old,digest,origin,token){
 if(old.revoked)return json({ok:false,code:'publication_revoked',error:'Эта операция уже отозвана. Для новой ссылки нужна новая публикация.'},409);
 if(old.digest!==digest)return json({ok:false,error:'ID операции уже использован для другого содержимого'},409);
 return json({ok:true,url:origin+'/d/'+token,token,expires_at:new Date(old.expires_at).toISOString(),replayed:true});
}
export default {async fetch(request,env,ctx){
 try{
  const url=new URL(request.url),path=url.pathname;
  const ai=await handleAi(request,env);if(ai)return ai;
  if(request.method==='GET'&&path==='/app/version.json')return json({version:'0.41.6',build:'2026-12-03-shared-ai',notes:'ИИ-предложение и концепт сайта, ожидание лимита, отзывы одной карточки, качественная сортировка и компактные рабочие экраны',download_url:null});
  if(request.method==='GET'&&path==='/health')return json({ok:true,service:'lead-hunter-demo-access',version:2});
  if(request.method==='GET'&&path==='/')return notice('Предложение начинается с вашей ссылки',200);
  const match=/^\/d\/([a-f0-9]{48})$/.exec(path);
  if(match&&request.method==='GET'){
   const key='demos/'+match[1],object=await env.BUCKET.get(key);
   if(!object)return notice('Доступ закрыт',404);
   const data=await object.json();
   if(data.revoked)return notice('Доступ закрыт',404);
   if(!Number.isFinite(data.expires_at)||Date.now()>=data.expires_at){
    // Keep a small receipt: a late retry must not reopen an expired URL.
    if(data.html)ctx.waitUntil(env.BUCKET.put(key,JSON.stringify({...data,html:''}),{onlyIf:{etagMatches:object.etag}}));
    return notice('Срок просмотра завершён',410);
   }
   return new Response(data.html,{headers:PAGE_HEADERS});
  }
  if(path==='/api/publish'&&request.method==='POST'){
   if(!await authorized(request,env))return json({ok:false,error:'Доступ отклонён'},401);
   if(!request.headers.get('content-type')?.startsWith('application/json'))return json({ok:false,error:'Ожидается JSON'},415);
   let data;
   try{data=JSON.parse(await boundedBody(request));}
   catch(e){return json({ok:false,error:e instanceof RangeError?'Макет превышает размер 3 МБ':'Некорректный JSON'},e instanceof RangeError?413:400);}
   if(!data||!/^([a-f0-9]{32})$/.test(data.operation_id)||typeof data.html!=='string'||data.html.length<20||!Number.isInteger(data.hours)||data.hours<1||data.hours>720)return json({ok:false,error:'Проверьте HTML и срок 1–720 часов'},400);
   if(/<\s*(script|iframe|object|embed|form)\b|\bon\w+\s*=|javascript\s*:/i.test(data.html))return json({ok:false,error:'Исполняемый контент не допускается'},400);
   const enc=new TextEncoder();
   const signingKey=await crypto.subtle.importKey('raw',enc.encode(env.PUBLISH_TOKEN),{name:'HMAC',hash:'SHA-256'},false,['sign']);
   const signature=new Uint8Array(await crypto.subtle.sign('HMAC',signingKey,enc.encode(data.operation_id)));
   const token=Array.from(signature.slice(0,24),b=>b.toString(16).padStart(2,'0')).join('');
   const digest=Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256',enc.encode(JSON.stringify([data.html,data.hours])))),b=>b.toString(16).padStart(2,'0')).join('');
   const key='demos/'+token,previous=await env.BUCKET.get(key);
   if(previous)return replay(await previous.json(),digest,url.origin,token);
   const expires_at=Date.now()+data.hours*3600000;
   const created=await env.BUCKET.put(key,JSON.stringify({html:data.html,digest,expires_at,created_at:Date.now()}),{onlyIf:{etagDoesNotMatch:'*'},httpMetadata:{contentType:'application/json'}});
   if(!created){const winner=await env.BUCKET.get(key);return winner?replay(await winner.json(),digest,url.origin,token):json({ok:false,error:'Повторите проверку публикации'},503);}
   return json({ok:true,url:url.origin+'/d/'+token,token,expires_at:new Date(expires_at).toISOString()},201);
  }
  const revoke=/^\/api\/demos\/([a-f0-9]{48})$/.exec(path);
  if(revoke&&request.method==='DELETE'){
   if(!await authorized(request,env))return json({ok:false,error:'Доступ отклонён'},401);
   const key='demos/'+revoke[1];
   for(let attempt=0;attempt<3;attempt++){
    const object=await env.BUCKET.get(key),old=object?await object.json():{expires_at:0,created_at:Date.now()};
    const result=await env.BUCKET.put(key,JSON.stringify({...old,html:'',revoked:true}),{onlyIf:object?{etagMatches:object.etag}:{etagDoesNotMatch:'*'}});
    if(result)return json({ok:true});
   }
   return json({ok:false,error:'Проверьте результат отзыва ещё раз'},503);
  }
  return json({ok:false,error:'Не найдено'},404);
 }catch{return json({ok:false,error:'Сервис временно недоступен'},503);}
}};
