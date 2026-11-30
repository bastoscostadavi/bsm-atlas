"""Combine completed Terra catalogues without resurrecting superseded paper links."""
from collections import defaultdict
from copy import deepcopy
import json

from .catalogue import identity, validate
from .completion_provenance import refresh_flag, merge_assumptions
from .contributions import merge_contributions
from .literature import bind_luna_receipt


def merge_catalogues(base, base_links, base_reviews, incoming, incoming_links, incoming_reviews):
    """Use incoming reviewed papers as authoritative, retaining other support.

    Stable production IDs survive only for identical mathematical inventories.
    Authorship stores are deliberately outside this operation.
    """
    cache = {}
    def fingerprint(entry):
        key = json.dumps(entry['specification'],sort_keys=True,separators=(',',':'))
        if key not in cache:cache[key]=identity(entry['specification'])['fingerprint']
        return cache[key]
    papers = deepcopy(base['papers']);by_arxiv={p['arxiv']:p for p in papers};occupied_papers={p['id']:p['arxiv'] for p in papers};paper_map={}
    for original in incoming['papers']:
        paper=deepcopy(original);previous=by_arxiv.get(paper['arxiv'])
        if previous:
            paper_map[paper['id']]=previous['id'];paper['id']=previous['id'];previous.clear();previous.update(paper)
        else:
            identifier=paper['id']
            if identifier in occupied_papers:
                identifier='arxiv-'+paper['arxiv'].replace('/','-').replace('.','-')
                if identifier in occupied_papers:raise ValueError('Paper identifier collision')
            paper_map[paper['id']]=identifier;paper['id']=identifier;occupied_papers[identifier]=paper['arxiv'];papers.append(paper);by_arxiv[paper['arxiv']]=paper
    reviewed={paper_map[p] for p in incoming_reviews['papers']}
    old_by_fp={fingerprint(e):e for e in base['entries']};reserved={}
    for e in base['entries']:
        fp=fingerprint(e)
        for name in [e['id'],*[a['id'] for a in e.get('aliases',[])]]:reserved[name]=fp
    groups={};removed_refs=0;renamed={};discarded_aliases=[]
    def aliases(target, candidates, fp):
        for alias in candidates:
            name=alias['id']
            if name==target['id']:continue
            if name in reserved and reserved[name]!=fp:discarded_aliases.append(name);continue
            reserved[name]=fp
            if not any(a['id']==name for a in target.get('aliases',[])):target.setdefault('aliases',[]).append(deepcopy(alias))
    for original in base['entries']:
        entry=deepcopy(original);entry['references']=[ref for ref in entry['references'] if ref['paper_id'] not in reviewed];removed_refs+=len(original['references'])-len(entry['references'])
        if entry['references']:refresh_flag(entry);groups[fingerprint(entry)]=entry
    for original in incoming['entries']:
        entry=deepcopy(original);fp=fingerprint(entry)
        for ref in entry['references']:ref['paper_id']=paper_map[ref['paper_id']]
        target=groups.get(fp)
        if target is None:
            old=old_by_fp.get(fp)
            if old:
                target=deepcopy(old);target['references']=[]
            else:
                target=deepcopy(entry);target['references']=[];target.pop('aliases',None)
                name=target['id']
                if name in reserved and reserved[name]!=fp:
                    for length in range(12,65,4):
                        candidate=name+'-'+fp[:length]
                        if candidate not in reserved or reserved[candidate]==fp:target['id']=candidate;break
                    else:raise ValueError('Entry identifier collision')
            reserved[target['id']]=fp;groups[fp]=target
        renamed[original['id']]=target['id']
        aliases(target,[{'id':entry['id'],'name':entry['name']},*entry.get('aliases',[])],fp)
        for ref in entry['references']:
            prior=next((x for x in target['references'] if x['paper_id']==ref['paper_id']),None)
            if prior is None:target['references'].append(ref)
            else:
                for locator in ref.get('locators',[]):
                    if locator not in prior.get('locators',[]):prior.setdefault('locators',[]).append(locator)
                if ref.get('parameter_names'):
                    if prior.get('parameter_names') not in (None,ref['parameter_names']):raise ValueError('Conflicting source parameter names')
                    prior['parameter_names']=ref['parameter_names']
                merge_assumptions(prior,ref)
        events=merge_contributions(target.get('contributions',[]),entry.get('contributions',[]))
        if events:target['contributions']=events
        refresh_flag(target)
    result={'schema_version':'bsm-atlas-1','papers':papers,'entries':list(groups.values())}
    by_paper=defaultdict(list)
    for e in incoming['entries']:
        for ref in e['references']:by_paper[ref['paper_id']].append(e)
    paper_by_id={p['id']:p for p in papers}
    links=deepcopy(base_links)
    for pid,receipt in incoming_links['papers'].items():
        target_id=paper_map[pid];paper=paper_by_id[target_id]
        if target_id in reviewed or receipt.get('models') or receipt.get('detached_models'):
            if (receipt.get('extractor') or {}).get('model') not in (None,'gpt-6-luna'):raise ValueError('Incoming annotation layer must retain its original Luna producer')
            receipt=bind_luna_receipt(receipt,by_paper[pid],result['entries'],paper,fingerprints=groups)
        links['papers'][target_id]=deepcopy(receipt)
    incoming_link_ids={paper_map[p] for p in incoming_links['papers']}
    base_by_paper=defaultdict(list)
    for e in base['entries']:
        for ref in e['references']:base_by_paper[ref['paper_id']].append(e)
    for pid in reviewed-incoming_link_ids:
        receipt=links['papers'].get(pid)
        if receipt is None:continue
        if (receipt.get('extractor') or {}).get('model') in (None,'gpt-6-luna'):
            links['papers'][pid]=bind_luna_receipt(receipt,base_by_paper[pid],result['entries'],paper_by_id[pid],fingerprints=groups)
        else:
            # Keep independently produced associations only for unchanged,
            # still-linked inventories, without relabeling their producer.
            receipt=deepcopy(receipt);bindings={e['id']:fingerprint(e) for e in base_by_paper[pid]};bindings.update(receipt.get('model_fingerprints',{}));active=[];active_bindings={}
            for model in receipt.get('models',[]):
                fp=bindings.get(model['entry_id']);target=groups.get(fp)
                if target and any(ref['paper_id']==pid for ref in target['references']):
                    model['entry_id']=target['id'];active.append(model);active_bindings[target['id']]=fp
                else:receipt.setdefault('detached_models',[]).append({'fingerprint':fp,'model':model})
            receipt.update(models=active,model_fingerprints=active_bindings,inventory_review_scope='entries');links['papers'][pid]=receipt
    registry=deepcopy(base_reviews)
    for pid,record in incoming_reviews['papers'].items():
        target_id=paper_map[pid];row=deepcopy(record);row['paper']['id']=target_id
        inherited=registry['papers'].get(target_id,{})
        exclusions=deepcopy(inherited.get('manual_exclusions',[]))
        for exclusion in row.get('manual_exclusions',[]):
            if exclusion not in exclusions:exclusions.append(exclusion)
        if exclusions:row['manual_exclusions']=exclusions
        registry['papers'][target_id]=row
    validate(result)
    report={'base_entries':len(base['entries']),'incoming_entries':len(incoming['entries']),'merged_entries':len(result['entries']),'merged_papers':len(papers),'incoming_reviewed_papers':len(reviewed),'superseded_production_paper_links_removed':removed_refs,'stable_existing_entry_ids_reused':sum(fp in old_by_fp for fp in {fingerprint(e) for e in incoming['entries']}),'incoming_entry_id_map':renamed,'paper_id_map':paper_map,'conflicting_aliases_omitted':sorted(set(discarded_aliases)),'author_stores_modified':False}
    return result,links,registry,report
