(function(root){
 'use strict';
 // One equal wedge per theory. Rings partition the same angular sequence by
 // semisimple algebra, full algebra, and (full algebra, matter core) cells:
 // theories in one cell differ only in their u(1) charges. Nothing is binned.
 const CX=600,CY=600,MAX_WIDTH=860,FORCES_WIDTH=560;
 // Proportions (outer radius 490): an open centre of ~0.3R, three rings of
 // equal width (each a partition of equal standing, coarse to fine outward,
 // where finer cells get more arc length), and the widest band for the only
 // radial quantity, log papers.
 const R1=[120,156],R2=[159,195],R3=[198,234],RS=242,LS=248;
 // The figure is the disc itself; algebra names live in the tooltips. The
 // Forces display keeps the same geometry and stops after the algebra rings.
 const PAD=24,box=outer=>({x:CX-outer-PAD,y:CY-outer-PAD,w:2*(outer+PAD),h:2*(outer+PAD)});
 // Rank is ordinal: ColorBrewer YlGnBu from navy (low) to pale (high), in both themes.
 const RANK=[0,3,4,5,6,7,8,9];
 const RANK_RAMP=['#081d58','#253494','#225ea8','#1d91c0','#41b6c4','#7fcdbb','#c7e9b4','#edf8b1'];
 const RANK_LABELS=['0–2','3','4','5','6','7','8','≥9'];
 const YEAR=['#5b4a9b','#a64c8c','#dc5d63','#ef8b3e','#e3a92f'];
 // Matter ring: real dimension of the matter representation on a log scale over
 // 10²–10⁴ (the few outside share the end tones); ColorBrewer Greys, with the
 // same direction as rank: dark (small) to light (large), in both themes.
 const SIZE=['#252525','#525252','#737373','#969696','#bdbdbd','#d9d9d9','#f0f0f0'],SIZE_LOG=[2,4];
 // hep-ph opens in 1992; the few older first papers share the first colour.
 const YEAR_FLOOR=1992,SPIKE_BASE=5;
 const esc=x=>String(x??'').replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;').replaceAll('"','&quot;');
 const fmt=n=>Number(n).toLocaleString('en-US');

 function references(e){return e.referenceCount??e.references?.length??e.paperIds?.length??0;}
 // byCore: the semisimple view of matter. Cells are matter cores (u(1) factors
 // omitted) inside each semisimple algebra, with no full-algebra ring.
 function layout(data,firstYears=[],byCore=false){
   const entries=data.entries,coreRank=new Map((data.cores||[]).map((c,i)=>[c.id,i]));
   const fullRank=new Map((data.fullAlgebras||[]).map((f,i)=>[f.id,i]));
   const byFull=new Map(),fullsBySem=new Map();
   entries.forEach((e,i)=>{if(!byFull.has(e.fullAlgebraId))byFull.set(e.fullAlgebraId,[]);byFull.get(e.fullAlgebraId).push(i);});
   for(const f of data.fullAlgebras||[]){if(!fullsBySem.has(f.semisimpleId))fullsBySem.set(f.semisimpleId,[]);fullsBySem.get(f.semisimpleId).push(f);}
   const order=[],sems=[],fulls=[],cells=[];
   const compare=(a,b)=>(coreRank.get(entries[a].coreId)??Infinity)-(coreRank.get(entries[b].coreId)??Infinity)||
     references(entries[b])-references(entries[a])||(entries[a].id<entries[b].id?-1:entries[a].id>entries[b].id?1:0);
   const byId=(a,b)=>entries[a].id<entries[b].id?-1:entries[a].id>entries[b].id?1:0;
   const coresBySem=new Map(),byCoreId=new Map();
   if(byCore){
     entries.forEach((e,i)=>{if(!byCoreId.has(e.coreId))byCoreId.set(e.coreId,[]);byCoreId.get(e.coreId).push(i);});
     const fullSem=new Map((data.fullAlgebras||[]).map(f=>[f.id,f.semisimpleId]));
     for(const c of data.cores||[]){const members=byCoreId.get(c.id)||[],sem=c.semisimpleId??(members.length?fullSem.get(entries[members[0]].fullAlgebraId):null);
       if(!coresBySem.has(sem))coresBySem.set(sem,[]);coresBySem.get(sem).push(c);}
   }
   for(const s of data.semisimpleAlgebras||[]){
     const start=order.length,rank=(s.factors||[]).reduce((t,a)=>t+a.rank,0);
     if(byCore)for(const c of coresBySem.get(s.id)||[]){
       const from=order.length;
       for(const i of [...(byCoreId.get(c.id)||[])].sort((a,b)=>(fullRank.get(entries[a].fullAlgebraId)??Infinity)-(fullRank.get(entries[b].fullAlgebraId)??Infinity)||references(entries[b])-references(entries[a])||byId(a,b)))order.push(i);
       if(order.length>from)cells.push({core:c.id,group:c,full:null,sem:sems.length,start:from,end:order.length});
     }
     else for(const f of fullsBySem.get(s.id)||[]){
       const from=order.length;
       for(const i of [...(byFull.get(f.id)||[])].sort(compare)){
         const last=cells[cells.length-1];
         if(!last||last.core!==entries[i].coreId||last.full!==fulls.length)cells.push({core:entries[i].coreId,full:fulls.length,sem:sems.length,start:order.length,end:order.length});
         order.push(i);cells[cells.length-1].end=order.length;
       }
       // A full algebra's rank adds one per u(1) factor to its semisimple rank.
       fulls.push({group:f,sem:sems.length,rank:rank+(f.abelianRank||0),start:from,end:order.length});
     }
     sems.push({group:s,rank,start,end:order.length});
   }
   if(order.length!==entries.length||new Set(order).size!==entries.length)throw new Error('Map partition does not cover the catalogue.');
   const cellAt=new Int32Array(order.length);cells.forEach((c,k)=>cellAt.fill(k,c.start,c.end));
   const years=order.map(i=>firstYears[i]??null),known=years.filter(y=>y!=null);
   return {order,sems,fulls,cells,cellAt,years,y0:known.length?Math.min(...known):null,y1:known.length?Math.max(...known):null};
 }

 const hex=h=>{const n=parseInt(h.slice(1),16);return[n>>16&255,n>>8&255,n&255];};
 const parse=c=>{c=c.trim();if(c.startsWith('#'))return hex(c.length===4?'#'+[...c.slice(1)].map(x=>x+x).join(''):c);const m=c.match(/\d+(\.\d+)?/g);return m?m.slice(0,3).map(Number):[128,128,128];};
 const mix=(a,b,t)=>a.map((x,i)=>Math.round(x+(b[i]-x)*t));
 const rgb=a=>'rgb('+a.join(',')+')';
 const rankBin=r=>RANK.reduce((k,x,i)=>r>=x?i:k,0);
 const luminance=c=>(.2126*c[0]+.7152*c[1]+.0722*c[2])/255;
 function rampColour(stops,t){t=Math.min(1,Math.max(0,t))*(stops.length-1);const i=Math.min(stops.length-2,Math.floor(t));return mix(hex(stops[i]),hex(stops[i+1]),t-i);}

 // mode 'matter' draws everything; 'forces' only the algebra rings (just the
 // semisimple one when semisimpleOnly). highlight: Set of matching entry ids,
 // or null when nothing is filtered; other wedges and empty arcs are dimmed.
 // scope: the drilled-down {semisimple, fullAlgebra, core}; its arcs light whole,
 // together with every layer that contains them.
 function mount(container,{data,firstYears=[],dimensions=[],mode='matter',semisimpleOnly=false,highlight=null,selected=null,scope=null,navigate=hash=>{root.location.hash=hash;},resetSelection=()=>{}}){
   // Semisimple views omit u(1) factors: the full-algebra ring merges into the
   // semisimple one, and matter cells become semisimple matter spectra.
   const matter=mode!=='forces',fullRing=!semisimpleOnly,byCore=matter&&semisimpleOnly,RA=fullRing?R1:[R1[0],R2[1]];
   // Entries (spikes) belong to the full view; semisimple matter shows rings only.
   const withSpikes=matter&&!byCore;
   const L=layout(data,firstYears,byCore),N=L.order.length,entries=data.entries;
   const outer=withSpikes?RS+LS:matter?R3[1]:R2[1],BOX=box(outer);
   const lit=L.order.map(i=>!highlight||highlight.has(entries[i].id)),litBefore=[0];lit.forEach(x=>litBefore.push(litBefore[litBefore.length-1]+(x?1:0)));
   const litIn=x=>litBefore[x.end]-litBefore[x.start];
   // With a filter every ring is drawn faded, then re-lit exactly over the
   // matching wedges, split at arc boundaries: the highlight is per entry.
   const semAt=new Int32Array(N),fullAt=new Int32Array(N).fill(-1);
   L.sems.forEach((x,k)=>semAt.fill(k,x.start,x.end));L.fulls.forEach((x,k)=>fullAt.fill(k,x.start,x.end));
   const runs=[];if(highlight)for(let p=0;p<N;p++)if(lit[p]){if(runs.length&&runs[runs.length-1][1]===p)runs[runs.length-1][1]=p+1;else runs.push([p,p+1]);}
   function litSpans(at){const out=[];for(const [a,b] of runs){let p=a;while(p<b){const k=at[p];let q=p+1;while(q<b&&at[q]===k)q++;if(k>=0)out.push([k,p,q]);p=q;}}return out;}
   const scopeSem=new Set(),scopeFull=new Set(),scopeCell=new Set();
   if(scope?.core)L.cells.forEach((c,k)=>{if(c.core===scope.core){scopeCell.add(k);scopeSem.add(c.sem);if(c.full!=null)scopeFull.add(c.full);}});
   if(scope?.fullAlgebra)L.fulls.forEach((f,k)=>{if(f.group.id===scope.fullAlgebra){scopeFull.add(k);scopeSem.add(f.sem);}});
   if(scope?.semisimple)L.sems.forEach((x,k)=>{if(x.group.id===scope.semisimple)scopeSem.add(k);});
   const whole=(arcs,set)=>[...set].map(k=>[k,arcs[k].start,arcs[k].end]);
   const litSem=[...litSpans(semAt),...whole(L.sems,scopeSem)],litFull=[...litSpans(fullAt),...whole(L.fulls,scopeFull)],litCell=[...litSpans(L.cellAt),...whole(L.cells,scopeCell)];
   const maxRefs=Math.max(1,...entries.map(references));
   // Every theory keeps a visible base; length above it is log(papers) relative to the maximum, so the base of the log cancels.
   const spike=p=>SPIKE_BASE+(LS-SPIKE_BASE)*Math.log(Math.max(1,p))/Math.log(Math.max(10,maxRefs));
   const y0=L.y0==null?null:Math.max(L.y0,Math.min(YEAR_FLOOR,L.y1));
   const ang=i=>-Math.PI/2+2*Math.PI*i/N;
   const yearColour=y=>y==null||y0==null?null:rampColour(YEAR,L.y1===y0?1:(y-y0)/(L.y1-y0));
   const gradient='linear-gradient(90deg,'+YEAR.join(',')+')';
   // Theories in one cell share their non-Abelian matter, hence its real dimension.
   const cellSize=L.cells.map(c=>dimensions[L.order[c.start]]??null),sized=cellSize.some(d=>d!=null);
   const sizeLevel=d=>Math.min(1,Math.max(0,(Math.log10(d)-SIZE_LOG[0])/(SIZE_LOG[1]-SIZE_LOG[0])));
   // One caption reads the rings from the centre out, each with its count;
   // spikes represent theories, and arc sizes show their counts.
   const plural=(n,one,many)=>fmt(n)+' '+(n===1?one:many);
   const [centreCount,centreSingular,centrePlural]=matter
     ? [N,'theory','theories']
     : fullRing
       ? [L.fulls.length,'full gauge algebra','full gauge algebras']
       : [L.sems.length,'semisimple algebra','semisimple algebras'];
   const centreLabel='Show all '+centrePlural;
   // Legend keys: a small label above each scale.
   const key=(label,scale)=>'<span class="map-key"><span class="map-key-label">'+label+'</span><span class="map-key-scale">'+scale+'</span></span>';
   function caption(){
     const rings=[plural(L.sems.length,'semisimple algebra','semisimple algebras')];
     if(fullRing)rings.push(plural(L.fulls.length,'full gauge algebra','full gauge algebras'));
     if(matter)rings.push(byCore?plural(L.cells.length,'semisimple matter spectrum','semisimple matter spectra'):plural(L.cells.length,'matter class up to u(1) charges','matter classes up to u(1) charges'));
     if(withSpikes)rings.push(plural(N,'theory','theories')+', one spike each, length log of linked papers');
     return (rings.length>1?'Rings: ':'Ring: ')+rings.join(' · ')+'.'+(withSpikes?'':' Arc sizes show the number of theories.');
   }
   const mapLabel=matter?'Map of atlas theories by gauge algebra, matter core and linked papers':'Map of atlas '+centrePlural;
   container.innerHTML='<figure class="atlas-map"><div class="map-stage"><canvas role="img" tabindex="0" aria-keyshortcuts="Escape" aria-label="'+mapLabel+'. Click the centre or press Escape to '+centreLabel.toLowerCase()+'."></canvas>'+
     '<div class="map-tip" role="status" hidden></div><button type="button" class="map-reset text-button" hidden>Reset zoom</button></div>'+
     '<figcaption class="map-legend">'+key('Rank',RANK_LABELS.map(label=>'<span class="map-swatch" title="Rank '+label+'">'+label+'</span>').join(''))+
     (withSpikes&&L.y0!=null?key('First paper','<span class="map-year">'+(L.y0<y0?'≤':'')+y0+'</span><span class="map-gradient" style="background:'+gradient+'"></span><span class="map-year">'+L.y1+'</span>'):'')+
     (matter&&sized?key('Matter dimension','<span class="map-year">≤10²</span><span class="map-gradient map-size-gradient"></span><span class="map-year">≥10⁴</span>'):'')+
     '<a class="map-download" href="#" download="bsm-atlas-map.svg">SVG</a>'+
     '<span class="map-note">'+caption()+'</span></figcaption></figure>';
   const canvas=container.querySelector('canvas'),ctx=canvas.getContext('2d'),tip=container.querySelector('.map-tip'),reset=container.querySelector('.map-reset');
   let cssW=0,cssH=0,dpr=1,vb=BOX,view={s:1,x:0,y:0},hover=null,colours=null,pinned=null;
   const position=new Map(L.order.map((i,p)=>[entries[i].id,p]));
   // A pinned model lights its whole chain — semisimple algebra, full algebra,
   // matter cell and its own spike — and fades the rest, over any filter.
   function select(id){pinned=withSpikes&&id!=null&&position.has(id)?{type:'entry',p:position.get(id)}:null;request();return pinned?.p??null;}
   function focus(){
     if(pinned){const p=pinned.p,whole=(arcs,k)=>k>=0?[[k,arcs[k].start,arcs[k].end]]:[];
       return {active:true,sem:whole(L.sems,semAt[p]),full:whole(L.fulls,fullAt[p]),cell:whole(L.cells,L.cellAt[p]),spike:q=>q===p};}
     if(highlight)return {active:true,sem:litSem,full:litFull,cell:litCell,spike:q=>lit[q]};
     return {active:false,sem:[],full:[],cell:[],spike:()=>true};
   }

   function theme(){
     const css=root.getComputedStyle(root.document.documentElement),v=name=>parse(css.getPropertyValue(name)||'#888');
     const bg=v('--bg'),ink=v('--ink'),muted=v('--muted'),line=v('--line'),accent=v('--accent');
     // One rank scale for both algebra rings; equal neighbours are split by
     // background rules only, so lightness always means rank.
     const scale=RANK_RAMP.map(hex),greys=SIZE,sizeColour=d=>d==null?null:rampColour(greys,sizeLevel(d));
     // Outside the current selection, arcs and spikes fade into the page.
     const fade=colour=>mix(colour,bg,.82);
     const semOn=L.sems.map(s=>scale[rankBin(s.rank)]),fullOn=L.fulls.map(f=>scale[rankBin(f.rank)]);
     // Ring 3 carries no rank: neutral tones mark cells shared by several theories.
     const cellOn=L.cells.map((c,i)=>sizeColour(cellSize[i])||(c.end-c.start>1?mix(muted,bg,.15):mix(line,bg,.1)));
     container.querySelectorAll?.('.map-swatch').forEach((swatch,i)=>{swatch.style.background=rgb(scale[i]);swatch.style.color=luminance(scale[i])>.55?'#1d1d1f':'#fff';});
     container.querySelectorAll?.('.map-size-gradient').forEach(bar=>{bar.style.background='linear-gradient(90deg,'+greys.join(',')+')';});
     const both=list=>({dim:list.map(c=>rgb(fade(c))),on:list.map(rgb)});
     const spikes=both(L.years.map(y=>yearColour(y)||muted));
     return {bg,ink,muted,line,accent,sem:both(semOn),full:both(fullOn),cell:both(cellOn),spikes};
   }
   function wedge(g,a0,a1,r0,r1){g.beginPath();g.arc(CX,CY,r1,a0,a1);g.arc(CX,CY,r0,a1,a0,true);g.closePath();}
   const scale=()=>cssW/vb.w*view.s;
   function draw(){
     if(!canvas.isConnected||!cssW)return;
     const k=scale(),px=1/k,c=colours;
     ctx.setTransform(1,0,0,1,0,0);ctx.fillStyle=rgb(c.bg);ctx.fillRect(0,0,canvas.width,canvas.height);
     ctx.setTransform(dpr*k,0,0,dpr*k,dpr*(view.x-vb.x*k),dpr*(view.y-vb.y*k));
     const font=size=>size*px+'px -apple-system,BlinkMacSystemFont,"Segoe UI",sans-serif';
     ctx.lineWidth=px;ctx.font=font(10);ctx.textBaseline='middle';ctx.textAlign='left';
     const tiny=k<2?1e-4:0;
     const F=focus();
     if(withSpikes)for(let p=0;p<N;p++){ctx.fillStyle=(F.spike(p)?c.spikes.on:c.spikes.dim)[p];wedge(ctx,ang(p),ang(p+1)+tiny,RS,RS+spike(references(entries[L.order[p]])));ctx.fill();}
     const ring=(arcs,colours,spans,r,pad)=>{arcs.forEach((x,i)=>{ctx.fillStyle=(F.active?colours.dim:colours.on)[i];wedge(ctx,ang(x.start),ang(x.end)+pad,r[0],r[1]);ctx.fill();});
       for(const [i,a,b] of spans){ctx.fillStyle=colours.on[i];wedge(ctx,ang(a),ang(b)+tiny,r[0],r[1]);ctx.fill();}};
     ring(L.sems,c.sem,F.sem,RA,0);
     if(fullRing)ring(L.fulls,c.full,F.full,R2,0);
     if(matter)ring(L.cells,c.cell,F.cell,R3,tiny);
     const centreHovered=hover?.type==='centre';
     if(centreHovered||F.active){
       ctx.beginPath();
       ctx.arc(CX,CY,R1[0]-px,0,2*Math.PI);
       ctx.fillStyle=rgb(mix(c.accent,c.bg,centreHovered ? .88 : .97));ctx.fill();
       ctx.strokeStyle=rgb(centreHovered?c.accent:mix(c.accent,c.bg,.65));
       ctx.lineWidth=px;ctx.stroke();
     }
     // Boundaries only where both neighbouring arcs remain visible.
     const wide=(n,r)=>2*Math.PI*r*n/N*k*dpr>3;
     ctx.strokeStyle=rgb(c.bg);ctx.lineWidth=Math.max(px*.9,.35/k);
     const rule=(p,r0,r1)=>{const a=ang(p);ctx.beginPath();ctx.moveTo(CX+r0*Math.cos(a),CY+r0*Math.sin(a));ctx.lineTo(CX+r1*Math.cos(a),CY+r1*Math.sin(a));ctx.stroke();};
     const ringEnd=matter?R3[1]:R2[1];
     L.sems.forEach((s,i)=>{if(L.sems.length>1&&wide(s.end-s.start,R1[0]+40)&&wide((L.sems[i-1]||L.sems.at(-1)).end-(L.sems[i-1]||L.sems.at(-1)).start,R1[0]+40))rule(s.start,RA[0],ringEnd);});
     if(fullRing)L.fulls.forEach(f=>{if(wide(f.end-f.start,R2[0]))rule(f.start,R2[0],ringEnd);});
     if(matter)L.cells.forEach(x=>{if(wide(x.end-x.start,R3[0]))rule(x.start,R3[0],R3[1]);});
     if(pinned)outline(pinned,k,px);
     if(hover&&!centreHovered)outline(hover,k,px);
   }
   function outline(h,k,px){
     ctx.save();ctx.strokeStyle=rgb(colours.ink);ctx.lineWidth=1.5*px;
     if(h.type==='entry'){
       const cell=L.cells[L.cellAt[h.p]],full=cell.full==null?null:L.fulls[cell.full],sem=L.sems[cell.sem],a=ang(h.p+.5);
       for(const [x,r] of [[sem,RA],[full,R2],[cell,R3]])if(x){wedge(ctx,ang(x.start),ang(x.end),r[0],r[1]);ctx.stroke();}
       const r=RS+spike(references(entries[L.order[h.p]]))+8*px;
       ctx.beginPath();ctx.moveTo(CX+(R3[1]+3*px)*Math.cos(a),CY+(R3[1]+3*px)*Math.sin(a));ctx.lineTo(CX+r*Math.cos(a),CY+r*Math.sin(a));ctx.stroke();
       ctx.fillStyle=rgb(colours.ink);ctx.beginPath();ctx.arc(CX+r*Math.cos(a),CY+r*Math.sin(a),2.6*px,0,2*Math.PI);ctx.fill();
     }else{wedge(ctx,ang(h.x.start),ang(h.x.end),h.r[0],h.r[1]);ctx.stroke();}
     ctx.restore();
   }
   function world(px,py){const k=scale();return[(px-view.x)/k+vb.x,(py-view.y)/k+vb.y];}
   function hit(px,py){
     const [x,y]=world(px,py),r=Math.hypot(x-CX,y-CY);
     if(r<R1[0])return {type:'centre'};
     if(r>(withSpikes?RS+LS+12:outer+5))return null;
     let a=Math.atan2(y-CY,x-CX)+Math.PI/2;if(a<0)a+=2*Math.PI;
     const p=Math.min(N-1,Math.floor(a/(2*Math.PI)*N)),cell=L.cells[L.cellAt[p]],full=cell.full==null?null:L.fulls[cell.full],sem=L.sems[cell.sem];
     if(r<=RA[1]+2)return{type:'sem',x:sem,r:RA};
     if(fullRing&&r<=R2[1]+2)return{type:'full',x:full,r:R2};
     if(!matter)return null;
     if(r<=R3[1]+5)return{type:'cell',x:cell,r:R3};
     return withSpikes?{type:'entry',p}:null;
   }
   // With a filter, arcs report how many of their theories match.
   const count=x=>{const n=x.end-x.start,k=litIn(x);return plural(n,'theory','theories')+(highlight?' · '+(k?fmt(k)+' match'+(k===1?'es':''):'none match')+' the current selection':'');};
   function describe(h){
     if(h.type==='centre')return '<strong>'+centreLabel+'</strong><span>'+plural(centreCount,centreSingular,centrePlural)+' in the atlas</span>';
     if(h.type==='entry'){const e=entries[L.order[h.p]],y=L.years[h.p],n=references(e);
       return '<strong>'+esc(e.name)+'</strong><span class="math">'+esc(L.cells[L.cellAt[h.p]].full!=null?L.fulls[L.cells[L.cellAt[h.p]].full].group.algebra:e.algebraExpanded)+'</span><span>'+fmt(n)+' paper'+(n===1?'':'s')+(y?' · since '+y:'')+'</span>';}
     const n=h.x.end-h.x.start;
     if(h.type==='cell'){const label=h.x.full==null?L.sems[h.x.sem].group.algebra:L.fulls[h.x.full].group.algebra;return '<span class="math">'+esc(label)+'</span><span>'+(h.x.full==null?'Matter, u(1) factors omitted · ':'Matter up to u(1) charges · ')+(cellSize[L.cellAt[h.x.start]]!=null?'dimension '+fmt(cellSize[L.cellAt[h.x.start]])+' · ':'')+count(h.x)+'</span>';}
     return '<span class="math">'+esc(h.x.group.algebra)+'</span><span>Rank '+h.x.rank+' · '+count(h.x)+'</span>';
   }
   function target(h){
     if(h.type==='entry')return '#theory/'+encodeURIComponent(entries[L.order[h.p]].id);
     if(h.type==='sem')return '#full-algebras?semisimple='+encodeURIComponent(h.x.group.id);
     if(h.type==='full')return '#full-algebra/'+encodeURIComponent(h.x.group.id);
     // A matter cell selects every theory sharing its semisimple matter, across
     // full algebras; semisimple views keep their own page.
     if(h.x.full==null)return '#cores?core='+encodeURIComponent(h.x.core);
     return '#core/'+encodeURIComponent(h.x.core);
   }
   function show(h,px,py){
     hover=h;canvas.style.cursor=h?'pointer':'default';
     if(!h){tip.hidden=true;return;}
     tip.innerHTML=describe(h);tip.hidden=false;
     const w=tip.offsetWidth,t=tip.offsetHeight;let x=px+14,y=py+14;if(x+w>cssW)x=px-w-14;if(y+t>cssH)y=py-t-14;
     tip.style.left=Math.max(0,x)+'px';tip.style.top=Math.max(0,y)+'px';
   }
   let frame=0;const request=()=>{if(!frame)frame=(root.requestAnimationFrame||(f=>f()))(()=>{frame=0;draw();});};
   function resize(){
     if(!canvas.isConnected){observer?.disconnect();themeObserver?.disconnect();return;}
     const width=Math.round(container.clientWidth||0);if(!width||width===cssW&&dpr===(root.devicePixelRatio||1))return;
     // Keep the zoomed view when the layout narrows, e.g. as a model is pinned.
     const before=cssW;cssW=Math.min(width,withSpikes?MAX_WIDTH:FORCES_WIDTH);vb=BOX;if(canvas.parentNode?.style)canvas.parentNode.style.width=cssW+'px';
     cssH=Math.round(cssW*vb.h/vb.w);dpr=root.devicePixelRatio||1;
     canvas.style.width=cssW+'px';canvas.style.height=cssH+'px';canvas.width=Math.round(cssW*dpr);canvas.height=Math.round(cssH*dpr);
     if(before){const ratio=cssW/before;view.x*=ratio;view.y*=ratio;}else{view={s:1,x:0,y:0};reset.hidden=true;}draw();
   }
   function zoom(px,py,factor){
     const s=Math.min(300,Math.max(1,view.s*factor)),ratio=s/view.s;
     view.x=px-(px-view.x)*ratio;view.y=py-(py-view.y)*ratio;view.s=s;
     if(s===1)view.x=view.y=0;reset.hidden=s===1;request();
   }
   let drag=null;
   canvas.addEventListener('pointerdown',e=>{drag={x:e.offsetX,y:e.offsetY,vx:view.x,vy:view.y,moved:false};canvas.setPointerCapture?.(e.pointerId);});
   canvas.addEventListener('pointermove',e=>{
     if(drag&&view.s>1){const dx=e.offsetX-drag.x,dy=e.offsetY-drag.y;if(Math.abs(dx)+Math.abs(dy)>3)drag.moved=true;if(drag.moved){view.x=drag.vx+dx;view.y=drag.vy+dy;show(null);request();return;}}
     show(hit(e.offsetX,e.offsetY),e.offsetX,e.offsetY);request();
   });
   canvas.addEventListener('pointerup',e=>{
     const previousDrag=drag;drag=null;
     if(!previousDrag||previousDrag.moved)return;
     const hitTarget=hit(e.offsetX,e.offsetY);
     if(hitTarget?.type==='centre')resetSelection();
     else if(hitTarget)navigate(target(hitTarget));
   });
   canvas.addEventListener('pointerleave',()=>{if(!drag){show(null);request();}});
   canvas.addEventListener('keydown',e=>{if(e.key==='Escape'){e.preventDefault();resetSelection();}});
   // Page scrolling is left alone; pinch or ⌘/Ctrl-scroll zooms.
   canvas.addEventListener('wheel',e=>{if(!e.ctrlKey&&!e.metaKey)return;e.preventDefault();zoom(e.offsetX,e.offsetY,Math.exp(-e.deltaY*.01));},{passive:false});
   canvas.addEventListener('dblclick',e=>{e.preventDefault();zoom(e.offsetX,e.offsetY,view.s<24?4:1/view.s);});
   reset.addEventListener('click',()=>zoom(0,0,1/view.s));
   container.querySelector('.map-download').addEventListener('click',e=>{
     const svg=toSVG(),link=e.currentTarget;
     link.href=URL.createObjectURL(new Blob([svg],{type:'image/svg+xml'}));setTimeout(()=>URL.revokeObjectURL(link.href),4000);
   });
   function toSVG(){
     const c=colours,f=v=>v.toFixed(3),out=[],F=focus(),base=colours=>F.active?colours.dim:colours.on;
     const path=(a0,a1,r0,r1)=>{const L1=a1-a0>Math.PI?1:0,p=(r,a)=>f(CX+r*Math.cos(a))+' '+f(CY+r*Math.sin(a));
       return 'M'+p(r1,a0)+'A'+r1+' '+r1+' 0 '+L1+' 1 '+p(r1,a1)+'L'+p(r0,a1)+'A'+r0+' '+r0+' 0 '+L1+' 0 '+p(r0,a0)+'Z';};
     out.push('<svg xmlns="http://www.w3.org/2000/svg" viewBox="'+[BOX.x,BOX.y,BOX.w,BOX.h].join(' ')+'"><rect x="'+BOX.x+'" y="'+BOX.y+'" width="'+BOX.w+'" height="'+BOX.h+'" fill="'+rgb(c.bg)+'"/>');
     if(withSpikes)for(let p=0;p<N;p++){const e=entries[L.order[p]];out.push('<path d="'+path(ang(p),ang(p+1),RS,RS+spike(references(e)))+'" fill="'+(F.spike(p)?c.spikes.on:c.spikes.dim)[p]+'"><title>'+esc(e.name)+'</title></path>');}
     const lift=(spans,colours,r)=>spans.forEach(([i,a,b])=>out.push('<path d="'+path(ang(a),ang(b),r[0],r[1])+'" fill="'+colours.on[i]+'"/>'));
     L.sems.forEach((s,i)=>out.push('<path d="'+path(ang(s.start),ang(s.end),RA[0],RA[1])+'" fill="'+base(c.sem)[i]+'"><title>'+esc(s.group.algebra)+'</title></path>'));lift(F.sem,c.sem,RA);
     if(fullRing)L.fulls.forEach((x,i)=>out.push('<path d="'+path(ang(x.start),ang(x.end),R2[0],R2[1])+'" fill="'+base(c.full)[i]+'"><title>'+esc(x.group.algebra)+'</title></path>'));if(fullRing)lift(F.full,c.full,R2);
     if(matter)L.cells.forEach((x,i)=>out.push('<path d="'+path(ang(x.start),ang(x.end),R3[0],R3[1])+'" fill="'+base(c.cell)[i]+'"/>'));if(matter)lift(F.cell,c.cell,R3);
     return out.join('')+'</svg>';
   }
   colours=theme();
   const observer=root.ResizeObserver?new root.ResizeObserver(resize):null;observer?.observe(container);if(!observer)root.addEventListener?.('resize',resize);
   const themeObserver=root.MutationObserver?new root.MutationObserver(()=>{if(!canvas.isConnected){themeObserver.disconnect();observer?.disconnect();return;}colours=theme();request();}):null;
   themeObserver?.observe(root.document.documentElement,{attributes:true,attributeFilter:['data-theme']});
   resize();
   const screen=(x,y)=>{const k=scale();return[(x-vb.x)*k+view.x,(y-vb.y)*k+view.y];};
   if(selected!=null)select(selected);
   return {layout:L,hit,screen,target,describe,toSVG,select,redraw:draw};
 }
 root.AtlasMap={layout,mount};
})(typeof window==='undefined'?globalThis:window);
