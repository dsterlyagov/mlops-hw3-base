"""Reindex an explicitly disposable corpus with the real local encoder, not paid LLM."""
import json
from submission.common import ROOT, WORK, metadata, atomic_json, checked_runtime, isolated_stack, new_dir, require

# This script executes inside the isolated container. It changes a temporary
# synthetic corpus only and never touches files or databases of normal runs.
INDEX_SCRIPT=r'''
import json,os,tempfile
from pathlib import Path
from empath.deployment import config
from empath.rag import seed,connect,search
from empath.config import ROOT
if os.getenv('EMPATH_EVALUATION')!='1': raise RuntimeError('evaluation only')
cfg=config().rag; path=ROOT/'data/knowledge.jsonl'
def state():
    with connect() as db:
        return {'revision':db.execute('SELECT revision FROM knowledge_index').fetchone()[0],
                'chunks':db.execute('SELECT count(*) FROM knowledge_chunks').fetchone()[0],
                'versions':[r[0] for r in db.execute("SELECT DISTINCT version FROM knowledge_chunks WHERE document_id='upload_limits' ORDER BY version").fetchall()]}
initial=state(); seed(path,cfg,include_restricted=True); reseeded=state()
rows=[json.loads(l) for l in path.read_text().splitlines() if l.strip()]
current=next(r for r in rows if r['document_id']=='upload_limits' and r['status']=='current')
current['status']='obsolete'; updated={**current,'version':max(r['version'] for r in rows if r['document_id']=='upload_limits')+1,'status':'current','text':'Учебная проверка обновления: максимальный размер файла Team 1536 МиБ, идентификатор REVISION-TEST-1536.'}
with tempfile.TemporaryDirectory() as directory:
    new=Path(directory)/'corpus.jsonl';new.write_text(''.join(json.dumps(r,ensure_ascii=False)+'\n' for r in [*rows,updated]))
    seed(new,cfg,include_restricted=True); changed=state()
    result=search('Учебная проверка обновления REVISION-TEST-1536 максимальный размер файла Team',cfg)
    sources=[{'document_id':r['document_id'],'version':r['version'],'score':r['score']} for r in result['sources']]
    seed(path,cfg,include_restricted=True); restored=state()
passed=initial==reseeded and changed['revision']!=initial['revision'] and changed['versions']==[updated['version']] and any(r['document_id']=='upload_limits' and r['version']==updated['version'] for r in sources) and restored==initial
print(json.dumps({'initial':initial,'reseeded':reseeded,'changed':changed,'sources':sources,'restored':restored,'passed':passed}))
'''


def run_deployment():
    from submission.common import read, check_metadata
    latest=WORK/'deployment'/'latest.json'
    if latest.is_file():
        prior=latest.parent/read(latest)['run'];record=read(prior/'result.json')
        check_metadata(record,allow_rc1=True)
        if record.get('passed') and read(prior/'stack.json').get('cleanup_ok'):
            print('Already passed:',prior/'result.json');return prior
    out=new_dir(WORK/'deployment')
    result={**metadata(),'passed':False}
    try:
        with isolated_stack('baseline',out) as stack:
            runtime=checked_runtime(stack,'baseline');atomic_json(out/'runtime.json',runtime)
            health=stack.run('exec','-T','empath','python','-m','empath.deployment','health',capture=True)
            atomic_json(out/'health.json',health)
            before=stack.snapshot()
            index=stack.run('exec','-T','empath','python','-c',INDEX_SCRIPT,capture=True)
            after=stack.snapshot()
            atomic_json(out/'index.json',index);result['tickets_unchanged']=before==after
            result['passed']=all(health.values()) and index['passed'] and result['tickets_unchanged']
    except BaseException as exc:
        result['passed']=False;result['error_type']=type(exc).__name__;raise
    finally:
        atomic_json(out/'result.json',result)
        atomic_json(WORK/'deployment'/'latest.json',{'run':out.name})
    print(out/'result.json');require(result['passed'],'deployment check failed')
