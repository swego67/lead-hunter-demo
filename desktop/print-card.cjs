'use strict';
const {randomBytes}=require('node:crypto');
function cardRequest(value){
  if(!value||typeof value!=='object'||Object.keys(value).sort().join(',')!=='companyId,revision'||!Number.isSafeInteger(value.companyId)||value.companyId<1||!Number.isSafeInteger(value.revision)||value.revision<1)throw new Error('Выберите сохранённую карточку демо');
  return `/demo-card/${value.companyId}?revision=${value.revision}`;
}
async function printCard({BrowserWindow,parent,origin,token,value,stillTrusted,fetcher=fetch}){
  const route=cardRequest(value);
  const response=await fetcher(origin+route,{headers:{'X-Lead-Hunter-Session':token},redirect:'error',signal:AbortSignal.timeout(10000)});
  if(!response.ok)throw new Error(response.status===409?'Адрес изменился. Перечитайте его перед печатью.':'Карточка недоступна. Перечитайте внешний адрес.');
  if(!response.headers.get('content-type')?.startsWith('text/html'))throw new Error('Не удалось подтвердить карточку');
  const reader=response.body.getReader();let size=0;const chunks=[];
  try{while(true){const {done,value:chunk}=await reader.read();if(done)break;size+=chunk.byteLength;if(size>200000)throw new Error('Карточка слишком большая');chunks.push(chunk);}}finally{await reader.cancel();}
  if(!stillTrusted())throw new Error('Окно изменилось');
  const html=Buffer.concat(chunks).toString('utf8');
  const child=new BrowserWindow({parent,width:820,height:880,title:'Lead Hunter — печать демо',show:false,
    webPreferences:{partition:'print-'+randomBytes(12).toString('hex'),nodeIntegration:false,contextIsolation:true,sandbox:true,webSecurity:true,javascript:false,webviewTag:false}});
  const session=child.webContents.session;
  session.setPermissionRequestHandler((_w,_p,cb)=>cb(false));session.setPermissionCheckHandler(()=>false);
  session.webRequest.onBeforeRequest((details,cb)=>cb({cancel:!details.url.startsWith('data:')}));
  child.webContents.on('will-navigate',event=>event.preventDefault());child.webContents.setWindowOpenHandler(()=>({action:'deny'}));
  try{
    await child.loadURL('data:text/html;charset=utf-8;base64,'+Buffer.from(html).toString('base64'));
    if(!stillTrusted())throw new Error('Окно изменилось');
    child.show();
    return await new Promise((resolve,reject)=>{
      let settled=false;
      const finish=result=>{if(settled)return;settled=true;resolve(result);};
      child.once('closed',()=>finish({status:'cancelled'}));
      child.webContents.print({silent:false,printBackground:true,pageSize:'A4'},(success,reason)=>{if(!success&&reason&&!/cancel/i.test(reason)){settled=true;reject(new Error('Система не смогла напечатать карточку. Проверьте выбранный принтер.'));return;}finish({status:success?'submitted':'cancelled'});});
    });
  }finally{if(!child.isDestroyed())child.destroy();}
}
module.exports={cardRequest,printCard};
