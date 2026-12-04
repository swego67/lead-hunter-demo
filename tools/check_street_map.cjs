/* Packaged integration with synthetic PNG tiles. Never request public map tiles. */
const path=require('node:path'),fs=require('node:fs/promises'),assert=require('node:assert/strict');
const {randomUUID}=require('node:crypto');
const {execFileSync}=require('node:child_process');
const root=path.resolve(__dirname,'..');
const {_electron}=require(path.join(root,'.venv/Lib/site-packages/playwright/driver/package'));
async function main(){
 const folder=path.join(root,'.runtime/street-map-native',randomUUID());await fs.mkdir(folder,{recursive:true});
 const source=`from pathlib import Path
import io,sys
from PIL import Image,ImageDraw
from platform_app.storage import Store
from platform_app.domain import prepare_company
p=Path(sys.argv[1]);s=Store(p/'platform.sqlite3')
c=prepare_company({'name':'Native Street Map QA','city':'Kazan'},demo=True);c['coordinates']={'lat':55.79,'lon':49.12};s.import_companies([c],'Synthetic tile QA')
im=Image.new('RGB',(256,256),'#dce9dc');d=ImageDraw.Draw(im);d.rectangle((0,116,256,140),fill='white');d.rectangle((116,0,140,256),fill='white');d.text((12,12),'TEST TILE',fill='#193830');im.save(p/'tile.png')`;
 execFileSync(path.join(root,'.venv/Scripts/python.exe'),['-c',source,folder],{cwd:root,windowsHide:true});
 const png=await fs.readFile(path.join(folder,'tile.png')),env={...process.env};delete env.ELECTRON_RUN_AS_NODE;
 const version=require('../desktop/package.json').version,report={version,personal_database_used:false,public_tile_requests:0,mocked_tiles:[],errors:[],folder};let app;
 try{
  app=await _electron.launch({executablePath:path.join(root,`.runtime/desktop-release-${version}/win-unpacked/Lead Hunter.exe`),args:[`--data-dir=${folder}`],env});
  const page=await app.firstWindow();await app.evaluate(({BrowserWindow})=>BrowserWindow.getAllWindows().forEach(w=>{w.setBackgroundThrottling(false);w.setOpacity(0);w.setSkipTaskbar(true);}));
  page.on('pageerror',e=>report.errors.push(e.message));await page.waitForURL('**/react/**');const origin=new URL(page.url()).origin;
  await page.route('https://tile.openstreetmap.org/**',r=>{report.mocked_tiles.push(r.request().url());return r.fulfill({body:png,contentType:'image/png'});});
  await page.goto(origin+'/react/#view=map');
  // CDP evaluate itself supplies a transient user gesture. Wait for it to expire
  // before checking an unsolicited renderer call, rather than testing the debugger.
  const denied=await page.evaluate(()=>new Promise(resolve=>setTimeout(async()=>{try{await window.leadHunterDesktop.setMapLayer(true);resolve(false);}catch{resolve(true);}},5600)));assert.equal(denied,true);report.no_gesture_denied=true;
  const map=page.getByRole('region',{name:'Карта результатов',exact:true});await map.locator('.map-stage').scrollIntoViewIfNeeded();
  await map.getByRole('button',{name:'Включить улицы · OpenStreetMap',exact:true}).click();
  await map.getByText('Уличная подложка загружена.',{exact:false}).waitFor();assert.ok(report.mocked_tiles.length>0&&report.mocked_tiles.length<=20);
  await page.screenshot({path:path.join(folder,'native-mock-map.png')});
  await map.getByLabel('Компания на карте',{exact:true}).selectOption({label:'Native Street Map QA · Kazan · DEMO'});
  await map.locator('.map-selection').getByText('Native Street Map QA · DEMO',{exact:true}).waitFor();
  await page.reload();await map.getByRole('button',{name:'Включить улицы · OpenStreetMap',exact:true}).waitFor();assert.equal(await map.locator('.map-tile-layer img').count(),0);report.reload_requires_click=true;
  assert.equal(report.errors.length,0);report.passed=true;
 }catch(e){report.passed=false;report.failure=e.message;process.exitCode=1;if(app){const p=await app.firstWindow();await p.screenshot({path:path.join(folder,'failure.png')});await fs.writeFile(path.join(folder,'failure-body.txt'),await p.locator('body').innerText());}}
 finally{if(app)await app.close();await fs.writeFile(path.join(folder,'result.json'),JSON.stringify(report,null,2));console.log(JSON.stringify(report,null,2));}
}
main().catch(e=>{console.error(e);process.exitCode=1;});
