/* Packaged UI acceptance on an isolated fictional workspace. */
const path=require('node:path');
const fs=require('node:fs/promises');
const assert=require('node:assert/strict');
const {randomUUID,createHash}=require('node:crypto');
const root=path.resolve(__dirname,'..');
const {_electron}=require(path.join(root,'.venv/Lib/site-packages/playwright/driver/package'));
async function main(){
 const release=process.env.LEAD_HUNTER_RELEASE_DIR||path.join(root,'.runtime/desktop-release-0.41.2-accepted');
 const folder=path.join(root,'.runtime/completion-native',randomUUID());await fs.mkdir(folder,{recursive:true});
 const report={errors:[],screens:[],restart:false};
 const env={...process.env};delete env.ELECTRON_RUN_AS_NODE;
 let app;
 try{
  for(let cycle=0;cycle<2;cycle++){
   app=await _electron.launch({executablePath:path.join(release,'win-unpacked/Lead Hunter.exe'),args:[`--data-dir=${folder}`],env,timeout:45000});
   const page=await app.firstWindow();page.setDefaultTimeout(15000);page.on('pageerror',e=>report.errors.push(e.message));
   await page.waitForURL('**/react/**');await page.getByRole('region',{name:'Обзор Lead Hunter',exact:true}).waitFor();
   assert.equal(await page.evaluate(()=>typeof window.require),'undefined');
   const pose=()=>page.locator('.mascot-lens').evaluate(el=>getComputedStyle(el).transform);
   const first=await pose();await page.waitForFunction(value=>getComputedStyle(document.querySelector('.mascot-lens')).transform!==value,first,{timeout:5500});
   await page.getByRole('button',{name:'Начать охоту за клиентами'}).click();
   await page.getByRole('button',{name:'Начать поиск компаний',exact:false}).waitFor();
   await page.locator('.sidebar .profile-link').click();
   await page.getByRole('button',{name:'Зарегистрироваться',exact:true}).click();
   await page.getByRole('status').filter({hasText:'Регистрация в разработке'}).waitFor();
   await page.locator('.sidebar [data-page=companies]').click();
   await page.getByRole('heading',{name:'База компаний',exact:true}).waitFor();
   assert.equal(await page.locator('.breadcrumb').count(),0);
   await page.locator('.sidebar [data-page=overview]').click();
   await page.screenshot({path:path.join(folder,`native-${cycle}.png`)});
   report.screens.push(`native-${cycle}.png`);
   await app.close();app=null;
  }
  report.restart=true;assert.deepEqual(report.errors,[]);
  const canonical=path.join(root,'platform_app/react_dist');const frozen=path.join(release,'win-unpacked/resources/backend/_internal/platform_app/react_dist');
  const files=await fs.readdir(canonical,{recursive:true});let checked=0;
  for(const file of files){if(!(await fs.stat(path.join(canonical,file))).isFile())continue;assert.deepEqual(await fs.readFile(path.join(canonical,file)),await fs.readFile(path.join(frozen,file)));checked++;}
  report.identical_react_files=checked;
  const output=path.join(root,'.runtime/completion-native-report.json');await fs.writeFile(output,JSON.stringify(report,null,2));console.log(JSON.stringify(report));
 }finally{if(app)await app.close();}
}
main().catch(e=>{console.error(e);process.exitCode=1;});
