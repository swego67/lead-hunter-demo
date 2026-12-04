import {useEffect,useState} from 'react';
import {request} from './api';
import {saveExperience,useExperience} from './experience';
import {CityPicker} from './CityPicker';
type Place={city:string;lat:number;lon:number;source:string};
type Weather={temperature:number;description:string;time:string};
function WeatherGlyph({description}:{description:string}){
 const snow=/снег|снеж/i.test(description),rain=/дожд|морос|лив/i.test(description),clear=/ясно|солнеч/i.test(description);
 return <svg viewBox="0 0 32 32" aria-hidden="true" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round">{clear?<><circle cx="16" cy="16" r="6"/><path d="M16 3v3m0 20v3M3 16h3m20 0h3M7 7l2 2m14 14 2 2M7 25l2-2M23 9l2-2"/></>:<><path d="M8 23a6 6 0 0 1-1-12 8 8 0 0 1 15-1 6.5 6.5 0 0 1 1 13H8Z"/>{snow?<path d="M10 27h.1M16 29h.1M22 27h.1" strokeWidth="3"/>:rain?<path d="m11 26-1 3m7-3-1 3m7-3-1 3"/>:null}</>}</svg>;
}
export function WeatherClock(){
 const {settings,ready}=useExperience();
 const [cityOpen,setCityOpen]=useState(false);
 const [now,setNow]=useState(new Date()),[place,setPlace]=useState<Place|null>(null),[weather,setWeather]=useState<Weather|null>(null),[error,setError]=useState(''),[refresh]=useState(0),[loading,setLoading]=useState(false);
 useEffect(()=>{if(!settings.clock)return;setNow(new Date());const timer=setInterval(()=>setNow(new Date()),10000);return()=>clearInterval(timer);},[settings.clock]);
 useEffect(()=>{
  if(!ready||!settings.weather)return;
  let alive=true;setPlace(null);setWeather(null);setError('');setLoading(true);
  if(settings.lat!==null&&settings.lon!==null){setPlace({city:settings.city||'Моё местоположение',lat:settings.lat,lon:settings.lon,source:settings.location_source});return;}
  void request('/api/location').then(r=>{
   if(typeof r.city!=='string'||typeof r.lat!=='number'||typeof r.lon!=='number')throw Error();
   if(alive)setPlace({city:r.city,lat:r.lat,lon:r.lon,source:String(r.source)});
  }).catch(()=>{if(alive){setError('Не удалось определить город');setLoading(false);}});
  return()=>{alive=false;};
 },[ready,settings.weather,settings.lat,settings.lon,settings.city,settings.location_source,refresh]);
 useEffect(()=>{
  if(!place||!settings.weather)return;let alive=true;
  const load=async()=>{
   if(alive)setLoading(true);
   try{const r=await request(`/api/weather?lat=${place.lat}&lon=${place.lon}`);
    if(typeof r.temperature!=='number'||!Number.isFinite(r.temperature)||typeof r.description!=='string'||typeof r.time!=='string'||!Number.isFinite(Date.parse(r.time)))throw Error();
    if(alive){setWeather({temperature:r.temperature,description:r.description,time:r.time});setError('');}
   }catch{if(alive){setWeather(null);setError('Погода пока недоступна');}}
   finally{if(alive)setLoading(false);}
  };
  void load();const timer=setInterval(()=>void load(),900000);return()=>{alive=false;clearInterval(timer);};
 },[place,settings.weather]);
 if(!ready||!settings.weather&&!settings.clock)return null;
 return <section className="weather-clock weather-widget" aria-label="Время и погода">
  {settings.weather?<>
   <div className="widget-forecast" aria-live="polite">{weather?<><WeatherGlyph description={weather.description}/><strong>{Math.round(weather.temperature)}°</strong></>:<span>{loading?'…':error||'—'}</span>}<button type="button" className="widget-place" onClick={()=>setCityOpen(v=>!v)} aria-expanded={cityOpen} title="Выбрать город">{place?.city||'Выбрать город'}</button></div>
  </>:null}
  {settings.clock?<div className="widget-clock-row"><time title="Время устройства" dateTime={now.toISOString()}>{now.toLocaleTimeString('ru-RU',{hour:'2-digit',minute:'2-digit'})}</time><div><span>{now.toLocaleDateString('ru-RU',{day:'2-digit',month:'2-digit',year:'numeric'})}</span><small>{now.toLocaleDateString('ru-RU',{weekday:'short'})}</small></div></div>:null}
  {cityOpen?<div className="widget-city-picker"><button className="text-link" onClick={()=>setCityOpen(false)}>Закрыть</button><CityPicker onSelect={async city=>{await saveExperience({...settings,city:city.city,lat:city.lat,lon:city.lon,location_source:'saved'},true);setCityOpen(false);}}/></div>:null}
 </section>;
}
