import {test} from 'node:test';
import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
import worker from '../worker/index.js';
const origin='https://example.test';
const payload={html:'<!doctype html><h1>Test concept</h1>',hours:1,operation_id:'12345678901234567890123456789012'};
const headers={authorization:'Bearer test-only-publisher','content-type':'application/json'};
function fixture(){
 const data=new Map(),pending=[];
 const etag=value=>createHash('sha256').update(value).digest('hex');
 const env={PUBLISH_TOKEN:'test-only-publisher',BUCKET:{
  get:async k=>{const value=data.get(k);return value===undefined?null:{etag:etag(value),json:async()=>JSON.parse(value)};},
  put:async(k,v,options={})=>{const old=data.get(k),condition=options.onlyIf;if(condition?.etagDoesNotMatch==='*'&&old!==undefined)return null;if(condition?.etagMatches&&(old===undefined||etag(old)!==condition.etagMatches))return null;data.set(k,v);return {etag:etag(v)};},
  delete:async k=>data.delete(k)
 }};
 const ctx={waitUntil:p=>pending.push(p)};
 return {env,data,ctx,flush:()=>Promise.all(pending)};
}
const publish=(f,value=payload)=>worker.fetch(new Request(origin+'/api/publish',{method:'POST',headers,body:JSON.stringify(value)}),f.env,f.ctx);
const view=(f,url)=>worker.fetch(new Request(url),f.env,f.ctx);
const revoke=(f,token)=>worker.fetch(new Request(origin+'/api/demos/'+token,{method:'DELETE',headers}),f.env,f.ctx);

test('publish replay does not extend expiry or reopen an expired link',async()=>{
 const f=fixture(),clock=Date.now;let time=10000000000;Date.now=()=>time;
 try{
  const published=await publish(f);assert.equal(published.status,201);const result=await published.json();
  const page=await view(f,result.url);assert.equal(page.status,200);assert.equal(page.headers.get('cache-control'),'no-store, max-age=0');assert.match(page.headers.get('content-security-policy'),/script-src 'none'/);
  time+=3600001;assert.equal((await view(f,result.url)).status,410);await f.flush();
  assert.equal(JSON.parse(f.data.get('demos/'+result.token)).html,'');
  const again=await (await publish(f)).json();assert.equal(again.expires_at,result.expires_at);assert.equal(again.replayed,true);
  assert.equal((await view(f,result.url)).status,410);
 }finally{Date.now=clock;}
});
test('revoked links cannot be reopened by replay and stored HTML is removed',async()=>{
 const f=fixture(),result=await (await publish(f)).json();
 assert.equal((await revoke(f,result.token)).status,200);assert.equal((await view(f,result.url)).status,404);
 assert.equal((await publish(f)).status,409);assert.equal((await revoke(f,result.token)).status,200);
 assert.equal(JSON.parse(f.data.get('demos/'+result.token)).html,'');
});
test('concurrent retries create one immutable version',async()=>{
 const f=fixture(),responses=await Promise.all(Array.from({length:12},()=>publish(f)));
 assert.equal(responses.filter(r=>r.status===201).length,1);assert.equal(responses.filter(r=>r.status===200).length,11);
 const values=await Promise.all(responses.map(r=>r.json()));assert.equal(new Set(values.map(v=>v.url)).size,1);assert.equal(f.data.size,1);
 assert.equal((await publish(f,{...payload,html:'<!doctype html><h1>Different contents</h1>'})).status,409);
 assert.equal((await (await view(f,values[0].url)).text()),payload.html);
});
test('reject unauthenticated writes and active HTML',async()=>{
 const f=fixture();
 for(const html of ['<script>alert(1)</script>','<img src=x onerror=alert(1)>','<form method=post></form>'])assert.equal((await publish(f,{...payload,html})).status,400);
 assert.equal((await worker.fetch(new Request(origin+'/api/publish',{method:'POST'}),f.env,f.ctx)).status,401);
 assert.equal((await worker.fetch(new Request(origin+'/api/demos/'+'a'.repeat(48),{method:'DELETE'}),f.env,f.ctx)).status,401);
 assert.equal(f.data.size,0);
});
test('oversized streams are cancelled before being fully buffered',async()=>{
 const f=fixture();let sent=0,cancelled=false;
 const stream=new ReadableStream({pull(controller){sent++;controller.enqueue(new Uint8Array(1000000));if(sent===20)controller.close();},cancel(){cancelled=true;}});
 const result=await worker.fetch(new Request(origin+'/api/publish',{method:'POST',headers,body:stream,duplex:'half'}),f.env,f.ctx);
 assert.equal(result.status,413);assert.equal(cancelled,true);assert.ok(sent<20);assert.equal(f.data.size,0);
});
test('revoking an unknown token records a closed receipt',async()=>{
 const f=fixture(),token='b'.repeat(48);assert.equal((await revoke(f,token)).status,200);assert.equal((await view(f,origin+'/d/'+token)).status,404);
 assert.equal(JSON.parse(f.data.get('demos/'+token)).revoked,true);
});
