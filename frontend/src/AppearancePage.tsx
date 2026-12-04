import {ColorWheel} from './ColorWheel';
import {useEffect,useRef,useState} from 'react';
import type {RefObject} from 'react';
import {request,record,RequestError} from './api';
import {appearanceOf,defaultAppearance,applyAppearance} from './appearance';
import type {Appearance} from './appearance';
import type {Mutation} from './navigation';
type NamedTheme={name:string;style:Appearance};
type State={revision:number;style:Appearance;themes:NamedTheme[]};
function parse(value:unknown):State{if(!record(value)||!Number.isSafeInteger(value.revision)||!Array.isArray(value.themes)||value.themes.length>12)throw new Error('Настройки оформления не прочитаны');return {revision:Number(value.revision),style:appearanceOf(value.style),themes:value.themes.map(t=>{if(!record(t)||typeof t.name!=='string'||!t.name.trim()||t.name.length>50)throw new Error('Сохранённая тема не прочитана');return {name:t.name,style:appearanceOf(t.style)};})};}
const presets=[{id:'brand',name:'Hunter Ember',style:{...defaultAppearance,theme:'dark',accent:'#df6920'}},{id:'light',name:'Светлый',style:{...defaultAppearance,theme:'light',accent:'#333333',colored_contacts:false}},{id:'dark',name:'Тёмный',style:{...defaultAppearance,theme:'dark',accent:'#dddddd',colored_contacts:false}}];
type NavigateHandler=(proceed:()=>void)=>void;
export function AppearancePage({preferred,mutate,guard,initial,onRegisterNavigation}:{preferred:'light'|'dark';mutate:Mutation;guard:RefObject<()=>boolean>;initial:Appearance;onRegisterNavigation:(handler:NavigateHandler|null)=>void}){
  const [selected,setSelected]=useState<number|null>(null);
  const [renaming,setRenaming]=useState(false),[rename,setRename]=useState('');
  const [state,setState]=useState<State|null>(null),[form,setForm]=useState<Appearance>({...defaultAppearance});
  const [themes,setThemes]=useState<NamedTheme[]>([]);
  const [busy,setBusy]=useState(false),[error,setError]=useState(''),[notice,setNotice]=useState('');
  const [uncertain,setUncertain]=useState(false);
  const base=useRef(''),revision=useRef(0),saved=useRef(initial),alive=useRef(true);
  const lock=useRef(false),pending=useRef<Record<string,unknown>|null>(null),leaveDialog=useRef<HTMLDialogElement>(null);
  const [continueNavigation,setContinueNavigation]=useState<(()=>void)|null>(null);
  const dirty=!!state&&JSON.stringify({style:form,themes})!==base.current;
  function adopt(s:State,preferredIndex:number|null=null){
    saved.current=s.style;
    revision.current=s.revision;
    const serialized=JSON.stringify(s.style);
    base.current=JSON.stringify({style:s.style,themes:s.themes});
    const sameStyle=(theme:NamedTheme|undefined)=>theme!==undefined&&JSON.stringify(theme.style)===serialized;
    const match=preferredIndex!==null&&sameStyle(s.themes[preferredIndex])
      ? preferredIndex : s.themes.findIndex(sameStyle);
    setState(s);
    setForm(s.style);
    setThemes(s.themes);
    setUncertain(false);
    setRenaming(false);
    pending.current=null;
    setSelected(match<0?null:match);
  }
  useEffect(()=>{alive.current=true;void request('/api/sales').then(r=>{if(alive.current)adopt(parse(r.settings));}).catch(e=>{if(alive.current)setError(e instanceof Error?e.message:'Не удалось загрузить оформление');});return()=>{alive.current=false;applyAppearance(saved.current,preferred);};},[]);
  useEffect(()=>{if(state)applyAppearance(form,preferred);},[form,preferred,state]);
  useEffect(()=>{guard.current=()=>!lock.current&&!(dirty||uncertain);const unload=(e:BeforeUnloadEvent)=>{if(dirty||uncertain||lock.current)e.preventDefault();};window.addEventListener('beforeunload',unload);return()=>{guard.current=()=>true;window.removeEventListener('beforeunload',unload);};},[dirty,uncertain,guard]);
  useEffect(()=>{onRegisterNavigation(next=>{if(!dirty&&!uncertain){next();return;}setContinueNavigation(()=>next);});return()=>onRegisterNavigation(null);},[dirty,uncertain,onRegisterNavigation]);
  useEffect(()=>{const dialog=leaveDialog.current;if(continueNavigation&&!dialog?.open)dialog?.showModal();else if(!continueNavigation&&dialog?.open)dialog.close();},[continueNavigation]);
  async function save():Promise<boolean>{if(lock.current||!state)return false;lock.current=true;setBusy(true);setError('');pending.current??={revision:revision.current,style:form,themes};try{const r=await mutate('/api/sales/settings',pending.current);if(alive.current){adopt(parse(r.settings),selected);setNotice('Оформление сохранено на этом компьютере.');}return true;}catch(e){if(alive.current){const unknown=!(e instanceof RequestError)||e.uncertain;setUncertain(unknown);if(!unknown)pending.current=null;setError(e instanceof Error?e.message:'Исход сохранения неизвестен');}return false;}finally{lock.current=false;if(alive.current)setBusy(false);}}
  async function saveAndContinue(){const next=continueNavigation;if(!next)return;if(await save()){setContinueNavigation(null);next();}}
  function discardAndContinue(){const next=continueNavigation;if(!next)return;if(state)adopt(state);setContinueNavigation(null);next();}
  function nextName(){let n=1;while(themes.some(t=>t.name==='Стиль '+n))n++;return 'Стиль '+n;}
  function addStyle(style:Appearance){if(themes.length>=12){setError('Можно сохранить до 12 своих стилей.');return;}setThemes([...themes,{name:nextName(),style:{...style}}]);setSelected(themes.length);setForm({...style});}
  function changeStyle(style:Appearance){if(selected===null){addStyle(style);return;}setForm(style);setThemes(items=>items.map((t,i)=>i===selected?{...t,style}:t));}
  const styleName=(selected===null?undefined:themes[selected]?.name)
    ?? presets.find(p=>JSON.stringify(p.style)===JSON.stringify(form))?.name
    ?? 'Текущий стиль';

  function selectStyle(style:Appearance,index:number|null){
    setSelected(index);
    setForm({...style});
    setRenaming(false);
    setError('');
  }

  function renameStyle(){
    const name=rename.trim();
    if(!name)return;
    if(themes.some((theme,index)=>index!==selected&&theme.name.toLocaleLowerCase('ru')===name.toLocaleLowerCase('ru'))){
      setError('Стиль с таким названием уже есть.');
      return;
    }
    if(selected===null){
      if(themes.length>=12){setError('Можно сохранить до 12 своих стилей.');return;}
      setThemes([...themes,{name,style:{...form}}]);
      setSelected(themes.length);
    }else{
      setThemes(items=>items.map((theme,index)=>index===selected?{...theme,name}:theme));
    }
    setRenaming(false);
    setError('');
  }

  function deleteStyle(){
    setThemes(items=>items.filter((_,index)=>index!==selected));
    selectStyle(presets[0]!.style,null);
  }

  const disabled=busy||uncertain||!state;

  return <section className="appearance-page" aria-label="Студия оформления"><div className="page-heading"><div><p className="eyebrow">Ваше рабочее пространство</p><h1>Студия оформления</h1><p className="page-subtitle">Изменения видны сразу. Сохранённые настройки восстановятся при следующем запуске.</p></div></div>
    <dialog ref={leaveDialog} className="appearance-leave-dialog" aria-labelledby="appearance-leave-title" onCancel={e=>{e.preventDefault();setContinueNavigation(null);}} onClose={()=>{if(continueNavigation)setContinueNavigation(null);}}><h2 id="appearance-leave-title">Сохранить оформление перед переходом?</h2><p>Вы изменили тему. Сохраните её, чтобы применить при следующем запуске.</p>{error?<p className="react-error" role="alert">{error}</p>:null}<div className="form-actions"><button className="button primary" disabled={busy||!state} onClick={()=>void saveAndContinue()}>{uncertain?'Проверить сохранение и перейти':'Сохранить и перейти'}</button><button className="button secondary" disabled={busy} onClick={discardAndContinue}>Перейти без сохранения</button><button className="button secondary" disabled={busy} onClick={()=>{setContinueNavigation(null);leaveDialog.current?.close();}}>Остаться</button></div></dialog>
    {error?<p className="react-error" role="alert">{error}</p>:null}<p className="react-feedback" role="status">{dirty?'Есть несохранённое оформление. ':''}{notice}</p>
    <div className="appearance-presets">
      {presets.map(p=><button key={p.id} disabled={disabled}
        aria-pressed={selected===null&&JSON.stringify(form)===JSON.stringify(p.style)}
        onClick={()=>selectStyle(p.style,null)}><i className={'preset-'+p.id}/><strong>{p.name}</strong></button>)}
      <button className="add-style" disabled={disabled||themes.length>=12}
        onClick={()=>{setRenaming(false);addStyle(form);}}><i aria-hidden="true">＋</i><strong>Добавить стиль</strong></button>
      {themes.map((theme,index)=><button key={index} disabled={disabled}
        aria-pressed={selected===index} onClick={()=>selectStyle(theme.style,index)}>
        <i style={{background:theme.style.accent}}/><strong>{theme.name}</strong>
      </button>)}
    </div>
    <ColorWheel value={form.accent} disabled={disabled} change={accent=>changeStyle({...form,accent})}/>
    <div className="style-context surface" role="group" aria-label={'Действия со стилем '+styleName}>
      <strong>{styleName}</strong>
      <button className="button secondary" disabled={disabled||selected===null&&themes.length>=12}
        onClick={()=>{setRename(styleName);setRenaming(true);}}>Переименовать</button>
      {selected!==null&&<>
        <button className="button secondary" disabled={disabled}
          onClick={()=>changeStyle({...form,accent:presets[0]!.style.accent})}>Сбросить цвета</button>
        <button className="button secondary" disabled={disabled} onClick={deleteStyle}>Удалить стиль</button>
      </>}
      {renaming&&<form onSubmit={event=>{event.preventDefault();renameStyle();}}>
        <label>Название стиля<input autoFocus value={rename} maxLength={50} required
          disabled={disabled} onChange={event=>setRename(event.target.value)}/></label>
        <button className="button primary" disabled={disabled}>Сохранить название</button>
      </form>}
    </div>
    <div className="appearance-save-row">
      <button className="button primary" aria-label={uncertain?'Проверить сохранение':'Сохранить оформление'}
        disabled={busy||!state||(!dirty&&!uncertain)}
        onClick={()=>void save()}>{uncertain?'Проверить сохранение':'Сохранить'}</button>
    </div>
  </section>;
}
