/* Packaged 0.41.5 acceptance on an isolated fictional database. */
const path=require('node:path');
const fs=require('node:fs/promises');
const {spawnSync}=require('node:child_process');
const {randomUUID}=require('node:crypto');
const assert=require('node:assert/strict');
const root=path.resolve(__dirname,'..');
const {_electron}=require(path.join(root,'.venv/Lib/site-packages/playwright/driver/package'));
async function main(){
 const folder=path.join(root,'.runtime','acceptance-0415',randomUUID());await fs.mkdir(folder,{recursive:true});
 const seed=spawnSync(path.join(root,'.venv/Scripts/python.exe'),['-c',"import sys;from pathlib import Path;from platform_app.server import Workspace;from platform_app.experience import save,DEFAULTS;w=Workspace(Path(sys.argv[1])/'platform.sqlite3');save(w.store,{**DEFAULTS,'weather':False});w.import_records({'records':[{'name':'Контрольная студия','city':'Казань','category':'Дизайн'}]});w.close()",folder],{cwd:root,encoding:'utf8'});
 assert.equal(seed.status,0,seed.stderr);
 const env={...process.env};delete env.ELECTRON_RUN_AS_NODE;
 let app;const errors=[];const report={version:'0.41.5',fictional_workspace:true};
 async function launch(){
  app=await _electron.launch({executablePath:path.join(root,'.runtime/desktop-release-0.41.5/win-unpacked/Lead Hunter.exe'),args:['--data-dir='+folder],env,timeout:45000});
  const page=await app.firstWindow();page.setDefaultTimeout(15000);page.on('pageerror',e=>errors.push(e.message));await page.waitForURL('**/react/**');await page.locator('.hunter-overview').waitFor();return page;
 }
 try{
  let page=await launch();const origin=new URL(page.url()).origin;
  const info=await page.evaluate(()=>window.leadHunterDesktop.info());assert.equal(info.version,'0.41.5');assert.equal(info.packaged,true);
  const security=await app.evaluate(({BrowserWindow})=>{const p=BrowserWindow.getAllWindows()[0].webContents.getLastWebPreferences();return {sandbox:p.sandbox,isolated:p.contextIsolation,node:p.nodeIntegration};});assert.deepEqual(security,{sandbox:true,isolated:true,node:false});report.security=security;
  assert.equal((await fetch(origin+'/api/portfolio')).status,403);report.private_api=true;
  const first=await page.locator('.mascot-lens').evaluate(el=>getComputedStyle(el).transform);await page.waitForTimeout(1400);const second=await page.locator('.mascot-lens').evaluate(el=>getComputedStyle(el).transform);assert.notEqual(first,second);report.original_lens_animates=true;
  await page.locator('.sidebar [data-page=demos]').click();const templates=await page.evaluate(async()=>{const r=await fetch('/api/state');return (await r.json()).demo_templates;});
  const last=templates.at(-1);await page.getByRole('button',{name:'Посмотреть '+last.name,exact:true}).click();await page.locator('#demo-sample iframe').waitFor();assert.equal(await page.locator('#demo-sample iframe').getAttribute('src'),last.preview_url);report.final_template_preview=true;
  await page.locator('.sidebar [data-page=portfolio]').click();await page.getByLabel('Название',{exact:true}).fill('Контрольный файл');await page.getByLabel('Файл',{exact:true}).setInputFiles({name:'layout.txt',mimeType:'text/plain',buffer:Buffer.from('native portfolio fixture')});await page.getByRole('button',{name:'Добавить в портфолио',exact:true}).click();await page.getByText('Работа сохранена.',{exact:true}).waitFor();report.portfolio_upload=true;
  await page.locator('.sidebar [data-page=appearance]').click();await page.getByRole('button',{name:'Hunter Ember',exact:true}).click();await page.getByRole('button',{name:'Добавить стиль',exact:true}).click();await page.getByRole('button',{name:'Стиль 1',exact:true}).click({button:'right'});await page.getByRole('button',{name:'Переименовать',exact:true}).click();await page.getByLabel('Название стиля',{exact:true}).fill('Мой Hunter');await page.getByRole('button',{name:'Сохранить название',exact:true}).click();await page.getByRole('button',{name:'Сохранить оформление',exact:true}).click();await page.getByText('Оформление сохранено на этом компьютере.',{exact:true}).waitFor();report.context_rename=true;
  await page.waitForTimeout(350);await page.screenshot({path:path.join(folder,'appearance.png'),fullPage:true,animations:'disabled'});
  await page.locator('.sidebar [data-page=settings]').click();await page.getByRole('heading',{name:'Настройки',exact:true}).waitFor();await page.waitForTimeout(350);assert.equal(await page.evaluate(()=>scrollY),0);await page.screenshot({path:path.join(folder,'settings.png'),fullPage:true,animations:'disabled'});assert(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));report.settings_layout=true;
  await app.close();app=null;page=await launch();
  await page.locator('.sidebar [data-page=portfolio]').click();await page.getByRole('heading',{name:'Контрольный файл',exact:true}).waitFor();
  const savedFile=path.join(folder,'downloaded-layout.txt');
  await app.evaluate(({BrowserWindow},destination)=>{globalThis.portfolioDownload={state:'waiting'};BrowserWindow.getAllWindows()[0].webContents.session.once('will-download',(_event,item)=>{item.setSavePath(destination);item.once('done',(_event,state)=>{globalThis.portfolioDownload={state};});});},savedFile);
  await page.getByRole('button',{name:/Скачать layout.txt/}).click();
  const deadline=Date.now()+15000;let downloadState;
  while(Date.now()<deadline){downloadState=await app.evaluate(()=>globalThis.portfolioDownload.state);if(downloadState!=='waiting')break;await page.waitForTimeout(100);}
  assert.equal(downloadState,'completed');const content=await fs.readFile(savedFile);assert.equal(content.toString(),'native portfolio fixture');report.portfolio_native_download_and_restart=true;
  await page.locator('.sidebar [data-page=appearance]').click();await page.getByRole('button',{name:'Мой Hunter',exact:true}).waitFor();report.appearance_restart=true;
  await page.locator('.sidebar [data-page=help]').click();await page.getByPlaceholder('Например: как создать демо?').fill('загрузить файл');await page.getByText('Как добавить файл или дизайн-систему в портфолио?',{exact:true}).waitFor();report.help_search=true;
  assert.deepEqual(errors,[]);report.renderer_errors=errors;
  await fs.writeFile(path.join(folder,'report.json'),JSON.stringify(report,null,2));console.log(JSON.stringify({folder,...report},null,2));
 }finally{if(app)await app.close();}
}
main().catch(e=>{console.error(e.message);process.exitCode=1;});
