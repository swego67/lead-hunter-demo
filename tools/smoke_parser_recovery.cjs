/* Packaged 0.39 worker/API/UI against fictional, pre-seeded normal cache.
 * No backend monkey patch, public query, personal DB or real clipboard. */
'use strict';
const path=require('node:path');
const fs=require('node:fs/promises');
const assert=require('node:assert/strict');
const {randomUUID}=require('node:crypto');
const {promisify}=require('node:util');
const execFile=promisify(require('node:child_process').execFile);
const root=path.resolve(__dirname,'..');
const {_electron}=require(path.join(root,'.venv/Lib/site-packages/playwright/driver/package'));
const api=(page,url,body)=>page.evaluate(async({url,body})=>{
 const r=await fetch(url,body?{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)}:{});
 const data=await r.json();if(!r.ok)throw Error(data.error||String(r.status));return data;
},{url,body});

async function scenario(width,scheme){
 const folder=path.join(root,'.runtime/desktop-parser-recovery',randomUUID());
 await fs.mkdir(folder,{recursive:true});
 const report={packaged:true,synthetic_transport:true,public_network_requests:0,personal_database_used:false,width,scheme,passed:false,errors:[],renderer_external:[]};
 let app,page;
 const launch=async()=>{
  const env={...process.env};delete env.ELECTRON_RUN_AS_NODE;
  app=await _electron.launch({executablePath:path.join(root,'.runtime','desktop-release-'+require('../desktop/package.json').version,'win-unpacked/Lead Hunter.exe'),args:['--data-dir='+folder],env,timeout:45000});
  page=await app.firstWindow();
  await app.evaluate(({BrowserWindow})=>BrowserWindow.getAllWindows().forEach(w=>{w.webContents.setBackgroundThrottling(false);w.hide();}));
  await page.setViewportSize({width,height:960});await page.emulateMedia({colorScheme:scheme,reducedMotion:'reduce'});
  page.on('pageerror',e=>report.errors.push(e.message));
  await page.waitForURL('**/react/**');const origin=new URL(page.url()).origin;
  page.on('request',r=>{if(!r.url().startsWith(origin)&&!r.url().startsWith('data:'))report.renderer_external.push(r.url());});
  report.version=(await page.evaluate(()=>window.leadHunterDesktop.info())).version;
  assert.equal(report.version,require('../desktop/package.json').version);
  await page.goto(origin+'/react/#page=research');
  await page.waitForFunction(theme=>document.documentElement.dataset.theme===theme,scheme);
  report.actual_theme=await page.locator('html').getAttribute('data-theme');
  return page.getByRole('region',{name:'Поиск компаний OSM',exact:true});
 };
 try{
  await execFile(path.join(root,'.venv/Scripts/python.exe'),[path.join(root,'tools/prepare_parser_recovery_fixture.py'),folder,scheme],{cwd:root,windowsHide:true});
  const fixture=JSON.parse(await fs.readFile(path.join(folder,'fixture.json'),'utf8'));
  let region=await launch();
  await region.getByRole('status').filter({hasText:'Получены данные для 1 из 2'}).waitFor();
  await region.locator('.parser-candidate input[type=checkbox]:enabled').check();
  const before=(await api(page,'/api/parser?run_id='+fixture.run_id)).run;
  const control={processed:2,revision:before.resume_revision,mode:'failed'};
  // Let the real frozen backend apply the POST; discard only its HTTP reply.
  const lost=async route=>{await route.fetch();await route.abort();};
  await page.route('**/api/parser/*/continue',lost);
  await region.getByRole('button',{name:'Повторить неудачные пары · 1',exact:true}).click();
  await region.getByRole('button',{name:'Проверить операцию',exact:true}).waitFor();
  await page.unroute('**/api/parser/*/continue',lost);
  await region.getByRole('button',{name:'Проверить операцию',exact:true}).click();
  await region.getByText('Показано 3 из 3 · выбрано 1',{exact:true}).waitFor();
  const after=(await api(page,'/api/parser?run_id='+fixture.run_id)).run;
  assert.equal(after.status,'completed');assert.equal(after.resume_revision,before.resume_revision+1);
  assert.equal(after.candidates.find(c=>c.id===before.candidates[0].id).company_id,fixture.imported_company_id);
  assert.deepEqual(after.parameters,before.parameters);assert.deepEqual(after.progress[0],before.progress[0]);
  assert.equal(after.progress[1].retries,1);assert.equal(after.progress[1].cached,true);
  assert.equal(new Set(after.candidates.map(c=>c.id)).size,3);
  assert.equal((await api(page,'/api/parser/'+fixture.run_id+'/continue',control)).replayed,true);
  assert.equal((await api(page,'/api/parser')).usage.day_used,0);
  assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),true);
  await page.screenshot({path:path.join(folder,'recovered.png'),fullPage:true});
  report.failed_only=true;report.selection_retained=true;report.lost_response_recovered=true;report.revision_replay=true;
  report.successful_pair_unchanged=true;report.imported_link_retained=true;report.cached_without_network=true;
  await app.close();app=null;region=await launch();
  await region.locator('.parser-candidate').nth(2).waitFor();
  const restarted=(await api(page,'/api/parser?run_id='+fixture.run_id)).run;
  assert.equal(restarted.status,'completed');assert.equal(restarted.candidates.length,3);
  assert.equal(restarted.resume_revision,after.resume_revision);
  assert.equal((await api(page,'/api/parser/'+fixture.run_id+'/continue',control)).replayed,true);
  assert.equal((await api(page,'/api/parser')).usage.day_used,0);
  assert.equal((await api(page,'/api/state')).companies.length,1);
  assert.equal(report.errors.length,0);assert.equal(report.renderer_external.length,0);
  report.restart_preserved=true;report.passed=true;
 }catch(error){report.failure=error.message;if(page)await page.screenshot({path:path.join(folder,'failure.png')}).catch(()=>{});throw error;}
 finally{if(app)await app.close();await fs.writeFile(path.join(folder,'result.json'),JSON.stringify(report,null,2));console.log(JSON.stringify({...report,artifacts:folder}));}
}
(async()=>{await scenario(1440,'dark');await scenario(390,'light');})().catch(e=>{console.error(e);process.exitCode=1;});
