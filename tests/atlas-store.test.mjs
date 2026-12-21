import assert from 'node:assert/strict';
import fs from 'node:fs';
import vm from 'node:vm';
import {webcrypto} from 'node:crypto';
import {gzipSync} from 'node:zlib';
import {completionFixture} from './completion-fixture.mjs';
const website=new URL('../website/',import.meta.url);
const full=JSON.parse(fs.readFileSync(new URL('field-catalogue.json',website)));
const context={URL,URLSearchParams,TextEncoder,crypto:webcrypto,setTimeout,clearTimeout,location:{href:'https://atlas.test/',hash:'#full-algebras'},history:{replaceState(_s,_t,h){context.location.hash=h;},pushState(_s,_t,h){context.location.hash=h;}}};context.window=context;context.addEventListener=()=>{};
for(const name of ['atlas-bootstrap.js','atlas-store.js','field-matrix.js','problem-explorer.js','connection-explorer.js','field-catalogue.js'])vm.runInNewContext(fs.readFileSync(new URL(name,website),'utf8'),context);
const requests=[];let failure=null,delay=()=>0;
const fetcher=async url=>{
 const name=new URL(url).pathname.slice(1);requests.push(name);
 const milliseconds=delay(name);if(milliseconds)await new Promise(resolve=>setTimeout(resolve,milliseconds));
 if(failure?.name===name){const status=failure.status;failure=null;return {ok:false,status};}
 const target=new URL(name,website);if(!fs.existsSync(target))return {ok:false,status:404};
 const text=fs.readFileSync(target,'utf8');return {ok:true,status:200,text:async()=>text};
};
const open=()=>context.AtlasStore.open(context.ATLAS_MANIFEST_URL,{base:'https://atlas.test/',fetch:fetcher});
const store=await open();context.ATLAS_PROBLEMS=store.annotations.problems;context.ATLAS_MECHANISMS=store.annotations.mechanisms;
const initial=[...requests];
assert.equal(initial.length,4);
assert(initial.every(name=>name.startsWith('data/')));
assert(!initial.some(name=>/field-catalogue|problem-data|mechanism-data/.test(name)));
assert.equal(store.data.papers.length,0);
assert(store.data.entries.every(entry=>!entry.specification&&!entry.regime&&!entry.references));
assert(store.data.entries.every(entry=>!entry.attribution&&!entry.contributions));
assert(store.data.cores.every(core=>!core.regime));
assert.equal(store.data.entries.length,full.entries.length);
for(const entry of store.data.entries){
 const properties=full.entries.find(e=>e.id===entry.id).properties;
 assert.equal(entry.propertySummary.perturbative,properties.anomalies.perturbative.status);
 assert(Object.keys(entry.propertySummary).every(key=>['perturbative','total'].includes(key)));
 assert.equal(entry.propertySummary.total,properties.parameters.total.status==='computed'?properties.parameters.total.value:undefined);
}
const bootstrapBytes=initial.reduce((n,name)=>n+fs.statSync(new URL(name,website)).size,0);
const bootstrapGzipBytes=initial.reduce((n,name)=>n+gzipSync(fs.readFileSync(new URL(name,website))).length,0);
assert(bootstrapGzipBytes<5*1024**2,'Bootstrap exceeded the compressed size budget');
const state={view:'catalogue',display:'list',browse:'full-algebras',q:'',core:'',semisimple:'',fullAlgebra:'',paper:'',abelianRank:'',open:'',panel:'references',limit:20,referencePage:1,connections:{problems:[],mechanisms:[]}};
// Property metadata filters the entire snapshot before loading visible bodies.
const propertyState={...state,browse:'entries',anomalyFree:'1',totalMin:'34',totalMax:'56'};
const expectedProperties=context.FieldCatalogue.findEntries(full,propertyState).map(e=>e.id);
const nonzeroState={...state,browse:'entries',anomalyFree:'0'};
const nonzeroEntries=store.filtered(nonzeroState);
assert(nonzeroEntries.length>0);
assert(nonzeroEntries.every(e=>e.propertySummary.perturbative==='nonzero'));
assert.deepEqual(Array.from(nonzeroEntries,e=>e.id),Array.from(context.FieldCatalogue.findEntries(full,nonzeroState),e=>e.id));
assert(expectedProperties.length>20);
assert.deepEqual(Array.from(store.filtered(propertyState),e=>e.id),Array.from(expectedProperties));
const propertyRequirements=store.requirements(propertyState);
assert.deepEqual(Array.from(propertyRequirements.bodies),[]);
await store.prepare(propertyState);
assert.equal(store.bodies.size,0,'Collapsed model names loaded field tables');
assert.equal(requests.length,initial.length,'Property filtering fetched field tables');
assert.equal(store.ensure(state),null);
const deep={...state,browse:'entries',open:store.data.entries.at(-1).id,panel:'problems'};
const deepRequirements=store.requirements(deep);
assert.equal(deepRequirements.bodies.length,1,'A deep entry link loaded closed models');
assert(deepRequirements.bodies.includes(deep.open));
assert.equal(store.visibleEntries(store.data.entries,deep).length,21);
const landing={...state,view:'sources',paperQuery:'',paperYear:'',paperPage:1};
await store.prepare(landing);assert.equal(requests.length,initial.length,'Opening Papers fetched the entire bibliography');
assert.equal(store.paperResults.total,0);

// Expanding a model loads just its field record. References wait for their
// own panel; closing the model needs no further network request.
const overviewStore=await open(),overview={...state,browse:'entries',open:store.data.entries.at(-1).id,panel:'overview'};
await overviewStore.prepare(overview);
assert.deepEqual(Array.from(overviewStore.bodies.keys()),[overview.open]);
assert.equal(overviewStore.papers.size,0);
const afterOverview=requests.length;
await overviewStore.prepare({...overview,open:''});
assert.equal(requests.length,afterOverview);

// Authors load their own directory and bounded credit pages, never the full
// bibliography or field bodies. Each author has one row per linked entry.
assert(!initial.includes(store.manifest.authors));
const authorStore=await open(),authorState={...state,view:'authors',author:'',authorQuery:'',authorPage:1};
await authorStore.prepare(authorState);
const authorIndex=await authorStore.json(authorStore.manifest.authors);
assert(authorIndex.length>20);assert.equal(authorStore.authorResults.rows.length,20);
assert.equal(authorStore.authorResults.total,authorIndex.length);
assert.equal(authorStore.bodies.size,0);assert.equal(authorStore.papers.size,0);
assert(fs.statSync(new URL(authorStore.manifest.authors,website)).size<2*1024**2,'Author directory exceeded its size budget');
const accented=authorIndex.find(a=>/[^\x00-\x7F]/.test(a.name))||authorIndex[0];
await authorStore.prepare({...authorState,authorQuery:accented.name.normalize('NFD').replace(/\p{M}/gu,'').toUpperCase()});
assert(authorStore.authorResults.rows.some(a=>a.id===accented.id));
await authorStore.prepare({...authorState,authorQuery:'zzzzNoRecordedAuthorzzzz'});
assert.equal(authorStore.authorResults.total,0);
const prolific=authorIndex.find(a=>a.entryCount>20);assert(prolific);
await authorStore.prepare({...authorState,author:prolific.id});
assert.equal(authorStore.authorResults.rows.length,20);
assert.equal(authorStore.authorResults.total,prolific.entryCount);
await authorStore.prepare({...authorState,author:prolific.id,authorPage:2});
assert(authorStore.authorResults.rows.length<=20);
assert.equal(authorStore.authorResults.page,2);
assert.equal(authorStore.bodies.size,0);assert.equal(authorStore.papers.size,0);
await authorStore.prepare({...authorState,author:'missing-author'});
assert.equal(authorStore.authorResults.author,null);
const authorNodes=new Map(),authorDocument={getElementById(id){if(!authorNodes.has(id))authorNodes.set(id,{setAttribute(){}});return authorNodes.get(id);}};
const authorApp=context.FieldCatalogue.create(authorStore.data,authorDocument);
context.location.hash='#author/'+prolific.id+'?page=2';authorApp.route();await authorStore.prepare(authorApp.state);authorApp.render();
assert.equal(authorApp.state.view,'authors');assert.equal(authorApp.state.authorPage,2);
assert(!authorNodes.get('view-content').innerHTML.includes('About entry authors'));
assert(!authorNodes.get('view-content').innerHTML.includes('earliest paper linked to it'));
assert(authorNodes.get('view-content').innerHTML.includes('href="#theory/'));
assert.equal(authorNodes.get('page-title').textContent,'Authors');
context.location.hash='#conventions/notation';authorApp.route();authorApp.render();
assert(authorNodes.get('view-content').innerHTML.includes('data-conventions-section="authors"'));
assert(authorNodes.get('view-content').innerHTML.includes('authors of the earliest paper currently linked to a theory'));
context.location.hash='#authors?sort=theories';authorApp.route();
await authorStore.ensure(authorApp.state);authorApp.render();
const rankedAuthors=[...authorIndex].sort((a,b)=>b.entryCount-a.entryCount);
assert.deepEqual(Array.from(authorStore.authorResults.rows,a=>a.id),rankedAuthors.slice(0,20).map(a=>a.id));
const authorDirectory=authorNodes.get('view-content').innerHTML;
assert.match(authorDirectory,/<button [^>]*class="author-sort"[^>]*aria-pressed="true"[^>]*>Theories ↓<\/button>/);
assert(authorDirectory.includes('href="#authors?sort=theories&amp;page=2"'));
assert(authorDirectory.includes('href="#author/'+encodeURIComponent(rankedAuthors[0].id)+'?sort=theories"'));
context.location.hash='#authors';authorApp.route();
await authorStore.ensure(authorApp.state);authorApp.render();
assert.match(authorNodes.get('view-content').innerHTML,/<button [^>]*class="author-sort"[^>]*aria-pressed="false"[^>]*>Theories ↕<\/button>/);
assert.equal(authorStore.authorResults.rows[0].id,authorIndex[0].id);
context.location.hash='#authors?search=Ma&page=2';authorApp.route();
assert.equal(authorApp.state.author,'');assert.equal(authorApp.state.authorQuery,'Ma');assert.equal(authorApp.state.authorPage,2);

// Semisimple matter tables load separately, only for visible filtered cores.
const coreStore=await open(),coreState={...state,browse:'cores',limit:3};
const coreRequirements=coreStore.requirements(coreState);
assert.equal(coreRequirements.bodies.length,0);
assert.equal(coreRequirements.cores.length,3);
assert.equal(coreStore.ready(coreState),false);
await coreStore.prepare(coreState);
assert.equal(coreStore.ready(coreState),true);
assert.equal(coreStore.coreBodies.size,3);
for(const id of coreRequirements.cores){
 const core=coreStore.coreById.get(id),expected=full.cores.find(row=>row.id===id);
 assert.deepEqual(JSON.parse(JSON.stringify(core.regime)),expected.regime);
 assert(core.regime.coreRows.length>0);
 assert(core.regime.factors.every(factor=>factor.type!=='U1'));
}
const coreNodes=new Map(),coreDocument={getElementById(id){if(!coreNodes.has(id))coreNodes.set(id,{setAttribute(){}});return coreNodes.get(id);}};
const coreApp=context.FieldCatalogue.create(coreStore.data,coreDocument);
Object.assign(coreApp.state,coreState);coreApp.render();
const coreHTML=coreNodes.get('model-entries').innerHTML;
assert.equal((coreHTML.match(/class="representation-matrix core-matrix"/g)||[]).length,3);
assert(coreHTML.includes('<th>Multiplicity</th>'));
assert(coreHTML.includes('class="core-open"'));
assert(!coreHTML.includes('class="core-members"'));
assert(!coreHTML.includes('u(1)'));
const selected=coreStore.data.entries[0],filteredCores=coreStore.requirements({...coreState,core:selected.coreId});
assert.deepEqual(Array.from(filteredCores.cores),[selected.coreId]);
coreApp.state.browse='algebras';coreApp.render();
assert(!coreNodes.get('model-entries').innerHTML.includes('representation-matrix'));

// A model with many references loads only one reference page and visible tables.
const many=[...store.data.entries].sort((a,b)=>b.referenceCount-a.referenceCount)[0];
assert(many.referenceCount>20);
const opened={...state,browse:'entries',open:many.id,core:many.coreId};
await store.prepare(opened);
assert.equal(store.papers.size,20);
assert.equal(store.data.entries.find(e=>e.id===many.id).regime.baseline,full.entries.find(e=>e.id===many.id).regime.baseline);
const firstCount=requests.length;await store.prepare(opened);assert.equal(requests.length,firstCount,'Repeated page fetched cached records again');
await store.prepare({...opened,referencePage:2});assert.equal(store.papers.size,40);

// Existing routes render from lazy records; reference DOM is actually paged.
const nodes=new Map(),document={getElementById(id){if(!nodes.has(id))nodes.set(id,{setAttribute(){}});return nodes.get(id);}};
const app=context.FieldCatalogue.create(store.data,document);
context.location.hash='#entry/'+many.id+'?panel=references';app.route();await store.prepare(app.state);app.render();
let html=nodes.get('model-entries').innerHTML;
const referenceList=/<ol class="reference-list"[^>]*>([\s\S]*?)<\/ol>/.exec(html)[1];
assert.equal((referenceList.match(/<li>/g)||[]).length,20);
assert(html.includes('data-reference-page="2"'));
for(const [alias,target] of [['minimal-atomic-dark-matter','atomic-dark-matter-secluded'],['minimal-left-right-model','lr-triplet-matter']]){
 context.location.hash='#entry/'+alias;app.route();assert.equal(app.state.open,target);
}

// The Map display fetches one compact year list, never the bibliography or
// field tables, and draws every entry. The former #map page redirects to it.
context.location.hash='#map';app.route();
assert.equal(app.state.view,'catalogue');assert.equal(app.state.browse,'entries');assert.equal(app.state.display,'map');
assert.equal(context.location.hash,'#theories?display=map');
const beforeMap=requests.length;await store.prepare(app.state);
assert.deepEqual(requests.slice(beforeMap),[store.manifest.map]);
assert.deepEqual(JSON.parse(JSON.stringify(store.requirements(app.state))),{bodies:[],cores:[],papers:[]});
assert.equal(store.mapData.firstYears.length,store.data.entries.length);
assert.equal(store.mapData.dimensions.length,store.data.entries.length);
// Entries with the same full algebra and core share their real matter dimension.
const cellDimensions=new Map();store.data.entries.forEach((e,i)=>{const key=e.fullAlgebraId+'|'+e.coreId,d=store.mapData.dimensions[i];if(cellDimensions.has(key))assert.equal(d,cellDimensions.get(key));else cellDimensions.set(key,d);});
const mounted=[];context.AtlasMap={mount:(_holder,options)=>mounted.push(options)};
app.render();assert.equal(mounted.length,1);assert.equal(mounted[0].firstYears,store.mapData.firstYears);
assert.equal(mounted[0].data,store.data);assert.equal(mounted[0].dimensions,store.mapData.dimensions);
assert.equal(mounted[0].mode,'matter');assert.equal(mounted[0].highlight,null);assert.equal(nodes.get('page-title').textContent,'Forces and Matter');
assert(nodes.get('view-content').innerHTML.includes('data-display="map" aria-pressed="true"'));
// Bare catalogue links use the figure; an explicit list survives filter updates.
const beforeDefaults=requests.length;
for(const [hash,mode] of [['#entries','matter'],['#full-algebras','forces'],['#cores','matter'],['#catalogue','forces'],['#entries?display=unknown','matter']]){
 context.location.hash=hash;app.route();await store.prepare(app.state);app.render();
 assert.equal(app.state.display,'map');assert.equal(mounted.at(-1).mode,mode);
 assert(nodes.get('nav-forces').href.includes('display=map'));
 assert(nodes.get('nav-matter').href.includes('display=map'));
}
assert.equal(requests.length,beforeDefaults,'Default maps fetched model tables or bibliography');
for(const target of ['entries','full-algebras']){
 context.location.hash='#'+target+'?display=list&anomalyFree=1';app.route();await store.prepare(app.state);app.render();
 assert.equal(app.state.display,'list');
 assert(nodes.get('view-content').innerHTML.includes('data-display="list" aria-pressed="true"'));
 assert(nodes.get('nav-forces').href.includes('display=map'));
 assert(nodes.get('nav-matter').href.includes('display=map'));
 app.url();assert(context.location.hash.includes('display=list'));app.route();assert.equal(app.state.display,'list');
}

// Filters highlight their entries; the Forces page draws only the algebra rings.
const anomalous=store.data.entries.filter(e=>e.propertySummary?.perturbative==='nonzero').map(e=>e.id);
context.location.hash='#full-algebras?display=map&anomalyFree=0';app.route();await store.prepare(app.state);app.render();
assert.equal(mounted.at(-1).mode,'forces');assert.equal(mounted.at(-1).semisimpleOnly,false);
assert.deepEqual([...mounted.at(-1).highlight].sort(),[...anomalous].sort());
assert.equal(nodes.get('page-title').textContent,'Forces');
// Clicking a semisimple arc on Forces and Matter stays on that page and display.
context.location.hash='#entries?display=map';app.route();app.render();
mounted.at(-1).navigate('#full-algebras?semisimple='+store.data.semisimpleAlgebras[0].id);
assert.equal(context.location.hash,'#theories?display=map&semisimple='+store.data.semisimpleAlgebras[0].id);
assert.equal(app.state.semisimple,store.data.semisimpleAlgebras[0].id);
mounted.at(-1).resetSelection();
// A spike selects its model on the map: page, display and filters stay, the URL
// records it, and nothing is fetched. List then opens that model; clicking the
// spike again clears the selection.
const pinned=store.data.entries[0];
const beforePin=requests.length;mounted.at(-1).navigate('#theory/'+pinned.id);
assert.equal(app.state.view,'catalogue');assert.equal(app.state.display,'map');assert.equal(app.state.pin,pinned.id);
assert.equal(context.location.hash,'#theories?display=map&pin='+pinned.id);assert.equal(requests.length,beforePin);
assert.equal(nodes.get('result-count').textContent,'1 theory');assert(!nodes.get('view-content').innerHTML.includes('id="reset-filters"'));
assert.deepEqual(Array.from(store.filtered(app.state),e=>e.id),[pinned.id]);
app.route();assert.equal(app.state.pin,pinned.id);app.render();assert.equal(mounted.at(-1).selected,pinned.id);
assert.deepEqual([...mounted.at(-1).highlight],[pinned.id]);
mounted.at(-1).navigate('#theory/'+pinned.id);assert.equal(app.state.pin,'');assert.equal(context.location.hash,'#theories?display=map');
assert.equal(nodes.get('result-count').textContent,store.data.entries.length+' theories');
mounted.at(-1).navigate('#theory/'+pinned.id);
app.state.display='list';app.state.open=pinned.id;app.url();app.route();await store.prepare(app.state);app.render();
assert.equal(app.state.pin,pinned.id);assert.equal(nodes.get('result-count').textContent,'1 theory');
assert.equal((nodes.get('model-entries').innerHTML.match(/class="model-entry model-disclosure\b/g)||[]).length,1);
assert.deepEqual(Array.from(store.filtered(app.state),e=>e.id),[pinned.id]);
app.state.display='map';app.state.open='';app.render();
app.state.q='singlet';app.state.fullAlgebra=pinned.fullAlgebraId;app.state.core=pinned.coreId;
mounted.at(-1).resetSelection();
assert.equal(app.state.pin,'');assert.equal(app.state.q,'');assert.equal(app.state.fullAlgebra,'');assert.equal(app.state.core,'');assert.equal(app.state.semisimple,'');
assert.equal(nodes.get('result-count').textContent,store.data.entries.length+' theories');
// Semisimple views stay semisimple: arcs and matter cells drill into the
// entries that share that semisimple part, never back to full algebras.
const sem0=store.data.semisimpleAlgebras[0].id,core0=store.data.cores[0].id;
context.location.hash='#catalogue?display=map';app.route();app.render();
assert.equal(mounted.at(-1).mode,'forces');assert.equal(mounted.at(-1).semisimpleOnly,true);
mounted.at(-1).navigate('#full-algebras?semisimple='+sem0);app.route();
assert.equal(app.state.browse,'algebras');assert.equal(app.state.semisimple,sem0);assert.equal(app.state.display,'map');
context.location.hash='#cores?display=map';app.route();app.render();
assert.equal(mounted.at(-1).mode,'matter');assert.equal(mounted.at(-1).semisimpleOnly,true);
mounted.at(-1).navigate('#cores?core='+core0);app.route();
assert.equal(app.state.browse,'cores');assert.equal(app.state.core,core0);assert.equal(app.state.display,'map');
await store.prepare(app.state);app.render();assert.deepEqual([...mounted.at(-1).highlight].sort(),[...store.data.cores[0].entryIds].sort());
assert.equal(mounted.at(-1).scope.core,core0);
// On Forces and Matter a matter cell selects every entry sharing that semisimple
// matter, across full algebras, rather than one full algebra.
const shared=store.data.cores.find(c=>new Set(c.entryIds.map(id=>store.byId.get(id).fullAlgebraId)).size>1);
context.location.hash='#entries?display=map';app.route();app.render();
mounted.at(-1).navigate('#core/'+shared.id);app.route();
assert.equal(app.state.core,shared.id);assert.equal(app.state.fullAlgebra,'');assert.equal(app.state.display,'map');
app.render();assert.deepEqual([...mounted.at(-1).highlight].sort(),[...shared.entryIds].sort());
// Problem and mechanism topics select entries in the map exactly as in the list,
// and their pickers stay in the Filters panel of the map display.
const topicKind=Object.keys(store.annotations.problems.linkCounts||{}).length?'problems':'mechanisms';
const topicLinks=store.annotations[topicKind].linkCounts||{};
const topic=Object.values(topicLinks).flatMap(terms=>Object.keys(terms))[0];
if(topic){
 const param=topicKind==='problems'?'problem':'mechanism';
 context.location.hash='#entries?display=map&'+param+'='+encodeURIComponent(topic);app.route();await store.prepare(app.state);app.render();
 const expected=store.data.entries.filter(e=>store.annotations[topicKind].links[e.id]?.[topic]).map(e=>e.id).sort();
 assert(expected.length>0);assert.deepEqual([...mounted.at(-1).highlight].sort(),[...expected]);
 assert(nodes.get('view-content').innerHTML.includes('connection-catalogue-filters'));
 // Drill-down keeps the topic selection.
 mounted.at(-1).navigate('#full-algebra/'+store.data.fullAlgebras[0].id);
 assert(new URLSearchParams(context.location.hash.split('?')[1]).get(param)===topic);
}
delete context.AtlasMap;

// Paper links fetch no bibliography records before disclosure.
const annotations=store.annotations.problems;
const [model,term]=Object.entries(annotations.linkCounts).flatMap(([id,terms])=>Object.entries(terms).filter(([,count])=>count>20).map(([term])=>[id,term]))[0];
const explorer=context.ProblemExplorer.create(store.data,annotations);
const beforeEvidence=requests.length;
assert(!explorer.evidence(model,term).includes('<blockquote>'));
assert(explorer.evidence(model,term).includes('data-lazy-evidence'));
assert.equal(requests.length,beforeEvidence);
const page=await store.loadEvidence('problems',model,term);
assert(page.rows.length<=20);assert(page.total>page.rows.length);
assert(explorer.evidence(model,term).includes('https://arxiv.org/abs/'));
assert(!explorer.evidence(model,term).includes('<blockquote>'));
for(const row of page.rows)assert.deepEqual(Object.keys(row),['paperId']);
assert(explorer.evidence(model,term).includes('data-evidence-page="2"'));
const next=await store.loadEvidence('problems',model,term,2);assert.equal(next.offset,page.rows.length);
assert.equal(store.annotations.problems.linkCounts[model][term],page.total);
const afterEvidence=requests.length;await store.loadEvidence('problems',model,term,2);assert.equal(requests.length,afterEvidence);

// Search is an indexed word-prefix intersection; bibliography loads by page.
await store.prepare({...landing,paperQuery:'2212.02487'});
assert.equal(store.paperResults.total,1);assert.equal(store.paperResults.rows[0].arxiv,'2212.02487v2');
await store.prepare({...landing,paperYear:'2020'});
const expected2020=full.papers.filter(p=>context.FieldCatalogue.arxivDate(p)?.year===2020).sort(context.FieldCatalogue.comparePapers);
assert.equal(store.paperResults.total,expected2020.length);
assert.deepEqual(Array.from(store.paperResults.rows,p=>p.id),expected2020.slice(0,20).map(p=>p.id));
await store.prepare({...landing,paperYear:'2020',paperPage:2});
assert.deepEqual(Array.from(store.paperResults.rows,p=>p.id),expected2020.slice(20,40).map(p=>p.id));
await store.prepare({...state,q:'su(5)'});
const found=context.FieldCatalogue.findEntries(store.data,{q:'su(5)'});
assert(found.length>0);assert(found.every(entry=>entry.algebraExpanded.includes('su(5)')));
const repeated=await store.search('su(2) su(2)','m');assert(repeated.length>0);assert(repeated.every(i=>store.data.entries[i].algebraExpanded.split(' ⊕ ').filter(factor=>factor==='su(2)').length>=2));

// A failed request is retryable; removed snapshot chunks require a reload.
const id=store.data.entries.at(-1).id,path=await store.recordPath('entries',id);
store.cache.delete(path);failure={name:path,status:503};await assert.rejects(store.record('entries',id),/retry/);
assert(await store.record('entries',id));
store.cache.delete(path);failure={name:path,status:404};await assert.rejects(store.record('entries',id),error=>error instanceof context.AtlasStore.SnapshotChangedError);
assert(await store.record('entries',id));

// The UI ignores old asynchronous search results after a newer query wins.
const fresh=await open(),directory=await fresh.json(fresh.manifest.search),slowPaths=new Set(await Promise.all(Array.from({length:directory.sup||0},(_,i)=>fresh.recordPath('search','sup\n'+i))));
delay=name=>slowPaths.has(name)?80:0;
const freshNodes=new Map(),freshDocument={getElementById(id){if(!freshNodes.has(id))freshNodes.set(id,{setAttribute(){}});return freshNodes.get(id);}};
context.ATLAS_PROBLEMS=fresh.annotations.problems;context.ATLAS_MECHANISMS=fresh.annotations.mechanisms;
const race=context.FieldCatalogue.create(fresh.data,freshDocument);race.state.display='list';race.state.browse='entries';race.state.q='supersymmetry';race.rows();
race.state.q='2212.02487';race.rows();
for(let i=0;i<100;i++){await new Promise(resolve=>setTimeout(resolve,10));if(!fresh.pending.size&&!fresh.queries.size)break;}
html=freshNodes.get('model-entries').innerHTML;assert(html.includes('Secluded atomic dark matter'));assert(!html.includes('Loading…'));
assert.equal(race.state.q,'2212.02487');
console.log(`Lazy catalogue: ${bootstrapBytes.toLocaleString()} bootstrap bytes; paged references/evidence, indexed search, retries, aliases and stale-request handling passed.`);

// Execute the actual bundled search code in a separate JavaScript thread.
const {Worker:ThreadWorker}=await import('node:worker_threads');
class BrowserWorker{
 constructor(url){
  const filename=new URL(new URL(url).pathname.slice(1),website).pathname;
  const program=`const {parentPort}=require('node:worker_threads'),fs=require('node:fs'),vm=require('node:vm');
   global.self=global;global.postMessage=data=>parentPort.postMessage(data);
   global.fetch=async url=>{const file=new URL(new URL(url).pathname.slice(1),${JSON.stringify(website.href)});parentPort.postMessage({resource:new URL(url).pathname});return fs.existsSync(file)?{ok:true,status:200,text:async()=>fs.readFileSync(file,'utf8')}:{ok:false,status:404};};
   vm.runInThisContext(fs.readFileSync(${JSON.stringify(filename)},'utf8'));
   parentPort.on('message',data=>global.onmessage({data}));`;
  this.requests=[];this.thread=new ThreadWorker(program,{eval:true});
  this.thread.on('message',data=>{if(data.resource)this.requests.push(data.resource);else this.onmessage?.({data});});
  this.thread.on('error',error=>this.onerror?.(error));
 }
 postMessage(data){this.thread.postMessage(data);}
 terminate(){return this.thread.terminate();}
}
context.Worker=BrowserWorker;
const threaded=await open();
try{
 const before=requests.length,rows=await threaded.search('2212.02487','p');
 assert.equal(rows.length,1);assert(threaded.worker.requests.length>0);
 assert.equal(requests.length,before,'Worker search downloaded indexes on the rendering thread');
 const selected=await threaded.search('su(5)','m');assert(selected.length>0);
 assert(selected.every(i=>threaded.data.entries[i].algebraExpanded.includes('su(5)')));
}finally{await threaded.worker?.terminate();}
context.Worker=class{constructor(){throw new Error('Workers unavailable');}};
const fallback=await open();assert.equal((await fallback.search('2212.02487','p')).length,1);assert.equal(fallback.useWorker,false);
delete context.Worker;
console.log('Actual search-worker execution and worker-unavailable fallback passed.');

// Disclosure and pagination controls invoke the lazy loader, not just its API.
class Element{
 constructor(){this.events=new Map();this.innerHTML='';}
 addEventListener(type,callback){if(!this.events.has(type))this.events.set(type,[]);this.events.get(type).push(callback);}
 setAttribute(){}
 setCustomValidity(message){this.validationMessage=message;}
 reportValidity(){this.reported=true;}
}
const controls=new Map(),controlDocument={documentElement:{dataset:{}},getElementById(id){if(!controls.has(id))controls.set(id,new Element());return controls.get(id);},querySelectorAll(){return [];}};
context.ATLAS_PROBLEMS=store.annotations.problems;context.ATLAS_MECHANISMS=store.annotations.mechanisms;context.location.hash='#problems';
const controlled=context.FieldCatalogue.create(store.data,controlDocument);controlled.start();
const holder={dataset:{evidenceKind:'problems',evidenceEntry:model,evidenceTerm:term},isConnected:true,innerHTML:'',outerHTML:''};
for(const listener of controls.get('view-content').events.get('toggle'))listener({target:{open:true,querySelectorAll(){return [holder];}}});
for(let i=0;i<100&&!holder.outerHTML.includes('https://arxiv.org/abs/');i++)await new Promise(resolve=>setTimeout(resolve,1));
assert(holder.outerHTML.includes('https://arxiv.org/abs/'));assert(!holder.outerHTML.includes('<blockquote>'));assert.equal(store.evidencePage('problems',model,term).page,1);
const nextButton={dataset:{evidencePage:'2'},closest(selector){return selector==='[data-evidence-page]'?this:selector==='[data-lazy-evidence]'?holder:null;}};
for(const listener of controls.get('view-content').events.get('click'))listener({target:nextButton,preventDefault(){}});
for(let i=0;i<100&&store.evidencePage('problems',model,term).page!==2;i++)await new Promise(resolve=>setTimeout(resolve,1));
assert.equal(store.evidencePage('problems',model,term).page,2);
// Even simultaneous disclosures cannot lose metadata to the general LRU.
store.papers.clear();assert(explorer.evidence(model,term).includes('https://arxiv.org/abs/'));
assert(!explorer.evidence(model,term).includes('Matched “'));
console.log('Disclosure events, evidence page controls and pinned page metadata passed.');

// Applying ranges, rejecting reversed bounds and resetting use the real controls.
context.location.hash='#entries';controlled.route();
const submitProperties=()=>{for(const listener of controls.get('view-content').events.get('submit'))listener({target:{id:'property-filter-form'},preventDefault(){}});};
controlDocument.getElementById('anomaly-free').value='1';
for(const [key,value] of Object.entries({totalMin:'34',totalMax:'56'}))controlDocument.getElementById(key).value=value;
submitProperties();
assert.equal(controlled.state.anomalyFree,'1');assert.equal(controlled.state.totalMin,'34');assert.equal(controlled.state.totalMax,'56');
assert(context.location.hash.includes('anomalyFree=1&totalMin=34&totalMax=56'));
controlDocument.getElementById('totalMax').value='12';submitProperties();
assert(controlDocument.getElementById('totalMax').reported);
assert.equal(controlled.state.totalMax,'56','Invalid range changed the active filter');
for(const listener of controls.get('view-content').events.get('input'))listener({target:{id:'totalMin'}});
assert.equal(controlDocument.getElementById('totalMax').validationMessage,'');
controlDocument.getElementById('totalMax').value='56';
controlDocument.getElementById('anomaly-free').value='0';submitProperties();
assert.equal(controlled.state.anomalyFree,'0');assert(context.location.hash.includes('anomalyFree=0'));
controlDocument.getElementById('anomaly-free').value='';submitProperties();
assert.equal(controlled.state.anomalyFree,'');assert(!context.location.hash.includes('anomalyFree='));
controlDocument.getElementById('anomaly-free').value='1';submitProperties();
assert(controls.get('view-content').innerHTML.includes('data-clear-filters>Clear filters'));
const resetProperties={closest(selector){return selector==='[data-clear-filters]'?this:null;}};
for(const listener of controls.get('view-content').events.get('click'))listener({target:resetProperties,preventDefault(){}});
assert.equal(controlled.state.totalMin,'');assert.equal(controlled.state.totalMax,'');assert.equal(controlled.state.anomalyFree,'');
assert(!context.location.hash.includes('totalMin'));
assert(controls.get('view-content').innerHTML.includes('data-clear-filters disabled>Clear filters'));
console.log('Property filter controls apply inclusive ranges, reject reversed bounds and reset.');

// Browsing does not keep every previously opened field table in memory.
const bounded=await context.AtlasStore.open(context.ATLAS_MANIFEST_URL,{base:'https://atlas.test/',fetch:fetcher,cacheBytes:4096});
const openedIds=bounded.data.entries.slice(0,90).map(entry=>entry.id);
await Promise.all(openedIds.map(id=>bounded.body(id)));
Object.assign(bounded.byId.get(openedIds[0]),{attribution:{status:'pending'},attribution_review:{decision:'corrected'},contributions:[{id:'cache-test'}]});
bounded.trimBodies(openedIds.slice(-20));
assert.equal(bounded.bodies.size,64);
assert(openedIds.slice(-20).every(id=>bounded.byId.get(id).regime));
assert(!bounded.byId.get(openedIds[0]).regime);
assert(!bounded.byId.get(openedIds[0]).properties);
assert(!bounded.byId.get(openedIds[0]).attribution);
assert(!bounded.byId.get(openedIds[0]).attribution_review);
assert(!bounded.byId.get(openedIds[0]).contributions);
assert.deepEqual(Array.from(bounded.filtered(propertyState),e=>e.id),Array.from(expectedProperties),'Evicting field tables changed property matches');
assert(bounded.bytes<=bounded.maxBytes||bounded.cache.size===1);
await bounded.body(openedIds[0]);assert(bounded.byId.get(openedIds[0]).regime);
const coreIds=bounded.data.cores.slice(0,90).map(core=>core.id);
await Promise.all(coreIds.map(id=>bounded.coreBody(id)));bounded.trimCoreBodies(coreIds.slice(-20));
assert.equal(bounded.coreBodies.size,64);
assert(coreIds.slice(-20).every(id=>bounded.coreById.get(id).regime));
assert(!bounded.coreById.get(coreIds[0]).regime);
await bounded.coreBody(coreIds[0]);assert(bounded.coreById.get(coreIds[0]).regime);
console.log('Bounded decoded-chunk and materialized-model caches reload evicted records correctly.');

// Assumptions belong to a paper reference and load with that model body.
const completionId=completionFixture.data.entries[0].id;
const completionManifest=JSON.parse(completionFixture.files['atlas-bootstrap.js'].split(' = ')[1].trim().replace(/;$/,''));
const completionStore=await context.AtlasStore.open(completionManifest,{base:'https://fixture.test/',fetch:async url=>{
 const text=completionFixture.files[new URL(url).pathname.slice(1)];
 return {ok:text!==undefined,status:text===undefined?404:200,text:async()=>text};
}}),completionEntry=completionStore.byId.get(completionId);
assert(!completionEntry.assumedParts);
await completionStore.prepare({...state,browse:'entries',core:completionEntry.coreId,open:completionId});
assert.equal(completionEntry.completion_assumed,true);
assert.deepEqual(JSON.parse(JSON.stringify(completionEntry.assumedParts['arxiv-2007-08733v5'])),completionFixture.data.entries[0].references[0].assumed_parts);
const completionNodes=new Map(),completionDocument={getElementById(id){if(!completionNodes.has(id))completionNodes.set(id,{setAttribute(){}});return completionNodes.get(id);}};
context.ATLAS_PROBLEMS=completionStore.annotations.problems;context.ATLAS_MECHANISMS=completionStore.annotations.mechanisms;
const completionApp=context.FieldCatalogue.create(completionStore.data,completionDocument);
Object.assign(completionApp.state,{...state,browse:'entries',core:completionEntry.coreId,open:completionId});completionApp.render();
const completionHTML=completionNodes.get('model-entries').innerHTML;
assert(completionHTML.includes('<summary>Atlas-supplied parts</summary>'));
assert(completionHTML.includes('class="assumed-part"'));
assert(completionEntry.completionRegime.rows.length>0);
console.log('Paper-specific assumptions load on demand and appear under the matching reference.');
