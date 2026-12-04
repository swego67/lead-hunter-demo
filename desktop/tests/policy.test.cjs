const {test}=require('node:test');
const assert=require('node:assert/strict');
const {mapTileUrl,mapTileRequest,mapTileHeaders,workspaceRequestAllowed}=require('../policy.cjs');

test('tile redirects cannot reach local backend or another resource',()=>{
  const origin='http://127.0.0.1:8456',frame={url:origin+'/react/'},win={isDestroyed:()=>false,webContents:{id:1,mainFrame:frame}},pending=new Map();
  const request={id:23,url:'https://tile.openstreetmap.org/4/3/2.png',method:'GET',resourceType:'image',webContentsId:1,frame};
  assert.equal(workspaceRequestAllowed(request,win,origin,true,pending),true);
  assert.equal(workspaceRequestAllowed(request,win,origin,false,pending),false);
  for(const url of [origin+'/api/state','https://tile.openstreetmap.org/4/3/1.png','https://evil.org/a.png','data:image/png,test'])assert.equal(workspaceRequestAllowed({...request,url},win,origin,true,pending),false);
  assert.equal(workspaceRequestAllowed(request,win,origin,true,pending),true);
  assert.equal(workspaceRequestAllowed({...request,id:24,url:origin+'/api/state'},win,origin,false,pending),true);
  assert.equal(workspaceRequestAllowed({...request,id:25},win,origin,false,pending),false);
});

test('map tile URLs are exact bounded HTTPS coordinates, without other resources',()=>{
  for(const v of ['https://tile.openstreetmap.org/0/0/0.png','https://tile.openstreetmap.org/19/524287/524287.png'])assert.equal(mapTileUrl(v),true);
  for(const v of ['http://tile.openstreetmap.org/0/0/0.png','https://tile.openstreetmap.org:443/0/0/0.png','https://tile.openstreetmap.org/20/0/0.png','https://tile.openstreetmap.org/0/1/0.png','https://tile.openstreetmap.org/1/0/2.png','https://tile.openstreetmap.org/1/-1/0.png','https://tile.openstreetmap.org/01/0/0.png','https://tile.openstreetmap.org/1/00/0.png','https://tile.openstreetmap.org/1/0/0.svg','https://tile.openstreetmap.org/1/0/0.png?a=1','https://tile.openstreetmap.org/1/0/0.png#test','https://tile.openstreetmap.org.evil.org/1/0/0.png','https://user@tile.openstreetmap.org/1/0/0.png',null])assert.equal(mapTileUrl(v),false,v);
});
test('tile egress requires opt-in, the main React frame, and only image GET',()=>{
  const origin='http://127.0.0.1:8456',mainFrame={url:origin+'/react/'},win={isDestroyed:()=>false,webContents:{id:14,mainFrame}};
  const d={url:'https://tile.openstreetmap.org/5/3/2.png',method:'GET',resourceType:'image',webContentsId:14,frame:mainFrame};
  assert.equal(mapTileRequest(d,win,origin,true),true);assert.equal(mapTileRequest(d,win,origin,false),false);
  for(const patch of [{method:'POST'},{resourceType:'xhr'},{resourceType:'subFrame'},{resourceType:'script'},{webContentsId:13},{frame:null},{frame:{url:origin+'/react/'}},{url:'https://evil.org/5/3/2.png'}])assert.equal(mapTileRequest({...d,...patch},win,origin,true),false);
  mainFrame.url=origin+'/preview/1';assert.equal(mapTileRequest(d,win,origin,true),false);
});
test('tile headers never leak workspace tokens, cookies or credentials; keep validators',()=>{
  const h=mapTileHeaders({'X-Lead-Hunter-Session':'PRIVATE','x-lead-hunter-session':'PRIVATE2',Cookie:'PRIVATE',Authorization:'PRIVATE','Proxy-Authorization':'PRIVATE','User-Agent':'old',Referer:'private-page','Cache-Control':'no-cache',Pragma:'no-cache','If-None-Match':'etag','If-Modified-Since':'date'},'0.34.0','http://127.0.0.1:8456');
  assert.equal(JSON.stringify(h).includes('PRIVATE'),false);assert.equal(h['User-Agent'],'LeadHunter/0.34.0 (Electron desktop; interactive OpenStreetMap map)');assert.equal(h.Referer,'http://127.0.0.1:8456/');assert.equal(h['If-None-Match'],'etag');assert.equal(h['If-Modified-Since'],'date');assert.equal(h['Cache-Control'],undefined);
});
const {localOrigin,externalUrl,sameOrigin,trustedSender,previewUrl}=require('../policy.cjs');
test('only an exact loopback backend origin is accepted',()=>{
  assert.equal(localOrigin('http://127.0.0.1:21803'),'http://127.0.0.1:21803');
  for(const value of ['https://example.com','http://localhost:21803','http://127.0.0.1:80','http://user@127.0.0.1:21803','http://127.0.0.1:21803/react/','http://127.0.0.1:21803/?token=secret'])assert.equal(localOrigin(value),null);
});
test('external navigation rejects privileged and local protocols',()=>{
  assert.equal(externalUrl('mailto:studio+test@example.org'),'mailto:studio+test@example.org');
  assert.equal(externalUrl('mailto:test%3Fname@example.org'),'mailto:test%3Fname@example.org');
  for(const value of ['mailto:a@example.org?bcc=evil@example.org','mailto:a@example.org#x','mailto:a%0Ab@example.org','mailto:a%0Db@example.org','mailto:broken','mailto:%ZZ@example.org'])assert.equal(externalUrl(value),null);
  assert.equal(externalUrl('https://gemini.google.com/app'),'https://gemini.google.com/app');
  for(const url of ['file:///C:/windows','javascript:alert(1)','http://example.com','https://user:pass@example.com','https://127.0.0.1','https://[::1]','https://app.local','https://example.com:9999','https://localhost'])assert.equal(externalUrl(url),null);
  assert.equal(sameOrigin('http://127.0.0.1:22','http://127.0.0.1:21803'),false);
});
test('phone links have no service codes, arguments or arbitrary handlers',()=>{
  assert.equal(externalUrl('tel:+79990000000'),'tel:+79990000000');
  assert.equal(externalUrl('tel:79990000000'),'tel:79990000000');
  for(const url of ['tel:+79990000000;ext=3','tel:+79990000000?x=y','tel:*100#','tel:+123','tel:+79990000000\n','tg://resolve?phone=123','whatsapp://send?phone=123'])assert.equal(externalUrl(url),null);
});
test('IPC only belongs to the main React frame',()=>{
  const frame={url:'http://127.0.0.1:21803/react/#page=overview'},contents={mainFrame:frame},win={webContents:contents,isDestroyed:()=>false},event={sender:contents,senderFrame:frame};
  assert.equal(trustedSender(event,win,'http://127.0.0.1:21803'),true);
  assert.equal(trustedSender({...event,senderFrame:{...frame}},win,'http://127.0.0.1:21803'),false);
  frame.url='http://127.0.0.1:21803/preview/1';assert.equal(trustedSender(event,win,'http://127.0.0.1:21803'),false);
});
test('read-only preview windows have a strict route allowlist',()=>{
  const origin='http://127.0.0.1:21803';
  for(const url of [origin+'/preview/1?version=2',origin+'/screenshots/'+'a'.repeat(32)+'-desktop.png','http://127.0.0.1:23000/d/'+'b'.repeat(48)])assert.equal(previewUrl(url,origin),url);
  for(const url of [origin+'/api/state',origin+'/react/',origin+'/preview/1?version=2&secret=x','http://127.0.0.1:23000/api/state','https://example.com/preview/1?version=2'])assert.equal(previewUrl(url,origin),null);
});
