/* Read-only import map using the parser already bundled with Vite/Rolldown.
 * No source execution, package installation or automatic deletion.
 */
import fs from 'node:fs';
import path from 'node:path';
import {fileURLToPath} from 'node:url';
import {parseAst} from '../frontend/node_modules/rolldown/dist/parse-ast-index.mjs';

const root=path.resolve(path.dirname(fileURLToPath(import.meta.url)),'..');
const source=path.join(root,'frontend/src');
const names=fs.readdirSync(source,{recursive:true}).filter(f=>/\.(?:tsx?|css)$/.test(f));
const graph={};
const slash=s=>s.split(path.sep).join('/');
for(const file of names){
 const text=fs.readFileSync(path.join(source,file),'utf8'),imports=[];
 if(file.endsWith('.css')){
  for(const m of text.matchAll(/@import\s+['"]([^'"]+)/g))imports.push({specifier:m[1],typeOnly:false});
 }else{
  let ast;try{ast=parseAst(text,{lang:file.endsWith('.tsx')?'tsx':'ts'},file);}catch{throw new Error('Import audit could not parse '+slash(file));}
  function walk(n){
   if(!n||typeof n!=='object')return;
   if(['ImportDeclaration','ExportNamedDeclaration','ExportAllDeclaration'].includes(n.type)&&n.source?.value){
    imports.push({specifier:n.source.value,typeOnly:n.importKind==='type'||n.exportKind==='type'||n.type==='ImportDeclaration'&&n.specifiers.length>0&&n.specifiers.every(s=>s.importKind==='type')});
   }
   if(n.type==='ImportExpression'){
    if(typeof n.source?.value==='string')imports.push({specifier:n.source.value,typeOnly:false});
    else imports.push({specifier:'<dynamic expression>',typeOnly:false,unresolved:true});
   }
   for(const value of Object.values(n))if(Array.isArray(value))value.forEach(walk);else if(value&&typeof value==='object')walk(value);
  }
  walk(ast);
 }
 graph[file]=imports.map(e=>{
  if(!e.specifier.startsWith('.'))return e;
  const base=path.normalize(path.join(path.dirname(file),e.specifier));
  const target=[base,base+'.ts',base+'.tsx',base+'.css',path.join(base,'index.ts')].find(n=>names.includes(n));
  return {...e,target};
 });
}
function reachable(includeTypes){
 const seen=new Set();function visit(file){if(seen.has(file))return;seen.add(file);for(const e of graph[file]||[])if(e.target&&(includeTypes||!e.typeOnly))visit(e.target);}
 visit('main.tsx');return seen;
}
const all=reachable(true),runtime=reachable(false);
const report={format:'lead-hunter-import-map',root:'frontend/src/main.tsx',files:names.length,
 unreachable:names.filter(f=>!all.has(f)).map(slash),typeOnly:names.filter(f=>all.has(f)&&!runtime.has(f)).map(slash),
 dynamicUnresolved:Object.entries(graph).flatMap(([f,edges])=>edges.filter(e=>e.unresolved).map(()=>slash(f))),
 graph:Object.fromEntries(Object.entries(graph).map(([f,ee])=>[slash(f),ee.map(e=>({...e,...(e.target?{target:slash(e.target)}:{})}))])),
 limitations:'Static imports, re-exports, literal dynamic imports and CSS @import only. Assets/tool entry points and dynamic expressions require human review.'};
const out=process.argv[2];
if(out){const destination=path.resolve(out);if(!destination.startsWith(path.join(root,'.runtime')+path.sep))throw new Error('Report must stay inside .runtime');fs.mkdirSync(path.dirname(destination),{recursive:true});fs.writeFileSync(destination,JSON.stringify(report,null,2));console.log(JSON.stringify({files:report.files,unreachable:report.unreachable,typeOnly:report.typeOnly,dynamicUnresolved:report.dynamicUnresolved}));}
else console.log(JSON.stringify(report,null,2));
