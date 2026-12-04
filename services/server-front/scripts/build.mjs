import {readFileSync,writeFileSync,mkdirSync,readdirSync,copyFileSync} from 'node:fs';
const types={js:'application/javascript',css:'text/css',woff2:'font/woff2',jpg:'image/jpeg',png:'image/png'};
const assets={};for(const name of readdirSync('assets')){const type=types[name.split('.').at(-1)];if(type)assets['/react/assets/'+name]={type,data:readFileSync('assets/'+name).toString('base64')};}
if(!Object.keys(assets).some(path=>path.endsWith('.js')))throw Error('Missing compiled UI');
mkdirSync('dist/server',{recursive:true});mkdirSync('dist/.openai',{recursive:true});
writeFileSync('dist/server/index.js',readFileSync('worker/index.js','utf8').replace('/*ASSET_DATA*/{}',JSON.stringify(assets)));
copyFileSync('.openai/hosting.json','dist/.openai/hosting.json');
