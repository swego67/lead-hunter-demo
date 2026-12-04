const form=document.querySelector('form'),code=document.querySelector('#code'),status=document.querySelector('#status'),button=document.querySelector('button');
const fragment=new URLSearchParams(location.hash.slice(1));const invitation=fragment.get('invite');
history.replaceState(null,'',location.pathname);
async function login(){
 button.disabled=true;status.textContent='Открываем пространство…';
 const controller=new AbortController(),timer=setTimeout(()=>controller.abort(),20000);
 try{
  const response=await fetch('/server/login',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({code:code.value.trim()}),signal:controller.signal});
  if(!response.headers.get('Content-Type')?.includes('application/json'))throw Error('Соединение восстанавливается. Подождите несколько секунд и повторите вход.');
  const value=await response.json();
  if(!response.ok||!value.ok)throw Error(value.error||'Не удалось войти. Повторите попытку.');
  code.value='';location.replace('/react/');
 }catch(error){
  status.textContent=error instanceof Error&&error.name!=='AbortError'&&error.name!=='TypeError'?error.message:'Сервер не ответил вовремя. Код сохранён — повторите вход через несколько секунд.';
  button.disabled=false;code.focus();
 }finally{clearTimeout(timer);}
}
form.addEventListener('submit',event=>{event.preventDefault();void login();});
if(invitation){code.value=invitation;void login();}else{code.focus();}
