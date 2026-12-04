export const templateIds=['atelier','care','bistro','beauty','food','auto','health','services','fitness','lounge','kids','hotel','flowers','noir','pulse','forma','petal','table','haven'] as const;
export type DemoTemplateId=typeof templateIds[number]|'classic';
export const templateNames:Record<string,string>={atelier:'Atelier',care:'Care',bistro:'Bistro',beauty:'Красота',food:'Еда и кафе',auto:'Авто',health:'Медицина и ветеринария',services:'Услуги',fitness:'Спорт',lounge:'Отдых',kids:'Дети и обучение',hotel:'Гостиницы',flowers:'Цветы',noir:'Noir Studio',pulse:'Pulse',forma:'Forma',petal:'Petal',table:'Table',haven:'Haven'};
export const industryTemplate=(id:string)=>templateIds.slice(3).includes(id as typeof templateIds[number]);
export interface DemoTemplate {id:Exclude<DemoTemplateId,'classic'>;name:string;category:string;description:string;preview_url:string;image_url:string;color:string;headline:string;eyebrow:string;family?:boolean}
export interface SiteBrief {goal:string;audience:string;wishes:string;avoid:string;direction:'editorial'|'spatial'|'minimal';motion:'soft'|'none'}
export interface DemoPhoto {data:string;alt:string;fingerprint?:string}
export const blankSiteBrief:SiteBrief={goal:'',audience:'',wishes:'',avoid:'',direction:'editorial',motion:'soft'};
export function siteBrief(value:unknown):SiteBrief{
  if(value===undefined)return {...blankSiteBrief};
  if(typeof value!=='object'||value===null||Array.isArray(value))throw new Error('Не удалось прочитать бриф сайта.');
  const brief=value as Record<string,unknown>;
  if(Object.keys(brief).some(k=>!Object.hasOwn(blankSiteBrief,k))||!['goal','audience','wishes','avoid'].every(k=>typeof brief[k]==='string')||!['editorial','spatial','minimal'].includes(String(brief.direction))||!['soft','none'].includes(String(brief.motion)))throw new Error('Не удалось прочитать бриф сайта.');
  return {...brief} as unknown as SiteBrief;
}
export interface DemoConfig {
  template:DemoTemplateId;demo_theme:'original'|'dark'|'cream'|'bright';demo_accent:string;title:string;description:string;about:string;eyebrow:string;services:string[];
  phone:string;address:string;hours:string;image_style:'stock'|'none'|'custom';
  photo_data:string;logo_data:string;photo_alt:string;photo_caption:string;photo_position:'top'|'center'|'bottom';
  design_brief:SiteBrief;
  content_mode:'template'|'html';custom_html:string;language:'ru'|'en';gallery:DemoPhoto[];
}
export interface DemoCurrent extends DemoConfig {company_id:number;updated_at:string;version:number}
export interface DemoVersion {version:number;created_at:string;restored_from:number|null;renderer_version:number;company:{name:string;city:string;country:string;category:string};config:DemoConfig & {photo_fingerprint?:string;logo_fingerprint?:string;html_fingerprint?:string}}
const obj=(v:unknown):v is Record<string,unknown>=>typeof v==='object'&&v!==null&&!Array.isArray(v);
const positive=(v:unknown):v is number=>Number.isSafeInteger(v)&&Number(v)>0;
export function imageData(value:unknown,role:'photo'|'logo'|'gallery'):value is string {
  return typeof value==='string'&&(value===''||value.length<=(role==='photo'?470000:role==='gallery'?107000:140000)&&new RegExp(`^data:image/${role==='logo'?'png':'jpeg'};base64,[A-Za-z0-9+/]+={0,2}$`).test(value));
}
export function demoConfig(value:unknown,summary=false):DemoConfig & {photo_fingerprint?:string;logo_fingerprint?:string;html_fingerprint?:string}{
  if(!obj(value)||![...templateIds,'classic'].includes(String(value.template))
    ||value.demo_theme!==undefined&&!['original','dark','cream','bright'].includes(String(value.demo_theme))
    ||value.demo_accent!==undefined&&(typeof value.demo_accent!=='string'||value.demo_accent!==''&&!/^#[a-f0-9]{6}$/i.test(value.demo_accent))
    ||!['title','description','about','eyebrow','phone','address','hours'].every(k=>typeof value[k]==='string')
    ||!Array.isArray(value.services)||!value.services.every(s=>typeof s==='string')
    ||!['stock','none','custom'].includes(String(value.image_style))
    ||!['photo_alt','photo_caption'].every(k=>value[k]===undefined||typeof value[k]==='string')
    ||value.photo_position!==undefined&&!['top','center','bottom'].includes(String(value.photo_position))
    ||!imageData(value.photo_data??'','photo')||!imageData(value.logo_data??'','logo')
    ||value.content_mode!==undefined&&!['template','html'].includes(String(value.content_mode))
    ||value.language!==undefined&&!['ru','en'].includes(String(value.language))
    ||value.custom_html!==undefined&&(typeof value.custom_html!=='string'||value.custom_html.length>160000)
    ||value.gallery!==undefined&&(!Array.isArray(value.gallery)||value.gallery.length>12||!value.gallery.every(p=>obj(p)&&typeof p.alt==='string'&&p.alt.length<=200&&imageData(p.data??'','gallery')&&(!summary?p.data:typeof p.fingerprint==='string'&&/^[a-f0-9]{64}$/.test(p.fingerprint))))
    ||summary&&!['photo','logo','html'].every(role=>value[role+'_fingerprint']===undefined||typeof value[role+'_fingerprint']==='string'&&/^[a-f0-9]{64}$/.test(String(value[role+'_fingerprint']))))
    throw new Error('Сервер вернул неподдерживаемые материалы демо. Обновите карточку.');
  return {...value,demo_theme:value.demo_theme??'original',demo_accent:value.demo_accent??'',design_brief:siteBrief(value.design_brief),photo_data:value.photo_data??'',logo_data:value.logo_data??'',photo_alt:value.photo_alt??'',photo_caption:value.photo_caption??'',photo_position:value.photo_position??'center',content_mode:value.content_mode??'template',custom_html:value.custom_html??'',language:value.language??'ru',gallery:(value.gallery??[] as unknown[]) as DemoPhoto[]} as unknown as DemoConfig;
}
export function demoDetail(c:Record<string,unknown>,id:number){
  let demo:DemoCurrent|null=null;
  if(c.demo!==null){if(!obj(c.demo)||c.demo.company_id!==id||!positive(c.demo.version)||typeof c.demo.updated_at!=='string')throw new Error('Не удалось прочитать демо выбранной компании.');demo={...demoConfig(c.demo),company_id:id,version:c.demo.version,updated_at:c.demo.updated_at};}
  if(!Array.isArray(c.demo_versions))throw new Error('Не удалось прочитать историю демо.');
  const versions=c.demo_versions.map(v=>{
    if(!obj(v)||!positive(v.version)||typeof v.created_at!=='string'||v.restored_from!==null&&!positive(v.restored_from)||!positive(v.renderer_version)||!obj(v.company))throw new Error('Не удалось прочитать версию демо.');
    const company=v.company;
    if(!['name','city','country','category'].every(k=>typeof company[k]==='string'))throw new Error('Не удалось прочитать снимок компании.');
    return {...v,config:demoConfig(v.config,true)} as unknown as DemoVersion;
  });
  if(new Set(versions.map(v=>v.version)).size!==versions.length||versions.some((v,i)=>i>0&&v.version>=versions[i-1]!.version)||Boolean(demo)!==Boolean(versions.length)||demo&&demo.version!==versions[0]?.version)throw new Error('История демо не соответствует текущей версии. Обновите карточку.');
  return {demo,demo_versions:versions};
}
export function demoCatalog(value:unknown):DemoTemplate[]{
  if(!Array.isArray(value)||!value.every(t=>obj(t)&&templateIds.includes(String(t.id) as typeof templateIds[number])&&['name','category','description','headline','eyebrow'].every(k=>typeof t[k]==='string')&&typeof t.color==='string'&&/^#[a-f0-9]{6}$/i.test(t.color)&&(/^\/demo-assets\/(atelier|care|bistro)\.jpg$/.test(String(t.image_url))||t.image_url===`/demo-art/${t.id}.svg`)&&t.preview_url===`/template-preview/${t.id}`)||new Set(value.map(t=>t.id)).size!==value.length)throw new Error('Не удалось прочитать коллекцию демо.');
  return value as DemoTemplate[];
}
export function previewUrl(value:unknown):string {if(typeof value!=='string'||!/^\/demo-draft\/[a-f0-9]{32}$/.test(value))throw new Error('Не удалось прочитать адрес предпросмотра. Внешние страницы не открывались.');return value;}
export const safePreview=(value:string)=>/^\/(?:template-preview\/(?:atelier|care|bistro|beauty|food|auto|health|services|fitness|lounge|kids|hotel|flowers|noir|pulse|forma|petal|table|haven)|preview\/[1-9][0-9]*\?version=[1-9][0-9]*|demo-draft\/[a-f0-9]{32})$/.test(value);
export const configOf=(value:DemoConfig):DemoConfig=>Object.fromEntries(Object.keys(blankDemo).map(k=>[k,value[k as keyof DemoConfig]])) as unknown as DemoConfig;
export const blankDemo:DemoConfig={template:'atelier',demo_theme:'original',demo_accent:'',title:'',description:'',about:'',eyebrow:'',services:[],phone:'',address:'',hours:'',image_style:'stock',photo_data:'',logo_data:'',photo_alt:'',photo_caption:'',photo_position:'center',design_brief:{...blankSiteBrief},content_mode:'template',custom_html:'',language:'ru',gallery:[]};
export const demoFieldLabels:Record<string,string>={template:'Шаблон',title:'Заголовок',description:'Описание',about:'О компании',eyebrow:'Надпись',services:'Услуги',phone:'Телефон',address:'Адрес',hours:'Часы работы',image_style:'Изображение',photo_fingerprint:'Собственное фото',logo_fingerprint:'Логотип',photo_alt:'Описание фото',photo_caption:'Подпись фото',photo_position:'Кадрирование',design_brief:'Бриф персонального сайта'};
Object.assign(demoFieldLabels,{demo_theme:'Тема демо',demo_accent:'Акцент демо',content_mode:'Режим страницы',language:'Язык',gallery:'Фотографии',html_fingerprint:'HTML макет'});
