/* Explicit live test of the packaged shared AI on two empty installations. */
const path=require('node:path');
const fs=require('node:fs/promises');
const {spawnSync}=require('node:child_process');
const {randomUUID}=require('node:crypto');
const assert=require('node:assert/strict');
const root=path.resolve(__dirname,'..');
const {_electron}=require(path.join(root,'.venv/Lib/site-packages/playwright/driver/package'));
async function main(){
 const version=require('../desktop/package.json').version,report=[];
 const env={...process.env};delete env.ELECTRON_RUN_AS_NODE;
 for(let index=0;index<2;index++){
  const folder=path.join(root,'.runtime','shared-ai-native',randomUUID());await fs.mkdir(folder,{recursive:true});
  const prepared=spawnSync(path.join(root,'.venv/Scripts/python.exe'),['-c',"import sys;from pathlib import Path;from platform_app.server import Workspace;from platform_app.experience import save,DEFAULTS;w=Workspace(Path(sys.argv[1])/'platform.sqlite3');save(w.store,{**DEFAULTS,'weather':False});w.close()",folder],{cwd:root,encoding:'utf8'});assert.equal(prepared.status,0,prepared.stderr);
  let app;
  try{
   app=await _electron.launch({executablePath:path.join(root,'.runtime','desktop-release-'+version,'win-unpacked/Lead Hunter.exe'),args:['--data-dir='+folder],env,timeout:45000});
   const page=await app.firstWindow();page.setDefaultTimeout(70000);await page.waitForURL('**/react/**');await page.locator('.hunter-overview').waitFor();
   assert.equal((await page.evaluate(()=>window.leadHunterDesktop.info())).version,version);
   const status=await page.evaluate(async()=>await (await fetch('/api/cloud-ai/status')).json());assert.equal(status.available,true);
   await page.locator('.sidebar [data-page=help]').click();await page.getByLabel('Ваш вопрос',{exact:true}).fill(index?'Как выбрать другой цвет приложения?':'Как добавить файл в портфолио?');await page.getByRole('button',{name:'Спросить ИИ',exact:true}).click();await page.locator('.help-answer').waitFor();
   const answer=await page.locator('.help-answer').innerText();assert(answer.length>20);if(index)assert(/оформлен/i.test(answer)&&!/нет информации о смене|не меняет интерфейс/i.test(answer));else assert(/портфолио/i.test(answer));
   await app.close();app=null;
   const inspected=spawnSync(path.join(root,'.venv/Scripts/python.exe'),['-c',"import json,sqlite3,sys;from pathlib import Path;db=sqlite3.connect(Path(sys.argv[1])/'platform.sqlite3');assert db.execute(\"SELECT 1 FROM preferences WHERE key='groq_credentials'\").fetchone() is None;v=json.loads(db.execute(\"SELECT payload FROM preferences WHERE key='shared_ai_installation'\").fetchone()[0]);print(json.dumps({'installation_id':v['id'],'protected_token':bool(v.get('token')),'provider_key':False}));db.close()",folder],{cwd:root,encoding:'utf8'});assert.equal(inspected.status,0,inspected.stderr);
   const result={version,...JSON.parse(inspected.stdout),answer};assert.equal(result.protected_token,true);report.push(result);
   console.log(JSON.stringify({installation:index+1,...result},null,2));
  }finally{if(app)await app.close();}
 }
 assert.notEqual(report[0].installation_id,report[1].installation_id);
 await fs.writeFile(path.join(root,'.runtime','shared-ai-native-report.json'),JSON.stringify(report,null,2));console.log('PASS: both fresh installations use shared AI without provider keys');
}
main().catch(e=>{console.error(e.message);process.exitCode=1;});
