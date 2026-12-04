/* Reopen a COPY of our saved public QA records. No new source request. */
const path=require('node:path'),fs=require('node:fs/promises'),assert=require('node:assert/strict');
const {randomUUID}=require('node:crypto');
const root=path.resolve(__dirname,'..');
const {_electron}=require(path.join(root,'.venv/Lib/site-packages/playwright/driver/package'));
async function main(){
 const folder=path.join(root,'.runtime/saved-map-check',randomUUID());await fs.mkdir(folder,{recursive:true});
 const args=process.argv.slice(2);let check=null,count=3,runId=null;
 if(args.length){assert.equal(args.length,1);assert.match(args[0],/^--osm-check=[a-f0-9-]{36}$/);check=args[0].slice(12);const prior=JSON.parse(await fs.readFile(path.join(root,'.runtime/osm-live-checks',check,'result.json'),'utf8'));assert.equal(prior.passed,true);assert.equal(prior.personal_database_used,false);count=prior.candidates;runId=prior.run_id;}
 const source=check?path.join(root,'.runtime/osm-live-checks',check,'platform.sqlite3'):path.join(root,'.runtime/facts-live/c18beb86-2760-4ced-8362-aec969e46b30/platform.sqlite3');
 await fs.copyFile(source,path.join(folder,'platform.sqlite3'));
 const version=require('../desktop/package.json').version,env={...process.env};delete env.ELECTRON_RUN_AS_NODE;
 let app;const report={version,source:check?`accepted public OSM check ${check}`:'three saved public OSM QA records',personal_database_used:false,new_source_request:false,renderer_external:[],errors:[],folder};
 try{
  app=await _electron.launch({executablePath:path.join(root,`.runtime/desktop-release-${version}/win-unpacked/Lead Hunter.exe`),args:[`--data-dir=${folder}`],env});
  const page=await app.firstWindow();await page.waitForURL('**/react/**');const origin=new URL(page.url()).origin;
  await app.evaluate(({BrowserWindow})=>BrowserWindow.getAllWindows().forEach(w=>{w.webContents.setBackgroundThrottling(false);w.hide();}));
  page.on('pageerror',e=>report.errors.push(e.message));page.on('request',r=>{if(!r.url().startsWith(origin)&&!r.url().startsWith('data:'))report.renderer_external.push(r.url());});
  if(check){await page.evaluate(async id=>{const data=await(await fetch('/api/parser?run_id='+id)).json();const r=await fetch('/api/parser/import',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({run_id:id,ids:data.run.candidates.map(c=>c.id),operation_id:crypto.randomUUID().replaceAll('-','')})});if(!r.ok)throw new Error('Import into isolated copy failed');},runId);report.saved_candidates_imported_into_copy=true;}
  const before=await page.evaluate(async()=>(await(await fetch('/api/state')).json()).companies);
  assert.equal(before.length,count);assert.ok(before.every(c=>c.coordinates));const selected=check?before.find(c=>c.contact_methods?.length)||before[0]:before.find(c=>c.name==='Шафран');
  await page.goto(origin+'/react/#view=map');
  const map=page.getByRole('region',{name:'Карта результатов',exact:true});await map.getByText(`${count} с координатами`,{exact:true}).waitFor();
  await map.getByLabel('Компания на карте',{exact:true}).selectOption(String(selected.id));
  await map.locator('.map-selection').getByText(selected.name,{exact:true}).waitFor();
  assert.ok((await map.getByText('Открыть улицы в OpenStreetMap ↗',{exact:true}).getAttribute('href')).startsWith('https://www.openstreetmap.org/'));
  await page.waitForTimeout(600);await page.screenshot({path:path.join(folder,'real-saved-map.png')});
  await map.getByRole('link',{name:'Открыть карточку',exact:true}).click();
  const contacts=page.getByRole('region',{name:'Контакты компании',exact:true});
  await contacts.waitFor();
  if(!check)assert.equal(await contacts.locator('a.contact-vk').getAttribute('href'),'https://vk.com/club17181195');
  else{await contacts.locator('a').first().waitFor();for(const item of selected.contact_methods||[])assert.ok(await contacts.locator('a').evaluateAll((links,url)=>links.some(a=>a.getAttribute('href')===url),item.url),item.kind+' is visible');}
  await page.getByRole('button',{name:'Закрыть карточку',exact:true}).click();
  await page.reload();await page.getByRole('region',{name:'Карта результатов',exact:true}).waitFor();
  const after=await page.evaluate(async()=>(await(await fetch('/api/state')).json()).companies);
  assert.deepEqual(after.map(c=>c.coordinates),before.map(c=>c.coordinates));
  assert.equal(report.errors.length,0);assert.equal(report.renderer_external.length,0);report.saved_real_points=count;report.contact_navigation=true;report.reload=true;report.passed=true;
  report.with_email=before.filter(c=>c.contact_methods?.some(m=>m.kind==='email')).length;
 }catch(e){report.passed=false;report.error=e.message;process.exitCode=1;}
 finally{if(app)await app.close();await fs.writeFile(path.join(folder,'result.json'),JSON.stringify(report,null,2));console.log(JSON.stringify(report,null,2));}
}
main().catch(e=>{console.error(e.message);process.exitCode=1;});
