/** Explicit click actions only. Desktop uses the isolated, gesture-checked IPC. */
export async function writeClipboard(value:string){
  if(window.leadHunterDesktop?.writeClipboard)return window.leadHunterDesktop.writeClipboard(value);
  return navigator.clipboard.writeText(value);
}
export async function readClipboard(){
  if(window.leadHunterDesktop?.readClipboard)return window.leadHunterDesktop.readClipboard();
  return navigator.clipboard.readText();
}
