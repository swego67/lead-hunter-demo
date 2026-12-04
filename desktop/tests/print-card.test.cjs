'use strict';
const test=require('node:test'),assert=require('node:assert/strict');
const {cardRequest,printCard}=require('../print-card.cjs');
test('print request only accepts positive safe IDs, never supplied HTML/URL',()=>{
  assert.equal(cardRequest({companyId:2,revision:3}),'/demo-card/2?revision=3');
  for(const value of [null,{},'https://evil.org',{companyId:2,revision:0},{companyId:true,revision:1},{companyId:2,revision:1,url:'https://evil.org'},{companyId:2,revision:Number.MAX_SAFE_INTEGER+1}])assert.throws(()=>cardRequest(value));
});
test('stale or foreign response cannot open print window',async()=>{
  const options={BrowserWindow:class{constructor(){throw Error('must not open');}},parent:{},origin:'http://127.0.0.1:1234',token:'private',value:{companyId:2,revision:1},stillTrusted:()=>true};
  await assert.rejects(printCard({...options,fetcher:async(url,init)=>{assert.equal(url,options.origin+'/demo-card/2?revision=1');assert.equal(init.redirect,'error');assert.equal(init.headers['X-Lead-Hunter-Session'],'private');return new Response('',{status:409});}}),/изменился/);
  await assert.rejects(printCard({...options,fetcher:async()=>new Response('x',{headers:{'Content-Type':'text/plain'}})}),/подтвердить/);
  await assert.rejects(printCard({...options,fetcher:async()=>new Response('a'.repeat(200001),{headers:{'Content-Type':'text/html'}})}),/большая/);
  await assert.rejects(printCard({...options,stillTrusted:()=>false,fetcher:async()=>new Response('<h1>test</h1>',{headers:{'Content-Type':'text/html'}})}),/изменилось/);
});
test('print uses isolated scriptless data page and explicit system dialog',async()=>{
  let destroyed=false,opts,loaded,printOpts;
  class Child{
    constructor(options){opts=options;this.webContents={session:{setPermissionRequestHandler(){},setPermissionCheckHandler(){},webRequest:{onBeforeRequest(){}}},on(){},setWindowOpenHandler(){},print(value,cb){printOpts=value;cb(true);}};}
    once(){} async loadURL(url){loaded=url;}show(){}isDestroyed(){return destroyed;}destroy(){destroyed=true;}
  }
  const result=await printCard({BrowserWindow:Child,parent:{},origin:'http://127.0.0.1:1234',token:'secret',value:{companyId:1,revision:1},stillTrusted:()=>true,fetcher:async()=>new Response('<h1>public</h1>',{headers:{'Content-Type':'text/html'}})});
  assert.equal(result.status,'submitted');assert.equal(opts.webPreferences.javascript,false);assert.equal(opts.webPreferences.nodeIntegration,false);assert.equal(opts.webPreferences.contextIsolation,true);assert.equal(opts.webPreferences.sandbox,true);
  assert.equal(printOpts.silent,false);assert.ok(loaded.startsWith('data:text/html;'));assert.ok(!loaded.includes('secret'));assert.ok(destroyed);
});
