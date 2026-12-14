"""Offline test evidence in a dedicated Compose project; no provider credentials."""
import os
import re
import subprocess
import sys
from submission.common import ROOT, WORK, atomic_json, metadata, new_dir, require

SUITES={
    'fast':['tests/test_acceleration.py','tests/test_candidate.py','tests/test_recovery.py','tests/test_submission_faults.py'],
    'regression':[],
    'faults':['tests/test_submission_faults.py','tests/test_reliability.py','tests/test_api.py','tests/test_journal.py','tests/test_rag.py','tests/test_nimbusdesk.py','tests/test_security.py','tests/test_longterm.py','tests/test_memory.py']
}


def counts(text):
    lines=[line for line in text.splitlines() if re.search(r'\b\d+ (passed|failed|skipped|error)',line) and ' in ' in line]
    if not lines:return {}
    return {k:int(v) for v,k in re.findall(r'(\d+) (passed|failed|skipped|errors?)\b',lines[-1])}


def run_checks(suite):
    require(suite in SUITES,'unknown suite')
    require((ROOT/'.env').exists(),'create .env from .env.example (no provider key needed for tests)')
    # Never replace existing results; reuse only a completed passing suite of this harness.
    from submission.common import read, check_metadata
    latest=WORK/'checks'/suite/'latest.json'
    if latest.is_file():
        prior=latest.parent/read(latest)['run'];record=read(prior/'result.json')
        try:check_metadata(record, allow_rc3=True)
        except ValueError:pass
        else:
            if record.get('passed') and record.get('cleanup_ok'):
                print('Already passed:',prior/'result.json');return prior
    out=new_dir(WORK/'checks'/suite)
    project='empath-submission-tests-'+out.name.lower()
    command=['docker','compose','--project-name',project,'--env-file',str(ROOT/'.env.example'),'-f',str(ROOT/'compose.yml'),'--profile','test']
    env={**os.environ,'COMPOSE_PROGRESS':'plain','COMPOSE_ANSI':'never'}
    result={**metadata(),'suite':suite,'project':project,'passed':False,'cleanup_ok':False,'commands':[]}
    def execute(args,name):
        result['commands'].append(args)
        with (out/(name+'.log')).open('w') as file:
            proc=subprocess.Popen(args,cwd=ROOT,env=env,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True)
            for line in proc.stdout:
                file.write(line);file.flush();print(line,end='',flush=True)
            return proc.wait()
    try:
        require(execute(command+['build','tests'],'build')==0,'test image build failed')
        if suite!='fast':require(execute(command+['up','-d','--wait','test-db'],'database')==0,'test DB failed')
        args=command+['run','--rm','--no-deps','tests','pytest','-q','-rs','-p','no:cacheprovider']+SUITES[suite]
        result['pytest_exit_code']=execute(args,'pytest')
        result['counts']=counts((out/'pytest.log').read_text())
        if suite=='faults':
            args=command+['run','--rm','--no-deps','-T','tests','python','-c',(ROOT/'submission/fault_trace.py').read_text()]
            proc=subprocess.run(args,cwd=ROOT,env=env,capture_output=True,text=True)
            result['fault_trace_exit_code']=proc.returncode
            if proc.returncode==0:
                import json
                atomic_json(out/'fault-traces.json',json.loads(proc.stdout))
            else:
                (out/'fault-traces-error.log').write_text(proc.stderr)
        result['host_test_exit_code']=execute([sys.executable,'-m','unittest','discover','-s','submission/tests','-v'],'host-tests')
        c=result['counts']
        result['passed']=result['pytest_exit_code']==0 and c.get('passed',0)>0 and not c.get('failed',0) and not c.get('skipped',0) and result['host_test_exit_code']==0 and result.get('fault_trace_exit_code',0)==0
    except BaseException as exc:
        result['error_type']=type(exc).__name__
        raise
    finally:
        try:
            result['cleanup_ok']=execute(command+['down','--volumes','--remove-orphans'],'cleanup')==0
        finally:
            result['passed']=result['passed'] and result['cleanup_ok']
            atomic_json(out/'result.json',result)
            atomic_json(WORK/'checks'/suite/'latest.json',{'run':out.name})
    print(out/'result.json')
    require(result['passed'],'suite failed or skipped checks; inspect saved result')


def run_final_host_checks():
    """Run the revised submission harness without Docker or provider secrets."""
    from submission.common import read, check_metadata, file_digest
    out=WORK/'final-host-tests';target=out/'result.json';log=out/'host-tests.log'
    if target.exists() and log.exists():
        record=read(target)
        try:check_metadata(record)
        except ValueError:pass
        else:
            if record.get('passed') and record.get('log_sha256')==file_digest(log):return record
    out.mkdir(parents=True,exist_ok=True)
    args=[sys.executable,'-m','unittest','discover','-s','submission/tests','-v']
    proc=subprocess.run(args,cwd=ROOT,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True)
    log.write_text(proc.stdout)
    match=re.search(r'Ran (\d+) tests? in ',proc.stdout)
    result={**metadata(),'command':args,'exit_code':proc.returncode,'count':int(match[1]) if match else 0,
            'passed':proc.returncode==0 and bool(match) and int(match[1])>0,'log_sha256':file_digest(log)}
    atomic_json(target,result)
    print(f"Final host tests: {result['count']} {'PASS' if result['passed'] else 'FAIL'}")
    return result
