const {test}=require('node:test');
const assert=require('node:assert/strict');
const load=()=>import('../../frontend/src/mapTiles.ts');
test('visible tiles cover only one current viewport and are bounded by the world',async()=>{
  const {visibleTiles,MAP_W:W,MAP_H:H}=await load();
  for(const [cx,cy,span] of [[.5,.5,.00002],[.83,.17,.004],[0,0,.05],[1,1,.05],[.5,.5,1.25],[.5,.5,1e-8],[-1,-1,.001],[.5,.5,.01]]){
    const tiles=visibleTiles(cx,cy,span);assert.ok(tiles.length<=20);assert.ok(new Set(tiles.map(t=>t.key)).size===tiles.length);
    assert.ok(new Set(tiles.map(t=>t.key.split('/')[0])).size<=1);
    let area=0;
    for(const t of tiles){
      const [z,x,y]=t.key.split('/').map(Number),n=2**z;
      assert.ok(z>=0&&z<=19&&x>=0&&x<n&&y>=0&&y<n);
      assert.equal(t.url,`https://tile.openstreetmap.org/${z}/${x}/${y}.png`);
      assert.ok(t.x<W&&t.x+t.size>0&&t.y<H&&t.y+t.size>0);
      area+=Math.max(0,Math.min(W,t.x+t.size)-Math.max(0,t.x))*Math.max(0,Math.min(H,t.y+t.size)-Math.max(0,t.y));
    }
    const worldLeft=W/2-cx/span*W,worldTop=H/2-cy/span*W,worldSize=W/span;
    const expected=Math.max(0,Math.min(W,worldLeft+worldSize)-Math.max(0,worldLeft))*Math.max(0,Math.min(H,worldTop+worldSize)-Math.max(0,worldTop));
    assert.ok(Math.abs(area-expected)<.01,'visible world area has no gaps or overlap');
  }
});
test('invalid math inputs cannot generate network URLs',async()=>{
  const {visibleTiles}=await load();for(const v of [NaN,Infinity,-Infinity])for(const args of [[v,.5,.01],[.5,v,.01],[.5,.5,v]])assert.deepEqual(visibleTiles(...args),[]);
  assert.deepEqual(visibleTiles(.5,.5,0),[]);assert.deepEqual(visibleTiles(.5,.5,-1),[]);
  assert.deepEqual(visibleTiles(.5,.5,.01,0),[]);assert.deepEqual(visibleTiles(.5,.5,.01,NaN),[]);
});
test('phone tiles keep readable raster scale and use fewer requests',async()=>{
  const {visibleTiles}=await load();const phone=visibleTiles(.5,.5,.00002,320),desktop=visibleTiles(.5,.5,.00002);
  assert.ok(phone.length<desktop.length);
  assert.ok(phone.every(t=>t.size/920*320>=256));
  assert.deepEqual(visibleTiles(.5,.5,.00002,4000),desktop);
});
