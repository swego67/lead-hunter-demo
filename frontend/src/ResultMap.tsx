import {useMemo,useState,useRef,useEffect} from 'react';
import type {ReactNode} from 'react';
import {StreetMapLayer} from './StreetMapLayer';
export type MapPoint={id:string;name:string;city:string;coordinates?:{lat:number;lon:number}|null;is_demo?:boolean};
const W=920,H=500;
const project=(lat:number,lon:number)=>({x:(lon+180)/360,y:(1-Math.log(Math.tan(Math.PI/4+Math.max(-85,Math.min(85,lat))*Math.PI/360))/Math.PI)/2});
const latitude=(y:number)=>Math.atan(Math.sinh(Math.PI*(1-2*y)))*180/Math.PI;
const valid=(p:MapPoint)=>p.coordinates&&Number.isFinite(p.coordinates.lat)&&Number.isFinite(p.coordinates.lon)&&Math.abs(p.coordinates.lat)<=90&&Math.abs(p.coordinates.lon)<=180;
export function ResultMap({points,renderSelection}:{points:MapPoint[];renderSelection:(id:string)=>ReactNode}){
  const [zoom,setZoom]=useState(1),[pan,setPan]=useState({x:0,y:0}),[chosen,setChosen]=useState('');
  const drag=useRef<{x:number;y:number;pan:{x:number;y:number};moved:boolean}|null>(null);
  const locations=useMemo(()=>points.filter(valid).map(p=>({...p,...project(p.coordinates!.lat,p.coordinates!.lon)})),[points]);
  const identity=locations.map(p=>p.id+':'+p.x+':'+p.y).join('|');
  useEffect(()=>{setPan({x:0,y:0});setZoom(1);setChosen('');},[identity]);
  const bounds=useMemo(()=>{
    if(!locations.length)return {x:.5,y:.5,span:1};
    const xs=locations.map(p=>p.x),ys=locations.map(p=>p.y),loX=Math.min(...xs),hiX=Math.max(...xs),loY=Math.min(...ys),hiY=Math.max(...ys);
    return {x:(loX+hiX)/2,y:(loY+hiY)/2,span:Math.max((hiX-loX)*1.25,(hiY-loY)*W/H*1.25,.00002)};
  },[locations]);
  const span=bounds.span/zoom,cx=bounds.x+pan.x,cy=bounds.y+pan.y;
  const marks=useMemo(()=>{
    const groups=new Map<string,{x:number;y:number;points:typeof locations}>();
    for(const p of locations){const x=W/2+(p.x-cx)/span*W,y=H/2+(p.y-cy)/span*W;if(x<0||x>W||y<0||y>H)continue;
      const key=Math.floor(x/32)+'|'+Math.floor(y/32),group=groups.get(key);
      if(group){group.x=(group.x*group.points.length+x)/(group.points.length+1);group.y=(group.y*group.points.length+y)/(group.points.length+1);group.points.push(p);}
      else groups.set(key,{x,y,points:[p]});
    }return [...groups.entries()];
  },[locations,cx,cy,span]);
  const selected=locations.find(p=>p.id===chosen),notShown=points.length-locations.length;
  const fit=()=>{setZoom(1);setPan({x:0,y:0});};
  return <section className="result-map" aria-label="Карта результатов"><div className="map-toolbar"><div><h3>География компаний</h3><p>{locations.length} с координатами{notShown?` · ${notShown} без координат`:''}</p></div><div><button className="icon-button" aria-label="Уменьшить карту" disabled={zoom<=.5} onClick={()=>setZoom(z=>Math.max(.5,z/1.5))}>−</button><button className="icon-button" aria-label="Увеличить карту" disabled={zoom>=128} onClick={()=>setZoom(z=>Math.min(128,z*1.5))}>+</button><button className="button secondary" onClick={fit}>Показать все точки</button></div></div>
    <p className="caption">Схема координат работает без сети. Приближайте группы, перетаскивайте карту или выбирайте компанию в списке. Уличную подложку можно включить отдельно.</p>
    {locations.length?<><StreetMapLayer cx={cx} cy={cy} span={span} identity={identity}><svg className="map-canvas" viewBox={`0 0 ${W} ${H}`} aria-label="Схема расположения компаний" role="group" tabIndex={0}
      onKeyDown={e=>{const move:{[k:string]:{x:number;y:number}}={ArrowLeft:{x:-.1,y:0},ArrowRight:{x:.1,y:0},ArrowUp:{x:0,y:-.1},ArrowDown:{x:0,y:.1}};if(move[e.key]){e.preventDefault();setPan(p=>({x:p.x+move[e.key]!.x*span,y:p.y+move[e.key]!.y*span}));}}}
      onPointerDown={e=>{if(e.button!==0||e.target instanceof Element&&e.target.closest('[data-marker]'))return;drag.current={x:e.clientX,y:e.clientY,pan,moved:false};e.currentTarget.setPointerCapture(e.pointerId);}}
      onPointerMove={e=>{if(!drag.current)return;const r=e.currentTarget.getBoundingClientRect(),dx=(e.clientX-drag.current.x)/r.width,dy=(e.clientY-drag.current.y)/r.width;if(Math.abs(dx)+Math.abs(dy)>.005)drag.current.moved=true;setPan({x:drag.current.pan.x-dx*span,y:drag.current.pan.y-dy*span});}}
      onPointerUp={()=>{drag.current=null;}} onPointerCancel={()=>{drag.current=null;}}>
      <rect width={W} height={H} className="map-ground"/>
      {Array.from({length:7},(_,i)=>{const x=50+i*(W-100)/6;return <g key={'x'+i}><path d={`M${x} 0V${H}`} className="map-gridline"/><text x={x+6} y={H-12} className="map-label">{((cx+(x-W/2)/W*span)*360-180).toFixed(3)}°</text></g>;})}
      {Array.from({length:5},(_,i)=>{const y=30+i*(H-60)/4;return <g key={'y'+i}><path d={`M0 ${y}H${W}`} className="map-gridline"/><text x={8} y={y-7} className="map-label">{latitude(cy+(y-H/2)/W*span).toFixed(3)}°</text></g>;})}
      {marks.map(([key,m])=>{const grouped=m.points.length>1,label=grouped?`Группа: ${m.points.length} компаний`:`Компания на карте: ${m.points[0]!.name}`;
        const choose=()=>{setChosen(m.points[0]!.id);if(grouped&&zoom<128){setPan({x:pan.x+(m.x-W/2)/W*span,y:pan.y+(m.y-H/2)/W*span});setZoom(z=>Math.min(128,z*2));}};
        return <g key={key} data-marker tabIndex={0} role="button" aria-label={label} className={`map-marker${m.points.some(p=>p.id===chosen)?' selected':''}`} transform={`translate(${m.x},${m.y})`} onClick={choose} onKeyDown={e=>{if(e.key==='Enter'||e.key===' '){e.preventDefault();choose();}}}><title>{label}</title><circle r={grouped?19:12}/>{grouped?<text textAnchor="middle" dy="5">{m.points.length}</text>:<circle r="3" className="marker-core"/>}</g>;
      })}
    </svg></StreetMapLayer><label className="map-select">Компания на карте<select aria-label="Компания на карте" value={selected?.id??''} onChange={e=>{setChosen(e.target.value);const p=locations.find(p=>p.id===e.target.value);if(p){setPan({x:p.x-bounds.x,y:p.y-bounds.y});}}}><option value="">Выберите компанию</option>{locations.map(p=><option key={p.id} value={p.id}>{p.name} · {p.city}{p.is_demo?' · DEMO':''}</option>)}</select></label>{selected?<div className="map-selection"><strong>{selected.name}{selected.is_demo?' · DEMO':''}</strong><p className="caption">{selected.coordinates!.lat.toFixed(6)}, {selected.coordinates!.lon.toFixed(6)}</p>{renderSelection(selected.id)}{!selected.is_demo?<a className="text-link" href={`https://www.openstreetmap.org/?mlat=${selected.coordinates!.lat}&mlon=${selected.coordinates!.lon}#map=17/${selected.coordinates!.lat}/${selected.coordinates!.lon}`} target="_blank" rel="noreferrer">Открыть улицы в OpenStreetMap ↗</a>:null}</div>:null}</>:<div className="empty-state"><h3>Нет координат для карты</h3><p>Доступные компании остаются в карточках и списке. Координаты города не подставляются вместо адреса организации.</p></div>}
    <p className="caption">© <a href="https://www.openstreetmap.org/copyright" target="_blank" rel="noreferrer">OpenStreetMap contributors · ODbL</a>. Показаны координаты исходных записей; положение и актуальность требуют проверки.</p>
  </section>;
}
