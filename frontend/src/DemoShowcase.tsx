import {useState} from 'react';
import {DemoPreview} from './DemoPreview';
export function DemoShowcase({url,title,phone=false}:{url:string;title:string;phone?:boolean}){
 const [scene,setScene]=useState(false);
 return <section className="demo-showcase" aria-label="Показ концепта"><div className="showcase-switch"><button type="button" className={`button ${scene?'secondary':'primary'}`} aria-pressed={!scene} onClick={()=>setScene(false)}>Сайт</button><button type="button" className={`button ${scene?'primary':'secondary'}`} aria-pressed={scene} onClick={()=>setScene(true)}>Презентация</button></div>{scene?<div className="device-scene"><div className="scene-orbit"/><div className="device-browser"><div className="device-browser-bar"><i/><i/><i/><span>Персональный концепт</span></div><DemoPreview url={url} title={title} viewport={{width:1120,height:800}}/></div><div className="device-phone"><span className="device-camera"/><DemoPreview url={url} title="Мобильная версия концепта" viewport={{width:390,height:780}}/></div><p>Один сайт. Два экрана. Ваша идея.</p></div>:<DemoPreview url={url} title={title} phone={phone}/>}</section>;
}
