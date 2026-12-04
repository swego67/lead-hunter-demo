import {LandingPrompt} from './LandingPrompt';
import {DemoShowcase} from './DemoShowcase';
import {PortfolioDemoPicker} from './PortfolioDemoPicker';
import { useEffect, useLayoutEffect, useRef, useState } from 'react';
import type { ChangeEvent, RefObject } from 'react';
import { companyDetail, request, RequestError } from './api';
import type { CompanyDetail } from './types';
import type { EditorActivity } from './navigation';
import type { Mutation } from './navigation';
import { messageOf } from './navigation';
import { blankDemo, configOf, templateIds, industryTemplate, demoFieldLabels, imageData, previewUrl } from './demoTypes';
import type { DemoConfig, DemoTemplate, DemoVersion } from './demoTypes';
import { DemoPreview } from './DemoPreview';
import { formatTime } from './formatting';

type Form=Omit<DemoConfig,'services'> & {services:string};
const formOf=(config:DemoConfig):Form=>({...configOf(config),services:config.services.join('\n')});
const payloadOf=(form:Form):DemoConfig=>({...form,services:form.services.split('\n').map(s=>s.trim()).filter(Boolean)});
const savedUrl=(id:number,version:number)=>`/preview/${id}?version=${version}`;
const length=(s:string)=>Array.from(s.trim()).length;
function initialForm(c:CompanyDetail):Form{
  const config=c.demo?configOf(c.demo):{...blankDemo,title:c.name,phone:c.phone,address:c.address,template:/клин|уборк|сервис/i.test(c.category)?'care' as const:/каф|коф|рестор/i.test(c.category)?'bistro' as const:'atelier' as const};
  const preset=new URLSearchParams(location.hash.slice(1)).get('demo_template');
  return formOf({...config,...(templateIds.includes((preset??'') as typeof templateIds[number])?{template:preset as DemoConfig['template'],...(industryTemplate(preset??'')?{image_style:'none' as const}:{})}:{})});
}
function validation(form:Form,complete:boolean){
  if(complete&&(!form.title.trim()||!form.description.trim()))return 'Заполните заголовок и описание. Материалы оставлены в редакторе.';
  const limits:Partial<Record<keyof Form,number>>={title:200,description:2000,about:2000,eyebrow:80,phone:100,address:300,hours:150,photo_alt:200,photo_caption:200};
  for(const [key,max] of Object.entries(limits))if(length(String(form[key as keyof Form]))>max)return `Поле «${demoFieldLabels[key]}»: максимум ${max} символов.`;
  const services=payloadOf(form).services;if(services.length>6||services.some(s=>length(s)>120))return 'Укажите до 6 услуг, до 120 символов в каждой.';
  if(form.image_style==='custom'&&!form.photo_data)return 'Для собственного изображения загрузите фото или выберите другой вариант.';
  return '';
}

export function DemoEditor({company:c,templates,visible,workspaceBusy,mutate,onUpdate,activity,onBusy,onAccess,onDirtyChange}:{company:CompanyDetail;templates:DemoTemplate[];visible:boolean;workspaceBusy:boolean;mutate:Mutation;onUpdate:(c:CompanyDetail)=>void;activity:RefObject<EditorActivity>;onBusy:(busy:boolean)=>void;onAccess:()=>void;onDirtyChange:(dirty:boolean)=>void}){
  const [form,setForm]=useState(()=>initialForm(c)),base=useRef(JSON.stringify(formOf(c.demo??{...blankDemo,title:c.name,phone:c.phone,address:c.address,template:initialForm(c).template}))),revision=useRef(c.demo?.version??0);
  const [portfolioBusy,setPortfolioBusy]=useState(false),[promptBusy,setPromptBusy]=useState(false),[promptDraft,setPromptDraft]=useState(false);
  const [busy,setBusy]=useState(false),[error,setError]=useState(''),[message,setMessage]=useState(''),[uncertain,setUncertain]=useState(false),[conflict,setConflict]=useState(false),[observed,setObserved]=useState<CompanyDetail|null>(null);
  const [preview,setPreview]=useState(c.demo?savedUrl(c.id,c.demo.version):''),[previewError,setPreviewError]=useState(''),[previewBusy,setPreviewBusy]=useState(false),[previewStale,setPreviewStale]=useState(false),[phone,setPhone]=useState(false);
  const [previewSource,setPreviewSource]=useState<'saved'|'live'>('saved');
  const [applied,setApplied]=useState(false),[showFields,setShowFields]=useState(false),[libraryRevision,setLibraryRevision]=useState(0);
  const [copiedVersion,setCopiedVersion]=useState(0);
  const [compare,setCompare]=useState(false),[left,setLeft]=useState(c.demo_versions.at(-1)?.version??1),[right,setRight]=useState(c.demo?.version??1);
  const [fileReset,setFileReset]=useState({photo:0,logo:0});
  const [files,setFiles]=useState<Partial<Record<'photo'|'logo',File>>>({}),[rights,setRights]=useState({photo:false,logo:false});
  const alive=useRef(false),locked=useRef(false),errorNode=useRef<HTMLParagraphElement>(null),reads=useRef<AbortController|null>(null),edits=useRef(0);
  const dirty=JSON.stringify(form)!==base.current||Boolean(files.photo||files.logo),dirtyNow=useRef(dirty),uncertainNow=useRef(uncertain);
  useLayoutEffect(()=>{dirtyNow.current=dirty;uncertainNow.current=uncertain;},[dirty,uncertain]);
  const disabled=busy||workspaceBusy||portfolioBusy||promptBusy;
  useEffect(()=>{alive.current=true;return()=>{alive.current=false;reads.current?.abort();};},[]);
  useEffect(()=>{activity.current={dirty:dirty||uncertain||promptDraft,busy:busy||portfolioBusy||promptBusy};return()=>{activity.current={dirty:false,busy:false};};},[activity,dirty,uncertain,busy,portfolioBusy,promptBusy,promptDraft]);
  useEffect(()=>{onDirtyChange(dirty||uncertain);},[dirty,uncertain,onDirtyChange]);
  useEffect(()=>{if(error&&visible)errorNode.current?.focus();},[error,visible]);
  // A GET or another form's mutation may refresh the detail. A dirty editor keeps
  // both its input and the revision it actually started editing.
  useEffect(()=>{if(!locked.current&&!edits.current&&!dirtyNow.current&&!uncertainNow.current){const next=formOf(c.demo??{...blankDemo,title:c.name,phone:c.phone,address:c.address,template:initialForm(c).template});base.current=JSON.stringify(next);revision.current=c.demo?.version??0;setForm(next);setPreview(c.demo?savedUrl(c.id,c.demo.version):'');setConflict(false);}},[c.demo]);
  // An input event can precede the render/effect which publishes dirty state.
  // Keep the edit generation synchronous; only an explicit load/save resets it.
  function markEdited(){edits.current++;dirtyNow.current=true;activity.current={...activity.current,dirty:true};}
  function edit<K extends keyof Form>(key:K,value:Form[K]){markEdited();if(key!=='design_brief'){setPreviewSource('live');setPreviewStale(true);}setForm(f=>({...f,[key]:value}));setMessage('');}
  function applyLayout(config:DemoConfig){markEdited();setApplied(true);setShowFields(true);setForm(formOf(config));setPreviewSource('live');setPreviewStale(true);setMessage('');}
  useEffect(()=>{
    if(!visible||previewSource!=='live'||!edits.current){setPreviewBusy(false);return;}
    const pending=new AbortController();let ignore=false;setPreviewStale(true);setPreviewBusy(false);
    const timer=setTimeout(()=>{const invalid=validation(form,false);if(invalid){setPreviewError(invalid);return;}setPreviewBusy(true);setPreviewError('');
      void request(`/api/companies/${c.id}/demo-preview`,payloadOf(form),pending.signal).then(result=>{const url=previewUrl(result.preview_url);if(!ignore){setPreview(url);setPreviewStale(false);}}).catch(e=>{if(!ignore)setPreviewError(messageOf(e));}).finally(()=>{if(!ignore)setPreviewBusy(false);});
    },450);
    return()=>{ignore=true;clearTimeout(timer);pending.abort();};
  },[form,visible,c.id,previewSource]);
  function start(){if(locked.current||workspaceBusy)return false;locked.current=true;activity.current={dirty:dirty||uncertain,busy:true};setBusy(true);onBusy(true);setError('');setMessage('');return true;}
  function finish(){locked.current=false;activity.current={dirty:dirtyNow.current||uncertainNow.current,busy:false};if(alive.current){setBusy(false);onBusy(false);}}
  function load(next:CompanyDetail){const value=formOf(next.demo??{...blankDemo,title:c.name,phone:c.phone,address:c.address});base.current=JSON.stringify(value);revision.current=next.demo?.version??0;edits.current=0;setPreviewSource('saved');setForm(value);setFiles({});setFileReset(old=>({photo:old.photo+1,logo:old.logo+1}));setRights({photo:false,logo:false});setPreview(next.demo?savedUrl(c.id,next.demo.version):'');setPreviewStale(false);setPreviewError('');setUncertain(false);setConflict(false);setObserved(null);setError('');onUpdate(next);}
  async function write(restore?:number){
    if(uncertain||conflict||locked.current||workspaceBusy)return;
    if(restore!==undefined&&!confirm(`Восстановить версию ${restore} новой версией?${dirty?' Несохранённые материалы редактора будут заменены.':''}`))return;
    if(restore===undefined){if(files.photo||files.logo){setError('Обработайте выбранные файлы или отмените их выбор перед сохранением версии.');return;}const invalid=validation(form,true);if(invalid){setError(invalid);return;}}
    if(!start())return;
    try{const result=companyDetail(await mutate(`/api/companies/${c.id}/${restore===undefined?'demo':'demo-restore'}`,restore===undefined?{...payloadOf(form),base_version:revision.current}:{version:restore,base_version:revision.current}),c.id);
      if(!result.demo||result.demo.version!==revision.current+1)throw new Error('Не удалось подтвердить сохранённую версию.');
      if(alive.current){load(result);setMessage(restore===undefined?'Макет сохранён.':`Версия ${restore} восстановлена новой версией ${result.demo.version}.`);}
    }catch(e){if(alive.current){if(!(e instanceof RequestError)||e.uncertain){uncertainNow.current=true;setUncertain(true);setError('Исход записи неизвестен. Материалы оставлены в редакторе. Проверьте сохранённые версии перед дальнейшей записью.');}else{if(e.message.includes('Демо изменилось'))setConflict(true);setError(messageOf(e));}}}finally{finish();}
  }
  async function check(){if(!start())return;const pending=new AbortController();reads.current=pending;try{const next=companyDetail(await request(`/api/companies/${c.id}`,undefined,pending.signal),c.id);if(alive.current&&!pending.signal.aborted){setObserved(next);setMessage('Актуальная версия прочитана. Введённые материалы оставлены в редакторе.');}}catch(e){if(alive.current&&!pending.signal.aborted)setError(messageOf(e));}finally{finish();}}
  function useObserved(){if(!observed||disabled)return;if(dirty&&!confirm('Загрузить актуальные материалы вместо несохранённых правок? Сначала скопируйте нужные тексты.'))return;load(observed);setMessage('Актуальные материалы загружены.');}
  function keepChecked(){if(!observed||disabled||observed.demo?.version&&observed.demo.version!==revision.current||!observed.demo&&revision.current!==0)return;setUncertain(false);setConflict(false);setObserved(null);setError('');setMessage('Исходная версия не изменилась. Ввод оставлен; при необходимости сохраните отдельным действием.');}
  async function saveLayout(){
    if(!c.demo||dirty||uncertain||conflict||!start())return;
    const version=c.demo.version;
    try{
      const data=new TextEncoder().encode('layout:'+c.id+':'+version);
      const digest=new Uint8Array(await crypto.subtle.digest('SHA-256',data));
      const id=Array.from(digest.slice(0,16),byte=>byte.toString(16).padStart(2,'0')).join('');
      const title=(c.demo.title+' · v'+version).slice(0,100);
      await mutate('/api/portfolio/from-demo',{id,company_id:c.id,version,title});
      if(alive.current){setCopiedVersion(version);setLibraryRevision(value=>value+1);setMessage('Копия сохранена в «Макетах сайтов».');}
    }catch(e){if(alive.current)setError(messageOf(e));}
    finally{finish();}
  }
  function pick(role:'photo'|'logo',event:ChangeEvent<HTMLInputElement>){const file=event.target.files?.[0];if(file)markEdited();setFiles(old=>({...old,[role]:file}));setRights(old=>({...old,[role]:false}));setError('');}
  async function normalize(role:'photo'|'logo'){
    const file=files[role];if(!file||!rights[role])return;if(file.size>5_000_000||!['image/jpeg','image/png','image/webp'].includes(file.type)){setError('Выберите JPEG, PNG или WebP до 5 МБ. Предыдущее изображение сохранено.');return;}if(!start())return;
    try{const data=await new Promise<string>((resolve,reject)=>{const reader=new FileReader();reader.onload=()=>typeof reader.result==='string'?resolve(reader.result):reject(new Error('Не удалось прочитать файл.'));reader.onerror=()=>reject(new Error('Не удалось прочитать файл.'));reader.readAsDataURL(file);});
      const result=await request('/api/demo-images/normalize',{data,role,confirm_rights:true});
      if(!imageData(result.data_url,role)||!result.data_url||!Number.isSafeInteger(result.width)||!Number.isSafeInteger(result.height)||Number(result.width)<1||Number(result.height)<1||Math.max(Number(result.width),Number(result.height))>(role==='photo'?1600:512)||!Number.isSafeInteger(result.bytes)||Number(result.bytes)<1||Number(result.bytes)>(role==='photo'?350000:100000))throw new Error('Не удалось проверить обработанное изображение. Предыдущее изображение оставлено.');
      if(alive.current){const normalized=result.data_url;markEdited();setPreviewSource('live');setForm(old=>({...old,[role+'_data']:normalized,...(role==='photo'?{image_style:'custom' as const}:{})}));setPreviewStale(true);setFiles(old=>({...old,[role]:undefined}));setFileReset(old=>({...old,[role]:old[role]+1}));setRights(old=>({...old,[role]:false}));setMessage('Изображение обработано локально. Для постоянного хранения сохраните версию демо.');}
    }catch(e){if(alive.current)setError(messageOf(e));}finally{finish();}
  }
  function remove(role:'photo'|'logo'){markEdited();setPreviewSource('live');setForm(old=>({...old,[role+'_data']:'',...(role==='photo'&&old.image_style==='custom'?{image_style:'none' as const}:{})}));setPreviewStale(true);}
  function field(key:'title'|'description'|'eyebrow'|'about'|'phone'|'address'|'hours'|'photo_alt'|'photo_caption',label:string,max:number,multi=false){return <label key={key}>{label}{multi?<textarea aria-label={label} name={`demo_${key}`} autoComplete="off" rows={key==='description'||key==='about'?4:2} value={form[key]} disabled={disabled} onChange={e=>edit(key,e.target.value)} aria-describedby={`demo-${key}-limit`}/>:<input aria-label={label} name={`demo_${key}`} autoComplete="off" value={form[key]} disabled={disabled} onChange={e=>edit(key,e.target.value)} aria-describedby={`demo-${key}-limit`}/>}<small id={`demo-${key}-limit`}>До {max} символов</small></label>;}
  const versions=c.demo_versions;
  const ready=!!c.demo||applied;
  return <section className="react-demo-editor" aria-label="Редактор демо">
    <div className="site-start-options">
    <LandingPrompt company={c} config={payloadOf(form)} disabled={disabled||uncertain||conflict}
      onApply={applyLayout} onDraftChange={setPromptDraft} onBusy={value=>{
        activity.current={...activity.current,busy:value};setPromptBusy(value);onBusy(value);
      }}/>
    <PortfolioDemoPicker company={c} config={payloadOf(form)} visible={visible} refreshKey={libraryRevision} disabled={disabled||uncertain||conflict} onBusy={value=>{activity.current={...activity.current,busy:value};setPortfolioBusy(value);onBusy(value);}} onApply={applyLayout}/>
    </div>
    {dirty||message?<p className="react-feedback" role="status">{dirty?'Макет изменён. ':''}{message}</p>:null}
    {error?<p className="react-error" ref={errorNode} tabIndex={-1} role="alert">{error}</p>:null}
    {ready?<div className="form-actions site-editor-actions">
      <button className="button primary" disabled={disabled||uncertain||conflict||(!dirty&&!!c.demo)} onClick={()=>void write()}>Сохранить макет сайта</button>
      {c.demo?<><button className="button secondary" disabled={disabled||dirty||uncertain||conflict||copiedVersion===c.demo.version} onClick={()=>void saveLayout()}>{copiedVersion===c.demo.version?'Сохранён в портфолио':'Сохранить в портфолио'}</button>
      <button type="button" className="text-link" disabled={disabled||dirty||uncertain||conflict} onClick={onAccess}>К ссылке для клиента</button></>:null}
      {uncertain||conflict?<button className="text-link" disabled={disabled} onClick={()=>void check()}>Проверить сохранённую версию</button>:null}
    </div>:null}
    {observed?<section className="react-message-observed" aria-label="Актуальная версия демо"><h3>Сейчас на сервере: {observed.demo?`версия ${observed.demo.version}`:'демо нет'}</h3><p>{observed.demo?.title}</p><p className="react-message-text">{observed.demo?.description}</p>{observed.demo&&visible?<DemoPreview url={savedUrl(c.id,observed.demo.version)} title="Актуальная сохранённая версия"/>:null}<div className="form-actions"><button className="button secondary" disabled={disabled} onClick={useObserved}>Загрузить актуальные материалы</button>{(observed.demo?.version??0)===revision.current?<button className="button secondary" disabled={disabled} onClick={keepChecked}>Оставить ввод после проверки</button>:<p className="caption">Исходная версия изменилась. Скопируйте нужные тексты перед загрузкой актуальных материалов.</p>}</div></section>:null}


    {ready?<div className="react-demo-workbench"><div className="react-demo-edit-column">
      <button type="button" className="button secondary" aria-expanded={showFields} onClick={()=>setShowFields(value=>!value)}>{showFields?'Свернуть редактор':'Изменить макет'}</button>
      <div hidden={!showFields} className="react-crm-form react-demo-fields">
      {form.content_mode==='html'?<label>HTML макета<textarea aria-label="HTML макета" value={form.custom_html} rows={10} disabled={disabled} onChange={e=>edit('custom_html',e.target.value)}/></label>:null}
      {industryTemplate(form.template)&&form.content_mode==='template'?<div className="form-row"><label>Тема демо<select aria-label="Тема демо" value={form.demo_theme==='original'?'dark':form.demo_theme} disabled={disabled} onChange={e=>edit('demo_theme',e.target.value as Form['demo_theme'])}><option value="dark">Тёмная</option><option value="cream">Светлый крем</option><option value="bright">Яркая</option></select></label><label>Акцент демо<input aria-label="Акцент демо" type="color" value={form.demo_accent||templates.find(t=>t.id===form.template)?.color||'#d4ad8a'} disabled={disabled} onChange={e=>edit('demo_accent',e.target.value)}/><button className="text-link" disabled={disabled||!form.demo_accent} onClick={()=>edit('demo_accent','')}>Вернуть цвет направления</button></label></div>:null}
      {field('title','Название макета',200)}{form.content_mode==='template'?<>{field('description','Описание',2000,true)}{field('eyebrow','Короткая надпись',80)}{field('about','О компании',2000,true)}
      <label>Услуги, по одной на строке<textarea aria-label="Услуги, по одной на строке" name="demo_services" autoComplete="off" rows={5} value={form.services} disabled={disabled} onChange={e=>edit('services',e.target.value)}/><small>До 6 услуг, до 120 символов каждая</small></label>
      {field('phone','Телефон в демо',100)}{field('address','Адрес в демо',300)}{field('hours','Часы работы',150)}</>:null}
      <details className="site-editor-media"><summary>Изображения и логотип</summary><label>Изображение в демо<select aria-label="Изображение в демо" name="demo_image_style" autoComplete="off" value={form.image_style} disabled={disabled} onChange={e=>edit('image_style',e.target.value as Form['image_style'])}><option value="stock" disabled={industryTemplate(form.template)}>Фото оформления</option><option value="none">Без фото</option><option value="custom">Собственное фото</option></select></label>
      {(['photo','logo'] as const).map(role=><fieldset className="react-demo-upload" key={role} disabled={disabled}><legend>{role==='photo'?'Собственное фото':'Логотип'}</legend>{form[role+'_data' as 'photo_data'|'logo_data']?<><img src={form[role+'_data' as 'photo_data'|'logo_data']} alt={role==='photo'?'Загруженное фото':'Загруженный логотип'} width="180" height="100"/><button className="text-link" onClick={()=>remove(role)}>Удалить {role==='photo'?'фото':'логотип'}</button></>:null}<label>Файл {role==='photo'?'фото':'логотипа'}<input key={fileReset[role]} name={`demo_${role}_file`} type="file" accept="image/jpeg,image/png,image/webp" onChange={e=>pick(role,e)}/></label><label className="react-demo-rights"><input type="checkbox" checked={rights[role]} onChange={e=>setRights(old=>({...old,[role]:e.target.checked}))}/>Есть право использовать {role==='photo'?'это фото':'этот логотип'}</label><button className="button secondary" disabled={disabled||!files[role]||!rights[role]} onClick={()=>void normalize(role)}>Обработать {role==='photo'?'фото':'логотип'}</button><button className="text-link" disabled={!files[role]} onClick={()=>{setFiles(old=>({...old,[role]:undefined}));setFileReset(old=>({...old,[role]:old[role]+1}));setRights(old=>({...old,[role]:false}));}}>Отменить выбор {role==='photo'?'фото':'логотипа'}</button><small>JPEG / PNG / WebP до 5 МБ. Подтверждение требуется для каждого файла. Обработка удаляет метаданные.</small></fieldset>)}
      {field('photo_alt','Описание фото',200)}{field('photo_caption','Подпись фото',200)}<label>Кадрирование<select aria-label="Кадрирование" name="demo_photo_position" autoComplete="off" value={form.photo_position} disabled={disabled} onChange={e=>edit('photo_position',e.target.value as Form['photo_position'])}><option value="top">Верх</option><option value="center">Центр</option><option value="bottom">Низ</option></select></label>
      </details>
    </div></div><div className="react-demo-preview-column">
      <div className="form-actions"><h3>Предпросмотр</h3><button className="button secondary" aria-pressed={phone} onClick={()=>setPhone(v=>!v)}>Ширина телефона</button></div>
      {previewBusy?<small className="caption">Обновляем предпросмотр…</small>:null}
      {previewError?<p className="react-error" role="alert">{previewError}</p>:null}
      {preview&&visible?<div aria-busy={previewStale}><DemoShowcase url={preview} title="Предпросмотр демо" phone={phone}/></div>:null}
    </div></div>:null}
    {versions.length?<details className="react-demo-versions" aria-label="Версии демо"><summary>Версии · {versions.length}</summary>
       <ol>{versions.map(v=><li key={v.version}><div><strong>Версия {v.version}{v.version===c.demo?.version?' · текущая':''}</strong><p>{formatTime(v.created_at)}</p></div>
         <button className="text-link" onClick={()=>{setPreviewSource('saved');setPreview(savedUrl(c.id,v.version));setPreviewStale(dirty);}}>Посмотреть версию {v.version}</button>
         {v.version!==c.demo?.version?<button className="button secondary" disabled={disabled||uncertain||conflict} onClick={()=>void write(v.version)}>Восстановить версию {v.version}</button>:null}
       </li>)}</ol>
       {versions.length>1?<button className="button secondary" aria-expanded={compare} onClick={()=>{setLeft(versions.at(-1)!.version);setRight(versions[0]!.version);setCompare(v=>!v);}}>Сравнить версии</button>:null}
    </details>:null}
    {compare&&versions.length>1?<section className="react-demo-comparison" aria-label="Сравнение версий"><h3>Сравнение сохранённых версий</h3><div className="react-demo-compare-panes">{([{value:left,set:setLeft,label:'Первая версия'},{value:right,set:setRight,label:'Вторая версия'}]).map(p=><div key={p.label}><label>{p.label}<select aria-label={p.label} name={p.label==='Первая версия'?'compare_left':'compare_right'} value={p.value} onChange={e=>p.set(Number(e.target.value))}>{versions.map(v=><option value={v.version} key={v.version}>Версия {v.version}</option>)}</select></label>{visible?<DemoPreview url={savedUrl(c.id,p.value)} title={p.label}/>:null}</div>)}</div><VersionDiff left={versions.find(v=>v.version===left)} right={versions.find(v=>v.version===right)}/></section>:null}
  </section>;
}

function VersionDiff({left,right}:{left?:DemoVersion;right?:DemoVersion}){
  if(!left||!right)return <p>Выберите доступные версии.</p>;
  const keys=Object.keys(demoFieldLabels),differences=keys.filter(k=>JSON.stringify(left.config[k as keyof typeof left.config]??'')!==JSON.stringify(right.config[k as keyof typeof right.config]??''));
  const value=(v:DemoVersion,key:string)=>{const x=v.config[key as keyof typeof v.config];if(key==='gallery'&&Array.isArray(x))return x.map((p,i)=>typeof p==='object'?`${i+1}: ${p.alt||'Без описания'} · ${p.fingerprint?.slice(0,12)||'фото'}`:String(p)).join('\n');if(key==='design_brief'&&x&&typeof x==='object')return Object.entries(x).map(([k,val])=>`${({goal:'Цель',audience:'Аудитория',wishes:'Пожелания',avoid:'Не подходит',direction:'Композиция',motion:'Движение'} as Record<string,string>)[k]??k}: ${val||'Не указано'}`).join('\n');return key.endsWith('_fingerprint')?x?'Есть изображение':'Нет изображения':Array.isArray(x)?x.join('\n'):String(x??'')||'Не указано';};
  return <><h4>Изменения материалов</h4>{differences.length?<div className="react-demo-differences">{differences.map(k=><div key={k}><strong>{demoFieldLabels[k]}</strong><p>Версия {left.version}: {value(left,k)}</p><p>Версия {right.version}: {value(right,k)}</p></div>)}</div>:<p>Материалы совпадают.</p>}{JSON.stringify(left.company)!==JSON.stringify(right.company)?<p>Снимок сведений компании различается: {left.company.name} · {left.company.city} / {right.company.name} · {right.company.city}.</p>:null}</>;
}
