const test=require('node:test'),assert=require('node:assert/strict'),path=require('node:path'),fs=require('node:fs'),{createRequire}=require('node:module');
const root=path.resolve(__dirname,'..'),pkg=require('../package.json');
const {FileMatcher}=require('app-builder-lib/out/fileMatcher');

test('desktop packaging uses a versioned directory and explicit app files',()=>{
 assert.equal(pkg.build.directories.output,'../.runtime/desktop-release-${version}');
 const filter=new FileMatcher(root,path.join(root,'unused-test-target'),s=>s,pkg.build.files).createFilter();
 const stat={isDirectory:()=>false};
 for(const name of ['main.cjs','preload.cjs','policy.cjs','print-card.cjs','package.json','assets/icon.png']){
  assert.ok(fs.existsSync(path.join(root,name)));assert.equal(filter(path.join(root,name),stat),true,name);
 }
 for(const name of ['.env','config.yaml','data/platform.sqlite3','tests/policy.test.cjs','node_modules/private/index.js','assets/private.key'])assert.equal(filter(path.join(root,name),stat),false,name);
});

test('only the affected builder matchers are overridden to patched minimatch',()=>{
 for(const owner of ['app-builder-lib','@electron/universal']){
  const req=createRequire(require.resolve(owner+'/package.json'));
  assert.equal(req('minimatch/package.json').version,'11.0.1');
  const {Minimatch}=req('minimatch');
  assert.equal(new Minimatch('assets/**/*',{dot:true}).match('assets/icons/logo.png'),true);
  assert.equal(new Minimatch('*.cjs',{dot:true}).match('data/platform.sqlite3'),false);
 }
 assert.equal(pkg.devDependencies['electron-builder'],'26.18.0');
});
