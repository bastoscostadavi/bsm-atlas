from copy import deepcopy
import unittest

from bsm_atlas.paper_authorship import data as authorship_data, author_id
from bsm_atlas.author_directory import directory


def entry(identifier, name='A. Author'):
    return {'id':identifier,'name':'Entry '+identifier,'author_credit':{
        'authors':[name], 'paper_id':'p'+identifier,'title':'Paper '+identifier,
        'url':'https://example.org/'+identifier,'date':'2000','date_precision':'year'}}


class AuthorDirectoryTests(unittest.TestCase):
    def test_source_paper_and_date_are_retained_without_research_metadata(self):
        entries=[entry('one')]
        index,rows=directory({'entries':entries,**authorship_data(entries)})
        self.assertEqual(index[0]['entryCount'],1)
        self.assertNotIn('creditCount',index[0]);self.assertNotIn('paperCount',index[0])
        row=rows[index[0]['id']][0]
        self.assertEqual(row['source'],{'title':'Paper one','url':'https://example.org/one'})
        self.assertEqual(row['date'],'2000')
        self.assertNotIn('assessment',row);self.assertNotIn('role',row)

    def test_one_author_record_across_papers_and_one_listing_per_entry(self):
        entries=[entry('one','  José  Author '),entry('two','Jose\u0301 Author')]
        data={'entries':entries,**authorship_data(entries)}
        self.assertEqual(len(data['authors']),1)
        self.assertEqual(len(data['entry_authors']),2)
        self.assertEqual(data['authors'][0]['id'],author_id('José Author'))
        data['entry_authors'].append(deepcopy(data['entry_authors'][0]))
        before=deepcopy(data);index,rows=directory(data)
        self.assertEqual(data,before)
        self.assertEqual(index[0]['entryCount'],2)
        self.assertEqual(len(rows[index[0]['id']]),2)
        self.assertEqual(directory({**data,'entry_authors':list(reversed(data['entry_authors']))}),(index,rows))

    def test_legacy_contributors_and_punctuation_never_appear(self):
        entries=[entry('one')]
        data={'entries':entries,**authorship_data(entries)}
        data['authors'] += [{'id':'ai','kind':'ai','name':'Worker','model':'model','provider':'openai'},
                            {'id':'human','kind':'human','name':'Atlas editor'},
                            {'id':'dot','kind':'human','name':'.'}]
        for identifier,role in [('ai','atlas_adder'),('human','reviewer'),('dot','paper_author')]:
            data['entry_authors'].append({'entry_id':'one','author_id':identifier,'role':role})
        index,rows=directory(data)
        self.assertEqual([a['name'] for a in index],['A. Author'])
        self.assertEqual(index[0]['entryCount'],1)
