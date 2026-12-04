'use strict';
const {app,BrowserWindow,Menu,dialog,ipcMain,shell,clipboard}=require('electron');
const {spawn}=require('node:child_process');
const {randomBytes}=require('node:crypto');
const path=require('node:path');
const {existsSync}=require('node:fs');
const {cardRequest,printCard}=require('./print-card.cjs');
const {localOrigin,sameOrigin,externalUrl,trustedSender,previewUrl,mapTileRequest,mapTileHeaders,workspaceRequestAllowed}=require('./policy.cjs');

app.enableSandbox();
app.setAppUserModelId('ru.leadhunter.workspace');
const arg=process.argv.find(a=>a.startsWith('--data-dir='));
const dataDir=arg?path.resolve(arg.slice(11)):path.join(process.env.LOCALAPPDATA||app.getPath('appData'),'LeadHunter','Desktop');
app.setPath('userData',path.join(dataDir,'window'));
let win,backend,origin,closing=false,stopping=false,failed=false;
let mapLayerEnabled=false;
let printing=false;
const token=randomBytes(32).toString('hex');
function backendEnvironment(){
  const env={};for(const k of ['SYSTEMROOT','WINDIR','TEMP','TMP','LOCALAPPDATA','USERPROFILE'])if(process.env[k])env[k]=process.env[k];
  return {...env,PYTHONIOENCODING:'utf-8',PYTHONUTF8:'1'};
}
function startBackend(){
  const root=path.resolve(__dirname,'..');
  const executable=app.isPackaged?path.join(process.resourcesPath,'backend','lead-hunter-backend.exe'):path.join(root,'.venv','Scripts','python.exe');
  const args=[...(app.isPackaged?[]:[path.join(root,'desktop_backend.py')]),'--data-dir',dataDir];
  if(!existsSync(executable))throw new Error('Локальный backend не найден. Переустановите приложение.');
  backend=spawn(executable,args,{cwd:path.dirname(executable),windowsHide:true,stdio:['pipe','pipe','ignore'],env:backendEnvironment()});
  backend.stdin.on('error',()=>{});
  backend.stdin.write(JSON.stringify({token})+'\n');
  return new Promise((resolve,reject)=>{
    let buffer='';const timer=setTimeout(()=>reject(new Error('Запуск занял слишком много времени. Закройте приложение и повторите.')),30000);
    backend.once('error',()=>{clearTimeout(timer);reject(new Error('Не удалось запустить локальный backend.'));});
    backend.stdout.on('data',chunk=>{
      buffer+=chunk.toString('utf8');if(buffer.length>8192){clearTimeout(timer);reject(new Error('Неверный ответ локального backend.'));return;}
      const end=buffer.indexOf('\n');if(end<0)return;
      try{const value=JSON.parse(buffer.slice(0,end));const parsed=localOrigin(value.origin);if(value.ready!==true||!parsed||!Number.isSafeInteger(value.pid)||value.pid<1)throw new Error();origin=parsed;clearTimeout(timer);resolve(origin);}catch{clearTimeout(timer);reject(new Error('Не удалось подтвердить запуск backend.'));}
      buffer='';
    });
    backend.once('exit',()=>{clearTimeout(timer);if(!origin)reject(new Error('Backend завершился до открытия окна.'));else if(!stopping&&!closing){failed=true;void dialog.showMessageBox(win,{type:'error',title:'Lead Hunter',message:'Локальный процесс завершился. Данные остаются в папке приложения.',detail:'Закройте окно и запустите Lead Hunter снова. Несохранённый текст можно скопировать перед закрытием.'});}});
  });
}
async function stopBackend(){
  if(stopping)return;stopping=true;
  if(!backend||backend.exitCode!==null)return;
  const exited=new Promise(resolve=>backend.once('exit',resolve));
  backend.stdin.end('shutdown\n');
  await Promise.race([exited,new Promise(resolve=>setTimeout(resolve,7000))]);
  if(backend.exitCode===null)backend.kill();
}
async function openExternal(value){
  const url=externalUrl(value);if(!url)return;
  const answer=await dialog.showMessageBox(win,{type:'question',title:'Внешняя ссылка',message:'Открыть сайт в вашем браузере?',detail:new URL(url).hostname,buttons:['Отмена','Открыть'],defaultId:0,cancelId:0});
  if(answer.response===1)await shell.openExternal(url);
}
async function openPreview(value){
  const url=previewUrl(value,origin);if(!url)return;
  const child=new BrowserWindow({parent:win,width:1100,height:840,title:'Lead Hunter — Предпросмотр',show:false,
    webPreferences:{partition:'preview-'+randomBytes(12).toString('hex'),nodeIntegration:false,contextIsolation:true,sandbox:true,webSecurity:true,javascript:false,webviewTag:false}});
  const session=child.webContents.session;
  session.setPermissionRequestHandler((_w,_p,callback)=>callback(false));session.setPermissionCheckHandler(()=>false);
  session.webRequest.onBeforeRequest((details,callback)=>{const clean=details.url.split('#')[0];callback({cancel:clean!==url&&!clean.startsWith('data:')});});
  session.webRequest.onBeforeSendHeaders((details,callback)=>{const headers={...details.requestHeaders};if(details.url===url&&sameOrigin(url,origin))headers['X-Lead-Hunter-Session']=token;callback({requestHeaders:headers});});
  child.webContents.on('will-navigate',(event,next)=>{if(next.split('#')[0]!==url)event.preventDefault();});
  child.webContents.setWindowOpenHandler(()=>({action:'deny'}));
  try{await child.loadURL(url);child.show();}catch{child.destroy();}
}
async function createWindow(){
  await startBackend();
  win=new BrowserWindow({width:1440,height:960,minWidth:390,minHeight:640,title:'Lead Hunter',show:false,backgroundColor:'#0d1518',frame:false,icon:path.join(__dirname,'assets','icon.png'),
    webPreferences:{preload:path.join(__dirname,'preload.cjs'),nodeIntegration:false,nodeIntegrationInWorker:false,contextIsolation:true,sandbox:true,webSecurity:true,allowRunningInsecureContent:false,webviewTag:false,spellcheck:false}});
  const session=win.webContents.session;
  const tileRequests=new Map();
  session.setPermissionRequestHandler(async(contents,permission,callback,details)=>{
    if(permission!=='geolocation'||contents!==win.webContents||!sameOrigin(details.requestingUrl||contents.getURL(),origin)){callback(false);return;}
    const answer=await dialog.showMessageBox(win,{type:'question',title:'Местоположение для погоды',message:'Разрешить определить местоположение устройства?',detail:'Координаты будут использованы только для города и погоды. Можно отказаться и указать местоположение вручную.',buttons:['Не разрешать','Разрешить'],defaultId:0,cancelId:0});callback(answer.response===1);
  });
  session.setPermissionCheckHandler((contents,permission,requestingOrigin)=>permission==='geolocation'&&contents===win.webContents&&sameOrigin(requestingOrigin,origin));
  session.webRequest.onBeforeRequest((details,callback)=>callback({cancel:!workspaceRequestAllowed(details,win,origin,mapLayerEnabled,tileRequests)}));
  session.webRequest.onCompleted(details=>tileRequests.delete(details.id));
  session.webRequest.onErrorOccurred(details=>tileRequests.delete(details.id));
  session.webRequest.onBeforeSendHeaders((details,callback)=>{
    if(!workspaceRequestAllowed(details,win,origin,mapLayerEnabled,tileRequests)){callback({cancel:true});return;}
    const headers={...details.requestHeaders};delete headers['X-Lead-Hunter-Session'];
    if(sameOrigin(details.url,origin))headers['X-Lead-Hunter-Session']=token;
    callback({requestHeaders:mapTileRequest(details,win,origin,mapLayerEnabled)?mapTileHeaders(headers,app.getVersion(),origin):headers});
  });
  win.webContents.on('did-start-navigation',(_event,_url,inPlace,isMainFrame)=>{if(isMainFrame&&!inPlace)mapLayerEnabled=false;});
  win.webContents.on('will-navigate',(event,url)=>{if(!sameOrigin(url,origin)){event.preventDefault();void openExternal(url);}});
  win.webContents.on('will-attach-webview',event=>event.preventDefault());
  win.webContents.setWindowOpenHandler(({url})=>{if(previewUrl(url,origin))void openPreview(url);else if(externalUrl(url))void openExternal(url);return {action:'deny'};});
  win.webContents.on('will-prevent-unload',event=>{
    const answer=dialog.showMessageBoxSync(win,{type:'question',title:'Несохранённые изменения',message:'Закрыть окно и потерять несохранённые правки?',buttons:['Остаться','Закрыть'],defaultId:0,cancelId:0});
    if(answer===1)event.preventDefault();
  });
  win.on('closed',()=>{win=null;app.quit();});
  await win.loadURL(origin+'/react/#page=overview');
  win.show();
}
ipcMain.handle('desktop:print-card',async(event,value)=>{
  if(!trustedSender(event,win,origin)||printing)throw new Error('Печать недоступна');
  cardRequest(value);
  if(!await event.senderFrame.executeJavaScript('navigator.userActivation.isActive'))throw new Error('Нажмите кнопку печати');
  if(!trustedSender(event,win,origin))throw new Error('Окно изменилось');
  if(printing)throw new Error('Печать уже открыта');
  printing=true;
  try{return await printCard({BrowserWindow,parent:win,origin,token,value,stillTrusted:()=>trustedSender(event,win,origin)});}finally{printing=false;}
});
ipcMain.handle('desktop:open-folder',async(event,kind)=>{
  if(!trustedSender(event,win,origin)||!['data','logs'].includes(kind))throw new Error('Папка недоступна');
  const folder=kind==='logs'?path.join(dataDir,'logs'):dataDir;
  require('node:fs').mkdirSync(folder,{recursive:true});
  const result=await shell.openPath(folder);if(result)throw new Error('Не удалось открыть папку');
});
ipcMain.handle('desktop:info',event=>{if(!trustedSender(event,win,origin))throw new Error('Недопустимый отправитель');return {version:app.getVersion(),packaged:app.isPackaged,platform:process.platform,mode:'local'};});
ipcMain.handle('desktop:map-layer',async(event,enabled)=>{
  if(!trustedSender(event,win,origin)||typeof enabled!=='boolean')throw new Error('Недопустимый запрос карты');
  if(enabled&&!await event.senderFrame.executeJavaScript('navigator.userActivation.isActive'))throw new Error('Нажмите кнопку включения улиц');
  if(!trustedSender(event,win,origin))throw new Error('Окно изменилось');
  mapLayerEnabled=enabled;
});
ipcMain.handle('desktop:clipboard',async(event,action,value)=>{
  if(!trustedSender(event,win,origin)||!['read','write'].includes(action))throw new Error('Недопустимый запрос буфера');
  if(!await event.senderFrame.executeJavaScript('navigator.userActivation.isActive'))throw new Error('Нажмите кнопку копирования или вставки');
  if(!trustedSender(event,win,origin))throw new Error('Окно изменилось');
  if(action==='read')value=clipboard.readText();
  if(typeof value!=='string'||value.length>170000||value.includes('\0'))throw new Error('Допустим текст буфера до 170 000 символов');
  if(action==='write'){clipboard.writeText(value);return;}
  return value;
});
ipcMain.handle('desktop:window',(event,action)=>{
  if(!trustedSender(event,win,origin))throw new Error('Недопустимый отправитель');
  if(action==='minimize')win.minimize();else if(action==='maximize'){if(win.isMaximized())win.unmaximize();else win.maximize();}else if(action==='close')win.close();else throw new Error('Неизвестное действие');
});
if(!app.requestSingleInstanceLock())app.quit();else {
  app.on('second-instance',()=>{if(win){if(win.isMinimized())win.restore();win.show();win.focus();}});
  app.on('before-quit',event=>{
    if(stopping)return;
    // A renderer dirty guard must run before terminating its backend.
    if(win&&!win.isDestroyed()&&!closing){event.preventDefault();win.close();return;}
    event.preventDefault();closing=true;void stopBackend().finally(()=>app.quit());
  });
  app.whenReady().then(async()=>{
    Menu.setApplicationMenu(null);
    try{await createWindow();}catch(error){failed=true;dialog.showErrorBox('Lead Hunter — ошибка запуска',error.message);closing=true;await stopBackend();app.quit();}
  });
}
