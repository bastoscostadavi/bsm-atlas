import assert from 'node:assert/strict';
import fs from 'node:fs';
const website=new URL('../website/',import.meta.url),read=p=>fs.readFileSync(new URL(p,website),'utf8');
const data=JSON.parse(read('field-catalogue.json'));
const source=JSON.parse(read('../atlas/catalogue.json'));
assert.equal(read('catalogue.json'),read('../atlas/catalogue.json'));
assert.equal(data.schema_version,'bsm-atlas-export-2');
assert.equal(read('entry.schema.json'),read('../atlas/entry.schema.json'));
assert.equal(read('catalogue.schema.json'),read('../atlas/catalogue.schema.json'));
assert.equal(read('field-catalogue-data.js'),'window.FIELD_CATALOGUE = '+read('field-catalogue.json').trimEnd()+';\n');
assert.equal(data.entries.length,source.entries.length);
assert.equal(data.papers.length,source.papers.length);
assert.equal(new Set(data.entries.map(e=>e.identity.fingerprint)).size,data.entries.length);
assert.deepEqual(Object.keys(data).sort(),['version','schema_version','representationConvention','entries','papers','templates','cores','semisimpleAlgebras','fullAlgebras','counts','propertySummary','authors','entry_authors'].sort());
const entryKeys=new Set(['id','name','specification','references','aliases','identity','paperIds','regime','algebraExpanded','algebraSignature','coreId','semisimpleId','fullAlgebraId','abelianRank','properties','completion_assumed','completionRegime','contributions','author_credit']);
for(const e of data.entries)for(const key of Object.keys(e))assert(entryKeys.has(key),key);
const papersById=new Map(data.papers.map(p=>[p.id,p]));
for(const e of data.entries){
 const credit=e.author_credit,paper=papersById.get(credit.paper_id);
 assert(e.paperIds.includes(credit.paper_id));
 assert(Array.isArray(credit.authors)&&credit.authors.length>0);
}
for(const e of data.entries){
 assert.equal(e.properties.fingerprint,e.identity.fingerprint);
 assert.equal(typeof e.properties.anomalies.perturbative.status,'string');
 assert.equal(e.properties.anomalies.global.complete,false);
}
const authorIds=new Set(data.authors.map(a=>a.id)),entryIds=new Set(data.entries.map(e=>e.id));
assert.equal(authorIds.size,data.authors.length);
for(const author of data.authors)assert.deepEqual(Object.keys(author).sort(),['id','name','orcid']);
for(const link of data.entry_authors){assert.deepEqual(Object.keys(link).sort(),['author_id','entry_id']);assert(authorIds.has(link.author_id));assert(entryIds.has(link.entry_id));}
assert.equal(new Set(data.entry_authors.map(link=>JSON.stringify([link.entry_id,link.author_id]))).size,data.entry_authors.length);
const html=read('index.html');
for(const file of fs.readdirSync(website))assert(!/\.py$|\.test\.mjs$/.test(file),'Python modules and test suites must live outside the published site: '+file);
const css=read('field-catalogue.css');
assert(css.includes('.conventions-view p .math{font:inherit}'));
assert(css.includes('.conventions-view p sub{font-size:.75em;line-height:0}'));
assert(html.includes('href="#problems"'));
assert(!html.includes('src="problem-data.js?'));
assert(html.includes('src="atlas-bootstrap.js?'));
assert(html.includes('src="atlas-store.js?'));
assert(!html.includes('src="field-catalogue-data.js?'));
assert(html.includes('src="problem-explorer.js?'));
assert(html.includes('href="#mechanisms"'));
assert(html.includes('id="nav-forces" href="#full-algebras"'));
assert(html.includes('id="nav-matter" href="#entries"'));
assert(!html.includes('id="catalogue-menu"'));
assert(!html.includes('src="mechanism-data.js?'));
assert(html.includes('src="connection-explorer.js?'));
assert(html.includes('href="#map"'));
assert(html.includes('src="atlas-map.js?'));
const repository=new URL('../',website);
for(const file of ['README.md','BSM_ATLAS_AGENT_PROMPT.md','atlas/README.md','atlas/FIELD_CONTENT_CONVENTIONS.md','website/README.md']){
 const document=new URL(file,repository);
 for(const match of fs.readFileSync(document,'utf8').matchAll(/\[[^\]]+\]\(([^)]+)\)/g)){
  const target=match[1].split('#')[0];if(!target||/^(https?:|mailto:)/.test(target))continue;
  assert(fs.existsSync(new URL(target,document)),file+': '+target);
 }
}
for(const match of html.matchAll(/(?:src|href)="([^"#]+)"/g)){
 const reference=match[1].split('?')[0];if(/^(https?:|mailto:)/.test(reference))continue;
 assert(fs.existsSync(new URL(reference,website)),reference);
}
assert(html.includes('data-diagram="s-channel"'));
assert.equal((html.match(/data-fermion-arrow=/g)||[]).length,4);
const lightIcon=read('favicon.svg'),darkIcon=read('favicon-dark.svg');
assert(lightIcon.includes('color="#1d1d1f"'));
assert(lightIcon.includes('fill="#fff"'));
assert(darkIcon.includes('color="#f5f5f7"'));
assert(darkIcon.includes('fill="#1f1e1d"'));
assert.equal(darkIcon.replace('color="#f5f5f7"','color="#1d1d1f"').replace('fill="#1f1e1d"','fill="#fff"'),lightIcon);
for(const file of ['field-catalogue.sqlite','field-catalogue.csv','nonabelian-cores.csv','semisimple-algebras.csv','full-gauge-algebras.csv','authors.csv','entry-authors.csv'])assert(fs.existsSync(new URL('downloads/'+file,website)));
for(const file of ['problems.csv','model-problems.csv','entry-problems.csv'])assert(!fs.existsSync(new URL('downloads/'+file,website)));
console.log('Static assets and catalogue exports agree.');
