(function(root){
 'use strict';
 const esc=x=>String(x??'').replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;').replaceAll('"','&quot;').replaceAll("'",'&#039;');
 const math=x=>esc(x).replace(/bar\(([^()]*)\)/g,(_,label)=>'<span class="rep-conjugate" aria-label="conjugate '+label+'">'+label+'</span>');
 const shorthand=x=>({'g_SM':'𝔤<sub>SM</sub>','R_SM':'R<sub>SM</sub>','F_SM':'F<sub>SM</sub>','H_SM':'H<sub>SM</sub>','R_MSSM':'R<sub>MSSM</sub>'}[x]||math(x));
 const notationModes={dimensions:'Dimensions',dynkin:'Dynkin labels',young:'Young diagrams',compare:'Compare notations'};
 const sourceURL=p=>p.url||'https://arxiv.org/abs/'+p.arxiv;
 const months=['Jan','Feb','Mar','Apr','May','Jun','Jul','Aug','Sep','Oct','Nov','Dec'];
 function arxivDate(paper){
   if(!paper.arxiv){
     const m=/^(\d{4})(?:-(\d{2}))?(?:-(\d{2}))?$/.exec(paper.date||'');
     if(!m)return null;
     const year=Number(m[1]),month=Number(m[2]||0);
     return {year,month,sequence:0,archive:'',value:paper.date,label:(m[3]?Number(m[3])+' ':'')+(month?months[month-1]+' ':'')+year};
   }
   const id=paper.arxiv.replace(/v[1-9]\d*$/,'');
   const modern=/^(\d{2})(\d{2})\.(\d{4,5})$/.exec(id);
   const legacy=/^([a-z-]+)\/(\d{2})(\d{2})(\d{3})$/.exec(id);
   if(!modern&&!legacy)return null;
   const yy=Number(modern?modern[1]:legacy[2]),month=Number(modern?modern[2]:legacy[3]);
   if(month<1||month>12)return null;
   const year=modern?(yy<7?2100:2000)+yy:(yy>=91?1900:2000)+yy;
   return {year,month,sequence:Number(modern?modern[3]:legacy[4]),archive:modern?'':legacy[1],
     value:year+'-'+String(month).padStart(2,'0'),label:months[month-1]+' '+year};
 }
 function comparePapers(a,b){
   const x=arxivDate(a),y=arxivDate(b);
   // Old-style sequences are comparable only within the same archive.
   return (x?.year??Infinity)-(y?.year??Infinity)||(x?.month??Infinity)-(y?.month??Infinity)||
     (x?.archive||'').localeCompare(y?.archive||'')||(x?.sequence??Infinity)-(y?.sequence??Infinity)||
     (a.arxiv||a.url||'').replace(/v[1-9]\d*$/,'').localeCompare((b.arxiv||b.url||'').replace(/v[1-9]\d*$/,''))||a.title.localeCompare(b.title);
 }
 const paperDate=p=>{const date=arxivDate(p);return date?'<time datetime="'+date.value+'">'+date.label+'</time>':'';};
 function attributionPanel(entry){
   // Older published snapshots can still contain the retired research record.
   // Read only its bibliography until the clean snapshot replaces that data.
   const paper=entry.attribution?.earliest_linked_papers?.[0];
   const credit=entry.author_credit||entry.associated_paper_credit||(paper?{
     authors:Array.isArray(paper.authors)?paper.authors:[paper.authors],
     date:paper.date,title:paper.title,url:sourceURL(paper)}:null);
   if(!credit)return '';
   const names=(credit.authors||[]).filter(name=>/\p{L}/u.test(String(name))).map(name=>String(name).replace(/(?:,\s*\.)+\s*$/,''));
   const safeURL=/^https:\/\/[^\s]+$/i.test(credit.url||'');
   const month=/^(\d{4})-(0[1-9]|1[0-2])$/.exec(credit.date||'');
   const day=/^(\d{4})-(0[1-9]|1[0-2])-(\d{2})$/.exec(credit.date||'');
   const date=month?months[Number(month[2])-1]+' '+month[1]:day?Number(day[3])+' '+months[Number(day[2])-1]+' '+day[1]:credit.date;
   return '<section class="entry-detail entry-attribution" aria-label="Attribution"><div class="detail-heading"><h2>Attribution</h2></div><div class="attribution-content"><p>'+esc(names.join(', '))+' · <time datetime="'+esc(credit.date)+'">'+esc(date)+'</time></p><p>'+
     (safeURL?'<a href="'+esc(credit.url)+'" target="_blank" rel="noopener noreferrer">'+esc(credit.title)+' ↗</a>':esc(credit.title))+'</p></div></section>';
 }
 const searchText=value=>String(value??'').normalize('NFD').replace(/\p{M}/gu,'').toLowerCase().replace(/\s+/g,' ').trim();
 function findPapers(papers,{q='',year=''}={}){
   const terms=searchText(q).replace(/(?:https?:\/\/arxiv\.org\/abs\/|arxiv:\s*)/g,'').split(' ').filter(Boolean);
   if(!terms.length&&!year)return [];
   return papers.filter(p=>{
     if(year&&String(arxivDate(p)?.year)!==String(year))return false;
     const text=searchText([p.title,p.authors,p.arxiv].join(' '));
     return terms.every(term=>text.includes(term));
   });
 }
 const entryTextIndexes=new WeakMap();
 const propertyFilterKeys=['anomalyFree','physicalMin','physicalMax'];
 const catalogueFilterKeys=['q','algebra','paper','abelianRank',...propertyFilterKeys];
 const countBound=value=>/^\d+$/.test(String(value??''))?String(value).replace(/^0+(?=\d)/,''):'';
 function matchesProperties(entry,filters={}){
   const p=entry.properties,summary=entry.propertySummary||{
     perturbative:p?.anomalies?.perturbative?.status,
     total:p?.parameters?.total?.status==='computed'?p.parameters.total.value:null,
     physical:p?.parameters?.physical?.status==='certified'?p.parameters.physical.value:null};
   if(filters.anomalyFree==='1'&&summary.perturbative!=='cancels')return false;
   if(filters.anomalyFree==='0'&&summary.perturbative!=='nonzero')return false;
   for(const key of ['total','physical']){
     const min=countBound(filters[key+'Min']),max=countBound(filters[key+'Max']);
     if(!min&&!max)continue;
     const value=countBound(summary[key]);
     if(!value||min&&BigInt(value)<BigInt(min)||max&&BigInt(value)>BigInt(max))return false;
   }
   return true;
 }
 function findEntries(data,filters={}){
   const {q='',algebra='',paper='',core='',semisimple='',fullAlgebra='',abelianRank=''}=filters;
   const needle=q.trim().toLowerCase();let index;
   if(needle&&!data._store){
     index=entryTextIndexes.get(data);
     if(!index){const papers=new Map(data.papers.map(p=>[p.id,p]));index=new Map(data.entries.map(e=>[e.id,[e.id,e.name,...(e.aliases||[]).flatMap(a=>[a.id,a.name]),e.algebraExpanded,JSON.stringify(e.specification),...e.paperIds,...e.paperIds.flatMap(id=>{const p=papers.get(id);return p?[p.title,p.authors,p.arxiv]:[];})].join(' ').toLowerCase()]));entryTextIndexes.set(data,index);}
   }
   return data.entries.filter(e=>matchesProperties(e,filters)&&(!core||e.coreId===core)&&(!semisimple||e.semisimpleId===semisimple)&&(!fullAlgebra||e.fullAlgebraId===fullAlgebra)&&(abelianRank===''||String(e.abelianRank)===String(abelianRank))&&(!algebra||(algebra.startsWith('na:')?data.semisimpleAlgebras.some(a=>a.id===e.semisimpleId&&a.algebraSignature===algebra.slice(3)):e.algebraSignature===algebra))&&(!paper||e.paperIds.includes(paper))&&(!needle||(data._store?data._store.entryMatches(q,e.id):index.get(e.id).includes(needle))));
 }
 const dynkinLabel=c=>c.factor==='u(1)'?String(c.value??'?'):c.dynkin?'['+c.dynkin.join(',')+']':'?';
 function dynkinTuple(components){
   if(!components.length)return '?';
   const nonabelian=components.filter(c=>c.factor!=='u(1)').map(dynkinLabel),charges=components.filter(c=>c.factor==='u(1)').map(dynkinLabel);
   return '('+nonabelian.join(', ')+(charges.length?'; '+charges.join(', '):'')+')';
 }
 function young(component){
   if(!component.youngRows)return '<span class="young-caption">'+esc(component.factor)+': Young diagram unavailable</span>';
   if(!component.youngRows.length)return '<span class="young-component"><span class="young-caption">'+esc(component.factor)+'</span><span class="math" title="Trivial representation: empty Young diagram">1</span></span>';
   const rows=component.youngRows;
   return '<span class="young-component"><span class="young-caption">'+esc(component.factor)+'</span><span class="young-shape" data-young-rows="'+esc(JSON.stringify(rows))+'">'+esc('rows ['+rows.join(',')+']')+'</span></span>';
 }
 function dimensionTuple(components){
   const ns=components.filter(c=>c.factor!=='u(1)').map(c=>c.value??'?'),qs=components.filter(c=>c.factor==='u(1)').map(c=>c.value??'?');
   return '('+ns.join(', ')+(qs.length?'; '+qs.join(', '):'')+')';
 }
 function representationMarkup(components,mode,bundle=true){
   if(!components.length)return '<span class="unresolved" title="Gauge algebra and representation unresolved">?</span>';
   const d=bundle?dimensionTuple(components):(components[0].value??'?');
   const exact=bundle?dynkinTuple(components):dynkinLabel(components[0]);
   const weights='<span class="math" title="'+esc(components.some(c=>c.factor!=='u(1)'&&!c.dynkin)?'Dynkin labels':'Highest-weight Dynkin labels')+'">'+esc(exact)+'</span>';
   const readable='<span class="math" title="Dynkin labels: '+esc(exact)+'">'+math(d)+'</span>';
   const diagrams='<span class="young-block">'+components.map(c=>c.factor==='u(1)'?'<span class="young-charge">'+esc(c.value??'?')+'</span>':young(c)).join('')+'</span>';
   if(mode==='dynkin')return weights;
   if(mode==='young')return diagrams;
   if(mode==='compare')return '<div class="representation-compare">'+readable+'<span class="dynkin-alternative"><span class="notation-label">Dynkin</span>'+weights+'</span>'+diagrams+'</div>';
   // Tables show dimensions; hovering or focusing a representation shows its
   // Dynkin labels and Young diagram in a floating card (see repCard below).
   const card='<span class="rep-card" hidden><span class="rep-card-row"><span class="notation-label">Dynkin</span>'+weights+'</span><span class="rep-card-row"><span class="notation-label">Young</span>'+diagrams+'</span></span>';
   return '<span class="rep-hover" tabindex="0"><span class="math">'+math(d)+'</span>'+card+'</span>';
 }
 function templateTable(template){return '<div class="matrix-wrap"><table class="template-table" aria-label="'+esc(template.name)+' reference"><thead><tr><th>Spacetime</th><th>𝔤<sub>SM</sub> · dimensions / Dynkin</th><th>Multiplicity</th></tr></thead><tbody>'+template.rows.map(row=>'<tr><td class="math">'+esc(row.lorentz.label).replaceAll('1/2','½')+'</td><td>'+representationMarkup(row.components,'dimensions')+'<span class="baseline-dynkin math">'+esc(dynkinTuple(row.components))+'</span></td><td>'+row.copies+'</td></tr>').join('')+'</tbody></table></div>';}

 function anomalyEquations(entry){
   const checks=entry.properties?.anomalies.perturbative.checks||[];
   if(!checks.length)return '';
   const factors=entry.specification.gauge_factors;
   const presented=new Map((entry.regime?.factors||[]).map(a=>[a.key,a.label]));
   const base=a=>presented.get(a.id)||({A:'su('+(a.rank+1)+')',B:'so('+(2*a.rank+1)+')',C:'sp_rank('+a.rank+')',D:'so('+(2*a.rank)+')',U1:'u(1)'}[a.family]||a.family.toLowerCase()+a.rank);
   const groups=new Map();
   for(const a of factors){const key=a.family+':'+a.rank;if(!groups.has(key))groups.set(key,[]);groups.get(key).push(a);}
   const labels=new Map(),legend=[];
   for(const group of groups.values())for(const [i,a] of group.entries()){
     const label=esc(base(a))+(group.length>1?'<sub>'+(i+1)+'</sub>':'');
     labels.set(a.id,'<span class="anomaly-factor" title="'+esc(a.id)+'">'+label+'</span>');
     if(group.length>1)legend.push(label+' = '+esc(a.id));
   }
   const key=ids=>JSON.stringify([...ids].sort());
   const coefficients=new Map();
   for(const check of checks){
     const ids=check.kind==='nonabelian_cubic'?[check.factors[0],check.factors[0],check.factors[0]]:
       check.kind==='nonabelian_squared_u1'?[check.factors[0],check.factors[0],check.factors[1]]:
       check.kind==='abelian_cubic'?check.factors:null;
     if(ids)coefficients.set(key(ids),check.coefficient);
   }
   function equation(ids,coefficient,gravity=false){
     const powers=new Map();for(const id of ids)powers.set(id,(powers.get(id)||0)+1);
     const terms=[...powers].map(([id,n])=>labels.get(id)+(n>1?'<sup>'+n+'</sup>':''));
     if(gravity)terms.unshift('grav<sup>2</sup>');
     return '<div class="anomaly-equation"'+(coefficient!=='0'?' data-nonzero':'')+'><span class="math">'+terms.join(' × ')+'</span><span>=</span><span class="anomaly-coefficient">'+esc(coefficient).replace(/\bz(\d+)\b/g,'z<sub>$1</sub>').replace(/\*\*(\d+)/g,'<sup>$1</sup>').replaceAll('*',' · ')+'</span></div>';
   }
   const equations=[];
   for(let i=0;i<factors.length;i++)for(let j=i;j<factors.length;j++)for(let k=j;k<factors.length;k++){
     const ids=[factors[i].id,factors[j].id,factors[k].id];
     // Missing tensor types vanish identically by tracelessness of a simple
     // algebra generator. This is only done for a completed 4D assessment.
     equations.push(equation(ids,coefficients.get(key(ids))??'0'));
   }
   for(const check of checks)if(check.kind==='gravitational_u1')equations.push(equation(check.factors,check.coefficient,true));
   return '<section class="anomaly-equations" aria-label="Anomaly equations"><h3>Anomaly equations</h3>'+
     (legend.length?'<p class="anomaly-factor-key">'+legend.join(' · ')+'</p>':'')+
     '<div class="anomaly-equation-grid">'+equations.join('')+'</div></section>';
 }

 function physicalParameterMessage(parameters){
   const physical=parameters.physical||{};
   let reason=physical.reason||'';
   if(!reason||reason.includes('not available for this spectrum'))reason=parameters.total?.reason||reason;
   const messages=[
     [/nonzero perturbative anomaly/,'Not assigned: perturbative anomaly'],
     [/Only four-dimensional/,'Outside current counting scope'],
     [/Symbolic charge families/,'Requires fixed charges'],
     [/Character multiplication/,'Character-operation limit reached'],
     [/Weyl group/,'Singlet-projection limit reached'],
     [/character budget|Character exceeds/,'Character-storage limit reached'],
     [/Residual field-redefinition group/,'Field-basis size limit reached'],
     [/field inventory/,'Field-inventory limit reached'],
     [/time budget/,'Symbolic time limit reached'],
     [/exact elimination budget/,'Symbolic size limit reached'],
     [/Install requirements/,'Symbolic solver unavailable'],
     [/storage budget/,'Tensor-storage limit reached'],
     [/Coupling action/,'Orbit-matrix size limit reached'],
     [/enumeration/,'Interaction-enumeration limit reached']];
   return {label:messages.find(([pattern])=>pattern.test(reason))?.[1]||'Orbit rank not established',reason};
 }
 function propertiesPanel(entry){
   const properties=entry.properties;
   if(!properties)return '';
   const {anomalies,parameters}=properties,p=anomalies.perturbative;
   const labels={cancels:'Vanish',nonzero:'Nonzero',conditions_not_resolved:'Cancellation conditions'};
   const metrics=[];
   if(labels[p.status])metrics.push('<div><dt>Perturbative anomalies</dt><dd data-status="'+esc(p.status)+'">'+esc(labels[p.status])+'</dd></div>');
   if(parameters.total.status==='computed'&&parameters.total.value!=null)metrics.push('<div><dt>Renormalizable operators</dt><dd>'+esc(parameters.total.value)+'</dd></div>');
   if(parameters.physical.status==='certified'&&parameters.physical.value!=null)metrics.push('<div><dt>Physical parameters</dt><dd>'+esc(parameters.physical.value)+'</dd></div>');
   else {const message=physicalParameterMessage(parameters);metrics.push('<div><dt>Physical parameters</dt><dd class="property-count-message" title="'+esc(message.reason)+'">'+esc(message.label)+'</dd></div>');}
   if(!metrics.length)return '';
   return '<section class="entry-detail entry-properties" id="properties-'+esc(entry.id)+'" aria-label="Properties">'+
     '<div class="detail-heading"><h2>Properties</h2></div><dl class="property-summary">'+metrics.join('')+'</dl>'+
     anomalyEquations(entry)+'<a class="property-method-link" href="#conventions/properties">Calculation methods ↗</a></section>';
 }

 function create(data,document){
   const state={solo:false,display:'map',pin:'',q:'',algebra:'',paper:'',open:'',panel:'overview',mode:'dimensions',view:'catalogue',browse:'full-algebras',core:'',semisimple:'',fullAlgebra:'',abelianRank:'',baselineOpen:{},limit:20,paperQuery:'',paperYear:'',paperPage:1,referencePage:1,problem:'',problemQuery:'',problemCategory:'',problemLayer:false,problemLimit:20,connections:{problems:[],mechanisms:[],view:'problems',q:'',filterQuery:'',limit:20}};
   Object.assign(state,Object.fromEntries(propertyFilterKeys.map(key=>[key,''])));
   Object.assign(state,{author:'',authorQuery:'',authorPage:1,conventionsSection:''});
   const problemExplorer=root.ProblemExplorer?.create(data,root.ATLAS_PROBLEMS);
   const mechanismExplorer=root.MechanismExplorer?.create(data,root.ATLAS_MECHANISMS);
   const connectionExplorer=root.ConnectionExplorer?.create(data,root.ATLAS_PROBLEMS,root.ATLAS_MECHANISMS);
   const papersPerPage=20;
   const paperById=data._store?.papers||new Map(data.papers.map(p=>[p.id,p]));
   const orderedPapers=[...data.papers].sort(comparePapers);
   const coreById=new Map((data.cores||[]).map(c=>[c.id,c]));
   const algebraById=new Map((data.semisimpleAlgebras||[]).map(a=>[a.id,a]));
   const fullAlgebraById=new Map((data.fullAlgebras||[]).map(a=>[a.id,a]));
   const entryById=new Map(data.entries.map(e=>[e.id,e]));
   const entryOrder=new Map(data.entries.map((e,i)=>[e.id,i]));
   const orderedEntryIds=ids=>[...ids].sort((a,b)=>(entryOrder.get(a)??Infinity)-(entryOrder.get(b)??Infinity));
   for(const e of data.entries)for(const a of e.aliases||[])entryById.set(a.id,e);
   let renderGeneration=0,entrySearchTimer;
   function defer(action,{keepResults=false}={}){
     const generation=++renderGeneration;
     if(!data._store)return false;
     const pending=data._store.ensure(state);
     if(!pending)return false;
     const container=document.getElementById('model-entries')||document.getElementById('view-content');
     const focusedEntry=document.activeElement?.dataset?.entryToggle;
     container.setAttribute?.('aria-busy','true');
     if(!keepResults)container.innerHTML='<p class="subtle" role="status">Loading…</p>';
     pending.then(()=>{if(generation===renderGeneration){container.setAttribute?.('aria-busy','false');action();if(focusedEntry)document.querySelector?.('[data-entry-toggle="'+focusedEntry+'"]')?.focus?.({preventScroll:true});}}).catch(error=>{
       if(generation!==renderGeneration)return;
       const reload=error instanceof root.AtlasStore.SnapshotChangedError;
       container.setAttribute?.('aria-busy','false');
       container.innerHTML='<p class="empty" role="alert">'+esc(error.message)+' <button type="button" class="text-button" '+(reload?'data-reload-catalogue':'data-load-retry')+'>'+(reload?'Reload catalogue':'Retry')+'</button></p>';
     });return true;
   }
   function downloadLink(name){return data.downloads?.[name]||({catalogue:'catalogue.json',sqlite:'downloads/field-catalogue.sqlite'}[name]||'downloads/'+name+'.csv');}
   function route(){
     ++renderGeneration;root.clearTimeout?.(entrySearchTimer);state.referencePage=1;
     let [raw,query='']=location.hash.slice(1).split('?');
     const p=new URLSearchParams(query);
     let moved=false;
     if(raw==='entries'){raw='theories';moved=true;}
     if(raw.startsWith('entry/')){raw='theory/'+raw.slice(6);moved=true;}
     if(!raw||raw==='map'){
       if(raw==='map'||!p.has('display'))p.set('display','map');
       raw='theories';moved=true;
     }
     if(raw==='authors/guide'||raw==='authors'&&p.get('about')==='entry-authors'){
       raw='conventions/authors';p.delete('about');p.delete('search');p.delete('page');moved=true;
     }
     const oldLayer=raw.split('/')[0];
     if(['problems','mechanisms'].includes(oldLayer)){
       const term=raw.includes('/')?decodeURIComponent(raw.slice(oldLayer.length+1)):'';
       if(term)p.append(oldLayer==='problems'?'problem':'mechanism',term);
       if(term||p.has('problem')||p.has('mechanism')||p.get('search')){
         raw='theories';if(p.get('search'))p.set('q',p.get('search'));p.delete('search');p.delete('about');p.delete('category');
       }else{raw='conventions/'+oldLayer;p.delete('about');}
       moved=true;
     }
     if(moved)history.replaceState(null,'','#'+raw+(p.size?'?'+p:''));
     // Theory permalinks open their details; catalogue routes default to the map.
     state.display=p.get('display')==='list'||/^(theory|model)\//.test(raw)?'list':'map';
     state.pin=entryById.get(p.get('pin')||'')?.id||'';
     if(p.has('notation'))state.mode=Object.hasOwn(notationModes,p.get('notation'))?p.get('notation'):'dimensions';
     state.view=raw==='about'?'atlas':raw==='problems'||raw.startsWith('problems/')?'problems':raw==='mechanisms'||raw.startsWith('mechanisms/')?'mechanisms':raw.startsWith('author/')?'authors':raw==='notation'||raw==='properties'||raw==='conventions'||raw.startsWith('conventions/')?'conventions':['atlas','sources','authors'].includes(raw)?raw:'catalogue';
     state.conventionsSection=raw==='notation'?'notation':raw==='properties'?'properties':raw.startsWith('conventions/')&&['notation','properties','authors','problems','mechanisms'].includes(raw.slice(12))?raw.slice(12):'';
     if(connectionExplorer)state.connections=connectionExplorer.parse(location.hash);
     state.panel=['references','problems','mechanisms','properties','attribution'].includes(p.get('panel'))?p.get('panel'):'overview';
     if(state.view==='problems'){
       state.problem=raw.startsWith('problems/')?decodeURIComponent(raw.slice(9)):'';
       state.problemQuery=(p.get('search')||'').trim();
       state.problemCategory=p.get('category')||'';
       state.problemLimit=20;
     }
     if(state.view==='sources'){
       state.paperQuery=(p.get('search')||'').trim();
       state.paperYear=p.get('year')||'';
       const page=Number(p.get('page'));
       state.paperPage=Number.isSafeInteger(page)&&page>0?page:1;
     }
     if(state.view==='authors'){
       try{state.author=raw.startsWith('author/')?decodeURIComponent(raw.slice(7)):'';}catch{state.author='invalid';}
       state.authorQuery=(p.get('search')||'').trim();
       const page=Number(p.get('page'));state.authorPage=Number.isSafeInteger(page)&&page>0?page:1;
     }
     state.browse=raw==='theories'||/^(theory|model|core|full-algebra)\//.test(raw)?'entries':raw==='full-algebras'?'full-algebras':raw==='cores'||raw.startsWith('algebra/')?'cores':raw==='catalogue'?'algebras':'full-algebras';
     state.core=raw.startsWith('core/')?decodeURIComponent(raw.slice(5)):p.get('core')||'';
     state.fullAlgebra=raw.startsWith('full-algebra/')?decodeURIComponent(raw.slice(13)):p.get('fullAlgebra')||'';
     state.semisimple=raw.startsWith('algebra/')?decodeURIComponent(raw.slice(8)):p.get('semisimple')||'';
     state.open='';
     if(raw.startsWith('theory/'))state.open=decodeURIComponent(raw.slice(7));
     if(raw.startsWith('model/')){
       const id=decodeURIComponent(raw.split('/')[1]);
       state.open=entryById.get(id)?.id||'';
     }
     for(const key of ['q','algebra','paper','abelianRank'])state[key]=p.get(key)||'';
     state.anomalyFree=['1','0'].includes(p.get('anomalyFree'))?p.get('anomalyFree'):'';
     for(const key of propertyFilterKeys.slice(1))state[key]=countBound(p.get(key));
     // A direct theory link (#theory/<id> without drill-down context) shows that
     // theory alone.
     state.solo=Boolean(state.open)&&/^(theory|model)\//.test(raw)&&!['core','fullAlgebra','semisimple'].some(key=>p.has(key));
     if(state.open&&!state.core&&!state.solo&&!state.pin)state.core=entryById.get(state.open)?.coreId||'';
     if(state.core)state.semisimple=coreById.get(state.core)?.semisimpleId||'';
     else if(state.open&&!state.pin)state.semisimple=entryById.get(state.open)?.semisimpleId||'';
     else if(state.fullAlgebra)state.semisimple=fullAlgebraById.get(state.fullAlgebra)?.semisimpleId||'';
     if(entryById.has(state.open))state.open=entryById.get(state.open).id;

   }
   function appendConnections(p){
     state.connections.problems.forEach(id=>p.append('problem',id));
     state.connections.mechanisms.forEach(id=>p.append('mechanism',id));
   }
   function currentEntries(){
     if(entryById.has(state.pin))return [entryById.get(state.pin)];
     if(state.solo&&entryById.has(state.open))return [entryById.get(state.open)];
     const entries=findEntries(data,state);
     return connectionExplorer?connectionExplorer.filterEntries(entries,state.connections):entries;
   }
   function url(){
     if(state.view==='conventions'){history.replaceState(null,'','#conventions'+(state.conventionsSection?'/'+state.conventionsSection:''));return;}
     if(connectionExplorer&&['problems','mechanisms'].includes(state.view)){
       history.replaceState(null,'',connectionExplorer.url(state.connections));return;
     }
     if(state.view==='problems'){
       history.replaceState(null,'',problemExplorer.problemLink(state.problem,state.problemQuery,state.problemCategory));
       return;
     }
     if(state.view==='sources'){
       history.replaceState(null,'',sourcesLink(state.paperPage));
       return;
     }
     if(state.view==='authors'){history.replaceState(null,'',authorsLink(state.authorPage));return;}
     const p=new URLSearchParams();
     if(state.open&&['references','problems','mechanisms','properties','attribution'].includes(state.panel))p.set('panel',state.panel);
     appendConnections(p);
     for(const key of catalogueFilterKeys)if(state[key])p.set(key,state[key]);
     if(state.core&&(state.open||state.browse==='cores'))p.set('core',state.core);
     if(state.fullAlgebra&&(state.open||state.core||state.browse!=='entries'))p.set('fullAlgebra',state.fullAlgebra);
     if(state.browse==='entries'&&state.semisimple&&!state.core)p.set('semisimple',state.semisimple);
     if(['algebras','full-algebras'].includes(state.browse)&&state.semisimple)p.set('semisimple',state.semisimple);
     if(state.mode!=='dimensions')p.set('notation',state.mode);
     if(state.display&&!state.open)p.set('display',state.display);
     if(state.pin)p.set('pin',state.pin);
     const target=state.view!=='catalogue'?state.view:state.open?'theory/'+encodeURIComponent(state.open):state.browse==='entries'?(state.core?'core/'+encodeURIComponent(state.core):state.fullAlgebra?'full-algebra/'+encodeURIComponent(state.fullAlgebra):'theories'):state.browse==='cores'?(state.semisimple?'algebra/'+encodeURIComponent(state.semisimple):'cores'):state.browse==='full-algebras'?'full-algebras':'catalogue';
     history.replaceState(null,'','#'+target+(p.size?'?'+p:''));
   }
   function level(){return state.browse;}
   function browseLink(target,extra={}){
     const p=new URLSearchParams();appendConnections(p);
     for(const key of catalogueFilterKeys)if(state[key])p.set(key,state[key]);
     if(state.mode!=='dimensions')p.set('notation',state.mode);
     if(state.display)p.set('display',state.display);
     for(const [key,value] of Object.entries(extra))if(value)p.set(key,value);
     return '#'+target+(p.size?'?'+p:'');
   }
   function updateCatalogueNavigation(){
     const gauge=['algebras','full-algebras'].includes(level());
     for(const [id,target,active] of [['nav-forces','full-algebras',gauge],['nav-matter','theories',!gauge]]){
       const link=document.getElementById(id);
       if(link){link.href=browseLink(target,{display:'map'});link.setAttribute?.('aria-current',state.view==='catalogue'&&active?'page':'false');}
     }
   }
   function completionDetails(e,ref){
     const parts=ref.assumed_parts||e.assumedParts?.[ref.paper_id],r=e.completionRegime;
     if(!parts||!r||![parts.gauge_factors,parts.matter,parts.representations].some(xs=>xs.length))return '';
     const mark=(html,label='Supplied by atlas')=>'<span class="assumed-part" title="'+esc(label)+'">'+html+'</span>';
     const name=i=>math(r.factors[i].label)+(r.factors.filter(a=>a.label===r.factors[i].label).length>1?'<sub>'+String(i+1)+'</sub>':'');
     const whole=new Map(parts.matter.map(x=>[x.row,x.copies])),cells=new Map();
     for(const cell of parts.representations){if(!cells.has(cell.row))cells.set(cell.row,new Map());cells.get(cell.row).set(cell.factor,cell.copies);}
     const indices=[...new Set([...whole.keys(),...cells.keys()])].sort((a,b)=>a-b);
     const rows=indices.flatMap(i=>{
       const row=r.rows[i],ratio=row.copies/row.sourceCopies,added=whole.get(i)||0,assignments=cells.get(i)||new Map();
       const render=(count,all)=>'<tr><td>'+(all?mark(math(row.lorentz.label)):math(row.lorentz.label))+'</td>'+row.components.map((c,j)=>{
         const value=representationMarkup([c],state.mode,false),n=all?count:assignments.get(j)||0;
         return '<td>'+(n?mark(value,'Supplied by atlas: '+String(n*ratio)+' of '+String(count*ratio)+' copies'):value)+'</td>';
       }).join('')+'<td>'+(all?mark(String(count*ratio)):String(count*ratio))+'</td></tr>';
       return [...(added?[render(added,true)]:[]),...(assignments.size?[render(row.sourceCopies-added,false)]:[])];
     }).join('');
     const factors=parts.gauge_factors.length?'<p>Gauge factors: '+parts.gauge_factors.map(i=>mark(name(i))).join(' ⊕ ')+'</p>':'';
     const table=rows?'<div class="matrix-wrap"><table class="representation-matrix completion-matrix" aria-label="Atlas-supplied parts of this paper inventory"><thead><tr><th>Spacetime</th>'+r.factors.map((_,i)=>'<th>'+name(i)+'</th>').join('')+'<th>Multiplicity</th></tr></thead><tbody>'+rows+'</tbody></table></div>':'';
     return '<details class="reference-completion"><summary>Atlas-supplied parts</summary>'+factors+table+'</details>';
   }
   function detail(e){
     const all=data._store?e.paperIds.map(id=>({paper_id:id})):[...e.references].sort((a,b)=>comparePapers(paperById.get(a.paper_id),paperById.get(b.paper_id)));
     const pages=data._store?Math.max(1,Math.ceil(all.length/20)):1;
     state.referencePage=Math.min(Math.max(1,state.referencePage),pages);
     const references=data._store?all.slice((state.referencePage-1)*20,state.referencePage*20):all;
     const pagination=pages>1?'<nav class="paper-pagination" aria-label="Reference pages">'+(state.referencePage>1?'<button type="button" class="text-button" data-reference-page="'+(state.referencePage-1)+'">← Previous</button>':'<span></span>')+'<span>Page '+state.referencePage+' of '+pages+'</span>'+(state.referencePage<pages?'<button type="button" class="text-button" data-reference-page="'+(state.referencePage+1)+'">Next →</button>':'<span></span>')+'</nav>':'';
     return '<section class="entry-detail" id="detail-'+esc(e.id)+'"><div class="detail-heading"><h2>References</h2><button class="icon-button" data-close aria-label="Close references">×</button></div><ol class="reference-list"'+(data._store?' start="'+((state.referencePage-1)*20+1)+'"':'')+' aria-label="Papers in chronological order">'+
       references.map(ref=>{const p=paperById.get(ref.paper_id),completion=completionDetails(e,ref);return '<li>'+paperDate(p)+'<div><a href="'+esc(sourceURL(p))+'" target="_blank" rel="noopener noreferrer">'+esc(p.title)+' ↗</a><p class="reference-meta">'+esc(p.authors)+(p.arxiv?'<br>arXiv:'+esc(p.arxiv):'')+'</p>'+completion+'</div></li>';}).join('')+'</ol>'+pagination+'</section>';
   }
   function gaugeHeading(c){
     if(c.sm)return c.label==='g_SM'?shorthand('g_SM'):'𝔤<sub>SM,'+esc(c.label.slice(5))+'</sub>';
     return math(c.label)+(c.role&&(c.repeated||c.label==='u(1)')?'<sub>'+esc(c.role)+'</sub>':'');
   }
   function algebraDiagrams(column,regime){
     if(!root.AtlasDiagrams)return '';
     const parts=column.positions.map(i=>regime.factors[i]).map(a=>{
       if(a.type==='U1')return '<span class="abelian-caption" title="Abelian factor: no ordinary Dynkin diagram">u(1)</span>';
       if(!root.AtlasDiagrams.dynkinLayout(a.type,a.rank))return '';
       return '<span class="dynkin-factor"><span class="dynkin-sketch" data-dynkin-family="'+esc(a.type)+'" data-dynkin-rank="'+a.rank+'">'+esc(a.id)+'</span><span class="diagram-caption">'+esc(a.label)+'</span></span>';
     });
     return '<span class="algebra-diagrams" aria-label="Gauge algebra Dynkin diagrams">'+parts.join('')+'</span>';
   }
   function gaugeCell(row,column,regime){
     const cs=column.positions.map(i=>{
       const c=row.components[i];
       const typedExpression=Object.keys(regime.parameters||{}).length>0&&typeof c.chargeExpression==='string'&&c.value===c.chargeExpression;
       return regime.factors[i].type==='U1'&&!/^-?\d+$/.test(String(c.value??''))&&!typedExpression?{...c,value:null}:c;
     });
     return representationMarkup(cs,state.mode,column.sm);
   }
   function matrix(e,r){
     const isCore=Array.isArray(r.coreRows),columns=isCore&&!r.factors.length?[]:root.FieldMatrix.gaugeColumns(r),include=!!state.baselineOpen[e.id];
     const rows=isCore?r.coreRows:root.FieldMatrix.matrixRows(r,data.templates,include);
     const dimensions=[...new Set(rows.map(x=>x.lorentz.spacetime.dimension))];
     const algebra=dimensions.length===1?(dimensions[0]&&/^\d+$/.test(dimensions[0])?'so(1,'+(Number(dimensions[0])-1)+')':dimensions[0]?'so(1,D−1), D = '+dimensions[0]:'dimension unrecorded'):'mixed dimensions';
     return parameterMetadata(r,e)+'<div class="matrix-wrap"><table style="'+(columns.length>2?'min-width:'+((columns.length+2)*105+80)+'px':'')+'" class="representation-matrix'+(isCore?' core-matrix':'')+'" aria-label="'+(isCore?'Representations in non-Abelian core ':'Matter content of ')+esc(e.name)+'"><thead><tr><th>Spacetime<span class="matrix-algebra">'+esc(algebra)+'</span></th>'+columns.map(c=>'<th>'+gaugeHeading(c)+(r.chargeConvention&&c.positions.some(i=>r.factors[i].type==='U1')?'<span class="matrix-algebra">'+esc(r.chargeConvention)+'</span>':'')+algebraDiagrams(c,r)+'</th>').join('')+'<th>Multiplicity</th>'+'</tr></thead><tbody>'+
       (r.baseline?'<tr class="baseline-group"><td colspan="'+(columns.length+2)+'"><button class="text-button" data-baseline="'+esc(e.id)+'" aria-expanded="'+include+'">'+shorthand(r.baseline)+'<span> '+(include?'−':'+')+'</span></button></td></tr>':'')+
       rows.map(row=>{
         const l=row.lorentz;
         return '<tr class="'+(row.template?'template-row':'')+'"><td><span class="math">'+esc(l.label).replaceAll('1/2','½')+'</span>'+(dimensions.length>1?'<span class="matrix-note">'+esc(l.spacetime.dimension||'D unknown')+'D</span>':'')+'</td>'+columns.map(c=>'<td>'+gaugeCell(row,c,r)+'</td>').join('')+'<td>'+esc(row.copies??'?')+'</td>'+'</tr>';
       }).join('')+(!rows.length?'<tr><td colspan="'+(columns.length+2)+'" class="subtle">No additional matter beyond this reference spectrum.</td></tr>':'')+'</tbody></table></div>';
   }
   function parameterMetadata(r,e){
     if(!Object.keys(r.parameters||{}).length)return '';
     const mapping=e.referenceParameters||e.references?.find(ref=>ref.parameter_names)?.parameter_names;
     return '<div class="family-parameters"><p>Integer parameters: <span class="math">'+Object.keys(r.parameters).map(esc).join(', ')+'</span>.</p><details><summary>Parameter constraints</summary><ul>'+r.constraints.map(c=>'<li><code>'+esc(c)+'</code></li>').join('')+'</ul>'+(mapping?'<p>Source parameter names: <code>'+Object.entries(mapping).map(([source,target])=>esc(source)+' → '+esc(target)).join(', ')+'</code>.</p>':'')+'<p>Charges use expanded integer polynomials. Constraints are retained, not solved for equivalent domains. Shared primitive normalization is applied after specialization. A symbolic family counts as one theory.</p></details></div>';
   }
   function algebraCards(entries){
     const matched=new Set(entries.map(e=>e.id));
     const algebras=(data.semisimpleAlgebras||[]).filter(a=>a.entryIds.some(id=>matched.has(id)));
     document.getElementById('result-count').textContent=algebras.length+' semisimple '+(algebras.length===1?'part':'parts');
     document.getElementById('model-entries').innerHTML=algebras.slice(0,state.limit).map(a=>{
       const members=entries.filter(e=>e.semisimpleId===a.id),count=new Set(members.map(e=>e.coreId).filter(Boolean)).size;
       const fullCount=new Set(members.map(e=>e.fullAlgebraId)).size;
       return '<article class="model-entry algebra-entry"><header class="model-heading"><h2 class="math">'+math(a.algebra)+'</h2><div class="algebra-branches"><a href="'+esc(browseLink('full-algebras',{semisimple:a.id}))+'">'+fullCount+' full gauge '+(fullCount===1?'algebra':'algebras')+' →</a><a href="'+esc(browseLink('algebra/'+a.id))+'">'+count+' matter '+(count===1?'spectrum':'spectra')+' ↓</a></div></header><div class="algebra-overview">'+algebraDiagrams({positions:a.factors.map((_,i)=>i)},{factors:a.factors})+'<span class="subtle">'+members.length+' '+(members.length===1?'theory':'theories')+'</span></div></article>';
     }).join('')+(algebras.length>state.limit?'<button class="load-more" data-more>Show more algebras</button>':'')+(!algebras.length?'<p class="empty">No algebras match these filters. <button class="text-button" data-reset>Reset</button></p>':'');
     root.AtlasDiagrams?.render(document);
   }
   function fullAlgebraCards(entries){
     const matched=new Set(entries.map(e=>e.id));
     const algebras=(data.fullAlgebras||[]).filter(a=>a.entryIds.some(id=>matched.has(id)));
     document.getElementById('result-count').textContent=algebras.length+' full gauge '+(algebras.length===1?'algebra':'algebras');
     document.getElementById('model-entries').innerHTML=algebras.slice(0,state.limit).map(a=>{
       const count=a.entryIds.filter(id=>matched.has(id)).length,href=browseLink('full-algebra/'+a.id);
       return '<article class="model-entry algebra-entry full-algebra-entry"><header class="model-heading"><h2><a class="core-title math" href="'+esc(href)+'">'+math(a.algebra)+'</a></h2><a class="core-open" href="'+esc(href)+'">Open '+count+' '+(count===1?'theory':'theories')+' ↓</a></header><div class="algebra-overview">'+algebraDiagrams({positions:a.factors.map((_,i)=>i)},{factors:a.factors})+'</div></article>';
     }).join('')+(algebras.length>state.limit?'<button class="load-more" data-more>Show more algebras</button>':'')+(!algebras.length?'<p class="empty">No full gauge algebras match these filters. <button class="text-button" data-reset>Reset</button></p>':'');
     root.AtlasDiagrams?.render(document);
   }
   function coreCards(entries){
     const matched=new Set(entries.map(e=>e.id));
     const cores=(data.cores||[]).filter(c=>c.entryIds.some(id=>matched.has(id)));
     const visible=cores.slice(0,state.limit);
     document.getElementById('result-count').textContent=cores.length+' semisimple matter '+(cores.length===1?'spectrum':'spectra');
     document.getElementById('model-entries').innerHTML=visible.map(c=>{
       const count=c.entryIds.filter(id=>matched.has(id)).length,href=browseLink('core/'+c.id,{fullAlgebra:state.fullAlgebra});
       return '<article class="model-entry core-entry"><header class="model-heading"><h2><a class="core-title" href="'+esc(href)+'">'+math(c.algebra)+'</a></h2><a class="core-open" href="'+esc(href)+'">Open '+count+' '+(count===1?'theory':'theories')+' →</a></header>'+matrix({id:c.id,name:c.algebra},c.regime)+'</article>';
     }).join('')+(cores.length>visible.length?'<button class="load-more" data-more>Show more cores ('+(cores.length-visible.length)+' remaining)</button>':'')+(!cores.length?'<p class="empty">No matter spectra match these filters. <button class="text-button" data-reset>Reset</button></p>':'');
     root.AtlasDiagrams?.render(document);
   }
   function rows(){
     if(defer(rows))return;
     updateCatalogueNavigation();
     const entries=currentEntries(),openIndex=entries.findIndex(e=>e.id===state.open);
     if(state.display==='map')return mapDisplay(entries);
     if(level()==='algebras')return algebraCards(entries);
     if(level()==='full-algebras')return fullAlgebraCards(entries);
     if(level()==='cores')return coreCards(entries);
     const key=document.getElementById('notation-key');
     if(key)key.hidden=!state.open;
     if(!data._store)state.limit=Math.max(state.limit,openIndex+1);
     const visible=data._store?data._store.visibleEntries(entries,state):entries.slice(0,state.limit);
     document.getElementById('result-count').textContent=entries.length+(entries.length===1?' theory':' theories');
     document.getElementById('model-entries').innerHTML=visible.map(e=>{
       const expanded=state.open===e.id;
       const heading='<header class="model-heading"><h2><button type="button" class="model-toggle" data-entry-toggle="'+esc(e.id)+'" aria-expanded="'+expanded+'" aria-controls="content-'+esc(e.id)+'">'+esc(e.name)+'</button></h2></header>';
       if(!expanded)return '<article class="model-entry model-disclosure" id="model-'+esc(e.id)+'">'+heading+'<div id="content-'+esc(e.id)+'" hidden></div></article>';
       const r=e.regime;
       const refsOpen=state.open===e.id&&state.panel==='references',problemsOpen=state.open===e.id&&state.panel==='problems',mechanismsOpen=state.open===e.id&&state.panel==='mechanisms';
       const mechanismLabel='Mechanisms ('+(mechanismExplorer?.count(e.id)||0)+')';
       const problemLabel='Problems ('+(problemExplorer?.count(e.id)||0)+')';
       const propertiesContent=propertiesPanel(e),propertiesButton=propertiesContent?'<button class="text-button" data-properties="'+esc(e.id)+'" aria-label="Properties for '+esc(e.name)+'" aria-expanded="'+(state.open===e.id&&state.panel==='properties')+'">Properties '+(state.open===e.id&&state.panel==='properties'?'−':'+')+'</button>':'';
       return '<article class="model-entry model-disclosure is-expanded" id="model-'+esc(e.id)+'">'+heading+'<div class="model-content" id="content-'+esc(e.id)+'"><p class="entry-algebra"><span>Gauge algebra</span><span class="math">'+math(e.algebraExpanded)+'</span></p>'+matrix(e,r)+'<div class="entry-actions">'+propertiesButton+'<button class="text-button" data-open="'+esc(e.id)+'" aria-label="References for '+esc(e.name)+' ('+(e.referenceCount??e.references.length)+')" aria-expanded="'+refsOpen+'">References ('+(e.referenceCount??e.references.length)+') '+(refsOpen?'−':'+')+'</button>'+(problemExplorer?'<button class="text-button problem-entry-button" data-problems="'+esc(e.id)+'" aria-label="Problems for '+esc(e.name)+'" aria-expanded="'+problemsOpen+'">'+problemLabel+' '+(problemsOpen?'−':'+')+'</button>':'')+(mechanismExplorer?'<button class="text-button problem-entry-button" data-mechanisms="'+esc(e.id)+'" aria-label="Mechanisms for '+esc(e.name)+'" aria-expanded="'+mechanismsOpen+'">'+mechanismLabel+' '+(mechanismsOpen?'−':'+')+'</button>':'')+'<button class="text-button" data-attribution="'+esc(e.id)+'" aria-label="Attribution for '+esc(e.name)+'" aria-expanded="'+(state.panel==='attribution')+'">Attribution '+(state.panel==='attribution'?'−':'+')+'</button></div>'+(state.panel==='attribution'?attributionPanel(e):state.panel==='properties'?propertiesContent:state.panel==='problems'&&problemExplorer?problemExplorer.entry(e.id):state.panel==='mechanisms'&&mechanismExplorer?mechanismExplorer.entry(e.id):refsOpen?detail(e):'')+'</div></article>';
     }).join('')+(entries.length>visible.length?'<button class="load-more" data-more>Show more theories ('+(entries.length-visible.length)+' remaining)</button>':'')+(!entries.length?'<p class="empty">No theories match these filters. <button class="text-button" data-reset>Reset</button></p>':'');
     root.AtlasDiagrams?.render(document);
   }
   const conventionIds={notation:'notation',properties:'model-properties',authors:'entry-authors',problems:'problems-guide',mechanisms:'mechanisms-guide'};
   function conventionSubsections(body){
     const parts=body.split(/<h3>([\s\S]*?)<\/h3>/);
     if(parts.length===1)return body;
     const introduction=parts.shift(),sections=[];
     for(let i=0;i<parts.length;i+=2)sections.push('<details class="conventions-subsection"><summary><h3>'+parts[i]+'</h3></summary><div class="conventions-subsection-content">'+parts[i+1]+'</div></details>');
     return introduction+sections.join('');
   }
   function topicGuide(kind){
     const layer=kind==='problems'?root.ATLAS_PROBLEMS:root.ATLAS_MECHANISMS;
     const terms=layer?.[kind]||[],name=kind==='problems'?'Problems':'Mechanisms';
     return '<p>'+name+' are topics mentioned in papers linked to each theory.</p>'+
       '<h3>How we build it</h3><div data-layer-build="'+kind+'"><p>We match keywords in the titles and abstracts of linked arXiv papers, then connect their theories to those topics. Matching uses whole words and phrases, with spelling and punctuation variants. Selecting several topics keeps only theories connected to all of them, even when matches come from different linked papers. <a href="https://github.com/bastoscostadavi/bsm-atlas/blob/main/atlas/TOPIC_KEYWORDS.md">More details in the repository</a>.</p></div>'+
       '<h3>'+name+' used ('+terms.length+')</h3><ul class="topic-list">'+terms.map(term=>'<li>'+esc(term.label)+'</li>').join('')+'</ul>';
   }
   function conventions(){
     const section=(key,title,body)=>'<details class="conventions-section" id="'+conventionIds[key]+'" data-conventions-section="'+key+'"'+(state.conventionsSection===key?' open':'')+'><summary><h2 class="conventions-heading" id="'+conventionIds[key]+'-heading">'+title+'</h2></summary><div class="conventions-content">'+body+'</div></details>';
     return section('notation','Notation',notation())+section('properties','Theory properties',propertiesGuide())+
       section('authors','Authors','<p>We list the authors of the earliest paper currently linked to a theory as its authors, and use that paper’s date. This convention does not establish who first proposed the theory. Contributions to the atlas record, such as adding or reviewing it, are tracked separately.</p>')+
       section('problems','Problems',conventionSubsections(topicGuide('problems')))+
       section('mechanisms','Mechanisms',conventionSubsections(topicGuide('mechanisms')));
   }
   function notation(){return '<div class="notation-content">'+conventionSubsections(
     '<h3>Forces</h3><p>The atlas records the local gauge algebra of each theory, its forces. For the Standard Model we write <span class="math">𝔤<sub>SM</sub> = su(3) ⊕ su(2) ⊕ u(1)</span>. Its semisimple part is su(3) ⊕ su(2), obtained by omitting the u(1) factor. These labels do not specify a global gauge group or a quotient by its centre.</p><p>Simple factors are identified by Cartan type and rank, and their order is standardized throughout the database. Each matter representation follows that same order. Swapping factors, together with their representations, therefore does not create a new theory.</p>'+
     '<h3>Matter</h3><p>The atlas records the gauge representations of each theory, its matter. These specify how the fields transform under gauge symmetry. The tables initially show representations by their dimensions. For <span class="math">𝔤<sub>SM</sub></span>, the tuple <span class="math">(3, 2; 1)</span> denotes an su(3) triplet, an su(2) doublet and u(1) charge +1. Non-Abelian representations appear before the semicolon; Abelian charges follow it.</p><p>Dimensions do not always distinguish representations, so the database stores their highest-weight Dynkin labels. There is one nonnegative integer for each simple-root node, in <a href="'+esc(data.representationConvention.nodeNumberingReference)+'">Bourbaki order</a>. The same example is <span class="math">([1,0], [1]; 1)</span>. For su(3), [1,0] is the fundamental and [0,1] its conjugate; all-zero labels denote a singlet.</p>'+
     '<h3>Spacetime representations</h3><p>The Spacetime column describes how the field transforms under Lorentz symmetry, independently of its gauge representation. In four dimensions we use <span class="math">(j<sub>L</sub>, j<sub>R</sub>)</span>: a scalar is (0,0), a left-handed Weyl fermion (½,0), and a vector (½,½). These are field representations, not counts of on-shell polarizations.</p><p>All independent 4D Weyl fermions are written as left-handed fields. A right-handed field is replaced by its left-handed charge conjugate, which conjugates its non-Abelian representations and negates its u(1) charges. A Dirac fermion contributes two independent Weyl components. The atlas is restricted to four-dimensional theories. A paper involving extra dimensions qualifies only when it explicitly specifies a complete four-dimensional effective gauge and matter inventory.</p>'+
     '<h3>Multiplicity</h3><p>Multiplicity counts independent fields with the same Lorentz and gauge representations; it is not the dimension of either representation. The SM quark doublet, for example, has multiplicity 3 because there are three generations, not 6 because it transforms as a colour triplet and a weak doublet.</p><p>Scalars count irreducible real gauge modules. A complex scalar in a real-type gauge representation contributes two such modules; in a complex- or pseudoreal-type representation it contributes one. A neutral complex singlet therefore counts 2, while a charged Higgs doublet counts 1. Conjugate scalar representations describe the same real module; this identification does not apply to Weyl fermions.</p>'+
     '<h3>u(1) charges</h3><p>For each u(1) factor, a fixed charge assignment is rescaled so that all charges are integers with gcd 1. The same normalization is applied to the entire matter content, including scalars and fermions. Ordinary SM hypercharge is therefore written as <span class="math">q = 6Y</span>.</p><p>Each row carries one charge per u(1) factor. Three generations with charges [0,−3,3] must be recorded as separate rows, rather than as three identical fields. With several u(1) factors, the charges follow the generator order shown in the columns.</p>'+
     '<h3>Symbolic charge families</h3><p>A paper may specify a family of charge assignments rather than a single numerical choice. We keep the family as one theory, with integer parameters <code>z1, z2, …</code> and the constraints stated by the source. Charge polynomials are expanded, like terms are collected, and monomials follow descending lexicographic order. For example:</p><p><code>(z1 + z2)**2 → z1**2 + 2*z1*z2 + z2**2</code></p><p>Parameter names are assigned consistently across the charges and constraints. Renaming parameters or reordering factors and rows does not create a new template. Constraints remain part of the theory, but we do not try to prove that differently written domains or general reparameterizations describe the same family. Choosing an allowed integer point gives a numerical assignment, which is then normalized to primitive charges. Original parameter names are available under Parameter constraints.</p>'+
     '<h3>Catalogue order</h3><p>Algebras are ordered by semisimple rank, dimension and Cartan type, then by the number of u(1) factors. Within each algebra, matter spectra are ordered by total real dimension of the Lorentz × gauge field representation, including multiplicities. Equal dimensions are resolved by the exact canonical representation labels and symbolic metadata.</p><p>For example, the SM field representation has dimension 184. Adding a real singlet, a complex singlet or a second Higgs doublet gives 185, 186 or 188. This counts the recorded field components, not on-shell polarizations. Gauge connections are already specified by the algebra.</p>'+
     '<h3>Display and diagrams</h3><p>The notation selector changes how a representation is displayed, not how it is stored. Choose Dimensions, Dynkin labels, Young diagrams or Compare notations to see the alternatives together. Young diagrams are available for A-series representations; an unavailable diagram does not mean the representation is unknown. The small Dynkin diagrams in column headings describe the gauge algebra, not an individual matter representation.</p>'+
     '<h3>SM shorthand</h3><p>We use <span class="math">R<sub>SM</sub> = F<sub>SM</sub> ⊕ H<sub>SM</sub></span> to avoid repeating the SM matter content in every theory. F<sub>SM</sub> contains three generations of left-handed Weyl fermions, and H<sub>SM</sub> is one complex Higgs doublet. No right-handed neutrino is included. Gauge connections are already implied by the algebra and are not additional matter rows.</p><p>The supersymmetric baseline <span class="math">R<sub>MSSM</sub></span> replaces R<sub>SM</sub>; it is not added to it. Its chiral multiplets each contain one complex scalar and one left-handed Weyl fermion.</p><details id="sm-reference"><summary>SM matter table</summary>'+templateTable(data.templates.R_SM)+'</details>'+
     '<details id="mssm-reference"><summary>MSSM matter table</summary><p>The MSSM contains three chiral matter families, two Higgs chiral multiplets and the gauge-adjoint gauginos.</p>'+templateTable(data.templates.R_MSSM)+'</details>'+
     '<p><a href="https://github.com/bastoscostadavi/bsm-atlas/blob/main/atlas/FIELD_CONTENT_CONVENTIONS.md">Full conventions ↗</a></p>')+'</div>';}

   function propertiesGuide(){return '<div class="properties-guide">'+conventionSubsections(`
     <p>The quantities shown in each theory are calculated from its recorded gauge algebra, matter representations and multiplicities.</p>
     <h3>Perturbative anomalies</h3>
     <p>In four dimensions, these anomalies come from chiral fermions. The sums run over independent left-handed Weyl fields, including multiplicities and representation dimensions under the other gauge factors. Ordinary scalars and vectors contribute zero.</p>
     <p>For each simple factor <span class="math">𝔤<sub>a</sub></span> and Abelian factor <span class="math">u(1)<sub>α</sub></span>, perturbative cancellation requires the following coefficients to vanish:</p>
     <div class="property-formulas" aria-label="Perturbative anomaly cancellation equations">
       <math display="block" aria-label="Pure non-Abelian cubic anomaly: sum over Weyl fields of multiplicity times spectator dimension times cubic index equals zero"><mrow>
         <msub><mi>𝒜</mi><msubsup><mi>𝔤</mi><mi>a</mi><mn>3</mn></msubsup></msub><mo>=</mo>
         <munder><mo>∑</mo><mi>i</mi></munder><msub><mi>n</mi><mi>i</mi></msub><msubsup><mi>D</mi><mi>i</mi><mrow><mo stretchy="false">(</mo><mi>a</mi><mo stretchy="false">)</mo></mrow></msubsup><msub><mi>A</mi><mi>a</mi></msub><mo stretchy="false">(</mo><msub><mi>R</mi><mrow><mi>i</mi><mi>a</mi></mrow></msub><mo stretchy="false">)</mo><mo>=</mo><mn>0</mn>
       </mrow></math>
       <math display="block" aria-label="Mixed non-Abelian squared U1 anomaly: sum of multiplicity times spectator dimension times twice the quadratic index times Abelian charge equals zero"><mrow>
         <msub><mi>𝒜</mi><mrow><msubsup><mi>𝔤</mi><mi>a</mi><mn>2</mn></msubsup><mo>×</mo><msub><mtext>u(1)</mtext><mi>α</mi></msub></mrow></msub><mo>=</mo>
         <munder><mo>∑</mo><mi>i</mi></munder><msub><mi>n</mi><mi>i</mi></msub><msubsup><mi>D</mi><mi>i</mi><mrow><mo stretchy="false">(</mo><mi>a</mi><mo stretchy="false">)</mo></mrow></msubsup><mn>2</mn><msub><mi>T</mi><mi>a</mi></msub><mo stretchy="false">(</mo><msub><mi>R</mi><mrow><mi>i</mi><mi>a</mi></mrow></msub><mo stretchy="false">)</mo><msub><mi>q</mi><mrow><mi>i</mi><mi>α</mi></mrow></msub><mo>=</mo><mn>0</mn>
       </mrow></math>
       <math display="block" aria-label="Abelian cubic and mixed anomaly: sum of multiplicity times full representation dimension times three Abelian charges equals zero, allowing repeated factors"><mrow>
         <msub><mi>𝒜</mi><mrow><msub><mtext>u(1)</mtext><mi>α</mi></msub><mo>×</mo><msub><mtext>u(1)</mtext><mi>β</mi></msub><mo>×</mo><msub><mtext>u(1)</mtext><mi>γ</mi></msub></mrow></msub><mo>=</mo>
         <munder><mo>∑</mo><mi>i</mi></munder><msub><mi>n</mi><mi>i</mi></msub><msub><mi>D</mi><mi>i</mi></msub><msub><mi>q</mi><mrow><mi>i</mi><mi>α</mi></mrow></msub><msub><mi>q</mi><mrow><mi>i</mi><mi>β</mi></mrow></msub><msub><mi>q</mi><mrow><mi>i</mi><mi>γ</mi></mrow></msub><mo>=</mo><mn>0</mn>
       </mrow></math>
       <math display="block" aria-label="Mixed gravitational U1 anomaly: sum of multiplicity times full representation dimension times Abelian charge equals zero"><mrow>
         <msub><mi>𝒜</mi><mrow><msup><mtext>grav</mtext><mn>2</mn></msup><mo>×</mo><msub><mtext>u(1)</mtext><mi>α</mi></msub></mrow></msub><mo>=</mo>
         <munder><mo>∑</mo><mi>i</mi></munder><msub><mi>n</mi><mi>i</mi></msub><msub><mi>D</mi><mi>i</mi></msub><msub><mi>q</mi><mrow><mi>i</mi><mi>α</mi></mrow></msub><mo>=</mo><mn>0</mn>
       </mrow></math>
     </div>
     <p>Here <span class="math">n<sub>i</sub></span> is the number of copies, <span class="math">R<sub>ia</sub></span> the representation under factor a, and <span class="math">q<sub>iα</sub></span> its Abelian charge. <span class="math">D<sub>i</sub> = ∏<sub>b</sub> dim R<sub>ib</sub></span> includes every simple factor; <span class="math">D<sub>i</sub><sup>(a)</sup> = ∏<sub>b≠a</sub> dim R<sub>ib</sub></span> includes only spectator factors. The indices α, β, γ may coincide.</p>
     <p><span class="math">A<sub>a</sub></span> is the cubic index, normalized to 1 on an SU(N) fundamental for N ≥ 3; algebras without a cubic invariant have an identically zero first equation. The quadratic index uses long roots of squared length 2, giving <span class="math">2T = 1</span> for an SU(N) fundamental. Thus a Weyl SU(2) doublet with q = 1 contributes 1 to the second equation; a scalar contributes zero. All arithmetic is exact.</p>
     <p><strong>Vanish</strong> means all checked coefficients are zero, including spectra with no chiral fermions. <strong>Nonzero</strong> means at least one coefficient cannot vanish. For symbolic charge families, <strong>Cancellation conditions</strong> gives the equations that the charges must satisfy within their stated domain.</p>
     <h3>Renormalizable operators</h3>
     <p>We count independent Hermitian, Lorentz- and gauge-invariant operators of mass dimension at most four with freely variable real coefficients, before field-basis redefinitions. We denote this count by <span class="math">N<sub>ops</sub></span>. Matter kinetic terms are canonically normalized, and all additional symmetries are accidental.</p>
     <p>The script finds gauge singlets in scalar products of degrees one through four, fermion bilinears and scalar–fermion–fermion products. Representation characters, symmetric powers and identical-field statistics determine the independent contractions, including flavor multiplicities. Each independent flavor component and gauge contraction is counted. A self-adjoint operator counts once. A complex operator O with an unconstrained complex coefficient contributes two Hermitian operators, <span class="math">O + O†</span> and <span class="math">i(O − O†)</span>, corresponding to the real and imaginary parts of its coefficient.</p>
     <p>Gauge kinetic operators, including Abelian kinetic mixing, and one theta term per simple non-Abelian factor are included. Fixed matter kinetic terms, vacuum energy, gravity and Abelian theta terms are excluded.</p>
     <h3>Physical parameters</h3>
     <p>Field-basis changes can relate different coefficients describing the same theory. We remove these redundant directions at generic couplings:</p>
     <div class="property-formulas"><math display="block" aria-label="Physical parameters equal the renormalizable operator count minus the generic orbit rank, or the operator count minus the dimension of the basis group plus the dimension of its stabilizer"><mrow><msub><mi>N</mi><mtext>physical</mtext></msub><mo>=</mo><msub><mi>N</mi><mtext>ops</mtext></msub><mo>−</mo><msub><mi>r</mi><mtext>generic</mtext></msub><mo>=</mo><msub><mi>N</mi><mtext>ops</mtext></msub><mo>−</mo><mi mathvariant="normal">dim</mi><mspace width="0.2em"/><mi>F</mi><mo>+</mo><mi mathvariant="normal">dim</mi><mspace width="0.2em"/><mi>H</mi></mrow></math></div>
     <p>F contains the allowed continuous basis changes: U(n) rotations among identical Weyl fermions, orthogonal, unitary or symplectic scalar rotations, and translations of neutral real scalars. H is the subgroup leaving generic couplings unchanged. These surviving accidental symmetries remove no parameters.</p>
     <p>The script constructs the infinitesimal action on the coupling tensors and computes its generic rank. Mass diagonalization and other standard forms fix part of the basis; the remaining rank is established by matching exact matrix-minor and stabilizer bounds, or by symbolic elimination. Chiral rephasings act on theta angles as well as masses and Yukawas. Free Abelian kinetic redundancies are removed in the flat-space convention. Each displayed value comes from an exact calculation of this rank.</p>
     <p>These counts describe generic couplings; special degeneracies or imposed coupling relations define different families. Counts are recalculated from the recorded fields when the atlas is rebuilt.</p>
     <div class="property-table-wrap"><table class="property-reference-table" aria-label="Reference checks of renormalizable operator and physical parameter counts"><thead><tr><th scope="col">Theory</th><th scope="col">Renormalizable operators</th><th scope="col">Physical</th></tr></thead><tbody>
       <tr><th scope="row">Standard Model</th><td>61</td><td>19</td></tr>
       <tr><th scope="row">SM + one real scalar singlet</th><td>67</td><td>24</td></tr>
       <tr><th scope="row">SM + three sterile Weyl fermions</th><td>91</td><td>37</td></tr>
       <tr><th scope="row">SM + a second Higgs doublet, general Yukawas</th><td>127</td><td>80</td></tr>
     </tbody></table></div>
     <p>Further reading: <a href="https://arxiv.org/abs/0802.0634">anomalies ↗</a>, <a href="https://renatofonseca.net/sym2int/">interaction counting ↗</a> and <a href="https://arxiv.org/abs/1504.07549">physical parameter counting ↗</a>.</p>
   `)+'</div>';}
   function sourcesLink(page){
     const p=new URLSearchParams();
     if(state.paperQuery.trim())p.set('search',state.paperQuery.trim());
     if(state.paperYear)p.set('year',state.paperYear);
     if(page>1)p.set('page',page);
     return '#sources'+(p.size?'?'+p:'');
   }
   function sources(){
     const searched=Boolean(state.paperQuery.trim()||state.paperYear);
     const prepared=data._store?.paperResults;
     const papers=prepared?prepared.rows:findPapers(orderedPapers,{q:state.paperQuery,year:state.paperYear});
     const total=prepared?prepared.total:papers.length;
     const pages=prepared?prepared.pages:Math.max(1,Math.ceil(total/papersPerPage));
     state.paperPage=prepared?prepared.page:Math.min(Math.max(1,state.paperPage),pages);
     const offset=(state.paperPage-1)*papersPerPage,visible=prepared?papers:papers.slice(offset,offset+papersPerPage);
     const count=(pages>1?(offset+1)+'–'+(offset+visible.length)+' of ':'')+total+' '+(total===1?'paper':'papers');
     const years=data._store?[...data._store.manifest.years]:[...new Set(orderedPapers.map(p=>arxivDate(p)?.year).filter(Boolean).map(String))];
     if(state.paperYear&&!years.includes(state.paperYear))years.push(state.paperYear);
     years.sort((a,b)=>Number(b)-Number(a));
     const pagination=pages>1?'<nav class="paper-pagination" aria-label="Bibliography pages">'+
       (state.paperPage>1?'<a href="'+esc(sourcesLink(state.paperPage-1))+'" rel="prev">← Previous</a>':'<span aria-disabled="true">← Previous</span>')+
       '<span>Page '+state.paperPage+' of '+pages+'</span>'+
       (state.paperPage<pages?'<a href="'+esc(sourcesLink(state.paperPage+1))+'" rel="next">Next →</a>':'<span aria-disabled="true">Next →</span>')+'</nav>':'';
     return '<section id="sources"><p class="section-note">Search papers by title, author or arXiv ID and find their linked atlas theories.</p>'+
       '<form id="paper-search-form" class="toolbar paper-search" role="search" aria-label="Bibliography search">'+
       '<label class="search-label"><span class="sr-only">Title, author or arXiv identifier</span><input type="search" id="paper-search" placeholder="Title, author or arXiv identifier" value="'+esc(state.paperQuery)+'"></label>'+
       '<label class="paper-year"><span class="sr-only">Year of first arXiv submission</span><select id="paper-year"><option value="">All years</option>'+years.map(year=>'<option value="'+esc(year)+'"'+(state.paperYear===year?' selected':'')+'>'+esc(year)+'</option>').join('')+'</select></label>'+
       '<button class="search-button" type="submit">Search</button></form>'+
       '<div id="paper-results" role="region" tabindex="-1" aria-label="Bibliography results">'+(!searched?'<p class="empty">Search by title, author or arXiv identifier, or choose a year.</p>':
         '<div class="results-bar"><span>'+count+(total?' · Oldest first':'')+'</span><a href="#sources">Clear search</a></div>'+
         (!total?'<p class="empty">No papers match your search. Try another title, author, arXiv identifier or year.</p>':
           '<div class="source-list">'+visible.map(p=>'<article class="paper-item"><h2 class="paper-title"><a href="'+esc(sourceURL(p))+'" target="_blank" rel="noopener noreferrer">'+esc(p.title)+' ↗</a></h2>'+
             '<p class="reference-meta">'+esc(p.authors)+'</p><p class="paper-meta">'+paperDate(p)+(p.arxiv?'<span>arXiv:'+esc(p.arxiv)+'</span>':'')+'</p>'+
             (p.entryIds.length?'<details class="paper-entries"><summary>'+p.entryIds.length+' atlas '+(p.entryIds.length===1?'theory':'theories')+'</summary><ul>'+orderedEntryIds(p.entryIds).map(id=>'<li><a href="#theory/'+esc(encodeURIComponent(id))+'">'+esc(entryById.get(id)?.name||id)+'</a></li>').join('')+'</ul></details>':'<p class="reference-meta">No linked atlas theories.</p>')+
             '</article>').join('')+'</div>'+pagination))+'</div></section>';
   }
   function authorsLink(page=1,id=state.author){
     const p=new URLSearchParams();if(state.authorQuery)p.set('search',state.authorQuery);if(page>1)p.set('page',page);
     return (id?'#author/'+encodeURIComponent(id):'#authors')+(p.size?'?'+p:'');
   }
   function authors(){
     const result=data._store?.authorResults||{rows:[],total:0,pages:1,page:1};
     state.authorPage=result.page;
     const pager=result.pages>1?'<nav class="paper-pagination" aria-label="Author pages">'+
       (result.page>1?'<a rel="prev" href="'+esc(authorsLink(result.page-1))+'">← Previous</a>':'<span aria-disabled="true">← Previous</span>')+
       '<span>Page '+result.page+' of '+result.pages+'</span>'+
       (result.page<result.pages?'<a rel="next" href="'+esc(authorsLink(result.page+1))+'">Next →</a>':'<span aria-disabled="true">Next →</span>')+'</nav>':'';
     const sourceLink=source=>/^https:\/\/[^\s]+$/i.test(source?.url||'')?'<a href="'+esc(source.url)+'" target="_blank" rel="noopener noreferrer">'+esc(source.title||'Source paper')+' ↗</a>':esc(source?.title||'');
     if(state.author){
       const a=result.author;
       if(!a)return '<section id="authors"><a href="'+esc(authorsLink(1,''))+'">← All authors</a><p class="empty">This author listing is not available in this snapshot.</p></section>';
       const metadata=a.orcid?'<a href="https://orcid.org/'+esc(encodeURIComponent(a.orcid))+'">ORCID '+esc(a.orcid)+' ↗</a>':'';
       return '<section id="authors"><a class="author-back" href="'+esc(authorsLink(1,''))+'">← All authors</a><header class="author-heading"><h2>'+esc(a.name)+'</h2>'+(metadata?'<p class="reference-meta">'+metadata+'</p>':'')+'</header>'+
         '<p class="section-note">'+a.entryCount+' atlas '+(a.entryCount===1?'theory':'theories')+'</p>'+
         '<div id="author-results" tabindex="-1" role="region" aria-label="Theories by this author"><div class="author-credits">'+result.rows.map(row=>'<article class="author-credit"><h3><a href="#theory/'+esc(encodeURIComponent(row.entry_id))+'">'+esc(row.entry_name)+'</a></h3><p class="paper-meta">'+(row.date?'<time datetime="'+esc(row.date)+'">'+esc(row.date)+'</time>':'<span>Date not recorded</span>')+'</p>'+
           (row.source?.title?'<p class="author-source">'+sourceLink(row.source)+'</p>':'')+'</article>').join('')+'</div>'+pager+'</div></section>';
     }
     return '<section id="authors"><p class="section-note">Authors of atlas theories.</p>'+
       '<form id="author-search-form" class="toolbar paper-search" role="search" aria-label="Author search"><label class="search-label"><span class="sr-only">Author name</span><input id="author-search" type="search" placeholder="Author name" value="'+esc(state.authorQuery)+'"></label><button type="submit" class="search-button">Search</button></form>'+
       '<div id="author-results" tabindex="-1" role="region" aria-label="Author results"><div class="results-bar"><span>'+result.total+' '+(result.total===1?'author':'authors')+'</span>'+(state.authorQuery?'<a href="#authors">Clear search</a>':'')+'</div>'+
       (result.total?'<div class="author-list">'+result.rows.map(a=>'<article class="author-item"><div><h2><a href="'+esc(authorsLink(1,a.id))+'">'+esc(a.name)+'</a></h2>'+'</div><p class="paper-meta"><span>'+a.entryCount+' atlas '+(a.entryCount===1?'theory':'theories')+'</span></p></article>').join('')+'</div>'+pager:'<p class="empty">'+(state.authorQuery?'No authors match this search. Try another recorded name or initials.':'No theory authors are available in this snapshot.')+'</p>')+'</div>'+
       '<p class="author-downloads"><a href="'+esc(downloadLink('authors'))+'" download>Authors · CSV ↘</a><a href="'+esc(downloadLink('entry-authors'))+'" download>Theory authors · CSV ↘</a></p></section>';
   }
   function atlasIntroduction(){
     const section=(key,title,body)=>'<details class="conventions-section" id="atlas-'+key+'"><summary><h2 class="conventions-heading" id="atlas-'+key+'-heading">'+title+'</h2></summary><div class="conventions-content">'+body+'</div></details>';
     return section('what','What is the atlas?','<p>Gauge symmetry and the representations of matter are the defining ingredients of the Standard Model. It can seem ungainly, even arbitrary, in its particulars, yet beautiful in its workings: gauge anomalies cancel exactly, and its dynamics span confinement, spontaneous symmetry breaking and weakly coupled scattering. In its minimal form, with massless neutrinos, the theory has just 19 free parameters, yet makes infinitely many predictions once their values are fixed. BSM Atlas takes these defining ingredients as a starting point for charting theories beyond the Standard Model. Each theory gives the gauge algebra, the Lorentz and gauge representations of the matter fields, and their multiplicities, using a common notation and linking to the papers in which they are studied.</p>')+
       section('how','How we built it','<p>We construct the atlas by ingesting arXiv papers, extracting complete gauge–matter specifications and expressing them in common conventions. Papers studying the same structure are linked to one theory. The <a href="#conventions/problems">Problems</a> and <a href="#conventions/mechanisms">Mechanisms</a> filters help navigate this space through keywords mentioned in linked papers’ titles and abstracts.</p>')+
       section('why','Why we built it','<p>In particle physics, individual theories often play a secondary role. Many serve to illustrate a general mechanism, and the simplest theory that exhibits it is usually the most convenient choice. This reflects an economy of attention. Studying a single one in depth can take a paper, and expert time is scarce, so the field tends to reward ideas that reach beyond any one case and organize many into broader classes. AI attention, by contrast, scales with compute, and may change the best strategy for exploring the landscape. Once any theory can be studied with ease, theories themselves can move to the center of how we explore physics beyond the Standard Model: write one down, work it out in detail, and see where it leads. Some lessons may only be learned this way, from complex theories no one had the time to study, in regions of the landscape that remain unexplored. The atlas is where that exploration begins: a map of those humans have already written down.</p>')+
       section('applications','Prospective applications',
         '<h3><a href="https://github.com/bastoscostadavi/bsm-ai-search">BSM AI Search</a></h3><p>AI agents would start from atlas theories, propose new theories and study them: constructing interactions, exploring parameter spaces, calculating observables and confronting them with data. The hope is to reach regions of the landscape no one has explored, uncover new mechanisms and, perhaps, find something surprising: a theory in which the ingredients that solve one problem also solve the others, leaving so little to arrange by hand that we might wonder whether nature made the same choice.</p>'+
         '<h3><a href="https://github.com/bastoscostadavi/bsm-foundation-model">BSM Foundation Model</a></h3><p>The effects of new physics may be small in each measurement, but a common underlying theory relates departures from Standard Model predictions across all of them. Their collective pattern may reveal a signal hidden in individual observations. Atlas theories would label simulations across theories, parameters and experiments, and a network trained on them would learn to infer the underlying gauge algebra and matter from data.</p>'+
         '<h3><a href="https://github.com/bastoscostadavi/bsm-benchmark">BSM Benchmark</a></h3><p>The atlas and its papers would become a reproducible test of AI systems on BSM research. Each task supplies a theory and asks a question that one of its linked papers has already answered.</p>');
   }
   function propertyFilterControls(){
     // One row of equally styled fields; changes apply at once (Enter also submits).
     const range=(key,label)=>'<div class="filter-field parameter-range" role="group" aria-labelledby="'+key+'-range-label"><span class="filter-label" id="'+key+'-range-label">'+label+'</span><div>'+['Min','Max'].map((bound,i)=>'<label><span class="sr-only">'+(i?'Maximum':'Minimum')+' '+label.toLowerCase()+'</span><input type="text" inputmode="numeric" pattern="[0-9]*" id="'+key+bound+'" placeholder="'+bound+'" value="'+esc(state[key+bound])+'"></label>').join('<span aria-hidden="true">–</span>')+'</div></div>';
     const anomaly='<label class="filter-field anomaly-filter"><span class="filter-label">Anomaly-free</span><select id="anomaly-free" title="Yes: checked perturbative anomalies vanish. No: a checked coefficient is nonzero. Not selected: all statuses.">'+[['','Any'],['1','Yes'],['0','No']].map(([value,label])=>'<option value="'+value+'"'+(state.anomalyFree===value?' selected':'')+'>'+label+'</option>').join('')+'</select></label>';
     const semisimple='<label class="semisimple-toggle" title="Compare semisimple parts with u(1) factors omitted"><input id="semisimple-only" type="checkbox"'+(['algebras','cores'].includes(level())?' checked':'')+'><span>Semisimple part only</span></label>';
     return '<form id="property-filter-form" class="property-filters" aria-label="Property filters">'+anomaly+range('physical','Physical parameters')+semisimple+'<button type="submit" class="sr-only">Apply filters</button></form>';
   }
   function catalogue(filterPanelOpen){
     const current=level(),isCores=current==='cores',isAlgebras=current==='algebras',isFullAlgebras=current==='full-algebras',isGauge=isAlgebras||isFullAlgebras;
     const semisimpleOnly=isAlgebras||isCores;
     const csvLabel=isAlgebras?'All semisimple algebras':isFullAlgebras?'All full gauge algebras':isCores?'All semisimple matter spectra':'All theories';
     const csvKey=isAlgebras?'semisimple-algebras':isFullAlgebras?'full-gauge-algebras':isCores?'nonabelian-cores':'field-catalogue';
     const csvDescription=isGauge?'One row per gauge algebra.':isCores?'One row per semisimple matter spectrum.':'One row per theory, with its exact specification.';
     const connectionCount=state.connections.problems.length+state.connections.mechanisms.length;
     const active=['algebra','paper','abelianRank','anomalyFree'].filter(k=>state[k]).length+connectionCount+Number(!!(state.physicalMin||state.physicalMax));
     const filtersOpen=filterPanelOpen??Boolean(active||semisimpleOnly);
     const filterFooter='<div class="filter-footer">'+
       (connectionExplorer?'<p class="connection-scope">Problems and mechanisms are topics mentioned in linked papers’ titles and abstracts. Theories must connect to every selection; matches may come from different papers.</p>':'')+
       '<button type="button" class="text-button" data-clear-filters'+(active||semisimpleOnly?'':' disabled')+'>Clear filters</button></div>';
     const p=paperById.get(state.paper);
     const core=coreById.get(state.core);
     const fullAlgebra=fullAlgebraById.get(state.fullAlgebra);
     const algebra=algebraById.get(core?.semisimpleId||state.semisimple);
     const context=state.fullAlgebra?'<span class="math">'+math(fullAlgebra?.algebra||'Full algebra not found')+'</span>':state.core?'<span class="math">'+math(core?.algebra||'Core not found')+'</span>':state.semisimple?'<span class="math">'+math(algebra?.algebra||'Algebra not found')+'</span>':'';
     const descriptions={
       algebras:'The semisimple part of the gauge algebra, with u(1) factors and matter representations omitted.',
       'full-algebras':'Gauge algebras, with matter representations omitted.',
       cores:'The semisimple part of the gauge algebra and its matter representations, with u(1) factors omitted.',
       entries:'Gauge algebras and matter representations'};
     return '<div class="catalogue-view-controls"><p class="section-note">'+descriptions[current]+'</p></div>'+(context?'<p class="layer-context">'+context+'</p>':'')+'<div class="toolbar" role="search" aria-label="Catalogue search"><label class="search-label"><span class="sr-only">Catalogue search</span><input type="search" id="entry-search" placeholder="Gauge algebra, representation, theory or paper" value="'+esc(state.q)+'"></label>'+
       '<details class="filter-panel"'+(filtersOpen?' open':'')+'><summary>Filters'+(active?' · '+active:'')+'</summary><div class="filter-fields">'+propertyFilterControls()+(connectionExplorer?connectionExplorer.catalogueFilters(state.connections):'')+filterFooter+'</div></details>'+
       '<details class="download-menu"><summary>Download</summary><div><p class="download-note">Complete datasets. Current search and filters are not applied.</p><a href="'+esc(downloadLink(csvKey))+'" download><strong>'+csvLabel+' · CSV'+(downloadLink(csvKey).endsWith('.gz')?' (gzip)':'')+'</strong><span>'+csvDescription+'</span></a><a href="'+esc(downloadLink('catalogue'))+'" download><strong>Complete catalogue · JSON'+(downloadLink('catalogue').endsWith('.gz')?' (gzip)':'')+'</strong><span>All theory specifications and paper references.</span></a><a href="'+esc(downloadLink('sqlite'))+'" download><strong>Catalogue database · SQLite'+(downloadLink('sqlite').endsWith('.gz')?' (gzip)':'')+'</strong><span>All theories and references in a relational database.</span></a><a href="'+esc(downloadLink('authors'))+'" download><strong>Authors · CSV'+(downloadLink('authors').endsWith('.gz')?' (gzip)':'')+'</strong><span>Human and AI author identities.</span></a><a href="'+esc(downloadLink('entry-authors'))+'" download><strong>Theory authors · CSV'+(downloadLink('entry-authors').endsWith('.gz')?' (gzip)':'')+'</strong><span>Theory authorship roles, dates and evidence.</span></a><p class="download-note">Problem and mechanism annotations are not included.</p></div></details></div>'+
       (p?'<div class="selected-paper">'+paperDate(p)+'<a href="'+esc(sourceURL(p))+'" target="_blank" rel="noopener noreferrer">'+esc(p.title)+' ↗</a></div>':'')+
       '<div class="results-bar"><span id="result-count"></span><span class="display-toggle" role="group" aria-label="Display">'+[['map','Map'],['list','List']].map(([value,label])=>'<button type="button" class="text-button" data-display="'+value+'" aria-pressed="'+(state.display===value)+'">'+label+'</button>').join('')+'</span></div>'+
       '<div id="model-entries" aria-label="Theories"></div>';
   }
   function mapYears(){
     if(data._store)return [];
     return data.entries.map(e=>{const years=(e.paperIds||[]).map(id=>arxivDate(paperById.get(id)||{})?.year).filter(Number.isFinite);return years.length?Math.min(...years):null;});
   }
   let mapView=null;
   function resultCount(entries){
     const matched=new Set(entries.map(e=>e.id)),groups=list=>(list||[]).filter(g=>g.entryIds.some(id=>matched.has(id))).length;
     const n=level()==='algebras'?groups(data.semisimpleAlgebras):level()==='full-algebras'?groups(data.fullAlgebras):level()==='cores'?groups(data.cores):entries.length;
     const [one,many]={algebras:['semisimple part','semisimple parts'],'full-algebras':['full gauge algebra','full gauge algebras'],cores:['semisimple matter spectrum','semisimple matter spectra'],entries:['theory','theories']}[level()];
     return n+' '+(n===1?one:many);
   }
   // Map clicks drill down within the current page and display, keeping filters.
   // A spike selects its model (lighting its whole chain); clicking it again
   // clears the selection, and switching to List opens the selected model.
   function pin(id){
     id=entryById.get(id)?.id||'';state.pin=id&&id!==state.pin?id:'';url();mapView?.select?.(state.pin||null);
     document.getElementById('result-count').textContent=resultCount(currentEntries());
   }
   function renderMapInteraction(){
     const previousCanvas=document.querySelector?.('.atlas-map canvas');
     const top=previousCanvas?.getBoundingClientRect().top;
     const hadFocus=previousCanvas&&document.activeElement===previousCanvas;
     render();
     const canvas=document.querySelector?.('.atlas-map canvas');
     if(!canvas||top===undefined)return;
     // The scope and filter controls can change height above the map.
     // Keep the canvas in the same place in the viewport.
     const offset=canvas.getBoundingClientRect().top-top;
     if(Math.abs(offset)>=1)root.scrollBy(0,offset);
     if(hadFocus)canvas.focus({preventScroll:true});
   }
   function restoreCatalogue(){
     Object.assign(state,Object.fromEntries(catalogueFilterKeys.map(key=>[key,''])),{open:'',pin:'',solo:false,core:'',fullAlgebra:'',semisimple:'',panel:'overview',limit:20});
     state.connections.problems=[];state.connections.mechanisms=[];url();
     if(state.display==='map')renderMapInteraction();
     else render();
   }
   function mapNavigate(hash){
     const theoryPrefix='#theory/';
     if(hash.startsWith(theoryPrefix))return pin(decodeURIComponent(hash.slice(theoryPrefix.length)));
     let [target,query='']=hash.slice(1).split('?');const extra=Object.fromEntries(new URLSearchParams(query));
     if(target==='full-algebras'&&level()==='entries')target='theories';
     if(target==='full-algebras'&&level()==='algebras')target='catalogue';
     if(target==='full-algebras'&&level()==='cores'){target='algebra/'+encodeURIComponent(extra.semisimple);delete extra.semisimple;}
     const next=browseLink(target,extra);
     if(next===location.hash)return;
     history.pushState(null,'',next);
     route();renderMapInteraction();
   }
   function mapDisplay(entries){
     document.getElementById('result-count').textContent=resultCount(entries);
     const key=document.getElementById('notation-key');if(key)key.hidden=true;
     const holder=document.getElementById('model-entries');
     if(!root.AtlasMap){holder.innerHTML='<p class="empty">Map unavailable.</p>';return;}
     const store=data._store?.mapData||{};
     try{mapView=root.AtlasMap.mount(holder,{data,selected:entryById.get(state.pin)?.id||null,firstYears:store.firstYears||mapYears(),dimensions:store.dimensions||[],
       mode:['algebras','full-algebras'].includes(level())?'forces':'matter',semisimpleOnly:['algebras','cores'].includes(level()),
       highlight:entries.length===data.entries.length?null:new Set(entries.map(e=>e.id)),
       scope:{semisimple:state.semisimple,fullAlgebra:state.fullAlgebra,core:state.core},navigate:mapNavigate,resetSelection:restoreCatalogue});}
     catch(error){holder.innerHTML='<p class="empty" role="alert">'+esc(error.message)+'</p>';}
   }
   function render(filterPanelOpen){
     if(defer(()=>render(filterPanelOpen)))return;
     const titles={catalogue:'Forces and Matter',atlas:'The atlas',sources:'Papers',authors:'Authors',conventions:'Conventions',problems:'Problems',mechanisms:'Mechanisms'};
     document.getElementById('page-title').textContent=state.view==='catalogue'?(level()==='algebras'||level()==='full-algebras'?'Forces':'Forces and Matter'):titles[state.view];
     const key=document.getElementById('notation-key');
     if(key)key.hidden=state.view!=='catalogue'||level()!=='entries'||!state.open;
     const content=document.getElementById('view-content');
     content.className=state.view+'-view';
     content.innerHTML=connectionExplorer&&['problems','mechanisms'].includes(state.view)?connectionExplorer.page(state.connections):state.view==='problems'?(problemExplorer?(state.problem?problemExplorer.problem(state.problem,state.problemQuery,state.problemLimit):problemExplorer.overview()):'<p class="empty">Problem preview unavailable.</p>'):state.view==='atlas'?atlasIntroduction():state.view==='sources'?sources():state.view==='authors'?authors():state.view==='conventions'?conventions():catalogue(filterPanelOpen);
     if(state.view==='catalogue')rows();else updateCatalogueNavigation();
     if(state.view==='conventions'){if(state.conventionsSection){const section=document.getElementById(conventionIds[state.conventionsSection]);if(section)section.open=true;section?.scrollIntoView?.({block:'start'});section?.querySelector?.('summary')?.focus?.({preventScroll:true});}else root.scrollTo?.({top:0});}
     root.AtlasDiagrams?.render(document);
     if(document.querySelectorAll)document.querySelectorAll('.site-header nav > a').forEach(a=>{if(!['nav-forces','nav-matter'].includes(a.id))a.setAttribute('aria-current',a.getAttribute('href')==='#'+state.view?'page':'false');});
   }
   function refreshCatalogueFilters(){
     url();
     if(defer(refreshCatalogueFilters,{keepResults:true}))return;
     const panel=document.querySelector?.('.filter-panel');
     const focused=document.activeElement;
     const {scrollX,scrollY}=root;
     const pickers=new Map(Array.from(panel?.querySelectorAll('.connection-picker')||[],picker=>[
       picker.dataset.picker,{open:picker.open,scrollTop:picker.querySelector('.connection-picker-options').scrollTop}
     ]));
     render(panel?.open);
     document.querySelectorAll?.('.filter-panel .connection-picker').forEach(picker=>{
       const previous=pickers.get(picker.dataset.picker);
       if(!previous)return;
       picker.open=previous.open;
       picker.querySelector('.connection-picker-options').scrollTop=previous.scrollTop;
     });
     if(focused&&panel?.contains(focused)){
       const {connectionKind}=focused.dataset;
       const replacement=connectionKind
         ? Array.from(document.querySelectorAll('input[data-connection-kind]')).find(input=>input.dataset.connectionKind===connectionKind&&input.value===focused.value)
         : focused.id&&document.getElementById(focused.id);
       if(focused.hasAttribute('data-clear-filters'))document.querySelector('.filter-panel > summary')?.focus({preventScroll:true});
       else replacement?.focus?.({preventScroll:true});
     }
     if(scrollY!==root.scrollY||scrollX!==root.scrollX)root.scrollTo(scrollX,scrollY);
   }
   function refreshConnections(){
     if(state.view==='catalogue'){refreshCatalogueFilters();return;}
     url();
     if(defer(refreshConnections))return;
     const results=document.getElementById('connection-results'),selection=document.getElementById('connection-selection');
     if(results)results.innerHTML=connectionExplorer.results(state.connections);
     if(selection)selection.outerHTML=connectionExplorer.chips(state.connections);
     const link=document.querySelector?.('.connection-intro>a');
     link?.setAttribute('href',connectionExplorer.catalogueURL(state.connections));
   }
   function start(){
     route();render();
     const content=document.getElementById('view-content');
     async function loadEvidence(holder,page=1){
       if(!data._store)return;
       const {evidenceKind:kind,evidenceEntry:entry,evidenceTerm:term}=holder.dataset;
       holder.innerHTML='<p class="subtle" role="status">Loading references…</p>';
       try{await data._store.loadEvidence(kind,entry,term,page);if(holder.isConnected){const renderer=kind==='problems'?problemExplorer:mechanismExplorer;holder.outerHTML=renderer.evidence(entry,term);}}
       catch(error){if(holder.isConnected){const reload=error instanceof root.AtlasStore.SnapshotChangedError;holder.innerHTML='<p role="alert">'+esc(error.message)+' <button type="button" class="text-button" '+(reload?'data-reload-catalogue':'data-evidence-page="'+page+'"')+'>'+(reload?'Reload catalogue':'Retry')+'</button></p>';}}
     }
     content.addEventListener('toggle',event=>{
       const section=event.target.dataset?.conventionsSection;
       if(section&&state.view==='conventions'){
         if(event.target.open)state.conventionsSection=section;
         else if(state.conventionsSection===section)state.conventionsSection='';
         url();return;
       }
       if(!event.target.open||!data._store)return;
       for(const holder of event.target.querySelectorAll('[data-lazy-evidence]'))if(!holder.dataset.loaded)loadEvidence(holder);
     },true);
     content.addEventListener('click',event=>{
       const target=event.target.closest('[data-evidence-page]');if(target){const holder=target.closest('[data-lazy-evidence]');if(holder){event.preventDefault();loadEvidence(holder,Number(target.dataset.evidencePage));}}
     });

     content.addEventListener('submit',e=>{
       if(e.target.id==='author-search-form'){
         e.preventDefault();state.authorQuery=document.getElementById('author-search').value.trim();state.author='';state.authorPage=1;url();render();return;
       }
       if(e.target.id==='property-filter-form'){
         e.preventDefault();
         const selected=document.getElementById('anomaly-free').value;
         const values={anomalyFree:['1','0'].includes(selected)?selected:''};
         for(const key of propertyFilterKeys.slice(1))values[key]=countBound(document.getElementById(key).value);
         for(const key of ['physical']){
           const maximum=document.getElementById(key+'Max'),invalid=values[key+'Min']&&values[key+'Max']&&BigInt(values[key+'Min'])>BigInt(values[key+'Max']);
           maximum.setCustomValidity(invalid?'Maximum must be at least the minimum.':'');
           if(invalid){maximum.reportValidity();return;}
         }
         Object.assign(state,values,{open:'',limit:20});refreshCatalogueFilters();return;
       }
       if(e.target.id==='problem-search-form'){
         e.preventDefault();state.problemQuery=document.getElementById('problem-search').value.trim();state.problemLimit=20;url();render();return;
       }
       if(e.target.id!=='paper-search-form')return;
       e.preventDefault();
       state.paperQuery=document.getElementById('paper-search').value.trim();
       state.paperYear=document.getElementById('paper-year').value;
       state.paperPage=1;
       url();render();
       document.getElementById('paper-results')?.focus?.({preventScroll:true});
     });
     content.addEventListener('input',e=>{
       if(propertyFilterKeys.includes(e.target.id))document.getElementById('physicalMax')?.setCustomValidity('');
       if(connectionExplorer&&e.target.id==='connection-filter-search'){
         state.connections.filterQuery=e.target.value;document.getElementById('connection-filter-groups').innerHTML=connectionExplorer.filterGroups(state.connections,[state.view]);return;
       }
       if(connectionExplorer&&e.target.id==='connection-model-search'){state.connections.q=e.target.value;state.connections.limit=20;refreshConnections();return;}
       if(e.target.id==='entry-search'){state.q=e.target.value;state.open='';url();if(data._store){root.clearTimeout(entrySearchTimer);entrySearchTimer=root.setTimeout(()=>{if(state.view==='catalogue')rows();},250);}else rows();}});
     content.addEventListener('change',e=>{
       if(['anomaly-free','physicalMin','physicalMax'].includes(e.target.id)){
         const form=document.getElementById('property-filter-form');
         if(form?.requestSubmit)form.requestSubmit();return;
       }
       if(e.target.id==='semisimple-only'){
         const gauge=['algebras','full-algebras'].includes(level());
         state.browse=gauge?(e.target.checked?'algebras':'full-algebras'):(e.target.checked?'cores':'entries');
         state.open='';state.limit=20;refreshCatalogueFilters();return;
       }
       if(connectionExplorer&&e.target.dataset?.connectionKind&&e.target.type==='checkbox'){
         const kind=e.target.dataset.connectionKind,ids=new Set(state.connections[kind]);
         if(e.target.checked)ids.add(e.target.value);else ids.delete(e.target.value);
         state.connections[kind]=[...ids];state.connections.limit=20;state.limit=20;state.open='';
         e.target.closest('label')?.classList.toggle('is-selected',e.target.checked);refreshConnections();return;
       }
     });
     content.addEventListener('click',e=>{
       if(e.target.closest('[data-load-retry]')){render();return;}
       const display=e.target.closest('[data-display]');
       if(display){
         const value=display.dataset.display;
         if(state.display!==value){
           if(value==='map'){state.pin=state.open||state.pin;if(state.solo)state.semisimple='';state.open='';state.solo=false;}
           else if(state.pin){state.open=state.pin;state.panel='overview';}
           state.display=value;url();render();
         }return;
       }
       if(e.target.closest('[data-reload-catalogue]')){root.location.reload();return;}
       const toggle=e.target.closest('[data-entry-toggle]');
       if(toggle){state.open=state.open===toggle.dataset.entryToggle?'':toggle.dataset.entryToggle;if(!state.open)state.solo=false;state.panel='overview';state.referencePage=1;url();rows();document.querySelector?.('[data-entry-toggle="'+toggle.dataset.entryToggle+'"]')?.focus?.({preventScroll:true});return;}
       const referencePage=e.target.closest('[data-reference-page]');
       if(referencePage){state.referencePage=Number(referencePage.dataset.referencePage);rows();return;}

       if(e.target.closest('[data-clear-filters]')){
         for(const key of catalogueFilterKeys)if(key!=='q')state[key]='';
         state.connections.problems=[];state.connections.mechanisms=[];
         if(level()==='algebras')state.browse='full-algebras';
         if(level()==='cores')state.browse='entries';
         state.open='';state.limit=20;
         refreshCatalogueFilters();return;
       }
       const remove=e.target.closest('[data-connection-remove]');
       if(connectionExplorer&&remove){
         const kind=remove.dataset.connectionKind;state.connections[kind]=state.connections[kind].filter(id=>id!==remove.dataset.connectionRemove);
         if(state.view==='catalogue')refreshCatalogueFilters();
         else{url();render();}
         return;
       }
       if(connectionExplorer&&e.target.closest('[data-connection-clear]')){
         state.connections.problems=[];state.connections.mechanisms=[];state.connections.limit=20;state.limit=20;
         if(state.view==='catalogue')refreshCatalogueFilters();
         else{url();render();}
         return;
       }
       if(connectionExplorer&&e.target.closest('[data-connection-more]')){state.connections.limit+=20;refreshConnections();return;}
       const property=e.target.closest('[data-properties]');
       if(property){state.panel=state.open===property.dataset.properties&&state.panel==='properties'?'overview':'properties';state.open=property.dataset.properties;url();rows();return;}
       const attribution=e.target.closest('[data-attribution]');
       if(attribution){state.panel=state.open===attribution.dataset.attribution&&state.panel==='attribution'?'overview':'attribution';state.open=attribution.dataset.attribution;url();rows();return;}
       const mechanisms=e.target.closest('[data-mechanisms]');
       if(mechanisms){state.panel=state.open===mechanisms.dataset.mechanisms&&state.panel==='mechanisms'?'overview':'mechanisms';state.open=mechanisms.dataset.mechanisms;url();rows();return;}
       if(e.target.closest('[data-problem-more]')){state.problemLimit+=20;render();return;}
       const problems=e.target.closest('[data-problems]');
       if(problems){state.panel=state.open===problems.dataset.problems&&state.panel==='problems'?'overview':'problems';state.open=problems.dataset.problems;url();rows();return;}
       const open=e.target.closest('[data-open]');
       if(e.target.closest('[data-more]')){state.limit+=20;rows();return;}
       const base=e.target.closest('[data-baseline]');
       if(base){state.baselineOpen[base.dataset.baseline]=!state.baselineOpen[base.dataset.baseline];rows();return;}
       if(open){
         const same=state.open===open.dataset.open&&state.panel==='references';
         state.open=open.dataset.open;
         state.panel=same?'overview':'references';state.referencePage=1;
         url();rows();
       }else if(e.target.closest('[data-close]')){state.panel='overview';url();rows();}
       else if(e.target.closest('[data-reset]'))restoreCatalogue();
     });
     // One floating card for representation details, positioned in the
     // viewport so scrolling table wrappers never clip it.
     let repCard=null;
     const hideRep=()=>{if(repCard)repCard.hidden=true;};
     const showRep=target=>{
       const cell=target?.closest?.('.rep-hover'),source=cell?.querySelector?.('.rep-card');if(!source||!document.body)return hideRep();
       if(!repCard){repCard=document.createElement('div');repCard.className='rep-tooltip';repCard.setAttribute('role','tooltip');document.body.appendChild(repCard);}
       repCard.innerHTML=source.innerHTML;repCard.hidden=false;
       const box=cell.getBoundingClientRect(),w=repCard.offsetWidth,h=repCard.offsetHeight,vw=root.innerWidth||document.documentElement.clientWidth;
       repCard.style.left=Math.max(8,Math.min(vw-w-8,box.left+box.width/2-w/2))+'px';
       repCard.style.top=(box.top-h-8>8?box.top-h-8:box.bottom+8)+'px';
     };
     content.addEventListener('mouseover',e=>{if(e.target.closest?.('.rep-hover'))showRep(e.target);});
     content.addEventListener('mouseout',e=>{if(e.target.closest?.('.rep-hover')&&!e.relatedTarget?.closest?.('.rep-hover'))hideRep();});
     content.addEventListener('focusin',e=>showRep(e.target));content.addEventListener('focusout',hideRep);
     root.addEventListener?.('scroll',hideRep,{passive:true});
     // Topic dropdowns close on an outside click or Escape.
     const closePickers=target=>document.querySelectorAll?.('.connection-picker[open]').forEach(picker=>{if(!target||!picker.contains(target))picker.open=false;});
     document.addEventListener?.('click',e=>closePickers(e.target));
     document.addEventListener?.('keydown',e=>{if(e.key==='Escape')closePickers(null);});
     window.addEventListener('hashchange',()=>{
       const wasSources=state.view==='sources',page=state.paperPage;
       route();render();
       if(wasSources&&state.view==='sources'&&state.paperPage!==page){
         const results=document.getElementById('paper-results');
         results?.scrollIntoView?.({block:'start'});
         results?.focus?.({preventScroll:true});
       }
     });
     let theme='';try{theme=localStorage.getItem('atlas-theme')||'';}catch{}
     if(theme!=='dark'&&theme!=='light')theme=root.matchMedia?.('(prefers-color-scheme: dark)').matches?'dark':'light';
     const button=document.getElementById('theme-toggle');
     const setTheme=t=>{
       document.documentElement.dataset.theme=t;
       button.setAttribute('aria-label','Switch to '+(t==='dark'?'light':'dark')+' theme');
       button.setAttribute('title','Switch to '+(t==='dark'?'light':'dark')+' theme');
       document.getElementById('atlas-favicon')?.setAttribute('href',(t==='dark'?'favicon-dark.svg':'favicon.svg')+'?v=20261201-map-1');
       document.getElementById('theme-color')?.setAttribute('content',t==='dark'?'#1f1e1d':'#ffffff');
     };
     setTheme(theme==='dark'?'dark':'light');
     button.addEventListener('click',()=>{theme=document.documentElement.dataset.theme==='dark'?'light':'dark';setTheme(theme);try{localStorage.setItem('atlas-theme',theme);}catch{}});
   }
   return {start,state,render,rows,route,url};
 }
 root.FieldCatalogue={anomalyEquations,propertiesPanel,attributionPanel,create,findEntries,findPapers,matchesProperties,esc,young,dynkinTuple,representationMarkup,arxivDate,comparePapers};
 if(root.document&&root.ATLAS_MANIFEST_URL&&root.AtlasStore){
   const container=root.document.getElementById('view-content');container.innerHTML='<p class="subtle" role="status">Loading catalogue…</p>';
   root.AtlasStore.open(root.ATLAS_MANIFEST_URL).then(store=>{root.ATLAS_PROBLEMS=store.annotations.problems;root.ATLAS_MECHANISMS=store.annotations.mechanisms;create(store.data,root.document).start();}).catch(error=>{container.innerHTML='<p role="alert">'+esc(error.message)+' <button type="button" class="text-button" id="reload-catalogue">Retry</button></p>';root.document.getElementById('reload-catalogue').addEventListener('click',()=>root.location.reload());});
 }else if(root.document&&root.FIELD_CATALOGUE)create(root.FIELD_CATALOGUE,root.document).start();
})(typeof window==='undefined'?globalThis:window);
