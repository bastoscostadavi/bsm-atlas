#!/usr/bin/env python3
"""Update the display of an already-checked Pages artifact, preserving its data."""
from argparse import ArgumentParser
from hashlib import sha256
from pathlib import Path
import re
import shutil
import subprocess


def update(site, script, store_script=None):
    site=Path(site);script=Path(script)
    protected={p.relative_to(site):sha256(p.read_bytes()).hexdigest()
               for p in site.rglob('*') if p.is_file() and p.relative_to(site).as_posix() not in {'field-catalogue.js','atlas-store.js','index.html'}}
    target=site/'field-catalogue.js'
    if not target.is_file() or not (site/'index.html').is_file():
        raise ValueError('Not a published catalogue artifact')
    shutil.copyfile(script,target)
    store_script=Path(store_script or script.with_name('atlas-store.js'))
    shutil.copyfile(store_script,site/'atlas-store.js')
    token=sha256(target.read_bytes()).hexdigest()[:16]
    path=site/'index.html';html=path.read_text()
    html,count=re.subn(r'(src="field-catalogue\.js)(?:\?[^"\s]*)?("\s)',rf'\1?v={token}\2',html)
    if count!=1:raise ValueError('Expected exactly one catalogue display script')
    store_token=sha256((site/'atlas-store.js').read_bytes()).hexdigest()[:16]
    html,count=re.subn(r'(src="atlas-store\.js)(?:\?[^"\s]*)?("\s)',rf'\1?v={store_token}\2',html)
    if count!=1:raise ValueError('Expected exactly one catalogue store script')
    path.write_text(html)
    subprocess.run(['node','--check',str(target)],check=True)
    subprocess.run(['node','--check',str(site/'atlas-store.js')],check=True)
    after={p.relative_to(site):sha256(p.read_bytes()).hexdigest()
           for p in site.rglob('*') if p.is_file() and p.relative_to(site).as_posix() not in {'field-catalogue.js','atlas-store.js','index.html'}}
    if after!=protected:raise ValueError('Display update changed protected site assets or catalogue data')
    subprocess.run(['node','-e',r'''
const fs=require('node:fs'),vm=require('node:vm'),assert=require('node:assert/strict');
const context={};vm.runInNewContext(fs.readFileSync(process.argv[1],'utf8'),context);
const paper={authors:'J. Choi, R. R. Volkas',date:'1993-08',arxiv:'hep-ph/9308234v2',title:'Source paper'};
const old={attribution:{earliest_linked_papers:[paper],notes:'The paper explicitly introduces -- unwanted commentary'},attribution_review:{notes:'Attribution awaiting evidence'}};
const render=context.FieldCatalogue.attributionPanel;
const markup=render(old);
assert(markup.includes('J. Choi, R. R. Volkas'));assert(markup.includes('Aug 1993'));assert(markup.includes('Source paper'));
for(const text of ['unwanted commentary','awaiting evidence','review pending','Earliest linked literature','Research evidence','gpt-6','<blockquote','<details'])assert(!markup.includes(text),text);
assert.equal((markup.match(/Source paper/g)||[]).length,1);
const clean=render({author_credit:{authors:['Author'],date:'1973',title:'Historical paper',url:'https://example.org/source'}});
assert(clean.includes('Historical paper'));assert(!clean.includes('<details'));
const punctuation=render({author_credit:{authors:['Real Author','.'],date:'2000',title:'Paper',url:'https://example.org/paper'}});
assert(punctuation.includes('Real Author'));assert(!punctuation.includes('Real Author, .'));
console.log('Clean attribution display passed for legacy and new catalogue data.');
''',str(target)],check=True)
    print('Preserved',len(protected),'published files; updated only the display scripts and cache tokens.')


if __name__=='__main__':
    p=ArgumentParser(description=__doc__);p.add_argument('site',type=Path);p.add_argument('--script',type=Path,default=Path('website/field-catalogue.js'))
    a=p.parse_args();update(a.site,a.script)
