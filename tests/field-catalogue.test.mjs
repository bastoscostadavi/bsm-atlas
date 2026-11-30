import assert from 'node:assert/strict';
import fs from 'node:fs';
import vm from 'node:vm';
import {completionFixture} from './completion-fixture.mjs';
const website=new URL('../website/',import.meta.url);
const context={URLSearchParams,location:{hash:'#catalogue'},history:{replaceState(_s,_t,hash){context.location.hash=hash;}}};
for(const file of ['representation-diagrams.js','field-matrix.js','field-catalogue.js'])vm.runInNewContext(fs.readFileSync(new URL(file,website),'utf8'),context);
const {findEntries,findPapers,esc,create,dynkinTuple,representationMarkup,arxivDate,comparePapers}=context.FieldCatalogue;
const data=JSON.parse(fs.readFileSync(new URL('field-catalogue.json',website)));
const navigation=fs.readFileSync(new URL('index.html',website),'utf8').match(/<nav[\s\S]*?<\/nav>/)[0];
assert(navigation.indexOf('href="#entries"')<navigation.indexOf('href="#problems"'));
assert(navigation.indexOf('href="#sources"')<navigation.indexOf('href="#authors"'));
assert(navigation.indexOf('href="#authors"')<navigation.indexOf('href="#conventions"'));
assert(!navigation.includes('href="#properties"'));
assert(!navigation.includes('href="#notation"'));
const referenceCount=id=>data.entries.find(e=>e.id===id).references.length;
assert.equal(findEntries(data).length,data.entries.length);
assert(findEntries(data,{paper:'P15'}).length>=3);
assert.equal(findEntries(data,{paper:'R01'}).length,0);
// Property ranges use inclusive exact integers; missing counts never match.
const propertyEntries=[
 {id:'lower',propertySummary:{perturbative:'cancels',total:60,physical:34}},
 {id:'upper',propertySummary:{perturbative:'cancels',total:80,physical:56}},
 {id:'outside',propertySummary:{perturbative:'cancels',total:90,physical:57}},
 {id:'anomalous',propertySummary:{perturbative:'nonzero',total:70,physical:40}},
 {id:'missing',propertySummary:{perturbative:'cancels',total:65}},
 {id:'conditional',propertySummary:{perturbative:'conditions_not_resolved'}},
 {id:'large',propertySummary:{perturbative:'cancels',physical:'9007199254740993'}}];
const propertyIds=filters=>Array.from(findEntries({entries:propertyEntries},filters),e=>e.id);
assert.deepEqual(propertyIds({physicalMin:'34',physicalMax:'56'}),['lower','upper','anomalous']);
assert.deepEqual(propertyIds({anomalyFree:'1',physicalMin:'34',physicalMax:'56'}),['lower','upper']);
assert.deepEqual(propertyIds({totalMin:'65',totalMax:'80',physicalMax:'56'}),['upper','anomalous']);
assert.deepEqual(propertyIds({physicalMin:'56',physicalMax:'56'}),['upper']);
assert.deepEqual(propertyIds({physicalMin:'56',physicalMax:'34'}),[]);
assert.deepEqual(propertyIds({physicalMin:'9007199254740993',physicalMax:'9007199254740993'}),['large']);
assert(!context.FieldCatalogue.matchesProperties({properties:{parameters:{physical:{status:'not_computed',value:40}}}},{physicalMin:'34'}));
assert(context.FieldCatalogue.matchesProperties({properties:{anomalies:{perturbative:{status:'cancels'}},parameters:{physical:{status:'certified',value:40}}}},{anomalyFree:'1',physicalMin:'34',physicalMax:'56'}));
assert(findEntries(data,{q:'singlet'}).length>0);
assert(findEntries(data,{q:'vector-like'}).length>0);
assert.equal(esc('<img onerror="x">'),'&lt;img onerror=&quot;x&quot;&gt;');
// Literature priority and atlas contribution history remain distinct, escaped
// and explicit when a historical addition date is unknown.
const unknownAttribution=context.FieldCatalogue.attributionPanel({});
assert(unknownAttribution.includes('Original proposers and proposal date not yet established.'));
const fallbackMarkup=context.FieldCatalogue.attributionPanel({
 associated_paper_credit:{authors:['<Oldest Author>'],date:'2000-11',title:'<Oldest linked paper>',url:'https://arxiv.org/abs/hep-ph/0011335v3'},
 attribution:{status:'needs_investigation'},attribution_review:{decision:'rejected',sources:[],evidence:[],proposals:[],notes:'Inventory mismatch'}});
assert(fallbackMarkup.includes('class="attribution-status">Earliest associated paper</p>'));
assert(fallbackMarkup.includes('&lt;Oldest Author&gt;'));
assert(fallbackMarkup.includes('Paper authorship only; original proposal unconfirmed.'));
assert(fallbackMarkup.includes('Inventory mismatch'));
assert(!fallbackMarkup.includes('Original proposers and proposal date not yet established.'));
assert(!unknownAttribution.includes('Historical addition date and contributor are not recorded.'));
assert(!unknownAttribution.includes('<details'));
const attributionMarkup=context.FieldCatalogue.attributionPanel({attribution:{status:'researched',
 original_proposal:{authors:['<Author>','Second Author'],title:'Original paper',date:'1973',url:'javascript:alert(1)',evidence:[{url:'https://example.org/paper',locator:'Introduction',quote:'<quoted text>'}]},
 earliest_linked_papers:[{authors:'Later author',date:'2000-01',arxiv:'0001.00001v1',title:'Linked paper'}]},
 contributions:[{action:'added',at:'2026-11-27T12:00:00Z',actor:{kind:'ai',name:'Atlas assistant',provider:'openai',model:'example-model'},note:'<note>'}]});
assert(attributionMarkup.includes('&lt;Author&gt;'));
assert(attributionMarkup.includes('&lt;Author&gt;, Second Author'));
assert(attributionMarkup.includes('datetime="1973"'));
assert(!attributionMarkup.includes('Earliest linked literature'));
assert(!attributionMarkup.includes('Later author'));
assert(attributionMarkup.includes('AI: openai / example-model'));
assert(attributionMarkup.includes('&lt;quoted text&gt;'));
assert(!attributionMarkup.includes('href="javascript:'));
assert(!attributionMarkup.includes('<note>'));
assert(attributionMarkup.startsWith('<section class="entry-detail entry-attribution"'));
assert(attributionMarkup.includes('<h2>Attribution</h2>'));
assert(attributionMarkup.includes('<details class="attribution-sources"><summary>Evidence</summary>'));
assert(attributionMarkup.includes('<summary>Atlas history</summary>'));
const attributionSummary=attributionMarkup.split('<details')[0];
assert(attributionSummary.includes('&lt;Author&gt;, Second Author'));
assert(attributionSummary.includes('Original paper'));
assert(!attributionMarkup.includes('review pending'));
for(const hidden of ['&lt;quoted text&gt;','Later author','example-model','Atlas history'])assert(!attributionSummary.includes(hidden));
const reviewedAttribution=context.FieldCatalogue.attributionPanel({
 attribution:{status:'researched',notes:'First-pass note',original_proposal:{authors:['Earlier candidate'],title:'Earlier candidate paper',date:'2000',url:'https://example.org/earlier',evidence:[]}},
 attribution_review:{decision:'corrected',model:'review-model',reviewed_at:'2026-11-28',proposals:[{authors:['Reviewed proposer'],title:'Reviewed paper',date:'1999',url:'https://example.org/reviewed',evidence:[]}],sources:[],evidence:[]}});
assert(reviewedAttribution.includes('Reviewed proposer'));
assert(!reviewedAttribution.includes('Earlier candidate paper'));
assert(reviewedAttribution.includes('First-pass note'));
assert(!reviewedAttribution.includes('<pre>'));
const unresolvedMarkup=context.FieldCatalogue.attributionPanel({attribution:{status:'unresolved',original_proposal:null,
 evidence:[{url:'https://example.org/paper',locator:'Section 2',quote:'This source has an incomplete history.'}]}});
assert(unresolvedMarkup.includes('unresolved after investigation'));
assert(unresolvedMarkup.includes('<summary>Evidence</summary>'));
assert(unresolvedMarkup.includes('This source has an incomplete history.'));
const documentedMarkup=context.FieldCatalogue.attributionPanel({attribution:{status:'researched',original_proposal:{
 claim:'documented_proposal',authors:['Proposing Author'],title:'New model',date:'2001',url:'https://example.org/model',evidence:[]}}});
assert(documentedMarkup.includes('class="attribution-status">Documented proposal'));
assert(documentedMarkup.includes('Original priority unconfirmed.'));
assert(!documentedMarkup.includes('<h3>Original proposal</h3>'));
const flaggedMarkup=context.FieldCatalogue.attributionPanel({attribution:{protocol:'oldest-paper-priority-1',status:'needs_investigation',
 original_proposal:{authors:['Wrong credit'],title:'Stale proposal',date:'2000'},
 priority_check:{decision:'cites_earlier',earlier_proposals:[{citation:'[12]',authors:'Earlier Author',title:'Earlier work',date:'1970',url:'',locator:'Introduction, citation [12]',quote:'This model was proposed earlier.'}]}}});
assert(flaggedMarkup.includes('Earlier proposal cited — needs investigation'));
assert(flaggedMarkup.includes('Introduction, citation [12]'));
assert(flaggedMarkup.includes('This model was proposed earlier.'));
assert(!flaggedMarkup.includes('Wrong credit'));
const oldestProposalMarkup=context.FieldCatalogue.attributionPanel({attribution:{protocol:'oldest-paper-priority-1',status:'researched',
 priority_check:{decision:'self_proposed',earlier_proposals:[]},original_proposal:{authors:['Paper Author'],title:'Oldest paper',date:'2000-11',url:'https://example.org/paper',evidence:[]}}});
assert(oldestProposalMarkup.includes('class="attribution-status">Proposed in this paper</p>'));
assert(oldestProposalMarkup.includes('datetime="2000-11">Nov 2000</time>'));
assert(oldestProposalMarkup.includes('Paper Author'));
const v2Record={protocol:'oldest-paper-priority-2',status:'researched',priority_check:{decision:'self_proposed'},
 original_proposal:{authors:['V2 Author'],title:'Oldest paper',date:'2000-11',url:'https://example.org/paper',evidence:[]}};
assert(context.FieldCatalogue.attributionPanel({attribution:v2Record}).includes('class="attribution-status">Proposed in this paper'));
v2Record.status='needs_investigation';v2Record.priority_check.decision='cites_earlier';
const v2FlaggedMarkup=context.FieldCatalogue.attributionPanel({attribution:v2Record});
assert(v2FlaggedMarkup.includes('Earlier proposal cited — needs investigation'));
assert(!v2FlaggedMarkup.includes('V2 Author'));
// The credited paper appears once. Quoted evidence and AI interpretation have
// separate closed disclosures, with no perpetual independent-review warning.
const tidyRecord={status:'researched',protocol:'oldest-paper-priority-2',priority_check:{decision:'self_proposed'},
 original_proposal:{authors:['Paper Author'],title:'One credited paper',date:'1993-08',url:'https://arxiv.org/abs/hep-ph/9308234v2',
 evidence:[{url:'https://arxiv.org/abs/hep-ph/9308234v2',locator:'main.tex:L133-L136',quote:'We add a real singlet.'}]},
 earliest_linked_papers:[{authors:'Paper Author',title:'One credited paper',arxiv:'hep-ph/9308234v2',date:'1993-08'}],
 notes:'The paper explicitly introduces this model.',investigator:{model:'gpt-6-luna'},investigated_at:'2026-11-27T19:10:23.935918+00:00'};
const tidyMarkup=context.FieldCatalogue.attributionPanel({attribution:tidyRecord});
assert.equal((tidyMarkup.match(/One credited paper/g)||[]).length,1);
assert(tidyMarkup.includes('<summary>Evidence</summary>'));
assert(tidyMarkup.includes('<summary>Model assessment</summary>'));
assert(tidyMarkup.includes('AI-generated assessment · gpt-6-luna'));
assert(tidyMarkup.includes('27 Nov 2026</time>'));
for(const hidden of ['We add a real singlet.','The paper explicitly','gpt-6-luna'])assert(!tidyMarkup.split('<details')[0].includes(hidden));
assert(!tidyMarkup.includes('<details open'));
assert(!tidyMarkup.includes('Independent review pending'));
assert(!tidyMarkup.includes('Earliest linked literature'));
const duplicateEvidence=context.FieldCatalogue.attributionPanel({attribution:{status:'researched',
 original_proposal:{...tidyRecord.original_proposal,evidence:[...tidyRecord.original_proposal.evidence,...tidyRecord.original_proposal.evidence]}}});
assert.equal((duplicateEvidence.match(/We add a real singlet\./g)||[]).length,1);
const inheritedNotes=context.FieldCatalogue.attributionPanel({attribution:tidyRecord,
 attribution_review:{decision:'needs_evidence',model:'gpt-6.1-terra',reviewed_at:'2026-11-28',notes:'',proposals:[]}});
assert(inheritedNotes.includes('AI-generated assessment · gpt-6-luna'));
assert(!inheritedNotes.includes('AI-generated assessment · gpt-6.1-terra'));
const zonedHistory=context.FieldCatalogue.attributionPanel({contributions:[
 {id:'later',action:'added',at:'2026-11-27T10:00:00-03:00',actor:{kind:'human',name:'Later contributor'}},
 {id:'earlier',action:'proposed',at:'2026-11-27T11:00:00Z',actor:{kind:'human',name:'Earlier contributor'}}]});
assert(zonedHistory.indexOf('Earlier contributor')<zonedHistory.indexOf('Later contributor'));
// Gauge-factor equations preserve computed coefficients, combine repeated
// factors into powers, and include the identically zero single-generator terms.
const equationEntry={specification:{gauge_factors:[{id:'weak',family:'A',rank:1},{id:'x',family:'U1',rank:1},{id:'y',family:'U1',rank:1}]},
 regime:{factors:[{key:'weak',label:'su(2)'},{key:'x',label:'u(1)'},{key:'y',label:'u(1)'}]},
 properties:{anomalies:{perturbative:{checks:[
  {kind:'nonabelian_cubic',factors:['weak'],coefficient:'0'},
  {kind:'nonabelian_squared_u1',factors:['weak','x'],coefficient:'1'},
  {kind:'nonabelian_squared_u1',factors:['weak','y'],coefficient:'2'},
  {kind:'abelian_cubic',factors:['x','x','x'],coefficient:'2'},
  {kind:'abelian_cubic',factors:['x','x','y'],coefficient:'4'},
  {kind:'abelian_cubic',factors:['x','y','y'],coefficient:'8'},
  {kind:'abelian_cubic',factors:['y','y','y'],coefficient:'16'},
  {kind:'gravitational_u1',factors:['x'],coefficient:'2'},
  {kind:'gravitational_u1',factors:['y'],coefficient:'4'}]}}}};
const equationMarkup=context.FieldCatalogue.anomalyEquations(equationEntry);
const equationText=x=>x.replace(/<sup>(.*?)<\/sup>/g,'^$1').replace(/<sub>(.*?)<\/sub>/g,'_$1').replace(/<[^>]+>/g,'');
const equations=new Map(Array.from(equationMarkup.matchAll(/<span class="math">(.*?)<\/span><span>=<\/span><span class="anomaly-coefficient">(.*?)<\/span>/g),m=>[equationText(m[1]),m[2]]));
assert.equal(equations.get('su(2)^2 × u(1)_1'),'1');
assert.equal(equations.get('su(2)^2 × u(1)_2'),'2');
assert.equal(equations.get('su(2) × u(1)_1^2'),'0');
assert.equal(equations.get('su(2) × u(1)_1 × u(1)_2'),'0');
assert.equal(equations.get('u(1)_1^2 × u(1)_2'),'4');
assert.equal(equations.get('grav^2 × u(1)_2'),'4');
assert.equal(equations.size,12);
assert.equal(context.FieldCatalogue.anomalyEquations({properties:{anomalies:{perturbative:{checks:[]}}}}),'');
// A verified SM baseline bundles its gauge columns even when the source uses
// arbitrary factor IDs and a different column order.
const renamedSM={baseline:'R_SM',factors:[{id:'u1',key:'y',role:'y'},{id:'A1',key:'w',role:'w'},{id:'A2',key:'c',role:'c'}]};
assert.equal(context.FieldMatrix.gaugeColumns(renamedSM)[0].label,'g_SM');
assert.deepEqual(Array.from(context.FieldMatrix.gaugeColumns(renamedSM)[0].positions),[2,1,0]);
assert.equal(context.FieldMatrix.gaugeColumns({...renamedSM,baseline:undefined}).length,3);
assert.equal(arxivDate({arxiv:'hep-ph/9212278v1'}).value,'1992-12');
assert.equal(arxivDate({arxiv:'hep-ph/0011335v3'}).value,'2000-11');
assert.equal(arxivDate({arxiv:'0704.0001v9'}).value,'2007-04');
assert.equal(arxivDate({arxiv:'1905.13729v1'}).label,'May 2019');
assert.equal(arxivDate({arxiv:'1905.13729v10'}).value,'2019-05');
assert.equal(arxivDate({arxiv:'1913.13729v1'}),null);
const dates=[{arxiv:'1501.00010v1',title:'c'},{arxiv:'hep-ph/9912345v2',title:'a'},{arxiv:'1501.00002v8',title:'b'}];
assert.deepEqual(Array.from([...dates].sort(comparePapers),p=>p.title),['a','b','c']);
assert.equal(comparePapers({arxiv:'0910.1785v5',title:'same'},{arxiv:'0910.1785v1',title:'same'}),0);
const bibliography=[
 {arxiv:'hep-ph/9212278v1',title:'Legacy model',authors:'René Example'},
 {arxiv:'2001.00001v2',title:'Modern gauge theory',authors:'Other Author'},
 {arxiv:'2002.00002v1',title:'Modern matter',authors:'René Example'}];
assert.equal(findPapers(bibliography).length,0);
assert.equal(findPapers(bibliography,{q:'  '}).length,0);
assert.equal(findPapers(bibliography,{q:'GAUGE THEORY'})[0],bibliography[1]);
assert.equal(findPapers(bibliography,{q:'rene'}).length,2);
assert.equal(findPapers(bibliography,{q:'modern author'})[0],bibliography[1]);
assert.equal(findPapers(bibliography,{q:'arXiv:hep-ph/9212278'})[0],bibliography[0]);
assert.equal(findPapers(bibliography,{q:'https://arxiv.org/abs/2001.00001v2'})[0],bibliography[1]);
assert.equal(findPapers(bibliography,{year:'1992'})[0],bibliography[0]);
assert.equal(findPapers(bibliography,{year:'2020'}).length,2);
assert.equal(findPapers(bibliography,{q:'rene',year:'2020'})[0],bibliography[2]);
assert.equal(findPapers(bibliography,{q:'gauge',year:'1992'}).length,0);
const nodes=new Map(),document={getElementById(id){if(!nodes.has(id))nodes.set(id,{setAttribute(name,value){this[name]=value;}});return nodes.get(id);}};
const app=create(data,document),content=()=>nodes.get('view-content').innerHTML,results=()=>nodes.get('model-entries').innerHTML;
context.location.hash='#entries?anomalyFree=1&totalMin=0&physicalMin=34&physicalMax=56';app.route();app.render();
assert.equal(app.state.physicalMin,'34');assert.equal(app.state.physicalMax,'56');assert.equal(app.state.totalMin,'0');
assert(content().includes('id="anomaly-free" checked'));
assert(content().includes('id="physicalMin" placeholder="Min" value="34"'));
assert(content().includes('Filters · 3'));
assert(content().includes('>Authors · CSV</strong>'));
assert(content().includes('href="downloads/authors.csv" download'));
assert(content().includes('>Entry authors · CSV</strong>'));
assert(content().includes('href="downloads/entry-authors.csv" download'));
app.url();assert(context.location.hash.includes('physicalMin=34&physicalMax=56'));
assert(nodes.get('nav-forces').href.includes('physicalMin=34'));
context.location.hash='#entries';app.route();
assert.equal(app.state.physicalMin,'');assert.equal(app.state.anomalyFree,'');
const viewTitles={
 algebras:'Forces',
 'full-algebras':'Forces',
 cores:'Forces and Matter',
 entries:'Forces and Matter'};
const viewSubtitles={
 algebras:'The semisimple part of the gauge algebra, with u(1) factors and matter representations omitted.',
 'full-algebras':'Gauge algebras, with matter representations omitted.',
 cores:'The semisimple part of the gauge algebra and its matter representations, with u(1) factors omitted.',
 entries:'Gauge algebras and matter representations'};
for(const [browse,count] of [['algebras',data.semisimpleAlgebras.length],['full-algebras',data.fullAlgebras.length],['cores',data.cores.length],['entries',data.entries.length]]){
 app.state.browse=browse;app.render();
 assert.equal(nodes.get('page-title').textContent,viewTitles[browse]);
 assert(content().includes('<p class="section-note">'+viewSubtitles[browse]+'</p>'));
 assert.equal((content().match(/class="section-note"/g)||[]).length,1);
 assert(nodes.get('result-count').textContent.startsWith(String(count)+' '));
 const gauge=['algebras','full-algebras'].includes(browse);
 assert.equal(nodes.get('nav-forces')['aria-current'],gauge?'page':'false');
 assert.equal(nodes.get('nav-matter')['aria-current'],gauge?'false':'page');
 assert.equal(content().includes('id="semisimple-only" type="checkbox" checked'),browse==='algebras'||browse==='cores');
 assert(!content().includes('catalogue-back'));
 if(browse==='cores'){
  assert(results().includes('class="representation-matrix'));
  assert(results().includes('<th>Multiplicity</th>'));
 }
 if(browse==='entries'){
  assert(results().includes('data-entry-toggle='));
  assert(!results().includes('class="representation-matrix'));
  assert(!results().includes('class="entry-actions"'));
  assert(!results().includes('entry-attribution'));
 }
 if(browse==='cores'){
  assert(!results().includes('u(1)'));
  assert(!results().includes('class="core-members"'));
  assert(results().includes('core-matrix'));
 }
}
// New spectra need not contain the SM; a pure su(2) algebra is valid.
assert(data.semisimpleAlgebras.every(a=>data.entries.some(e=>e.semisimpleId===a.id)));
assert(data.semisimpleAlgebras.some(a=>a.algebra==='su(5)'));
// Algebra cards preserve the generated mathematical order.
const orderingAlgebras=['su(3) ⊕ su(2)','su(5)','so(10)'].map(label=>data.semisimpleAlgebras.find(a=>a.algebra===label));
const orderingEntries=orderingAlgebras.map((a,i)=>({...data.entries.find(e=>e.semisimpleId===a.id),name:i===1?'Ordering middle':'Ordering visible'}));
const orderingApp=create({...data,entries:orderingEntries,semisimpleAlgebras:orderingAlgebras},document);
const algebraCardIds=()=>Array.from(results().matchAll(/href="#algebra\/([^"?]+)/g),m=>m[1]);
orderingApp.state.browse='algebras';orderingApp.render();
for(const id of ['algebra-filter','paper-filter','abelian-rank-filter'])assert(!content().includes('id="'+id+'"'));
assert.deepEqual(algebraCardIds(),orderingAlgebras.map(a=>a.id));
orderingApp.state.q='Ordering visible';orderingApp.render();
assert.deepEqual(algebraCardIds(),[orderingAlgebras[0].id,orderingAlgebras[2].id]);
// Matter cards preserve generated representation order, including filtered
// results; model names, identities and core hashes are not sorting criteria.
const matterOrderingIds=['real-singlet-z2','complex-singlet-portal','two-higgs-doublets'];
const matterOrderingEntries=matterOrderingIds.map((id,i)=>({...data.entries.find(e=>e.id===id),name:(i===0?'Z ':i===1?'M ':'A ')+(i===1?'Matter ordering middle':'Matter ordering visible')}));
const matterOrderingCores=matterOrderingEntries.map(e=>({...data.cores.find(c=>c.id===e.coreId),entryIds:[e.id]}));
const matterOrderingApp=create({...data,entries:matterOrderingEntries,cores:matterOrderingCores},document);
const matterEntryIds=()=>Array.from(results().matchAll(/<article class="model-entry model-disclosure[^"]*" id="model-([^"]+)"/g),m=>m[1]);
const matterCoreIds=()=>Array.from(results().matchAll(/class="core-title" href="#core\/([^"?]+)/g),m=>m[1]);
for(const browse of ['entries','cores']){
 matterOrderingApp.state.browse=browse;matterOrderingApp.state.q='';matterOrderingApp.render();
 const renderedIds=browse==='entries'?matterEntryIds:matterCoreIds;
 const expectedIds=browse==='entries'?matterOrderingIds:matterOrderingCores.map(c=>c.id);
 assert.deepEqual(renderedIds(),expectedIds);
 matterOrderingApp.state.q='Matter ordering visible';matterOrderingApp.render();
 assert.deepEqual(renderedIds(),[expectedIds[0],expectedIds[2]]);
}
app.state.q='two-higgs-doublets';app.state.browse='entries';app.state.open='two-higgs-doublets';app.render();
assert(results().includes('aria-expanded="true" aria-controls="content-two-higgs-doublets"'));
assert(results().includes('class="entry-algebra"'));
assert(!results().includes('class="reference-list"'));
assert(results().includes('(1, 2; 3)'));
assert(results().includes('<th>Multiplicity</th>'));
assert(results().includes('data-dynkin-family="A"'));
for(const mode of ['dynkin','young','compare']){
 app.state.mode=mode;app.render();
 assert(results().includes(mode==='young'?'data-young-rows="[1]"':'([0,0], [1]; 3)'));
}
app.state.mode='dimensions';app.state.q='vlq-t-singlet';app.state.open='vlq-t-singlet';app.state.panel='references';app.render();
assert(results().includes('rep-conjugate'));
assert(results().includes('aria-label="conjugate 3"'));
assert(results().includes('<h2>References</h2>'));
assert(results().includes('data-properties="vlq-t-singlet"'));
const beforeProperties=structuredClone(app.state),beforePropertiesHash=context.location.hash;
app.state.panel='properties';app.render();
assert(results().includes('<dt>Perturbative anomalies</dt>'));
assert(results().includes('Physical parameters'));
for(const [reason,label] of [
 ['Character multiplication exceeds the exact operation budget.','Character-operation limit reached'],
 ['Exact symbolic orbit elimination exceeded its time budget.','Symbolic time limit reached'],
 ['The recorded spectrum has a nonzero perturbative anomaly.','Not assigned: perturbative anomaly'],
 ['Only four-dimensional scalars and left-handed Weyl matter are supported.','Outside current counting scope'],
 ['Selected coupling subspace did not saturate the full orbit bound.','Orbit rank not established']]){
 const markup=context.FieldCatalogue.propertiesPanel({properties:{anomalies:{perturbative:{status:'unsupported',checks:[]}},parameters:{total:{status:'not_computed',reason},physical:{status:'not_computed',value:null}}}});
 assert(markup.includes('<dt>Physical parameters</dt>'));assert(markup.includes(label));
 assert(markup.includes('title="'+reason+'"'));
}
assert(!results().includes('Not computed'));
assert(!results().includes('<dt>Global anomalies</dt>'));
assert(results().includes('class="entry-detail entry-properties"'));
assert(results().includes('<h3>Anomaly equations</h3>'));
assert(!results().includes('<details class="anomaly-equations"'));
assert(results().includes('href="#conventions/properties">Calculation methods'));
assert(!results().includes('Details and assumptions'));
assert(!results().includes('canonical matter kinetic terms'));
app.url();assert(context.location.hash.includes('panel=properties'));
app.route();assert.equal(app.state.panel,'properties');
context.location.hash='#properties';app.route();app.render();
assert.equal(app.state.view,'conventions');
assert.equal(app.state.conventionsSection,'properties');
assert.equal(nodes.get('page-title').textContent,'Conventions');
for(const title of ['Perturbative anomalies','Renormalizable operators','Physical parameters'])assert(content().includes('<h3>'+title+'</h3>'));
assert.equal((content().match(/<h2(?:\s[^>]*)?>/g)||[]).length,2);
assert(content().includes('id="notation-heading">Notation</h2>'));
assert(content().includes('id="model-properties-heading">Model properties</h2>'));
assert(content().includes('Reference checks of renormalizable operator and physical parameter counts'));
assert(content().includes('<td>61</td><td>19</td>'));
assert(!content().includes('<h2>Global anomalies</h2>'));
assert(!content().includes('In the matter table, a scalar is'));
assert(content().includes('Each displayed value comes from an exact calculation of this rank'));
assert.equal((content().match(/<math display="block"/g)||[]).length,5);
assert(!content().includes('Global anomalies'));
assert(!content().includes('Not computed'));
assert(!content().includes('Scope and unavailable results'));
app.url();assert.equal(context.location.hash,'#conventions/properties');
Object.assign(app.state,beforeProperties);context.location.hash=beforePropertiesHash;app.render();
assert(results().includes('https://arxiv.org/abs/'));
assert(!/>P\d+</.test(results()));
assert(results().includes('aria-label="References for Standard Model with a vector-like T singlet ('+referenceCount('vlq-t-singlet')+')"'));
assert(results().includes('>References ('+referenceCount('vlq-t-singlet')+') −</button>'));
assert.equal((results().match(/data-open=/g)||[]).length,1);
app.state.q='nmssm-matter';app.state.open='nmssm-matter';app.render();
assert(results().includes('>References ('+referenceCount('nmssm-matter')+') −</button>'));
assert(!results().includes('Oldest first'));
assert(!results().includes('reference-order'));
assert(results().includes('<ol class="reference-list" aria-label="Papers in chronological order">'));
assert(results().indexOf('hep-ph/9212278v1')<results().indexOf('0910.1785v5'));
assert(results().includes('<time datetime="1992-12">Dec 1992</time>'));
assert(results().includes('<time datetime="2009-10">Oct 2009</time>'));
assert(results().indexOf('class="representation-matrix')<results().indexOf('class="reference-list"'));
const completionId=completionFixture.data.entries[0].id;
const completionApp=create(completionFixture.data,document);
Object.assign(completionApp.state,{browse:'entries',open:completionId,panel:'references'});completionApp.render();
assert(results().includes('<summary>Atlas-supplied parts</summary>'));
assert(results().includes('aria-label="Atlas-supplied parts of this paper inventory"'));
assert(results().includes('class="assumed-part"'));
const completed=completionFixture.data.entries[0],originalFactorLabel=completed.completionRegime.factors[0].label;
completed.completionRegime.factors[0].label='<unsafe>';completionApp.render();
assert(results().includes('&lt;unsafe&gt;'));assert(!results().includes('<unsafe>'));
completed.completionRegime.factors[0].label=originalFactorLabel;
app.render();
const savedOrder=data.entries.find(e=>e.id==='nmssm-matter').references.map(ref=>ref.paper_id).join(',');
app.render();assert.equal(data.entries.find(e=>e.id==='nmssm-matter').references.map(ref=>ref.paper_id).join(','),savedOrder);
const many=JSON.parse(JSON.stringify(data)),manyEntry=many.entries.find(e=>e.id==='nmssm-matter');
many.papers=Array.from({length:100},(_,i)=>({id:'internal-'+i,arxiv:'2001.'+String(100-i).padStart(5,'0')+'v1',title:'Paper '+(100-i),authors:'Example author',entryIds:[manyEntry.id]}));
manyEntry.paperIds=many.papers.map(p=>p.id);manyEntry.references=many.papers.map(p=>({paper_id:p.id,locators:['main.tex: Eq. (internal-source-marker)']}));many.entries=[manyEntry];
const manyApp=create(many,document);manyApp.state.browse='entries';manyApp.state.open=manyEntry.id;manyApp.state.panel='references';manyApp.render();
assert.equal((results().match(/data-open=/g)||[]).length,1);
assert(results().includes('>References (100) −</button>'));
assert.equal((results().match(/<li><time/g)||[]).length,100);
assert(results().indexOf('2001.00001v1')<results().indexOf('2001.00100v1'));
assert(results().includes('Example author'));
// Source locators stay out of the bibliography; attribution evidence can
// separately name a TeX source file when its locator is needed for review.
const manyReferenceList=results().match(/<ol class="reference-list"[\s\S]*?<\/ol>/)[0];
assert(!manyReferenceList.includes('main.tex'));
assert(!results().includes('internal-source-marker'));
assert.deepEqual(manyEntry.references[0].locators,['main.tex: Eq. (internal-source-marker)']);
app.state.q='u1-ybl-charge-family';app.state.open='u1-ybl-charge-family';app.render();
assert(results().includes('Integer parameters:'));
assert(results().includes('Parameter constraints'));
assert(results().includes('Source parameter names:'));
assert(!results().includes('q = '));
app.state.q='smash-down';app.state.open='';app.render();
assert(results().includes('data-entry-toggle="smash-down" aria-expanded="false"'));
assert(!results().includes('data-open='));
assert(!results().includes('Demonstrated results'));
assert(!content().includes('id="problem-filter"'));
context.location.hash='#notation';app.route();app.render();
assert.equal(app.state.view,'conventions');assert.equal(app.state.conventionsSection,'notation');
for(const phrase of ['Bourbaki','all-zero labels denote a singlet','left-handed fields','negates its u(1) charges','Scalars count irreducible real gauge modules','three generations, not 6','Symbolic charge families','descending lexicographic order','we do not try to prove that differently written domains','SM matter table','MSSM matter table'])assert(content().includes(phrase),phrase);
assert(content().includes('([0,1], [0]; -4)'));
assert(!content().includes('id="notation-guide"'));
app.url();assert.equal(context.location.hash,'#conventions/notation');
for(const [route,section] of [['#conventions',''],['#conventions/notation','notation'],['#conventions/properties','properties']]){
 context.location.hash=route;app.route();app.render();
 assert.equal(app.state.view,'conventions');assert.equal(app.state.conventionsSection,section);
 assert(content().includes('id="notation"'));assert(content().includes('id="model-properties"'));
 app.url();assert.equal(context.location.hash,route);
}
app.state.view='sources';app.render();
assert(content().includes('id="paper-search-form"'));
assert(content().includes('id="paper-year"'));
assert(!content().includes('class="paper-item"'));
assert(!content().includes('General solution to the U(1) anomaly equations'));
app.state.paperQuery='General solution to the U(1) anomaly equations';app.render();
assert(content().includes('General solution to the U(1) anomaly equations'));
assert.equal((content().match(/class="paper-item"/g)||[]).length,1);
assert(content().includes('href="https://arxiv.org/abs/'));
assert(!/>P\d+</.test(content()));
// Search result pages stay bounded, preserve criteria and link to individual entries.
manyApp.state.view='sources';manyApp.state.paperQuery='example';manyApp.render();
assert.equal((content().match(/class="paper-item"/g)||[]).length,20);
assert(content().includes('1–20 of 100 papers'));
assert(content().includes('Page 1 of 5'));
assert(content().includes('href="#sources?search=example&amp;page=2" rel="next"'));
assert(content().includes('href="#entry/'+manyEntry.id+'"'));
assert(content().indexOf('2001.00001v1')<content().indexOf('2001.00020v1'));
assert(!content().includes('2001.00021v1'));
context.location.hash='#sources?search=example&year=2020&page=5';manyApp.route();manyApp.render();
assert.equal(manyApp.state.paperPage,5);
assert(content().includes('81–100 of 100 papers'));
assert(content().includes('href="#sources?search=example&amp;year=2020&amp;page=4" rel="prev"'));
assert(!content().includes('rel="next"'));
manyApp.url();assert.equal(context.location.hash,'#sources?search=example&year=2020&page=5');
for(const page of ['-1','0','1.5','NaN','999999999999999999999']){
 context.location.hash='#sources?search=example&page='+page;manyApp.route();manyApp.render();
 assert.equal(manyApp.state.paperPage,1);
}
context.location.hash='#sources?search=example&page=100';manyApp.route();manyApp.render();
assert.equal(manyApp.state.paperPage,5);
context.location.hash='#sources?year=2020';manyApp.route();manyApp.render();
assert(content().includes('1–20 of 100 papers'));
context.location.hash='#sources?search=unmatched';manyApp.route();manyApp.render();
assert(content().includes('No papers match your search.'));
assert(!content().includes('class="paper-item"'));
assert(!content().includes('paper-pagination'));
context.location.hash='#sources';manyApp.route();manyApp.render();
assert.equal(manyApp.state.paperQuery,'');assert.equal(manyApp.state.paperYear,'');
assert(!content().includes('class="paper-item"'));
const unlinked=create({...many,papers:[{...many.papers[0],entryIds:[],title:'<script>unsafe</script>'}]},document);
unlinked.state.view='sources';unlinked.state.paperQuery='unsafe';unlinked.render();
assert(content().includes('No linked atlas entries.'));
assert(content().includes('&lt;script&gt;unsafe&lt;/script&gt;'));
assert(!content().includes('<script>'));
app.state.view='atlas';app.render();
for(const route of ['#problems','#mechanisms','https://github.com/bastoscostadavi/bsm-ai-search','https://github.com/bastoscostadavi/bsm-foundation-model','https://github.com/bastoscostadavi/bsm-benchmark'])assert(content().includes('href="'+route+'"'));
const primary=id=>data.entries.find(e=>e.id===id).regime;
const nm=context.FieldMatrix.matrixRows(primary('nmssm-matter'),data.templates);
assert.equal(nm.length,2);
assert.deepEqual(Array.from(nm,r=>r.copies).sort(),[1,2]);
assert.equal(context.FieldMatrix.gaugeColumns(primary('nmssm-matter'))[0].label,'g_SM');
assert(!context.FieldMatrix.gaugeColumns(primary('su5-adjoint-renormalizable')).some(c=>c.sm));
const vlq=context.FieldMatrix.matrixRows(primary('vlq-t-singlet'),data.templates);
assert.equal(vlq.length,2);
assert(vlq.some(r=>dynkinTuple(r.components)==='([0,1], [0]; -4)'));
const thdm=context.FieldMatrix.matrixRows(primary('two-higgs-doublets'),data.templates,true);
assert(thdm.length>context.FieldMatrix.matrixRows(primary('two-higgs-doublets'),data.templates).length);
const safe=representationMarkup([{factor:'u(1)',value:'<script>'}],'dimensions',false);
assert(!safe.includes('<script>'));assert(safe.includes('&lt;script&gt;'));
const smFull=data.fullAlgebras.find(a=>a.algebra==='su(3) ⊕ su(2) ⊕ u(1)');
const smAlgebra=smFull.semisimpleId;
const core=data.entries.find(e=>e.id==='vlq-t-singlet').coreId;
for(const [hash,browse] of [['#catalogue','algebras'],['#full-algebras?semisimple='+smAlgebra,'full-algebras'],['#algebra/'+smAlgebra,'cores'],['#core/'+core,'entries'],['#full-algebra/'+smFull.id,'entries'],['#entry/vlq-t-singlet','entries']]){
 context.location.hash=hash;app.route();app.render();assert.equal(app.state.browse,browse);
 assert(!content().includes('catalogue-back'));
}
// The two navigation links always open a full view, clearing drill-down grouping.
const menuHrefs=()=>['nav-forces','nav-matter'].map(id=>nodes.get(id).href);
const menuTargets=['#full-algebras','#entries'];
app.state.mode='dimensions';
for(const hash of [
 '#full-algebra/2198b5a34a3b9308100b195aa59bd4e51b773bf46ce03c92905a34b6ca973c54',
 '#full-algebras?semisimple='+smAlgebra,'#algebra/'+smAlgebra,
 '#core/'+core+'?fullAlgebra='+smFull.id,'#entry/vlq-t-singlet']){
 context.location.hash=hash;app.route();app.render();assert.deepEqual(menuHrefs(),menuTargets,hash);
 for(const target of menuHrefs()){
  context.location.hash=target;app.route();app.render();
  for(const key of ['core','fullAlgebra','semisimple','open'])assert.equal(app.state[key],'');
 }
 assert.equal(nodes.get('result-count').textContent,data.entries.length+' entries');
}
context.location.hash='#full-algebra/'+smFull.id+'?q=vector-like&paper=P15&abelianRank=1&notation=compare';
app.route();app.render();
for(const [i,href] of menuHrefs().entries()){
 const [target,query]=href.split('?');assert.equal(target,menuTargets[i]);
 const params=new URLSearchParams(query);
 for(const [key,value] of Object.entries({q:'vector-like',paper:'P15',abelianRank:'1',notation:'compare'}))assert.equal(params.get(key),value);
 for(const key of ['core','fullAlgebra','semisimple'])assert.equal(params.has(key),false);
}
context.location.hash='#algebra/'+smAlgebra+'?fullAlgebra='+smFull.id;
app.route();app.render();assert(results().includes('fullAlgebra='+smFull.id));
context.location.hash='#core/'+core+'?fullAlgebra='+smFull.id+'&notation=compare';
app.route();app.render();assert.equal(nodes.get('result-count').textContent,findEntries(data,{core,fullAlgebra:smFull.id}).length+' entries');
assert.equal(app.state.mode,'compare');
app.state.q='vector-like';app.url();app.route();
assert.equal(app.state.core,core);assert.equal(app.state.fullAlgebra,smFull.id);assert.equal(app.state.q,'vector-like');
context.location.hash='#entry/lns-single-singlet-quarks';app.route();assert.equal(app.state.open,'nmssm-matter');
context.location.hash='#full-algebra/not-real';app.route();app.render();assert.equal(nodes.get('result-count').textContent,'0 entries');
context.location.hash='#about';app.route();assert.equal(app.state.view,'atlas');
context.location.hash='#catalogue';
// Direct navigation and semisimple toggles work alongside the entry controls.
const uiNodes=new Map(),documentEvents=new Map(),windowEvents=new Map();
const uiDocument={documentElement:{dataset:{}},addEventListener(name,fn){documentEvents.set(name,fn);},
  getElementById(id){
    if(!uiNodes.has(id))uiNodes.set(id,{events:new Map(),attributes:new Map(),setAttribute(name,value){this.attributes.set(name,value);},addEventListener(name,fn){this.events.set(name,fn);},
      contains(target){return Boolean(target.insideCatalogue);},querySelector(){return {focus(){}};}});
    return uiNodes.get(id);
  }};
context.window={addEventListener(name,fn){windowEvents.set(name,fn);}};
context.localStorage={getItem(){return null;},setItem(){}};
const disclosure=create(data,uiDocument);disclosure.start();
assert.equal(uiNodes.get('atlas-favicon').attributes.get('href'),'favicon.svg?v=20261023-01');
assert.equal(uiNodes.get('theme-color').attributes.get('content'),'#ffffff');
uiNodes.get('theme-toggle').events.get('click')();
assert.equal(uiNodes.get('atlas-favicon').attributes.get('href'),'favicon-dark.svg?v=20261023-01');
assert.equal(uiNodes.get('theme-color').attributes.get('content'),'#1f1e1d');
uiNodes.get('theme-toggle').events.get('click')();
assert.equal(uiNodes.get('atlas-favicon').attributes.get('href'),'favicon.svg?v=20261023-01');
disclosure.state.browse='entries';disclosure.render();
assert(!uiNodes.get('model-entries').innerHTML.includes('representation-matrix'));
const modelClick=id=>({target:{closest(selector){return selector==='[data-entry-toggle]'?{dataset:{entryToggle:id}}:null;}}});
uiNodes.get('view-content').events.get('click')(modelClick('nmssm-matter'));
assert.equal(disclosure.state.open,'nmssm-matter');
assert.equal(disclosure.state.panel,'overview');
assert(uiNodes.get('model-entries').innerHTML.includes('representation-matrix'));
assert(!uiNodes.get('model-entries').innerHTML.includes('class="entry-detail entry-attribution"'));
const attributionClick={target:{closest(selector){return selector==='[data-attribution]'?{dataset:{attribution:'nmssm-matter'}}:null;}}};
uiNodes.get('view-content').events.get('click')(attributionClick);
assert.equal(disclosure.state.panel,'attribution');
assert(uiNodes.get('model-entries').innerHTML.includes('<h2>Attribution</h2>'));
assert(!uiNodes.get('model-entries').innerHTML.includes('class="reference-list"'));
assert(context.location.hash.includes('panel=attribution'));
const attributionRoute=create(data,uiDocument);attributionRoute.route();
assert.equal(attributionRoute.state.panel,'attribution');
uiNodes.get('view-content').events.get('click')(attributionClick);
assert.equal(disclosure.state.panel,'overview');
assert(!uiNodes.get('model-entries').innerHTML.includes('class="entry-detail entry-attribution"'));
assert(!uiNodes.get('model-entries').innerHTML.includes('class="reference-list"'));
assert(context.location.hash.includes('#entry/nmssm-matter'));
const referenceClick={target:{closest(selector){return selector==='[data-open]'?{dataset:{open:'nmssm-matter'}}:null;}}};
uiNodes.get('view-content').events.get('click')(referenceClick);
assert.equal(disclosure.state.open,'nmssm-matter');
assert(uiNodes.get('model-entries').innerHTML.includes('Papers in chronological order'));
uiNodes.get('view-content').events.get('click')(referenceClick);
assert.equal(disclosure.state.open,'nmssm-matter');
assert.equal(disclosure.state.panel,'overview');
assert(!uiNodes.get('model-entries').innerHTML.includes('class="reference-list"'));
assert(uiNodes.get('model-entries').innerHTML.includes('representation-matrix'));
uiNodes.get('view-content').events.get('click')(modelClick('nmssm-matter'));
assert.equal(disclosure.state.open,'');
assert(!uiNodes.get('model-entries').innerHTML.includes('representation-matrix'));
uiNodes.get('view-content').events.get('click')(modelClick('real-singlet-z2'));
uiNodes.get('view-content').events.get('click')(modelClick('complex-singlet-portal'));
assert.equal(disclosure.state.open,'complex-singlet-portal');
assert.equal((uiNodes.get('model-entries').innerHTML.match(/class="model-content"/g)||[]).length,1);
const toggleSemisimple=checked=>uiNodes.get('view-content').events.get('change')({target:{id:'semisimple-only',checked}});
for(const [full,semisimple] of [['full-algebras','algebras'],['entries','cores']]){
 context.location.hash='#'+full+'?q=singlet&notation=compare';windowEvents.get('hashchange')();
 assert.equal(disclosure.state.browse,full);
 toggleSemisimple(true);assert.equal(disclosure.state.browse,semisimple);
 assert.equal(disclosure.state.q,'singlet');assert.equal(disclosure.state.mode,'compare');
 const hash=context.location.hash;disclosure.route();disclosure.render();
 assert.equal(disclosure.state.browse,semisimple);assert.equal(context.location.hash,hash);
 toggleSemisimple(false);assert.equal(disclosure.state.browse,full);
 assert.equal(disclosure.state.q,'singlet');assert.equal(disclosure.state.mode,'compare');
}
// Toggling within a drill-down retains exactly the same filtered entries after reload.
context.location.hash='#core/'+core+'?fullAlgebra='+smFull.id;windowEvents.get('hashchange')();
const beforeToggle=findEntries(data,disclosure.state).map(e=>e.id);
toggleSemisimple(true);disclosure.route();
assert.deepEqual(findEntries(data,disclosure.state).map(e=>e.id),beforeToggle);
toggleSemisimple(false);disclosure.route();
assert.deepEqual(findEntries(data,disclosure.state).map(e=>e.id),beforeToggle);
context.location.hash='';windowEvents.get('hashchange')();assert.equal(disclosure.state.browse,'full-algebras');

context.location.hash='#sources?search=example&year=2020&page=3';
windowEvents.get('hashchange')();
uiDocument.getElementById('paper-search').value='  singlet  ';uiDocument.getElementById('paper-year').value='';
let submitted=false;
uiNodes.get('view-content').events.get('submit')({target:{id:'paper-search-form'},preventDefault(){submitted=true;}});
assert(submitted);assert.equal(disclosure.state.paperQuery,'singlet');assert.equal(disclosure.state.paperPage,1);
assert.equal(context.location.hash,'#sources?search=singlet');
assert.equal(disclosure.state.q,'');
assert(uiNodes.get('view-content').innerHTML.includes('class="paper-item"'));
context.location.hash='#sources';windowEvents.get('hashchange')();
assert(!uiNodes.get('view-content').innerHTML.includes('class="paper-item"'));
uiNodes.get('paper-search').value=' ';uiNodes.get('paper-year').value='';
uiNodes.get('view-content').events.get('submit')({target:{id:'paper-search-form'},preventDefault(){}});
assert.equal(context.location.hash,'#sources');
assert(!uiNodes.get('view-content').innerHTML.includes('class="paper-item"'));

const authorRow={id:'author-safe',name:'<Author>',kind:'ai',provider:'<Provider>',model:'Test model',entryCount:1,paperCount:1,creditCount:1};
const authorStore={papers:new Map(),ensure(){return null;},authorResults:{rows:[authorRow],total:1,page:1,pages:1}};
const authorData={...data,_store:authorStore};
const authorView=create(authorData,uiDocument);
context.location.hash='#authors?search=%3CName%3E&page=2';authorView.route();authorView.render();
assert.equal(authorView.state.view,'authors');assert.equal(authorView.state.authorQuery,'<Name>');
let authorHTML=uiNodes.get('view-content').innerHTML;
assert(authorHTML.includes('&lt;Author&gt;'));assert(authorHTML.includes('&lt;Provider&gt;'));assert(!authorHTML.includes('<Author>'));
assert(authorHTML.includes('value="&lt;Name&gt;"'));assert(authorHTML.includes('href="#author/author-safe'));
authorStore.authorResults={author:authorRow,rows:[{entry_id:'model',entry_name:'<Entry>',role:'original_proposer',date:'2001',assessment:'first_pass',source:{url:'javascript:bad()',title:'<Paper>'}}],total:1,pages:1,page:1};
context.location.hash='#author/author-safe';authorView.route();authorView.render();authorHTML=uiNodes.get('view-content').innerHTML;
assert(authorHTML.includes('&lt;Entry&gt;'));assert(authorHTML.includes('&lt;Paper&gt;'));assert(authorHTML.includes('First pass'));
assert(authorHTML.includes('datetime="2001"'));assert(!authorHTML.includes('href="javascript:'));
assert.equal(uiNodes.get('page-title').textContent,'Authors');

console.log('Catalogue, authors, bibliography, notation, routes and navigation checks passed.');
