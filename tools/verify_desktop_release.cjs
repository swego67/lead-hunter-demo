/* Read-only comparison of the shipped release and its canonical source assets. */
'use strict';
const fs=require('node:fs');
const path=require('node:path');
const crypto=require('node:crypto');
const assert=require('node:assert/strict');
const {pathToFileURL}=require('node:url');
const root=path.resolve(__dirname,'..');
const source=JSON.parse(fs.readFileSync(path.join(root,'desktop/package.json'),'utf8'));
const hash=p=>crypto.createHash('sha256').update(fs.readFileSync(p)).digest('hex');
function files(folder,prefix=''){
 return fs.readdirSync(path.join(folder,prefix),{withFileTypes:true}).flatMap(e=>{
  assert.ok(!e.isSymbolicLink(),'Release resources must not be symbolic links');
  return e.isDirectory()?files(folder,path.join(prefix,e.name)):[path.join(prefix,e.name)];
 });
}
async function main(){
 assert.match(source.version,/^\d+\.\d+\.\d+$/);
 const release=process.env.LEAD_HUNTER_RELEASE_DIR||path.join(root,'.runtime','desktop-release-'+source.version);
 const asar=await import(pathToFileURL(path.join(root,'desktop/node_modules/@electron/asar/lib/asar.js')).href);
 const archive=path.join(release,'win-unpacked/resources/app.asar');
 for(const name of ['main.cjs','preload.cjs','policy.cjs','print-card.cjs']){
  assert.deepEqual(asar.extractFile(archive,name),fs.readFileSync(path.join(root,'desktop',name)),name);
 }
 const metadata=JSON.parse(asar.extractFile(archive,'package.json'));
 for(const key of ['name','version','main','productName'])assert.equal(metadata[key],source[key],key);
 const canonical=path.join(root,'platform_app/react_dist');
 const frozen=path.join(release,'win-unpacked/resources/backend/_internal/platform_app/react_dist');
 const names=files(canonical).sort();assert.ok(names.length);assert.deepEqual(names,files(frozen).sort());
 for(const name of names)assert.equal(hash(path.join(canonical,name)),hash(path.join(frozen,name)),name);
 const backend=path.join(release,'win-unpacked/resources/backend/lead-hunter-backend.exe');
 const browserRoot=path.join(release,'win-unpacked/resources/backend/_internal/.browsers');
 const fullBrowser=fs.readdirSync(browserRoot).find(name=>name.startsWith('chromium-'));
 assert.ok(fullBrowser,'Visible Chromium for manual verification must be packaged');
 assert.ok(fs.existsSync(path.join(browserRoot,fullBrowser,'chrome-win64/chrome.exe')),'Visible Chromium executable missing');
 assert.equal(hash(path.join(root,'.runtime/desktop-backend/lead-hunter-backend/lead-hunter-backend.exe')),hash(backend));
 const installer=path.join(release,`Lead-Hunter-Setup-${source.version}-x64.exe`);
 const report={version:source.version,ipc_files_identical:4,packaged_metadata_matches:true,
  react_files_identical:names.length,backend_identical:true,visible_chromium_packaged:true,installer_bytes:fs.statSync(installer).size,
  installer_sha256:hash(installer),backend_sha256:hash(backend),asar_sha256:hash(archive)};
 const output=path.join(root,'.runtime',`release-${source.version}-verified.json`);
 fs.writeFileSync(output,JSON.stringify(report,null,2));process.stdout.write(JSON.stringify(report,null,2)+'\n');
}
main().catch(e=>{console.error(e.message);process.exitCode=1;});
