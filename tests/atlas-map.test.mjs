import assert from 'node:assert/strict';
import fs from 'node:fs';
import vm from 'node:vm';
const website=new URL('../website/',import.meta.url);
const source=fs.readFileSync(new URL('atlas-map.js',website),'utf8');

// The map partitions one equal wedge per entry: semisimple > full algebra >
// (full algebra, core) cells; cells order by core, then papers, then id.
const fixture={
 semisimpleAlgebras:[{id:'A',algebra:'su(3) ⊕ su(2)',factors:[{rank:2},{rank:1}]},{id:'B',algebra:'su(5)',factors:[{rank:4}]}],
 fullAlgebras:[{id:'A1',algebra:'su(3) ⊕ su(2) ⊕ u(1)',semisimpleId:'A',abelianRank:1},{id:'A2',algebra:'su(3) ⊕ su(2) ⊕ u(1) ⊕ u(1)',semisimpleId:'A',abelianRank:2},{id:'B0',algebra:'su(5)',semisimpleId:'B',abelianRank:0}],
 cores:[{id:'c1'},{id:'c2'},{id:'c3'}],
 entries:[
  {id:'e5',name:'E5',fullAlgebraId:'B0',coreId:'c3',referenceCount:2},
  {id:'e1',name:'E1',fullAlgebraId:'A1',coreId:'c2',referenceCount:5},
  {id:'e2',name:'E2',fullAlgebraId:'A1',coreId:'c1',referenceCount:1},
  {id:'e3',name:'E3',fullAlgebraId:'A1',coreId:'c1',referenceCount:9},
  {id:'e4',name:'E4 <b>',fullAlgebraId:'A2',coreId:'c1',referenceCount:1}]};
const years=[2020,1995,2001,2010,null];
const context={};vm.runInNewContext(source,context);
const {layout}=context.AtlasMap;
const plain=x=>JSON.parse(JSON.stringify(x));// values cross a vm realm
const L=layout(fixture,years);
assert.deepEqual(plain(L.order.map(i=>fixture.entries[i].id)),['e3','e2','e1','e4','e5']);
assert.deepEqual(plain(L.sems.map(s=>[s.start,s.end,s.rank])),[[0,4,3],[4,5,4]]);
assert.deepEqual(plain(L.fulls.map(f=>[f.group.id,f.sem,f.rank,f.start,f.end])),[['A1',0,4,0,3],['A2',0,5,3,4],['B0',1,4,4,5]]);
assert.deepEqual(plain(L.cells.map(c=>[c.core,c.full,c.start,c.end])),[['c1',0,0,2],['c2',0,2,3],['c1',1,3,4],['c3',2,4,5]]);
assert.deepEqual(Array.from(L.cellAt),[0,0,1,2,3]);
assert.deepEqual(plain(L.years),[2010,2001,1995,null,2020]);
assert.equal(L.y0,1995);assert.equal(L.y1,2020);
assert.throws(()=>layout({...fixture,fullAlgebras:fixture.fullAlgebras.slice(1)}),/does not cover/);

// Built catalogue: every ring is an exact partition of the explorer groups.
const built=new URL('field-catalogue.json',website);
if(fs.existsSync(built)){
 const data=JSON.parse(fs.readFileSync(built));const M=layout(data);
 const N=data.entries.length;
 assert.equal(M.order.length,N);assert.equal(new Set(M.order).size,N);
 assert.equal(M.sems.length,data.semisimpleAlgebras.length);assert.equal(M.fulls.length,data.fullAlgebras.length);
 M.sems.forEach(s=>assert.equal(s.end-s.start,s.group.entryIds.length));
 M.fulls.forEach(f=>{assert.equal(f.end-f.start,f.group.entryIds.length);const s=M.sems[f.sem];assert(f.start>=s.start&&f.end<=s.end);assert.equal(f.group.semisimpleId,s.group.id);});
 assert.equal(M.cells.reduce((t,c)=>t+c.end-c.start,0),N);
 assert.equal(new Set(M.cells.map(c=>c.core+'|'+c.full)).size,M.cells.length);
 for(const c of M.cells)for(let p=c.start;p<c.end;p++){const e=data.entries[M.order[p]];assert.equal(e.coreId,c.core);assert.equal(e.fullAlgebraId,M.fulls[c.full].group.id);}
 // Semisimple matter: exactly one contiguous cell per matter core.
 const K=layout(data,[],true);assert.equal(K.cells.length,data.cores.length);assert.equal(new Set(K.cells.map(c=>c.core)).size,data.cores.length);
 for(const c of K.cells)for(let p=c.start;p<c.end;p++)assert.equal(data.entries[K.order[p]].coreId,c.core);
}

// Mounted view: hit testing is exact by angle and links into the explorer.
function element(){return {style:{},hidden:false,innerHTML:'',isConnected:true,offsetWidth:120,offsetHeight:40,listeners:{},
 addEventListener(type,f){this.listeners[type]=f;},querySelector(){return null;}};}
const canvas=element(),tip=element(),reset=element(),download=element(),container=element();
const canvasText=[];
const ctx=new Proxy({fillText:text=>canvasText.push(text)},{get:(o,k)=>k in o?o[k]:()=>{},set:(o,k,v)=>(o[k]=v,true)});
canvas.getContext=()=>ctx;container.clientWidth=1560;
container.querySelector=s=>({canvas,'.map-tip':tip,'.map-reset':reset,'.map-download':download})[s];
const root={document:{documentElement:{}},devicePixelRatio:1,requestAnimationFrame:f=>f(),
 getComputedStyle:()=>({getPropertyValue:name=>({'--bg':'#ffffff','--ink':'#1d1d1f','--muted':'#6e6e73','--line':'#e8e8ed'})[name]})};
root.window=root;vm.runInNewContext(source.replace("typeof window==='undefined'?globalThis:window",'window'),root);
const visited=[];let restored=0;
const view=root.AtlasMap.mount(container,{data:fixture,firstYears:years,dimensions:[1000,188,242,242,50],navigate:hash=>visited.push(hash),resetSelection:()=>restored++});
assert(container.innerHTML.includes('Matter dimension'));
assert(container.innerHTML.includes('Rings: 2 semisimple algebras · 3 full gauge algebras · 4 matter classes up to u(1) charges · 5 theories, one spike each, length log of linked papers.'));
assert.deepEqual(canvasText,[],'The map has no radial number marks');
assert(!container.innerHTML.includes('su(5)</'),'Algebra names appear only on hover');
assert(container.innerHTML.includes('>1995</span>')&&container.innerHTML.includes('>2020</span>'));
assert.equal(container.innerHTML.split('5 theories').length,2,'The entry count appears once, in the caption');
// World radius r at a clockwise fraction from 12 o'clock (centre 600, 600), in screen pixels.
const at=(r,fraction)=>{const a=-Math.PI/2+2*Math.PI*fraction;return view.screen(600+r*Math.cos(a),600+r*Math.sin(a));};
const probe=(r,f)=>view.hit(...at(r,f));
assert.equal(probe(100,.1).type,'centre');
assert.equal(probe(138,.1).x.group.id,'A');
assert.equal(probe(138,.9).x.group.id,'B');
assert.equal(probe(177,.7).x.group.id,'A2');
assert.equal(probe(216,.3).x.core,'c1');
assert.equal(probe(300,.5).p,2);
assert.equal(view.target(probe(300,.5)),'#theory/e1');
assert.equal(view.target(probe(138,.1)),'#full-algebras?semisimple=A');
assert.equal(view.target(probe(177,.7)),'#full-algebra/A2');
assert.equal(view.target(probe(216,.3)),'#core/c1');
assert.match(view.describe(probe(300,.7)),/E4 &lt;b&gt;/);
assert.match(view.describe(probe(300,.1)),/9 papers · since 2010/);
assert.match(view.describe(probe(216,.1)),/Matter up to u\(1\) charges · dimension 242 · 2 theories/);
assert.match(view.describe(probe(216,.5)),/Matter up to u\(1\) charges · dimension 188 · 1 theory</);
assert.match(view.describe(probe(138,.9)),/Rank 4 · 1 theory<\/span>$/);
assert.match(view.describe(probe(177,.7)),/Rank 5 · 1 theory<\/span>$/);
assert(container.innerHTML.includes("<span class=\"map-key-label\">Rank</span>"),"Scale labels sit above their scales");
canvas.listeners.pointerdown({offsetX:at(300,.5)[0],offsetY:at(300,.5)[1],pointerId:1});
canvas.listeners.pointerup({offsetX:at(300,.5)[0],offsetY:at(300,.5)[1]});
assert.deepEqual(plain(visited),['#theory/e1']);
const clickAt=point=>{const [offsetX,offsetY]=point;canvas.listeners.pointerdown({offsetX,offsetY,pointerId:1});canvas.listeners.pointerup({offsetX,offsetY});};
const [centreX,centreY]=view.screen(600,600);
canvas.listeners.pointermove({offsetX:centreX,offsetY:centreY});
assert.equal(tip.hidden,false);
assert.match(tip.innerHTML,/Show all theories.*5 theories in the atlas/);
clickAt([centreX,centreY]);assert.equal(restored,1);assert.equal(visited.length,1);
clickAt(view.screen(0,0));assert.equal(restored,1,'Blank space outside the disc must not restore the map');
canvas.listeners.wheel({ctrlKey:true,offsetX:100,offsetY:100,deltaY:-100,preventDefault(){}});
clickAt(view.screen(600,600));assert.equal(restored,2,'The clickable centre must follow zoom and pan');
const [offsetX,offsetY]=view.screen(600,600);
canvas.listeners.pointerdown({offsetX,offsetY,pointerId:1});canvas.listeners.pointermove({offsetX:offsetX+20,offsetY});canvas.listeners.pointerup({offsetX:offsetX+20,offsetY});
assert.equal(restored,2,'Dragging across the centre must not restore the map');
canvas.listeners.keydown({key:'Escape',preventDefault(){}});assert.equal(restored,3);
const svg=view.toSVG();
// Same scale in both themes: rank 3 deep blue, rank 5 lighter (YlGnBu, navy to pale).
assert(svg.includes('fill="rgb(37,52,148)"')&&svg.includes('fill="rgb(29,145,192)"'));
assert.equal((svg.match(/<path /g)||[]).length,5+2+3+4);

// Forces display: only the algebra rings, with filters dimming arcs that hold
// no matching entry and tooltips counting matches.
function mounted(options){
 const canvas=element(),holder=element();canvas.getContext=()=>ctx;holder.clientWidth=1560;
 const parts={canvas,'.map-tip':element(),'.map-reset':element(),'.map-download':element()};holder.querySelector=s=>parts[s];
 const view=root.AtlasMap.mount(holder,{data:fixture,firstYears:years,dimensions:[1000,188,242,242,50],navigate(){},...options});
 const point=(r,f)=>{const a=-Math.PI/2+2*Math.PI*f;return view.hit(...view.screen(600+r*Math.cos(a),600+r*Math.sin(a)));};
 return {view,holder,point};
}
const forces=mounted({mode:'forces',highlight:new Set(['e3','e5'])});
assert.match(forces.view.describe(forces.point(0,0)),/Show all full gauge algebras.*3 full gauge algebras in the atlas/);
assert.match(forces.holder.innerHTML,/press Escape to show all full gauge algebras/);
assert(!forces.holder.innerHTML.includes('Spike length')&&!forces.holder.innerHTML.includes('Matter dimension'));
assert(forces.holder.innerHTML.includes('Rings: 2 semisimple algebras · 3 full gauge algebras. Arc sizes show the number of theories.'));
assert(!forces.holder.innerHTML.includes('spike'));
assert.equal(forces.point(216,.3),null);assert.equal(forces.point(300,.3),null);
assert.match(forces.view.describe(forces.point(138,.1)),/Rank 3 · 4 theories · 1 matches the current selection/);
assert.match(forces.view.describe(forces.point(177,.7)),/Rank 5 · 1 theory · none match the current selection/);
const forcesSVG=forces.view.toSVG();
assert.equal((forcesSVG.match(/<path /g)||[]).length,2+3+4,'Matching wedges are re-lit inside their arcs');
assert(!forcesSVG.includes('fill="rgb(29,145,192)"'),'The unmatched rank-5 arc is dimmed');
const semisimple=mounted({mode:'forces',semisimpleOnly:true});
assert.match(semisimple.view.describe(semisimple.point(0,0)),/Show all semisimple algebras.*2 semisimple algebras in the atlas/);
assert.equal(semisimple.point(177,.7).type,'sem','Without u(1) factors the semisimple ring takes the full-algebra band');assert.equal((semisimple.view.toSVG().match(/<path /g)||[]).length,2);
assert(semisimple.holder.innerHTML.includes('Ring: 2 semisimple algebras. Arc sizes show the number of theories.'));
// Matter display with a filter: unmatched spikes fade, matched ones keep their colour.
const filtered=mounted({highlight:new Set(['e1'])});
assert.match(filtered.view.describe(filtered.point(216,.5)),/1 theory · 1 matches the current selection/);
assert.equal((filtered.view.toSVG().match(/<path /g)||[]).length,5+2+3+4+3);
// Semisimple matter: cells are matter cores across full algebras; no full ring.
const C=layout(fixture,years,true);
assert.deepEqual(plain(C.order.map(i=>fixture.entries[i].id)),['e3','e2','e4','e1','e5']);
assert.deepEqual(plain(C.cells.map(c=>[c.core,c.sem,c.start,c.end])),[['c1',0,0,3],['c2',0,3,4],['c3',1,4,5]]);
const cores=mounted({semisimpleOnly:true});
assert.equal(cores.point(177,.1).type,'sem');
assert.equal(cores.view.target(cores.point(216,.1)),'#cores?core=c1');
assert.match(cores.view.describe(cores.point(216,.1)),/Matter, u\(1\) factors omitted · dimension 242 · 3 theories/);
assert(cores.holder.innerHTML.includes('Rings: 2 semisimple algebras · 3 semisimple matter spectra. Arc sizes show the number of theories.'));
assert.equal((cores.view.toSVG().match(/<path /g)||[]).length,2+3,'Semisimple matter draws rings only, no entry spikes');
assert.equal(cores.point(300,.1),null);assert.equal(cores.view.select('e1'),null);
assert(!cores.holder.innerHTML.includes('Spike length')&&!cores.holder.innerHTML.includes('First paper'));
assert(cores.holder.innerHTML.includes('Matter dimension'));
// A drilled-down scope lights its arcs whole, with the layers that contain it.
const scoped=mounted({semisimpleOnly:true,highlight:new Set(['e3','e2','e4']),scope:{core:'c1'}});
const scopedFills=[...scoped.view.toSVG().matchAll(/<path d="[^"]*" fill="([^"]+)"/g)].map(m=>m[1]);
// 2 faded semisimple arcs, then its re-lit matches and the whole su(3)⊕su(2) arc.
assert.equal(scopedFills.length,2+2+3+2);assert.equal(scopedFills[3],'rgb(37,52,148)');
const fullScope=mounted({highlight:new Set(['e3','e2']),scope:{fullAlgebra:'A1'}}).view.toSVG();
assert((fullScope.match(/fill="rgb\(37,52,148\)"/g)||[]).length>=2,'The containing semisimple arc is lit');
// Pinning outlines one model; unknown ids and the Forces display pin nothing.
assert.equal(filtered.view.select('e1'),2);assert.equal(filtered.view.select('missing'),null);assert.equal(forces.view.select('e1'),null);
assert.equal(mounted({selected:'e5'}).view.select('e5'),4);
// A pinned model lights its semisimple algebra, full algebra and matter cell
// whole, plus its own spike; everything else fades.
const pinnedView=mounted({selected:'e1'}).view,pinnedSVG=pinnedView.toSVG();
assert.equal((pinnedSVG.match(/<path /g)||[]).length,5+2+3+4+3);
const fills=[...pinnedSVG.matchAll(/<path d="[^"]*" fill="([^"]+)"/g)].map(m=>m[1]);
assert.equal(fills.slice(5,7).filter(f=>f==='rgb(37,52,148)').length,0,'Rings start faded');
// Order: 5 spikes, 2 semisimple arcs + 1 re-lit, 3 full arcs + 1 re-lit, 4 cells + 1 re-lit.
assert.equal(fills[7],'rgb(37,52,148)');assert.equal(fills[11],'rgb(34,94,168)');
console.log('Map partition, hit testing, links, display modes and pinning checks passed.');
