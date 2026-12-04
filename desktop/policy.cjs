'use strict';
const { isIP } = require('node:net');
function localOrigin(value) {
  try { const u=new URL(value); return u.protocol==='http:' && u.hostname==='127.0.0.1' && Number(u.port)>1024 && !u.username && !u.password && u.pathname==='/' && !u.search && !u.hash ? u.origin : null; } catch { return null; }
}
function sameOrigin(value,origin) { try { const u=new URL(value); return u.origin===origin&&!u.username&&!u.password; } catch { return false; } }
function externalUrl(value) {
  if(typeof value!=='string'||value.length>24000)return null;
  if(value.startsWith('mailto:')){try{const raw=value.slice(7);return !/[?#\s]/.test(raw)&&/^[A-Za-z0-9.!#$%&'*+\/=?^_`{|}~-]{1,100}@[A-Za-z0-9.-]+\.[A-Za-z]{2,20}$/.test(decodeURIComponent(raw))?value:null;}catch{return null;}}
  if(/^tel:\+?[0-9]{7,15}$/.test(value))return value;
  try { const u=new URL(value); const host=u.hostname.toLowerCase();
    if(u.protocol!=='https:'||u.username||u.password||u.port&&u.port!=='443'||isIP(host)||!host.includes('.')||host==='localhost'||/\.(?:localhost|local|internal|lan)$/.test(host))return null;
    return u.href;
  } catch { return null; }
}
function trustedSender(event,win,origin) {
  return Boolean(win&&!win.isDestroyed()&&event.sender===win.webContents&&event.senderFrame===win.webContents.mainFrame&&sameOrigin(event.senderFrame.url,origin)&&new URL(event.senderFrame.url).pathname==='/react/');
}
function previewUrl(value,origin){
  try{const u=new URL(value);if(u.username||u.password||u.hash)return null;
    if(u.origin===origin&&(/^\/screenshots\/[a-f0-9]{32}-(desktop|mobile)\.png$/.test(u.pathname)&&!u.search||/^\/preview\/[1-9][0-9]*$/.test(u.pathname)&&/^\?version=[1-9][0-9]*$/.test(u.search)))return u.href;
    if(u.protocol==='http:'&&u.hostname==='127.0.0.1'&&Number(u.port)>1024&&/^\/d\/[a-f0-9]{48}$/.test(u.pathname)&&!u.search)return u.href;
  }catch{}return null;
}
function mapTileUrl(value){
  if(typeof value!=='string')return false;
  const match=/^https:\/\/tile\.openstreetmap\.org\/([0-9]|1[0-9])\/(0|[1-9][0-9]{0,5})\/(0|[1-9][0-9]{0,5})\.png$/.exec(value);
  return !!match&&Number(match[2])<2**Number(match[1])&&Number(match[3])<2**Number(match[1]);
}
function mapTileRequest(details,win,origin,enabled){
  return Boolean(enabled&&win&&!win.isDestroyed()&&details.method==='GET'&&details.resourceType==='image'&&details.webContentsId===win.webContents.id&&details.frame===win.webContents.mainFrame&&sameOrigin(details.frame?.url,origin)&&new URL(details.frame.url).pathname==='/react/'&&mapTileUrl(details.url));
}
function mapTileHeaders(headers,version,origin){
  const next={};
  for(const [k,v] of Object.entries(headers))if(!['x-lead-hunter-session','cookie','authorization','proxy-authorization','user-agent','referer','pragma','cache-control'].includes(k.toLowerCase()))next[k]=v;
  next['User-Agent']='LeadHunter/'+version+' (Electron desktop; interactive OpenStreetMap map)';
  next['Referer']=origin+'/';
  return next;
}
function workspaceRequestAllowed(details,win,origin,enabled,pendingTiles){
  // A tile redirect must not inherit permission to query the local workspace.
  if(pendingTiles.has(details.id)&&pendingTiles.get(details.id)!==details.url)return false;
  const tile=mapTileRequest(details,win,origin,enabled);
  if(tile)pendingTiles.set(details.id,details.url);
  return sameOrigin(details.url,origin)||details.url.startsWith('data:')||details.url.startsWith('blob:')||tile;
}
module.exports={localOrigin,sameOrigin,externalUrl,trustedSender,previewUrl,mapTileUrl,mapTileRequest,mapTileHeaders,workspaceRequestAllowed};
