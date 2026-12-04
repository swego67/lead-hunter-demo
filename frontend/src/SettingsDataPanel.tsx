import {useEffect,useRef,useState} from 'react';
import type {RefObject} from 'react';
import {request,RequestError,workspace} from './api';
import {backup as readBackup} from './settingsTypes';
import type {Backup} from './settingsTypes';
import type {WorkspaceState} from './types';
import type {Mutation} from './navigation';
import {activeStatus,messageOf} from './navigation';
import {formatTime} from './formatting';
const bytes=(n:number)=>new Intl.NumberFormat('ru-RU').format(n)+' байт';
const unknown=(e:unknown)=>!(e instanceof RequestError)||e.uncertain;
export function SettingsDataPanel({data,workspaceBusy,mutate,guard}:{data:WorkspaceState;workspaceBusy:boolean;mutate:Mutation;guard:RefObject<()=>boolean>}){
 const [operation,setOperation]=useState(''),[busy,setBusy]=useState(false),[error,setError]=useState(''),[message,setMessage]=useState('');
 const [archive,setArchive]=useState<Backup|null>(null),[backupUnknown,setBackupUnknown]=useState(false);
 const [storage,setStorage]=useState(data.screenshot_storage),[confirmDelete,setConfirmDelete]=useState({older:false,orphans:false}),[deleteUnknown,setDeleteUnknown]=useState(false);
 const alive=useRef(false),locked=useRef(false),disabled=busy||workspaceBusy;
 const hasJobs=data.jobs.some(j=>activeStatus(j.status));
 useEffect(()=>{alive.current=true;return()=>{alive.current=false;};},[]);
 useEffect(()=>setStorage(data.screenshot_storage),[data.screenshot_storage]);
 useEffect(()=>setConfirmDelete({older:false,orphans:false}),[storage.older.token,storage.orphans.token]);
 useEffect(()=>{guard.current=()=>!locked.current&&(!(deleteUnknown||backupUnknown)||confirm('Исход операции с данными не проверен. Покинуть настройки?'));return()=>{guard.current=()=>true;};},[guard,deleteUnknown,backupUnknown]);
 useEffect(()=>{const prevent=(e:BeforeUnloadEvent)=>{if(locked.current||deleteUnknown||backupUnknown)e.preventDefault();};window.addEventListener('beforeunload',prevent);return()=>window.removeEventListener('beforeunload',prevent);},[deleteUnknown,backupUnknown]);
 function start(kind:string){if(locked.current||workspaceBusy)return false;locked.current=true;setOperation(kind);setBusy(true);setError('');setMessage('');return true;}
 function finish(){locked.current=false;if(alive.current){setBusy(false);setOperation('');}}
 async function check(_kind:'storage'){
  if(!start('read'))return;
  try{const next=workspace(await request('/api/state'));if(alive.current){setStorage(next.screenshot_storage);setConfirmDelete({older:false,orphans:false});setDeleteUnknown(false);setMessage('Состав снимков перечитан. Для удаления подтвердите новый состав отдельным действием.');}}
  catch(e){if(alive.current)setError(messageOf(e));}finally{finish();}
 }
  async function createBackup(){
    if(hasJobs)return;if(backupUnknown&&!confirm('Предыдущая копия могла быть создана. Проверили папку backups? Создать ещё один отдельный архив?'))return;
    if(!start('backup'))return;
    try{const result=readBackup(await mutate('/api/backups',{confirm_backup:true}));if(alive.current){setArchive(result);setBackupUnknown(false);setMessage('Резервная копия готова. Скачайте ZIP и сохраните отдельно от приложения.');}}
    catch(e){if(alive.current){if(unknown(e)){setBackupUnknown(true);setError('Исход создания копии неизвестен. Архив мог появиться в папке backups рядом с базой. Проверьте папку; повтор создаст отдельный архив. Автоматического повтора нет.');}else setError(messageOf(e));}}finally{finish();}
  }
  async function clean(scope:'older'|'orphans'){
    if(hasJobs||deleteUnknown||!confirmDelete[scope]||!storage[scope].count)return;
    const token=storage[scope].token;if(!start('delete'))return;
    try{const result=await mutate('/api/screenshots/delete',{scope,expected_token:token,confirm_delete:true});if(!['removed','hidden','failed'].every(k=>Number.isSafeInteger(result[k])&&Number(result[k])>=0))throw new Error('Ответ очистки не прочитан.');
      if(alive.current){setConfirmDelete({older:false,orphans:false});setMessage(`Удалено PNG: ${result.removed}. Скрыто: ${result.hidden}. Ошибок удаления: ${result.failed}. Измерения, история и демо сохранены.`);}
    }catch(e){if(alive.current){setConfirmDelete({older:false,orphans:false});if(unknown(e)){setDeleteUnknown(true);setError('Исход очистки неизвестен. Перечитайте состав снимков перед новым удалением. Автоматического повтора нет.');}else{if(messageOf(e).includes('Состав снимков изменился'))setDeleteUnknown(true);setError(messageOf(e));}}}finally{finish();}
  }
return <div className="settings-data-stack">{error?<p className="react-error" role="alert">{error}</p>:null}<p className="react-feedback" role="status">{message}</p>    <section className="surface react-settings-backup" aria-label="Резервная копия"><h2>Резервная копия</h2><p>Компании, история, сообщения, версии демо, настройки и PNG — в одном ZIP. До 64 МиБ и 510 снимков.</p><p className="caption">Архив не шифруется и остаётся в папке backups рядом с базой. Сохраните скачанную копию отдельно. Автоматического удаления старых ZIP нет.</p><button className="button primary" disabled={disabled||hasJobs} onClick={()=>void createBackup()}>{operation==='backup'?'Создаём копию…':backupUnknown?'Создать ещё одну копию':'Создать резервную копию'}</button>
      {archive?<div className="react-backup-result"><h3>Подтверждённая копия</h3><p>{formatTime(archive.created_at)} · {bytes(archive.bytes)} · {archive.images} PNG</p><a className="button secondary" href={archive.download_url} download={archive.filename}>Скачать ZIP</a>{backupUnknown?<p className="caption">Эта ссылка относится к предыдущей подтверждённой копии.</p>:null}</div>:null}
      <details className="restore-help"><summary>Как восстановить данные</summary><p>Восстановление создаёт отдельную новую папку и сохраняет текущую базу. Из папки проекта выполните команду со своим ZIP и новой папкой назначения:</p><pre>{String.raw`.\.venv\Scripts\python.exe restore_workspace.py "C:/путь/копия.zip" --destination "C:/путь/восстановлено"`}</pre><p className="caption">Команда проверит архив и выведет строку запуска отдельного пространства. Родительская папка должна существовать, папка назначения — ещё нет. Восстановление из браузера не выполняется.</p></details>
    </section>
<details className="surface settings-maintenance"><summary>Обслуживание хранилища</summary>    <section className="surface react-settings-storage" aria-label="Хранилище снимков"><h2>Хранилище снимков</h2><p>{storage.all.count} PNG · {bytes(storage.all.bytes)}</p><p className="caption">Очистка необратимо удаляет только PNG анализатора. Измерения, оценки, история, фото/логотипы и версии демо остаются. Неиспользуемые — PNG без ссылок из сохранённых измерений и заданий, включая остатки остановленных попыток.</p>
      {(['older','orphans'] as const).map(scope=><fieldset className="react-storage-selection" key={scope} disabled={disabled||hasJobs||deleteUnknown||!storage[scope].count}><legend>{scope==='older'?'Старше 30 дней':'Неиспользуемые снимки'}</legend><p>{storage[scope].count} PNG · {bytes(storage[scope].bytes)}</p><label className="react-authorization"><input name={`confirm_${scope}`} type="checkbox" checked={confirmDelete[scope]} onChange={e=>setConfirmDelete(old=>({...old,[scope]:e.target.checked}))}/>{scope==='older'?'Подтверждаю удаление PNG старше 30 дней':'Подтверждаю удаление неиспользуемых PNG'}</label><button className="button secondary" disabled={disabled||hasJobs||deleteUnknown||!storage[scope].count||!confirmDelete[scope]} onClick={()=>void clean(scope)}>{operation==='delete'?'Удаляем PNG…':scope==='older'?'Удалить снимки старше 30 дней':'Удалить неиспользуемые снимки'}</button></fieldset>)}
      <button className="text-link" disabled={disabled} onClick={()=>void check('storage')}>Обновить состав снимков</button>
    </section></details>{hasJobs?<p className="caption">Завершите активное задание перед резервированием и очисткой.</p>:null}</div>;
}
