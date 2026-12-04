/* Explicit opt-in live acceptance. Bounded sequential attempts per selected pair, fresh isolated data. */
'use strict';
const path=require('node:path');
const fs=require('node:fs/promises');
const assert=require('node:assert/strict');
const {randomUUID}=require('node:crypto');
const {promisify}=require('node:util');
const runFile=promisify(require('node:child_process').execFile);
const root=path.resolve(__dirname,'..');
const args=process.argv.slice(2);
const requireNoVpn=args.includes('--require-no-vpn'),moscowScenario=args.includes('--moscow-scenario'),expandedScenario=args.includes('--expanded-scenario'),regionalScenario=args.includes('--regional-scenario'),action=args.filter(a=>!['--require-no-vpn','--moscow-scenario','--expanded-scenario','--regional-scenario'].includes(a));
const resume=action.length===1&&/^--resume=[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/.test(action[0])?action[0].slice(9):null;
if(action.length!==1||args.length!==action.length+Number(requireNoVpn)+Number(moscowScenario)+Number(expandedScenario)+Number(regionalScenario)||(action[0]!=='--confirm-external-osm'&&!resume)||((requireNoVpn||moscowScenario||expandedScenario||regionalScenario)&&resume)||(Number(moscowScenario)+Number(expandedScenario)+Number(regionalScenario)>1)){
 console.error('Usage: node tools/check_osm_live.cjs --confirm-external-osm [--require-no-vpn] [--moscow-scenario | --expanded-scenario | --regional-scenario] | --resume=<own-check-uuid>');
 console.error('VK Maps: Krasnodar/hair/500 m, --expanded-scenario hair/5000 m, --moscow-scenario cafe+clinic/1500 m, or --regional-scenario Krasnodar+Sochi/beauty+car/5000 m. New .runtime database; never data/. Up to four sequential attempts per pair; no unbounded retries.');
 process.exitCode=2;
}else void main().catch(()=>{process.exitCode=1;});

async function main(){
 const {_electron}=require(path.join(root,'.venv/Lib/site-packages/playwright/driver/package'));
 const folder=path.join(root,'.runtime','osm-live-checks',resume||randomUUID());
 let previous;
 if(resume){
  previous=JSON.parse(await fs.readFile(path.join(folder,'result.json'),'utf8'));
  assert.equal(previous.personal_database_used,false);assert.equal(previous.packaged,true);
  assert.equal(previous.server,'vk');assert.ok(['completed','partial'].includes(previous.status));assert.ok(previous.candidates>0);
 }else await fs.mkdir(folder,{recursive:true});
 const moscow=moscowScenario||previous?.scenario==='moscow',expanded=expandedScenario||previous?.scenario==='expanded',regional=regionalScenario||previous?.scenario==='regional';let attempts=regional?4:moscow?2:1;
 const executablePath=path.join(root,'.runtime','desktop-release-'+require('../desktop/package.json').version,'win-unpacked','Lead Hunter.exe');
 const env={...process.env};delete env.ELECTRON_RUN_AS_NODE;
 const report={packaged:true,personal_database_used:false,server:'vk',connection:'direct',scenario:regional?'regional':moscow?'moscow':expanded?'expanded':'krasnodar',radius:moscow?1500:expanded||regional?5000:500,per_pair:expanded||regional?100:20,category:regional?'beauty,car':moscow?'cafe,clinic':'hair',automatic_retries:1,automatic_fallback:true,require_no_vpn:requireNoVpn,resumed_without_external_request:!!resume,errors:[],renderer_external_requests:[],artifacts:folder};
 let app;const started=Date.now();
 const launch=async()=>{
  app=await _electron.launch({executablePath,args:['--data-dir='+folder],env,timeout:45000});
  // Hidden test windows must keep polling. Do not change the shipped app's preferences.
  const page=await app.firstWindow();await app.evaluate(({BrowserWindow})=>BrowserWindow.getAllWindows().forEach(w=>{w.webContents.setBackgroundThrottling(false);w.hide();}));
  await page.waitForURL('**/react/**');const origin=new URL(page.url()).origin;
  page.on('pageerror',()=>report.errors.push('JavaScript error'));
  page.on('request',r=>{if(!r.url().startsWith(origin)&&!r.url().startsWith('data:'))report.renderer_external_requests.push(new URL(r.url()).protocol);});
  return page;
 };
 const api=(page,url,body)=>page.evaluate(async({url,body})=>{
  const r=await fetch(url,body?{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)}:{});
  if(!r.ok)throw new Error('Local API HTTP '+r.status);return r.json();
 },{url,body});
 const wait=async(page,id)=>{
  const until=Date.now()+(regional?1000000:moscow?500000:250000);
  while(Date.now()<until){const s=await api(page,'/api/parser?run_id='+id);if(!['queued','running','stopping'].includes(s.run.status))return s;await page.waitForTimeout(250);}
  throw new Error('Live search did not finish within the acceptance deadline');
 };
 const inspectRoute=async()=>{
  const script=await fs.readFile(path.join(root,'tools/osm_route.ps1'),'utf8');
  const powershell=path.join(process.env.SYSTEMROOT||'C:\\Windows','System32/WindowsPowerShell/v1.0/powershell.exe');
  const {stdout}=await runFile(powershell,['-NoProfile','-NonInteractive','-Command',script],{windowsHide:true,timeout:15000,maxBuffer:65536});
  return JSON.parse(stdout);
 };
 try{
  report.stage='network preflight';
  if(requireNoVpn){
   report.route_before=await inspectRoute();
   if(!report.route_before.ordinary_route){report.external_attempts=0;report.error='Проверка без VPN остановлена: обычный физический маршрут не подтверждён. Поисковый запрос не отправлен.';throw new Error('Network preflight failed');}
  }
  report.stage='launch';
  let page=await launch();report.version=await page.evaluate(async()=>(await window.leadHunterDesktop.info()).version);
  assert.equal((await api(page,'/api/state')).companies.length,0);
  await page.locator('.sidebar [data-page=research]').click();
  report.stage='search defaults';
  const parser=page.getByRole('region',{name:'Поиск компаний OSM',exact:true});
  await parser.getByLabel('Сервер OSM',{exact:true}).locator('option[value="vk"]').waitFor({state:'attached'});
  assert.equal(await parser.getByLabel('Сервер OSM',{exact:true}).inputValue(),'vk');
  assert.equal(await parser.getByLabel('Подключение OSM',{exact:true}).count(),0);
  let id;
  if(resume){
   id=previous.run_id||(await api(page,'/api/parser')).run.id;
   await parser.getByLabel('История поисков',{exact:true}).selectOption(id);
   console.log('Continuing saved live results; no external request.');
  }else{
   if(regional){
    await parser.getByLabel('Сочи',{exact:true}).check();
    await parser.locator('summary').filter({hasText:'Авто'}).click();await parser.getByLabel('Автосервис',{exact:true}).check();
   }else if(moscow){
    await parser.getByLabel('Москва',{exact:true}).check();await parser.getByLabel('Краснодар',{exact:true}).uncheck();
    await parser.getByLabel('Салон красоты',{exact:true}).uncheck();
    await parser.locator('summary').filter({hasText:'Еда и напитки'}).click();await parser.getByLabel('Кафе',{exact:true}).check();
    await parser.locator('summary').filter({hasText:'Медицина'}).click();await parser.getByLabel('Клиника',{exact:true}).check();
   }else{
    await parser.getByLabel('Парикмахерская',{exact:true}).check();await parser.getByLabel('Салон красоты',{exact:true}).uncheck();
   }
   await parser.getByLabel('Радиус',{exact:true}).selectOption(moscow?'1500':expanded||regional?'5000':'500');
   await parser.getByLabel('На категорию',{exact:true}).selectOption(expanded||regional?'100':'20');
   await parser.locator('.parser-consent input').check();
   await parser.getByRole('button',{name:'Найти клиентов',exact:true}).click();
   console.log('Started explicit live OSM search: '+attempts+' selected pairs, bounded alternate query and sequential fallback enabled.');
   await parser.getByLabel('История поисков',{exact:true}).locator('option:not([disabled])').first().waitFor({state:'attached'});
   id=await parser.getByLabel('История поисков',{exact:true}).inputValue();
  }
  report.run_id=id;report.stage='response';
  const state=await wait(page,id),run=state.run;
  Object.assign(report,{status:run.status,source_completed:run.status==='completed',candidates:run.candidates.length,with_coordinates:run.candidates.filter(c=>c.coordinates).length,error:run.error,progress:run.progress,external_attempts:state.usage.day_used});
  if(!resume)attempts=run.progress.reduce((sum,p)=>sum+(p.attempts?.length??0),0);else attempts=previous.external_attempts;
  assert.equal(run.parameters.connection,'direct');assert.equal(state.usage.day_used,attempts);assert.equal(run.status,resume?previous.status:'completed');assert.ok(run.candidates.length>0);
  if(resume){assert.deepEqual(run.progress,previous.progress);assert.equal(run.candidates.length,previous.candidates);}
  assert.ok(run.candidates.every(c=>!c.is_demo&&['https://maps.mail.ru/osm/tools/overpass/api/interpreter','https://overpass-api.de/api/interpreter','https://overpass.private.coffee/api/interpreter'].includes(c.source_endpoint)&&c.network_route==='direct'&&c.request_method===(c.source_endpoint.includes('maps.mail.ru')?'GET':'POST')&&c.prospect_assessment));
  report.actual_servers=[...new Set(run.candidates.map(c=>c.source_endpoint))];
  report.priority_scores=run.candidates.map(c=>c.prospect_assessment.score);
  report.source_fields={phones:run.candidates.filter(c=>c.company.phone).length,websites:run.candidates.filter(c=>c.company.website).length,contacts:run.candidates.filter(c=>c.company.parser_data?.contacts.length).length,schedules:run.candidates.filter(c=>c.company.parser_data?.opening_hours).length};
  report.stage='results UI';
  await parser.locator('.parser-candidate').first().waitFor();await page.screenshot({path:path.join(folder,'live-results.png'),fullPage:true});
  report.stage='import';
  await parser.locator('.parser-candidate .select-all input').first().check();
  await parser.getByRole('button',{name:'Добавить выбранные в базу',exact:true}).click();
  await parser.getByRole('link',{name:'Открыть в базе',exact:true}).first().waitFor();
  const saved=await api(page,'/api/state');assert.equal(saved.companies.length,1);
  const linked=(await api(page,'/api/parser?run_id='+id)).run.candidates.find(c=>c.company_id);
  assert.ok(linked);const cid=linked.company_id;
  const imported={operation_id:randomUUID().replaceAll('-',''),run_id:id,ids:[linked.id]};
  assert.equal((await api(page,'/api/parser/import',imported)).existing,1);
  assert.equal((await api(page,'/api/parser/import',imported)).replayed,true);
  const payload={...run.parameters,cities:run.parameters.cities.map(c=>c.id),confirm_external_request:true,operation_id:id};
  assert.equal((await api(page,'/api/parser/start',payload)).replayed,true);report.import_without_duplicate=true;
  report.stage='cache';
  if(resume){
   // An old cache may have expired. Resume must never create a new external attempt.
   report.cache_check_skipped=true;
  }else{
   const cached=await api(page,'/api/parser/start',{...payload,operation_id:randomUUID().replaceAll('-','')});
   const fromCache=await wait(page,cached.run_id);assert.ok(fromCache.run.progress.every(p=>p.cached));assert.equal(fromCache.usage.day_used,attempts);report.cache_without_network=true;
  }
  await app.close();app=null;
  report.stage='restart';
  page=await launch();const reopened=await api(page,'/api/state');assert.equal(reopened.companies.length,1);assert.equal(reopened.companies[0].id,cid);
  const persisted=(await api(page,'/api/parser?run_id='+id)).run;
  assert.equal(persisted.parameters.server,'vk');assert.equal(persisted.candidates.find(c=>c.id===linked.id).company_id,cid);
  assert.equal(persisted.status,run.status);assert.deepEqual(persisted.progress,run.progress);
  assert.equal((await api(page,'/api/parser')).usage.day_used,attempts);report.persistence_after_restart=true;
  if(requireNoVpn){report.route_after=await inspectRoute();assert.equal(report.route_after.ordinary_route,true);}
  assert.deepEqual(report.errors,[]);assert.deepEqual(report.renderer_external_requests,[]);report.stage='complete';report.passed=true;
 }catch(error){report.passed=false;report.check_error_type=error.name;report.check_error=String(error.message).slice(0,1000);process.exitCode=1;}
 finally{
  if(app)await app.close();report.seconds=(Date.now()-started)/1000;
  // Preserve the original live failure; a local resume does not turn it into a full source success.
  await fs.writeFile(path.join(folder,resume?'resume-result.json':'result.json'),JSON.stringify(report,null,2));
  await fs.writeFile(path.join(root,'.runtime','osm-live-checks','latest.json'),JSON.stringify(report,null,2));
  console.log(JSON.stringify(report,null,2));
 }
}
