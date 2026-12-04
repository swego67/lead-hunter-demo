/* One explicit small packaged acceptance, three public records, no personal DB. */
'use strict';
const path=require('node:path'),fs=require('node:fs/promises'),assert=require('node:assert/strict');
const {randomUUID}=require('node:crypto'),{promisify}=require('node:util'),execFile=promisify(require('node:child_process').execFile);
const root=path.resolve(__dirname,'..');
const arg=process.argv.slice(2),resume=arg.length===1&&/^--resume=[a-f0-9-]{36}$/.test(arg[0])?arg[0].slice(9):null;
if(arg.join(' ')!=='--confirm-external-osm'&&!resume){console.error('Usage: node tools/check_company_facts_live.cjs --confirm-external-osm | --resume=<own-check-uuid> (saved data only)');process.exitCode=2;}
else main().catch(()=>{process.exitCode=1;});
async function main(){
 const id=resume||randomUUID(),folder=path.join(root,'.runtime/facts-live',id);
 if(!resume)await execFile(path.join(root,'.venv/Scripts/python.exe'),[path.join(root,'tools/prepare_facts_live.py'),'--confirm-external-osm',id],{cwd:root,windowsHide:true,timeout:30000});
 else{const old=JSON.parse(await fs.readFile(path.join(folder,'result.json'),'utf8'));assert.equal(old.personal_database_used,false);assert.equal(old.packaged,true);assert.equal(old.companies.length,3);}
 const {_electron}=require(path.join(root,'.venv/Lib/site-packages/playwright/driver/package'));
 const report={version:require('../desktop/package.json').version,personal_database_used:false,packaged:true,resumed_without_external_request:!!resume,errors:[],renderer_external_requests:[],folder};let app;
 const env={...process.env};delete env.ELECTRON_RUN_AS_NODE;
 const launch=async()=>{
  app=await _electron.launch({executablePath:path.join(root,'.runtime','desktop-release-'+report.version,'win-unpacked/Lead Hunter.exe'),args:['--data-dir='+folder],env,timeout:45000});
  const page=await app.firstWindow();await app.evaluate(({BrowserWindow})=>BrowserWindow.getAllWindows().forEach(w=>{w.webContents.setBackgroundThrottling(false);w.hide();}));
  await page.waitForURL('**/react/**');const origin=new URL(page.url()).origin;
  page.on('pageerror',e=>report.errors.push(e.message));page.on('console',m=>{if(m.type()==='error')report.errors.push(m.text());});page.on('request',r=>{if(!r.url().startsWith(origin)&&!r.url().startsWith('data:'))report.renderer_external_requests.push(r.url());});return page;
 };
 const api=(page,url)=>page.evaluate(async url=>{const r=await fetch(url);if(!r.ok)throw new Error('Local API '+r.status);return r.json();},url);
 try{
  let page=await launch();await page.goto(new URL('/react/#page=companies',page.url()).href);
  const seed=JSON.parse(await fs.readFile(path.join(folder,'seed.json'),'utf8'));
  if(!resume){for(const c of seed.public_objects)await page.getByLabel('Выбрать '+c.name,{exact:true}).check();
   await page.getByRole('button',{name:'Дополнить сведения выбранных',exact:true}).click();
   console.log('Real packaged enrichment started for three public OSM objects.');}
  else console.log('Checking saved source results; no new enrichment or external request.');
  let state,job;const deadline=Date.now()+240000;
  while(Date.now()<deadline){state=await api(page,'/api/state');job=state.jobs.find(j=>j.kind==='facts-enrichment');if(job&&!['queued','running','stopping'].includes(job.status))break;await page.waitForTimeout(500);}
  assert.equal(job?.status,'completed');report.job_id=job.id;report.results=job.details.results;
  report.companies=[];
  for(const c of seed.public_objects){
   const company=(await api(page,'/api/companies/'+c.id)).company;
   report.companies.push({name:company.name,country:company.country,address:company.address,phone:company.phone,website:company.website,contacts:company.parser_data?.contacts??[],sources:company.fact_sources,issues:company.fact_check?.issues});
   assert.equal(company.country,'Россия');
  }
  const shafran=report.companies.find(c=>c.name==='Шафран');assert.ok(shafran.address.includes('Галерная'));assert.ok(shafran.contacts.some(l=>l.kind==='vk'));
  const target=seed.public_objects.find(c=>c.name==='Шафран');
  await page.goto(new URL('/react/#page=companies&company='+target.id,page.url()).href);
  await page.getByRole('region',{name:'Контакты компании',exact:true}).waitFor();
  assert.equal(await page.locator('.sidebar [data-page=analysis]').count(),0);
  assert.equal(await page.locator('.contact-workspace a.contact-vk').count(),1);report.current_contact_ui=true;
  await page.getByRole('region',{name:'Заполнение сведений',exact:true}).locator('dd').filter({hasText:shafran.address}).waitFor();
  await page.screenshot({path:path.join(folder,'company-facts.png'),fullPage:true});
  await app.close();app=null;page=await launch();
  const after=(await api(page,'/api/companies/'+target.id)).company;assert.equal(after.address,shafran.address);assert.equal(after.country,'Россия');report.persistence_after_restart=true;
  assert.deepEqual(report.errors,[]);assert.deepEqual(report.renderer_external_requests,[]);report.passed=true;
 }catch(e){report.passed=false;report.error=e.message;process.exitCode=1;}
 finally{if(app)await app.close();if(resume){try{await fs.copyFile(path.join(folder,'resume-result.json'),path.join(folder,'resume-history-'+Date.now()+'.json'));}catch(e){if(e.code!=='ENOENT')throw e;}}await fs.writeFile(path.join(folder,resume?'resume-result.json':'result.json'),JSON.stringify(report,null,2));console.log(JSON.stringify(report,null,2));}
}
