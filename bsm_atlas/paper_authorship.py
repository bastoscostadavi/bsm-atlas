"""Entry authorship is the bibliography of its oldest associated paper."""
import re
from .bibliography import paper_order, paper_date, paper_url


def author_names(paper):
    if paper.get('author_names'):
        names=[name.strip() for name in paper['author_names'] if any(c.isalpha() for c in name)]
        if not names:raise ValueError('Paper has no valid authors: '+paper['id'])
        return names
    text = re.sub(r'\s+Pages\s*,?\s*:\s*,?\s*\d+\s+pages\s*$', '', paper['authors'], flags=re.I)
    names=[]
    for name in re.split(r'\s*(?:,|;|\band\b|&)\s*', text):
        name=name.strip()
        if not any(c.isalpha() for c in name):continue
        if names and re.fullmatch(r'(?:Jr\.?|Sr\.?|II|III|IV)',name):names[-1]+=', '+name
        else:names.append(name)
    if not names:raise ValueError('Paper has no authors: '+paper['id'])
    return names


def attach(entry, papers):
    # Research outputs are not entry metadata. This also cleans cached exports.
    for key in ('attribution','attribution_review','associated_paper_credit','author_credit'):
        entry.pop(key,None)
    paper=min((papers[r['paper_id']] for r in entry['references']),key=paper_order)
    date,precision=paper_date(paper)
    entry['author_credit']={'paper_id':paper['id'],'authors':author_names(paper),
        'date':date,'date_precision':precision,'title':paper['title'],'url':paper_url(paper)}


def data(entries):
    from .authorship import _key, authorship_data
    # Atlas contribution events remain separate from literature authors.
    output=authorship_data([{'id':e['id'],'contributions':e.get('contributions',[])} for e in entries])
    authors={a['id']:a for a in output['authors']}
    for entry in entries:
        credit=entry['author_credit']
        for name in credit['authors']:
            if not any(c.isalpha() for c in name):continue
            actor={'kind':'human','name':name,'provider':None,'model':None,'scope':credit['url']}
            identifier='author-'+_key(actor)
            authors.setdefault(identifier,{'id':identifier,'kind':'human','name':name,'orcid':None,'provider':None,'model':None})
            link={'entry_id':entry['id'],'author_id':identifier,'role':'paper_author',
                'date':credit['date'],'date_precision':credit['date_precision'],'event_id':None,
                'evidence':[{'paper_id':credit['paper_id'],'url':credit['url']}],'recorded_at':None}
            link['id']='entry-author-'+_key(link)
            output['entry_authors'].append(link)
    output['authors']=sorted(authors.values(),key=lambda a:a['id'])
    output['entry_authors']=sorted({a['id']:a for a in output['entry_authors']}.values(),key=lambda a:a['id'])
    return output
