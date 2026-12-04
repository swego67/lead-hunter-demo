const ASSETS=/*ASSET_DATA*/{};
const json=(value,status=200)=>new Response(JSON.stringify(value),{status,headers:{'Content-Type':'application/json; charset=utf-8','Cache-Control':'no-store','X-Content-Type-Options':'nosniff','Referrer-Policy':'no-referrer'}});
function recovering(request){
 const message='Восстанавливаем соединение с сервером. Сохранённые данные остаются на месте.';
 if(request.method==='GET'&&(request.headers.get('Accept')||'').includes('text/html'))return new Response('<!doctype html><html lang="ru"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><meta http-equiv="refresh" content="5"><title>Lead Hunter · подключение</title><style>body{margin:0;min-height:100vh;display:grid;place-items:center;background:#17120f;color:#f5eee7;font:16px/1.6 system-ui}main{max-width:480px;padding:32px}h1{font-size:30px}span{color:#df6920}p{color:#bfae9f}a{color:#f3a165}</style><main><span>LEAD HUNTER</span><h1>Восстанавливаем соединение</h1><p>Данные сохранены. Страница обновится автоматически через несколько секунд.</p><a href="/server/login">Повторить вход</a></main></html>',{status:503,headers:{'Content-Type':'text/html; charset=utf-8','Cache-Control':'no-store','Retry-After':'5','Referrer-Policy':'no-referrer','X-Content-Type-Options':'nosniff','Content-Security-Policy':"default-src 'none'; style-src 'unsafe-inline'; frame-ancestors 'none'; base-uri 'none'"}});
 const response=json({ok:false,error:message+(request.method==='POST'?' Действие могло сохраниться; проверьте его состояние перед повтором.':'')},503);response.headers.set('Retry-After','5');return response;
}
function equal(a,b){if(typeof a!=='string'||typeof b!=='string'||a.length!==b.length)return false;let mismatch=0;for(let i=0;i<a.length;i++)mismatch|=a.charCodeAt(i)^b.charCodeAt(i);return mismatch===0;}
function backend(value){try{const u=new URL(value);return u.protocol==='https:'&&/^[a-z0-9-]+(?:\.app)?\.lhr\.life$/.test(u.hostname)&&!u.port&&u.pathname==='/'&&!u.username&&!u.password&&!u.search&&!u.hash?u.origin:null;}catch{return null;}}
export default {async fetch(request,env){
 const url=new URL(request.url);
 if(url.pathname==='/_bridge/register'){
  if(request.method!=='POST'||!env.BRIDGE_KEY||!equal(request.headers.get('Authorization'),'Bearer '+env.BRIDGE_KEY))return json({ok:false,error:'Недоступно'},403);
  if(Number(request.headers.get('Content-Length')||0)>1024)return json({ok:false},413);
  let value;try{const raw=await request.text();if(raw.length>1024)return json({ok:false},413);value=JSON.parse(raw);}catch{return json({ok:false},400);}
  const origin=backend(value.origin);if(!origin)return json({ok:false},400);
  await env.BUCKET.put('pilot/backend.json',JSON.stringify({origin,seen:Date.now()}));return json({ok:true});
 }
 if(ASSETS[url.pathname]&&['GET','HEAD'].includes(request.method)){
  const item=ASSETS[url.pathname],bytes=Uint8Array.from(atob(item.data),c=>c.charCodeAt(0));
  return new Response(request.method==='HEAD'?null:bytes,{headers:{'Content-Type':item.type,'Cache-Control':'public, max-age=31536000, immutable','X-Content-Type-Options':'nosniff','Cross-Origin-Resource-Policy':'same-origin'}});
 }
 if(!['GET','HEAD','POST'].includes(request.method))return json({ok:false},405);
 if(Number(request.headers.get('Content-Length')||0)>35000000)return json({ok:false,error:'Файл слишком большой'},413);
 const saved=await env.BUCKET.get('pilot/backend.json');const current=saved?await saved.json():null;
 if(!current||!backend(current.origin)||Date.now()-current.seen>180000){
  return recovering(request);
 }
 const headers=new Headers();for(const name of ['Content-Type','Cookie','Origin','Sec-Fetch-Site','X-LH-CSRF','Accept']){const value=request.headers.get(name);if(value)headers.set(name,value);}
 headers.set('X-LH-Bridge',env.BRIDGE_KEY);headers.set('X-LH-Visitor-IP',request.headers.get('CF-Connecting-IP')||'');headers.set('X-LH-Public-Origin',url.origin);
 try{
  const response=await fetch(current.origin+url.pathname+url.search,{method:request.method,headers,body:request.method==='POST'?request.body:undefined,redirect:'manual'});
  if([502,503,504].includes(response.status)){if(response.body)await response.body.cancel();return recovering(request);}
  const returned=new Headers(response.headers);returned.delete('x-backend-addr');returned.delete('server');returned.set('Cache-Control','no-store');
  const location=returned.get('Location');if(location?.startsWith(current.origin))returned.set('Location',url.origin+location.slice(current.origin.length));
  return new Response(response.body,{status:response.status,headers:returned});
 }catch{return recovering(request);}
}};
