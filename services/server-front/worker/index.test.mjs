import test from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import worker from './index.js';

const origin='https://pilot.example';
const secret='fixture-only-long-random-bridge-key';
function bucket(){let value=null;return {async put(key,body){value=JSON.parse(body);},async get(){return value?{json:async()=>value}:null;},seed(data){value=data;}};}
test('only authorized heartbeat may register a fixed HTTPS tunnel',async()=>{
 const BUCKET=bucket(),env={BUCKET,BRIDGE_KEY:secret};
 const call=(value,key=secret)=>worker.fetch(new Request(origin+'/_bridge/register',{method:'POST',headers:{Authorization:'Bearer '+key},body:JSON.stringify(value)}),env);
 assert.equal((await call({origin:'https://demo.app.lhr.life'},'wrong')).status,403);
 for(const address of ['http://127.0.0.1','https://evil.example','https://demo.app.lhr.life/private','https://x@demo.app.lhr.life'])assert.equal((await call({origin:address})).status,400);
 assert.equal((await call({origin:'https://demo.app.lhr.life'})).status,200);
});
test('offline or stale backend fails closed',async()=>{
 const BUCKET=bucket(),env={BUCKET,BRIDGE_KEY:secret};
 assert.equal((await worker.fetch(new Request(origin+'/api/state'),env)).status,503);
 BUCKET.seed({origin:'https://demo.app.lhr.life',seen:Date.now()-190000});
 assert.equal((await worker.fetch(new Request(origin+'/api/state'),env)).status,503);
});
test('upstream 502 becomes a recoverable page and never retries a write',async()=>{
 const BUCKET=bucket();BUCKET.seed({origin:'https://demo.app.lhr.life',seen:Date.now()});
 const original=globalThis.fetch;let calls=0;
 globalThis.fetch=async()=>{calls++;return new Response('Bad Gateway',{status:502});};
 try{
  const page=await worker.fetch(new Request(origin+'/server/login',{headers:{Accept:'text/html'}}),{BUCKET,BRIDGE_KEY:secret});
  assert.equal(page.status,503);assert((await page.text()).includes('http-equiv="refresh"'));
  const result=await worker.fetch(new Request(origin+'/api/import',{method:'POST',body:'{}'}),{BUCKET,BRIDGE_KEY:secret});
  assert.equal(result.status,503);assert((await result.json()).error.includes('могло сохраниться'));assert.equal(calls,2);
 }finally{globalThis.fetch=original;}
});
test('proxy preserves application cookies and CSRF, never trusts client bridge headers',async()=>{
 const BUCKET=bucket();BUCKET.seed({origin:'https://demo.app.lhr.life',seen:Date.now()});
 const original=globalThis.fetch;let actual;
 globalThis.fetch=async(url,options)=>{actual={url,...options};return new Response('{"ok":true}',{headers:{'Set-Cookie':'__Host-lh-session=fixture; Secure; HttpOnly; Path=/','X-Backend-Addr':'private'}});};
 try{
  const response=await worker.fetch(new Request(origin+'/api/import?x=1',{method:'POST',headers:{Cookie:'__Host-lh-session=fixture','X-LH-CSRF':'csrf-fixture','X-LH-Bridge':'forged','CF-Connecting-IP':'203.0.113.8','Content-Type':'application/json'},body:'{}'}),{BUCKET,BRIDGE_KEY:secret});
  assert.equal(actual.url,'https://demo.app.lhr.life/api/import?x=1');
  assert.equal(actual.headers.get('X-LH-Bridge'),secret);assert.equal(actual.headers.get('X-LH-CSRF'),'csrf-fixture');assert.equal(actual.headers.get('Cookie'),'__Host-lh-session=fixture');
  assert.equal(actual.headers.get('X-LH-Public-Origin'),origin);assert(!response.headers.has('x-backend-addr'));assert(response.headers.get('Set-Cookie').includes('HttpOnly'));
 }finally{globalThis.fetch=original;}
});
