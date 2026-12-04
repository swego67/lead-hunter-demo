export const MAP_W=920,MAP_H=500;
export type Tile={key:string;url:string;x:number;y:number;size:number};
/** Only the visible viewport at one zoom level; never neighbouring zooms/prefetch. */
export function visibleTiles(cx:number,cy:number,span:number,pixelWidth=MAP_W):Tile[]{
  if(![cx,cy,span,pixelWidth].every(Number.isFinite)||span<=0||pixelWidth<=0)return [];
  // Raster labels remain readable on a phone; cap resolution to avoid extra tiles.
  const z=Math.max(0,Math.min(19,Math.floor(Math.log2(Math.min(MAP_W,pixelWidth)/(256*span))))),n=2**z;
  const left=cx-span/2,right=cx+span/2,top=cy-span*MAP_H/MAP_W/2,bottom=cy+span*MAP_H/MAP_W/2;
  const x0=Math.max(0,Math.floor(left*n)),x1=Math.min(n-1,Math.ceil(right*n)-1),y0=Math.max(0,Math.floor(top*n)),y1=Math.min(n-1,Math.ceil(bottom*n)-1);
  const tiles:Tile[]=[];
  // 256px tiles and a 920×500 logical canvas need at most 5×3 tiles.
  for(let x=x0;x<=x1&&tiles.length<20;x++)for(let y=y0;y<=y1&&tiles.length<20;y++){
    const key=`${z}/${x}/${y}`;
    tiles.push({key,url:`https://tile.openstreetmap.org/${key}.png`,x:MAP_W/2+(x/n-cx)/span*MAP_W,y:MAP_H/2+(y/n-cy)/span*MAP_W,size:MAP_W/(n*span)});
  }
  return tiles;
}
