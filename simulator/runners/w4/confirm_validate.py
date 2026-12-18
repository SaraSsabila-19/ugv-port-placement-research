"""Use the unchanged pilot ledger and historical validator for confirmatory jobs."""
from pilot_validate import ledger,original_check,GUARDED
from confirm_contract import *

def validate(case,j,identity):
    confirm_job(j);p=profile(j);folder=case/j['scenario']/'results'/('W4-CONFIRMATORY-'+j['id']);s=read(folder/'run_settings.json');need(s['network_validation']==identity,'Effective wiring identity');need(sha(case/'canonical_expected.csv')==sha(folder/'canonical_requests.csv'),'Generated/actual demand mismatch')
    need(read(case/'validation_source_expectation.json')=={'original_source_sha256':{'app.py':GUARDED}},'Validator source expectation')
    core=ledger(folder,p,150,j['seed'],j['seed_index'],j['algorithm'],folder.name,14400.);o=original_check(case,folder,j,p);need(o['completed_requests']==core['completed_requests'] and o['canonical_sha256']==core['canonical_sha256'],'W2 validator disagreement');return core
