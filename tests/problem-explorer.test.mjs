import assert from 'node:assert/strict';
import fs from 'node:fs';
import vm from 'node:vm';
const website=new URL('../website/',import.meta.url);
const context={URLSearchParams,location:{hash:'#problems'},history:{replaceState(_s,_t,h){context.location.hash=h;}}};
context.window=context;
for(const file of ['problem-data.js','problem-explorer.js','field-matrix.js','field-catalogue.js'])vm.runInNewContext(fs.readFileSync(new URL(file,website),'utf8'),context);
const data=JSON.parse(fs.readFileSync(new URL('field-catalogue.json',website)));
const annotations=context.ATLAS_PROBLEMS,explorer=context.ProblemExplorer.create(data,annotations);
// Preserve baseline evidence for entry/paper pairs that remain in the catalogue.
// Withdrawn or corrected inventories do not inherit an obsolete assessment.
const baseline=JSON.parse(fs.readFileSync(new URL('../atlas/literature_baseline.json',website))).problems;
let retainedBaseline=0;
for(const [entry,terms] of Object.entries(baseline.links))for(const [term,rows] of Object.entries(terms)){
 const current=data.entries.find(e=>e.id===entry||e.aliases?.some(a=>a.id===entry));
 for(const row of rows)if(current?.paperIds.includes(row.paperId)){
  assert(annotations.links[current.id]?.[term]?.some(actual=>JSON.stringify(actual)===JSON.stringify(row)));retainedBaseline++;
 }
}
assert(retainedBaseline>0);
const darkMatterPaperCount=new Set(Object.values(annotations.links).flatMap(terms=>(terms.dark_matter||[]).map(row=>row.paperId))).size;
const darkMatterPaperLabel=darkMatterPaperCount.toLocaleString('en')+' supporting papers';
assert(!annotations.links['sm-chromomagnetic-eft']);
assert(!annotations.assessed.includes('sm-chromomagnetic-eft'));
for(const id of Object.keys(annotations.links))assert(data.entries.some(e=>e.id===id));
assert.equal(annotations.problems.length,13);
assert(!annotations.categories.some(c=>c.id==='established_theory_dynamics'));
assert.equal((explorer.overview('established_theory_dynamics').match(/class="problem-card"/g)||[]).length,13);
const overview=explorer.overview();
assert.equal((overview.match(/class="problem-card"/g)||[]).length,13);
assert(overview.includes('Neutrino masses')&&overview.includes('Dark matter'));
for(const removed of ['Experimental','Search problems','problem-categories','problem-stats','16 problem definitions'])assert(!overview.includes(removed));
assert(overview.includes('About Problems'));
assert(overview.includes('href="#conventions/problems"'));
assert(!overview.includes('Problems layer'));
assert(!overview.includes('To construct this layer'));
// Problem lists retain the mathematical catalogue order, including across algebras.
const linkedOrder=Array.from(explorer.problem('dark_matter','',2000).matchAll(/<h3><a href="#entry\/([^?]+)\?panel=problems/g),m=>decodeURIComponent(m[1]));
assert.deepEqual(linkedOrder,data.entries.filter(e=>annotations.links[e.id]?.dark_matter).map(e=>e.id));
assert.equal(explorer.count('mssm-matter'),13);
const unassessed=data.entries.find(e=>!explorer.assessed(e.id));
const zero=data.entries.find(e=>explorer.assessed(e.id)&&!explorer.count(e.id));
assert(explorer.entry(unassessed.id).includes('It is unassessed'));
assert(explorer.entry(zero.id).includes('No “addresses” associations'));
assert(explorer.problem('qcd_mass_gap').includes('Problem not found'));
assert(!explorer.entry('mssm-matter').includes('>Confinement</span>'));
assert(explorer.problem('dark_matter','nuMSM').includes(darkMatterPaperLabel));
assert(!explorer.problem('dark_matter','nuMSM').includes('<h3><a href="#entry/mssm-matter'));
assert(explorer.entry('numsm').includes('Quote not found'));
assert(!explorer.entry('numsm').includes('Evidence review needed'));
for(const model of Object.values(annotations.links))for(const rows of Object.values(model))for(const row of rows){
 assert(Array.isArray(row.reviewReasons));
 assert.equal(row.needsReview,row.reviewReasons.length>0);
}
// Show every recorded failure, without treating missing check details as a pass.
const withFlags=reasons=>context.ProblemExplorer.create(data,{...annotations,links:{numsm:{dark_matter:[{
 paperId:data.papers[0].id,rationale:'Example',evidence:[],needsReview:true,reviewReasons:reasons
}]}}}).entry('numsm');
const flags=withFlags(['quote_found','quote_near_locator','quote_within_35_words','locator_has_valid_line','limited_text_coverage']);
for(const label of ['Quote not found','Quote not near cited lines','Quote exceeds 35 words','Missing or invalid line reference','Limited text coverage'])assert(flags.includes(label));
assert(!flags.includes('Automated checks passed'));
assert(withFlags([]).includes('Source checks incomplete'));
// Source text is escaped even inside quotations and rationales.
const unsafe=context.ProblemExplorer.create(data,{...annotations,links:{numsm:{dark_matter:[{paperId:data.papers[0].id,rationale:'<script>x</script>',needsReview:true,evidence:[{quote:'<img onerror="x">',locator:'<bad>'}]}]}}});
assert(unsafe.entry('numsm').includes('&lt;script&gt;'));
assert(!unsafe.entry('numsm').includes('<img'));
const nodes=new Map(),document={getElementById(id){if(!nodes.has(id))nodes.set(id,{});return nodes.get(id);}};
const app=context.FieldCatalogue.create(data,document);
context.location.hash='#problems?about=layer';app.route();app.render();
assert.equal(app.state.view,'conventions');assert.equal(app.state.conventionsSection,'problems');
assert.equal(nodes.get('problems-guide').open,true);
assert.equal(nodes.get('page-title').textContent,'Conventions');
context.location.hash='#atlas';app.route();app.render();
const paragraphs=Array.from(nodes.get('view-content').innerHTML.matchAll(/<p>(.*?)<\/p>/g),m=>m[1]);
const construction=paragraphs.find(p=>p.includes('href="#conventions/problems"'));
assert(construction);
assert(construction.includes('href="#conventions/mechanisms"'));
assert(!construction.includes('href="#problems?about=layer"'));
for(const [view,title] of [['sources','Papers'],['conventions','Conventions'],['notation','Conventions'],['properties','Conventions']]){
 context.location.hash='#'+view;app.route();app.render();
 assert.equal(nodes.get('page-title').textContent,title);
}
context.location.hash='#problems/dark_matter?search=nuMSM';app.route();app.render();
assert.equal(app.state.view,'catalogue');assert.equal(app.state.browse,'entries');assert.equal(app.state.q,'nuMSM');
assert(context.location.hash.includes('problem=dark_matter'));
context.location.hash='#entry/numsm?panel=problems';app.route();app.render();
assert.equal(app.state.panel,'problems');
assert(nodes.get('model-entries').innerHTML.includes('Problem associations'));
app.url();assert(context.location.hash.includes('panel=problems'));
context.location.hash='#entry/numsm';app.route();app.render();
assert.equal(app.state.panel,'overview');
assert(nodes.get('model-entries').innerHTML.includes('representation-matrix'));
assert(!nodes.get('model-entries').innerHTML.includes('Papers in chronological order'));
console.log('Problem categories, source evidence, coverage states and entry routes passed.');
