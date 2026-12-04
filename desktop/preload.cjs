'use strict';
const {contextBridge,ipcRenderer}=require('electron');
if(location.pathname==='/react/') {
  contextBridge.exposeInMainWorld('leadHunterDesktop',Object.freeze({
    openFolder:kind=>ipcRenderer.invoke('desktop:open-folder',kind),
    info:()=>ipcRenderer.invoke('desktop:info'),
    minimize:()=>ipcRenderer.invoke('desktop:window','minimize'),
    maximize:()=>ipcRenderer.invoke('desktop:window','maximize'),
    close:()=>ipcRenderer.invoke('desktop:window','close'),
    writeClipboard:value=>ipcRenderer.invoke('desktop:clipboard','write',value),
    readClipboard:()=>ipcRenderer.invoke('desktop:clipboard','read'),
    setMapLayer:enabled=>ipcRenderer.invoke('desktop:map-layer',enabled),
    printDemoCard:value=>ipcRenderer.invoke('desktop:print-card',value),
  }));
}
