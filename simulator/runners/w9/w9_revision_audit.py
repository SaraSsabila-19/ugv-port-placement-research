"""Offline audit of the revised package. No engine import, worker or launch path."""
import csv,json,hashlib,re,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
from w9_design import technical,validate_tq_coverage,calibration,charger,need
from w9_seed_audit import audit
from w9_guarded_preparation import check_manifest

def read(p):return json.loads(p.read_bytes())
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def verify(root):
    root=Path(root).resolve();entries=check_manifest(root);o=root/'outputs';e=root/'evidence';c=root/'code'
    need(read(root/'RELEASE_LOCK.json')=={'status':'DRAFT_OFFLINE_REVIEW','execution_gate_enabled':False},'Draft lock must remain disabled')
    expected={'UTP_BASE':read(e/'T1D_RELEASE_CANDIDATE.json')['engine_sha256'],'UM_BASE':read(root/'historical_settings/UM/W5MAIN-1752.json')['backend_source']['sha256'],'UTP_CANDIDATE':sha(c/'backend_source_w9_candidate.py'),'UM_CANDIDATE':sha(c/'backend_source_w9_um_candidate.py'),'TQ_DRAFT':sha(o/'TQ_DRAFT.json'),'SEED_AUDIT':sha(o/'REVISED_SEED_AUDIT.json'),'SEED_RECONCILIATION':sha(o/'HISTORICAL_SEED_RECONCILIATION.json')}
    need(read(o/'PROTOCOL_IDENTITIES.json')==expected,'Protocol identity drift');text=(root/'PROTOCOL_TEMPLATE.md').read_text()
    for k,v in expected.items():text=text.replace('{{'+k+'}}',v)
    need(text==(root/'W9_v0.3_PROTOCOL_DRAFT.md').read_text() and set(re.findall(r'\b[0-9a-f]{64}\b',text))==set(expected.values()),'Protocol hash generation mismatch')
    need(not re.search(r'\b(?:unbound|pending)\b',text,re.I),'Stale protocol language')
    tq=technical(read(e/'UTP_replay_references.json'),read(o/'UM_REPLAY_REFERENCES.json'));need(tq==read(o/'TQ_DRAFT.json') and validate_tq_coverage(tq),'TQ registry regeneration');cal=calibration();cc=charger();need(cal==read(o/'CAL_DRAFT.json') and cc==read(o/'CONF_C_DRAFT.json'),'Scientific registry drift')
    budget={'technical':len(tq),'calibration':len(cal),'confirmatory_A_upper_bound':3840,'confirmatory_C':len(cc),'reference_C':sum(x['category']=='REF' for x in cc),'total_upper_bound':len(tq)+len(cal)+3840+len(cc),'optional_B':0,'bound_UM_replay_slots':sum(x['category']=='TQ_REPLAY' and x['network']=='UM' and x['reference'] is not None for x in tq),'execution_authorised':False};need(read(o/'BUDGET.json')==budget,'Budget mismatch')
    hist=read(e/'W9_HISTORICAL_NUMERIC_EXCLUSIONS.json');values=set(hist['values']);need(len(values)==1355 and len(hist['W4']['confirmatory'])==128 and len(hist['T1D'])==33 and set(hist['T1D'])<=values and all(set(x)<=values for x in hist['W4'].values()),'Historical seed coverage')
    seed=audit(values);need(seed==read(o/'REVISED_SEED_AUDIT.json') and seed['pass_available_only'],'Revised collision audit mismatch')
    with (o/'HISTORICAL_SEED_RECONCILIATION.csv').open(newline='') as f:rows=list(csv.DictReader(f))
    need(len({(r['campaign'],r['execution_id']) for r in rows})==len(rows) and all(int(r['trial_seed']) in values for r in rows),'Historical ledger seed mapping');matched=sum(bool(r['receipt_sha256']) for r in rows);report=read(o/'HISTORICAL_SEED_RECONCILIATION.json');need(matched==report['complete_receipt_index_rows_mapped']==8784 and report['not_reconciled_to_full_acceptance_index']==22512,'Historical scope mismatch')
    return {'status':'REVISION_STATIC_AUDIT_PASS_EXECUTION_BLOCKED','manifest_entries':entries,'protocol_identity_count':len(expected),'TQ_coverage':True,'budget':budget,'seed_audit':seed,'accepted_receipt_index_rows_mapped':matched,'unreconciled_accepted_identity_rows':22512,'simulations_executed':0,'execution_authorised':False}
if __name__=='__main__':print(json.dumps(verify(sys.argv[1]),indent=2,sort_keys=True))
