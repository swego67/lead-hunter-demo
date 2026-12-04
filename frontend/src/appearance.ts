export type Appearance={theme:string;accent:string;background:string;radius:number;columns:number;density:string;motion:number;font:string;glow:number;border:number;blur:number;opacity:number;colored_contacts:boolean};
export const defaultAppearance:Appearance={theme:'inherit',accent:'orange',background:'solid',radius:20,columns:4,density:'comfortable',motion:100,font:'manrope',glow:20,border:50,blur:0,opacity:100,colored_contacts:true};
export const appearanceEnums:Record<string,string[]>={theme:['inherit','light','dark'],accent:['mint','violet','blue','rose','lime','orange'],background:['solid','gradient','aurora','grain','stripes'],density:['compact','comfortable','large'],font:['manrope','system']};
export const appearanceRanges:Record<string,[number,number]>={radius:[4,28],columns:[1,4],motion:[0,100],glow:[0,100],border:[20,100],blur:[0,20],opacity:[85,100]};
export function appearanceOf(value:unknown):Appearance{
  if(value===undefined)return {...defaultAppearance};
  if(!value||typeof value!=='object'||Array.isArray(value))throw new Error('Оформление не прочитано');
  const raw=value as Record<string,unknown>,s={...defaultAppearance,...raw};
  if(Object.keys(raw).some(k=>!Object.hasOwn(defaultAppearance,k))||Object.entries(appearanceEnums).some(([k,v])=>!v.includes(String(s[k as keyof Appearance]))&&!(k==='accent'&&/^#[0-9a-f]{6}$/i.test(String(s.accent))))||Object.entries(appearanceRanges).some(([k,[min,max]])=>!Number.isInteger(s[k as keyof Appearance])||Number(s[k as keyof Appearance])<min||Number(s[k as keyof Appearance])>max)||typeof s.colored_contacts!=='boolean')throw new Error('Недопустимые параметры оформления');
  return s;
}
const light:Record<string,string>={mint:'#126b5a',violet:'#7146bd',blue:'#1769b3',rose:'#ad3268',lime:'#4b711b',orange:'#a15316'};
const dark:Record<string,string>={mint:'#9fe5d4',violet:'#b69af7',blue:'#8cc3ff',rose:'#ff9dc8',lime:'#c1ed76',orange:'#ffbe89'};
const hues:Record<string,number>={mint:165,violet:266,blue:214,rose:334,lime:88,orange:27};
// Every workspace material comes from the same hue. Status/error colours remain
// semantic, so a red theme never makes an error indistinguishable from a success.
function customHue(hex:string){if(!/^#[0-9a-f]{6}$/i.test(hex))return 165;const [r,g,b]=[1,3,5].map(i=>parseInt(hex.slice(i,i+2),16)/255),max=Math.max(r!,g!,b!),min=Math.min(r!,g!,b!),d=max-min;if(!d)return 0;return ((max===r?(g!-b!)/d:max===g?(b!-r!)/d+2:(r!-g!)/d+4)*60+360)%360;}
function luminance(hex:string){const rgb=[1,3,5].map(i=>parseInt(hex.slice(i,i+2),16)/255).map(v=>v<=.04045?v/12.92:((v+.055)/1.055)**2.4);return .2126*rgb[0]!+.7152*rgb[1]!+.0722*rgb[2]!;}
function readableAccent(hex:string,night:boolean){
 const background=night?.008:.92,target=night?255:0;
 for(let step=0;step<=20;step++){
  const ratio=step/20,mixed='#'+[1,3,5].map(i=>Math.round(parseInt(hex.slice(i,i+2),16)*(1-ratio)+target*ratio).toString(16).padStart(2,'0')).join('');
  const l=luminance(mixed);if((Math.max(l,background)+.05)/(Math.min(l,background)+.05)>=4.5)return mixed;
 }
 return night?'#ffffff':'#000000';
}
export function paletteColors(accent:string,theme:string):Record<string,string>{
  const h=hues[accent]??customHue(accent),night=theme==='dark',neutral=/^#[0-9a-f]{6}$/i.test(accent)&&accent.slice(1,3)===accent.slice(3,5)&&accent.slice(3,5)===accent.slice(5,7);
  const color=(s:number,l:number)=>`hsl(${h} ${neutral?0:s}% ${l}%)`;
  return {'--palette-hue':h+'deg','--canvas':color(night?24:26,night?7:96),
    '--surface':color(night?24:44,night?12:98),'--surface-soft':color(night?24:28,night?15:93),
    '--surface-raised':color(night?24:30,night?18:100),'--ink':color(night?22:32,night?95:14),
    '--muted':color(night?16:18,night?73:35),'--line':color(22,night?25:84),
    '--line-strong':color(20,night?40:66),'--frame':color(22,night?5:89),
    '--sidebar':color(28,neutral&&!night?98:8),'--sidebar-soft':color(26,neutral&&!night?93:15),'--sidebar-line':color(22,neutral&&!night?83:25),
    '--sidebar-ink':color(20,neutral&&!night?20:79),'--sidebar-muted':color(18,neutral&&!night?40:68),'--sidebar-bright':color(20,neutral&&!night?8:96),
    '--sidebar-glow':color(32,18),'--on-accent':night?color(35,10):'#ffffff',
    '--ambient':`hsl(${h} ${neutral?0:45}% ${night?55:35}% / ${night?.07:.045})`,
    '--shadow':`0 8px 28px hsl(${h} ${neutral?0:35}% 5% / ${night?.10:.035})`,
    '--raised-shadow':`0 20px 52px hsl(${h} ${neutral?0:35}% 5% / ${night?.30:.10})`,
    '--studio-canvas':color(28,night?7:98),'--studio-accent':color(55,night?82:35),
    '--studio-ink':color(20,night?96:14),'--studio-muted':color(18,night?73:35)};
}
export function applyAppearance(style:Appearance,preferred:'light'|'dark'){
  const root=document.documentElement,theme=style.theme==='inherit'?preferred:style.theme,accent=/^#[0-9a-f]{6}$/i.test(style.accent)?style.accent:(theme==='dark'?dark:light)[style.accent]!;
  root.dataset.theme=theme;root.dataset.workspaceBackground=style.background;root.dataset.workspaceDensity=style.density;root.dataset.workspaceMotion=style.motion===0?'off':'on';root.dataset.coloredContacts=String(style.colored_contacts);
  const vars:Record<string,string>={...paletteColors(style.accent,theme),'--accent':accent,'--accent-readable':readableAccent(accent,theme==='dark'),'--on-accent':/^#[0-9a-f]{6}$/i.test(style.accent)?(luminance(accent)>.179?'#000000':'#ffffff'):paletteColors(style.accent,theme)['--on-accent']!,'--accent-hover':`color-mix(in srgb,${accent} 85%,${theme==='dark'?'white':'black'})`,'--accent-soft':`color-mix(in srgb,${accent} 12%,var(--surface))`,'--focus':readableAccent(accent,theme==='dark'),'--radius':style.radius+'px','--workspace-columns':String(style.columns),'--workspace-glow':String(style.glow/100),'--workspace-border':String(style.border/100),'--workspace-blur':style.blur+'px','--workspace-opacity':style.opacity+'%','--workspace-motion':Math.round(style.motion*1.6)+'ms'};
  for(const [k,v] of Object.entries(vars))root.style.setProperty(k,v);
  root.style.fontFamily=style.font==='system'?"'Segoe UI',system-ui,sans-serif":"Manrope,'Segoe UI',sans-serif";
}
