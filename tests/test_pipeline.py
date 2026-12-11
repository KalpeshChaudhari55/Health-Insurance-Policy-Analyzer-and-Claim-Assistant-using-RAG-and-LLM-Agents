from datetime import date
from src.ingestion import Page,chunk_pages
from src.retrieval import PolicyIndex,HashingEmbeddings
from src.agent.checks import run_waiting_period,run_claim_checklist
from src.agent.query_parser import parse_question
from app import create_app

def test_chunker(index):
    ids={d.metadata['clause_id'] for d in index.documents()};assert {'2.1','3.2','4.6','5.4'}<=ids
    assert index.get_clause('4.6')[0].metadata['section_type']=='exclusion';assert index.get_clause('3.2')[0].metadata['section_type']=='waiting_period';assert index.get_clause('5.4')[0].metadata['section_type']=='claim';assert index.get_clause('3.1')[0].metadata['title']=='Initial Waiting Period'
def test_long_clause_split():
    docs=chunk_pages([Page('SECTION 4: Exclusions\n4.1 Long clause. '+('Long text sentence. '*200),1,'x.txt')],500);assert len(docs)>1 and all(d.metadata['clause_id']=='4.1' for d in docs)
def test_search_roundtrip(index,tmp_path):
    assert index.search('spectacles contact lenses LASIK',section_type='exclusion')[0][0].metadata['clause_id']=='4.6';index.save(tmp_path);loaded=PolicyIndex.load(tmp_path,HashingEmbeddings());assert loaded and loaded.get_clause('4.6')
def test_waiting(index):
    r=run_waiting_period(index,{'treatment':'knee replacement','policy_start':'2026-03-01','treatment_date':'2026-12-01'});assert r.status=='not_satisfied' and r.details['eligible_from']=='2028-03-01'
    assert run_waiting_period(index,{'treatment':'hernia','is_accident':True}).status=='satisfied'
def test_checklist(index):
    r=run_claim_checklist(index,{'claim_type':'reimbursement'});assert any('discharge summary' in x for x in r.details['items']) and any('claim form' in x for x in r.details['items']) and not any('FIR' in x for x in r.details['items']);assert any('FIR' in x for x in run_claim_checklist(index,{'is_accident':True}).details['items'])
def test_parser():
    p=parse_question('Policy started on 2025-01-10, I had an accident and need hernia surgery');assert p['policy_start']=='2025-01-10' and p['is_accident'] and 'hernia' in p['treatment']
    assert parse_question('policy is 5 months old',today=date(2026,12,11))['policy_start']=='2026-07-11'
import pytest
@pytest.mark.parametrize('q,o,v,c',[
    ('Is LASIK surgery covered?',{},'NOT_COVERED','4.6'),('Is IVF covered?',{},'NOT_COVERED','4.8'),
    ('Is knee replacement covered?',{'policy_start':'2026-03-01','treatment_date':'2026-12-01'},'NOT_YET_ELIGIBLE','3.2'),
    ('Is knee replacement covered?',{'policy_start':'2022-01-01'},'COVERED_WITH_CONDITIONS','3.2'),
    ('Is robotic surgery covered?',{},'COVERED_WITH_CONDITIONS','2.9'),
    ('Is maternity covered?',{'policy_start':'2026-07-01','treatment_date':'2026-12-01'},'NOT_YET_ELIGIBLE','3.4'),
    ('Is dental treatment covered after an accident?',{},'COVERED_WITH_CONDITIONS','4.7'),
    ('What documents for reimbursement claim?',{},'INFO','5.4')])
def test_verdicts(assistant,q,o,v,c):
    r=assistant.ask(q,o);assert r['verdict']==v,(q,r);assert c in [x['clause_id'] for x in r['citations']]
def test_citation_validation(assistant):
    p=assistant._package('NOT_COVERED','Clause 4.6 applies.',[],[],{},['4.6','99.9']);assert [x['clause_id'] for x in p['citations']]==['4.6']
def test_flask(index):
    c=create_app(index).test_client();assert c.get('/health').json['status']=='ok';assert c.post('/api/ask',json={'question':'Is LASIK surgery covered?'}).json['verdict']=='NOT_COVERED';assert c.post('/api/ask',json={'question':''}).status_code==400;assert c.get('/').status_code==200

def test_section_filter(index):assert all(d.metadata['section_type']=='exclusion' for d,s in index.search('LASIK',section_type='exclusion'))
def test_sources(index):assert index.sources()==['test_policy.txt']
def test_remove_source(index):
    clone=PolicyIndex(HashingEmbeddings());clone._set(index.documents());clone.remove_source('test_policy.txt');assert clone.documents()==[]
def test_clause_text_preserved(index):assert 'spectacles' in index.get_clause('4.6')[0].metadata['text']
def test_policy_age_calendar():assert parse_question('policy is 5 months old',today=date(2026,12,11))['policy_start']=='2026-07-11'
def test_accident_parser():assert parse_question('I had an accident and require hernia surgery')['is_accident'] is True
def test_claim_type_override():assert parse_question('help',{'claim_type':'reimbursement'})['claim_type']=='reimbursement'
