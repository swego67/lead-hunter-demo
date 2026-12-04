import {ClientLinkBadge,ClientLinksList,linkState} from './ClientLinks';
import {DemoPreview} from './DemoPreview';
import {useEffect,useRef,useState} from 'react';
import {companyLink} from './types';
import type {Company} from './types';
import type {DemoTemplate} from './demoTypes';
import {request,record} from './api';
import {messageOf} from './navigation';
import {Icon} from './Icon';
type Folder={id:string;parent_id:string|null;title:string};
type FileItem={id:string;title:string;filename:string;size:number;folder_id:string;url:string;archived:number};
type DemoItem={company_id:number;version:number;title:string;company_name?:string;updated_at?:string};
type Trash={items:FileItem[];folders:Folder[];demos?:DemoItem[]};
type State={items:FileItem[];folders:Folder[];trash?:Trash;demos?:DemoItem[]};
type VisibleEntry={id:string|number;title:string};
type EntryKind='folder'|'file'|'demo';
const entryLabels:Record<EntryKind,{name:string;object:string;removed:string;restored:string}>={
  folder:{name:'Папка',object:'папку',removed:'Папка с содержимым перемещена в корзину.',restored:'Папка восстановлена.'},
  file:{name:'Файл',object:'файл',removed:'Файл перемещён в корзину.',restored:'Файл восстановлен.'},
  demo:{name:'Демо',object:'демо',removed:'Демо перемещено в корзину портфолио.',restored:'Демо восстановлено.'},
};
function read(r:Record<string,unknown>):State{if(!Array.isArray(r.items)||!Array.isArray(r.folders)||!r.folders.every(f=>record(f)&&typeof f.id==='string'&&typeof f.title==='string'))throw Error('Не удалось прочитать папки');return r as unknown as State;}
function encode(file:File):Promise<string>{return new Promise((resolve,reject)=>{const reader=new FileReader();reader.onload=()=>resolve(String(reader.result).split(',')[1]||'');reader.onerror=()=>reject(Error('Не удалось прочитать файл'));reader.readAsDataURL(file);});}
export function PortfolioPage({companies}:{companies:Company[];templates:DemoTemplate[]}){
 const route=new URLSearchParams(location.hash.slice(1));
 const routeFolder=route.get('folder')==='layouts'?'layouts':route.get('page')==='demos'?'demos':null;
 const [renaming,setRenaming]=useState<{entry:VisibleEntry;kind:EntryKind}|null>(null),[renameTitle,setRenameTitle]=useState(''),[renameError,setRenameError]=useState('');
 const renameDialog=useRef<HTMLDialogElement>(null);
 const [showTrash,setShowTrash]=useState(false),[showLinks,setShowLinks]=useState(false),[demoQuery,setDemoQuery]=useState(''),[accessFilter,setAccessFilter]=useState(''),[demoLimit,setDemoLimit]=useState(24);
 const [state,setState]=useState<State>({items:[],folders:[]}),[folder,setFolder]=useState<string|null>(routeFolder),[busy,setBusy]=useState(false),[error,setError]=useState(''),[notice,setNotice]=useState(''),[loading,setLoading]=useState(true),[newFolder,setNewFolder]=useState(false),[name,setName]=useState('');
 const input=useRef<HTMLInputElement>(null),layoutInput=useRef<HTMLInputElement>(null),alive=useRef(true),lock=useRef(false),pending=useRef<Record<string,unknown>|null>(null),folderOperation=useRef<string|null>(null);
 useEffect(()=>{alive.current=true;void request('/api/portfolio').then(r=>{if(alive.current)setState(read(r));}).catch(e=>{if(alive.current)setError(messageOf(e));}).finally(()=>{if(alive.current)setLoading(false);});return()=>{alive.current=false;};},[]);
 useEffect(()=>{setFolder(routeFolder);setShowTrash(false);setShowLinks(false);},[routeFolder]);
 useEffect(()=>{if(renaming&&!renameDialog.current?.open)renameDialog.current?.showModal();},[renaming]);
 function open(id:string|null){setShowLinks(false);setShowTrash(false);setFolder(id);setNewFolder(false);setName('');setError('');setNotice('');}
 async function create(){if(lock.current||!name.trim())return;lock.current=true;setBusy(true);setError('');folderOperation.current??=crypto.randomUUID().replaceAll('-','');try{const next=read(await request('/api/portfolio/folders',{id:folderOperation.current,parent_id:folder,title:name.trim()}));setState(next);folderOperation.current=null;setName('');setNewFolder(false);setNotice('Папка создана.');}catch(e){setError(messageOf(e));}finally{lock.current=false;setBusy(false);}}
 async function upload(files:FileList|null,target=folder){if(!files||!target||lock.current)return;lock.current=true;setBusy(true);setError('');let saved=0;try{for(const file of Array.from(files)){if(!file.size||file.size>25*1024*1024)throw Error('Выберите непустые файлы размером до 25 МБ каждый.');if(target==='layouts'&&(!/\.(html?|json)$/i.test(file.name)||file.size>170000))throw Error('Для макета выберите HTML или JSON до 170 КБ.');pending.current??={id:crypto.randomUUID().replaceAll('-',''),title:file.name.slice(0,100),kind:target==='demos'||target==='layouts'?'Макет':'Сделанная работа',description:'',url:'',filename:file.name,content:await encode(file),folder_id:target};setState(read(await request('/api/portfolio',pending.current)));pending.current=null;saved++;}setNotice(`Сохранено файлов: ${saved}.`);}catch(e){setError(`${saved?`Сохранено файлов: ${saved}. `:''}${messageOf(e)}`);}finally{lock.current=false;setBusy(false);if(input.current)input.current.value='';if(layoutInput.current)layoutInput.current.value='';}}
 async function retry(){if(!pending.current||lock.current)return;lock.current=true;setBusy(true);try{setState(read(await request('/api/portfolio',pending.current)));pending.current=null;setError('');setNotice('Файл сохранён.');}catch(e){setError(messageOf(e));}finally{lock.current=false;setBusy(false);}}
 function endpoint(entry:VisibleEntry,kind:EntryKind,action:'rename'|'archive'){
   const prefix=kind==='folder'?'folders/':kind==='demo'?'demos/':'';
   return '/api/portfolio/'+prefix+entry.id+'/'+action;
 }
 async function saveName(){
   if(!renaming||lock.current||!renameTitle.trim())return;
   lock.current=true;setBusy(true);setRenameError('');
   try{
     const next=read(await request(endpoint(renaming.entry,renaming.kind,'rename'),{title:renameTitle.trim()}));
     if(alive.current){setState(next);setNotice('Название изменено.');renameDialog.current?.close();}
   }catch(e){if(alive.current)setRenameError(messageOf(e));}
   finally{lock.current=false;if(alive.current)setBusy(false);}
 }
 async function setArchived(entry:VisibleEntry,kind:EntryKind,archived:boolean){
   if(lock.current)return;
   lock.current=true;setBusy(true);setError('');setNotice('');
   try{
     const next=read(await request(endpoint(entry,kind,'archive'),{archived}));
     if(alive.current){
       setState(next);
       if(folder&&!next.folders.some(item=>item.id===folder))setFolder(null);
       setNotice(archived?entryLabels[kind].removed:entryLabels[kind].restored);
     }
   }catch(e){if(alive.current)setError(messageOf(e));}
   finally{lock.current=false;if(alive.current)setBusy(false);}
 }
 function itemActions(entry:VisibleEntry,kind:EntryKind){
   const object=entryLabels[kind].object;
   const label='Удалить '+object+' '+entry.title;
   const question='Точно удалить '+object+' «'+entry.title+'»?';
   const details=kind==='folder'?'В корзину попадёт всё содержимое папки.':
     kind==='demo'?'Демо попадёт в корзину портфолио. Версии и клиентские ссылки хранятся в карточке компании.':
     'Файл можно восстановить из корзины.';
   const renameLabel='Переименовать '+object+' '+entry.title;
   return <div className="explorer-item-actions">
     <button type="button" className="icon-button explorer-item-action" disabled={busy} title={renameLabel} aria-label={renameLabel}
       onClick={()=>{setRenameTitle(entry.title);setRenameError('');setRenaming({entry,kind});}}><Icon name="edit"/></button>
     <button type="button" className="icon-button explorer-item-action" disabled={busy} title={label} aria-label={label}
     onClick={()=>{if(window.confirm(question+'\n\n'+details))void setArchived(entry,kind,true);}}><Icon name="trash"/></button>
   </div>;
 }
 const current=state.folders.find(f=>f.id===folder),trail:Folder[]=[];let node=current;const seen=new Set<string>();while(node&&!seen.has(node.id)){seen.add(node.id);trail.unshift(node);node=state.folders.find(f=>f.id===node?.parent_id);}
 const items=state.items.filter(f=>f.folder_id===folder&&!f.archived),folders=state.folders.filter(f=>f.parent_id===folder),demos=folder==='demos'?(state.demos??[]):[];
 const accessByCompany=new Map(companies.map(company=>[company.id,company.client_links??[]]));
 const shownDemos=demos.filter(demo=>{
   const name=(demo.title+' '+(demo.company_name??'')).toLocaleLowerCase('ru');
   const active=accessByCompany.get(demo.company_id)?.some(link=>linkState(link)==='active')??false;
   return name.includes(demoQuery.trim().toLocaleLowerCase('ru'))&&(!accessFilter||active===(accessFilter==='active'));
 });
 const trash=state.trash??{folders:[],items:[]};
 const trashEntries=[...trash.folders.map(entry=>({entry,kind:'folder' as const})),
                    ...trash.items.map(entry=>({entry,kind:'file' as const})),
                    ...(trash.demos??[]).map(demo=>({entry:{id:demo.company_id,title:demo.title},kind:'demo' as const}))];
 const layoutFolder=state.folders.some(item=>item.id==='layouts');
 const folderMissing=!loading&&folder!==null&&!current;
 const emptyLayouts=!loading&&!error&&layoutFolder&&folder==='layouts'&&!folders.length&&!items.length;
 const chooseLayout=(label:string)=><button type="button" className="button primary"
   disabled={busy||!!pending.current||loading} onClick={()=>layoutInput.current?.click()}>{label}</button>;
 return <section className="project-explorer react-page" aria-label="Мои проекты"><div className="page-heading"><h1>Мои проекты</h1>
   <div className="form-actions">
     <button type="button" className={'button '+(showLinks?'primary':'secondary')} aria-pressed={showLinks}
       onClick={()=>{setShowTrash(false);setShowLinks(value=>!value);}}>Ссылки клиентам</button>
     <button type="button" className={'button '+(showTrash?'primary':'secondary')} aria-pressed={showTrash}
       disabled={busy} onClick={()=>{setShowLinks(false);setShowTrash(value=>!value);setNotice('');setError('');}}>
       Корзина{trashEntries.length?' · '+trashEntries.length:''}
     </button>
   </div></div>
 {error?<p role="alert" className="react-error">{error}</p>:null}
 <p role="status">{busy?'Сохраняем…':notice}</p>
 {showLinks?<ClientLinksList companies={companies}/>:showTrash?<section aria-label="Корзина проектов">
   {trashEntries.length?<ul className="explorer-trash-list">{trashEntries.map(({entry,kind})=><li className="surface" key={kind+entry.id}>
     <div><strong>{entry.title}</strong><small>{entryLabels[kind].name}</small></div>
     <button type="button" className="button secondary" disabled={busy} aria-label={'Восстановить '+entryLabels[kind].object+' '+entry.title}
       onClick={()=>void setArchived(entry,kind,false)}>Восстановить</button>
   </li>)}</ul>:<p className="caption">Корзина пуста.</p>}
 </section>:<><div className="explorer-toolbar"><button className="button secondary" disabled={busy||folder===null} onClick={()=>open(current?.parent_id??null)} aria-label="На уровень выше">↑</button><nav aria-label="Путь к папке"><button onClick={()=>open(null)}>Мои проекты</button>{trail.map(f=><span key={f.id}> / <button onClick={()=>open(f.id)} aria-current={f.id===folder?'page':undefined}>{f.title}</button></span>)}</nav><button className="button secondary" disabled={busy||folderMissing} onClick={()=>{setNewFolder(true);setName('');folderOperation.current=null;}}>Новая папка</button>{folder&&!folderMissing&&folder!=='layouts'?<button className="button secondary" disabled={busy||!!pending.current} onClick={()=>input.current?.click()}>Добавить файлы</button>:null}{emptyLayouts||!layoutFolder?null:chooseLayout('Добавить макет')}<input ref={layoutInput} type="file" accept=".html,.htm,.json" multiple hidden aria-label="Добавить макет сайта" onChange={e=>{open('layouts');void upload(e.target.files,'layouts');}}/><input ref={input} type="file" multiple hidden aria-label="Добавить файлы в папку" onChange={e=>void upload(e.target.files)}/></div>
 {pending.current?<button className="button secondary" disabled={busy} onClick={()=>void retry()}>Повторить сохранение файла</button>:null}
 {newFolder?<form className="explorer-new-folder" onSubmit={e=>{e.preventDefault();void create();}}><label>Название папки<input autoFocus maxLength={100} value={name} disabled={busy} onChange={e=>{folderOperation.current=null;setName(e.target.value);}}/></label><button className="button primary" disabled={busy||!name.trim()}>Создать папку</button><button type="button" className="button secondary" disabled={busy} onClick={()=>setNewFolder(false)}>Отмена</button></form>:null}
 {folder==='demos'&&!folderMissing?<div className="portfolio-demo-filters">
   <label>Найти демо<input type="search" value={demoQuery} onChange={event=>{setDemoQuery(event.target.value);setDemoLimit(24);}} placeholder="Название или компания"/></label>
   <label>Доступ<select value={accessFilter} onChange={event=>{setAccessFilter(event.target.value);setDemoLimit(24);}}>
     <option value="">Все демо</option><option value="active">С активной ссылкой</option><option value="inactive">Без активной ссылки</option>
   </select></label>
 </div>:null}
 {loading?<p>Загружаем папки…</p>:folderMissing?<div className="explorer-empty">
   <p>{trash.folders.some(item=>item.id===folder)?'Папка в корзине. Восстановите её, чтобы открыть содержимое.':'Папка недоступна.'}</p>
   <button type="button" className="button secondary" onClick={()=>setShowTrash(true)}>Открыть корзину</button>
 </div>:emptyLayouts?<section className="surface explorer-layout-empty" aria-label="Загрузка макета">
   <h2>Загрузите свой макет</h2>
   <p>Используйте его как основу лендинга. После загрузки файл можно выбрать в карточке компании во вкладке «Макет сайта».</p>
   {chooseLayout('Загрузить макет')}
   <small className="caption">HTML со встроенными стилями или JSON с материалами · до 170 КБ</small>
 </section>:<div className="explorer-list" role="list" aria-label="Содержимое папки">{folders.map(f=><div role="listitem" className="explorer-entry explorer-folder-entry" key={f.id}>
   <button type="button" className="explorer-folder-open" disabled={busy} onClick={()=>open(f.id)} aria-label={'Открыть папку '+f.title}>
     <span aria-hidden="true">📁</span><strong>{f.title}</strong><small>Папка</small>
   </button>
   {itemActions(f,'folder')}
 </div>)}{items.map(f=><div role="listitem" className="explorer-entry explorer-file-entry" key={f.id}>{itemActions(f,'file')}<span aria-hidden="true">📄</span><strong>{f.title}</strong><small>{f.filename?`${(f.size/1024).toFixed(0)} КБ`:'Ссылка'}</small>{f.filename?<a href={'/api/portfolio/'+f.id+'/file'} download={f.filename}>Скачать</a>:null}{f.url?<a href={f.url} target="_blank" rel="noopener noreferrer">Открыть ссылку</a>:null}</div>)}{shownDemos.slice(0,demoLimit).map(c=><div role="listitem" className="explorer-entry explorer-demo-card" key={'demo-'+c.company_id}>{itemActions({id:c.company_id,title:c.title},'demo')}<div className="explorer-demo-background" aria-hidden="true" inert><DemoPreview url={'/preview/'+c.company_id+'?version='+c.version} title={'Макет: '+c.title} viewport={{width:1280,height:900}}/></div><div className="explorer-demo-caption"><strong>{c.title}</strong><small>{c.company_name?c.company_name+' · ':''}Версия {c.version}</small><ClientLinkBadge links={accessByCompany.get(c.company_id)}/><div className="form-actions"><a href={companyLink(c.company_id)+'&tab=demo'}>Открыть макет</a><a href={'/demo-export/'+c.company_id+'?version='+c.version} download>Скачать ZIP</a></div></div></div>)}{!folders.length&&!items.length&&!shownDemos.length?<p className="explorer-empty">{demos.length?'Нет демо по этим фильтрам.':'Папка пуста.'}</p>:null}</div>}
   {folder==='demos'&&shownDemos.length>demoLimit?<button className="button secondary" onClick={()=>setDemoLimit(value=>value+24)}>Показать ещё</button>:null}
   </>}
 <dialog ref={renameDialog} className="explorer-rename-dialog" aria-label="Переименовать"
   onCancel={event=>{if(lock.current)event.preventDefault();}} onClose={()=>setRenaming(null)}>
   {renaming?<form onSubmit={event=>{event.preventDefault();void saveName();}}>
     <h2>Переименовать {entryLabels[renaming.kind].object}</h2>
     <label>Новое название<input autoFocus required maxLength={100} disabled={busy}
       value={renameTitle} onFocus={event=>event.currentTarget.select()} onChange={event=>setRenameTitle(event.target.value)}/></label>
     {renameError?<p role="alert" className="react-error">{renameError}</p>:null}
     <div className="form-actions">
       <button type="button" className="button secondary" disabled={busy} onClick={()=>renameDialog.current?.close()}>Отмена</button>
       <button type="submit" className="button primary" disabled={busy||!renameTitle.trim()||renameTitle.trim()===renaming.entry.title}>Сохранить</button>
     </div>
   </form>:null}
 </dialog>
 </section>;
}
