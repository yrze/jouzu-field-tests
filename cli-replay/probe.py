import hashlib,http.server,json,os,pathlib,secrets,signal,subprocess,sys,threading,time,uuid
from collections import Counter
p=pathlib.Path('/case')
home=p/'home'; repo=p/'repo'; sessions=p/'sessions'; cwd=repo
for d in (home,repo,sessions):d.mkdir()
conf=home/'.config/jouzu/agent';conf.mkdir(parents=True)
(conf/'models.json').write_text(json.dumps({'providers':{'replay':{'baseUrl':'http://127.0.0.1:19577/v1','api':'openai-completions','apiKey':'synthetic-no-secret','models':[{'id':'fixture-model','name':'Fixture Model','input':['text'],'reasoning':False,'contextWindow':int(os.getenv('FIXTURE_CONTEXT','16384')),'maxTokens':2048,'cost':dict(input=0,output=0,cacheRead=0,cacheWrite=0),'compat':{'supportsDeveloperRole':False,'supportsStore':False,'supportsReasoningEffort':False}}]}}}))
case=sys.argv[1]
lib=repo/'ledger.py'; tests=repo/'test_ledger.py'
nonce=secrets.token_hex(12); orig=f'# {nonce}\ndef total(values):\n    return len(values)\n'
intermediate=orig+'# edit checkpoint\n'
final=intermediate.replace('return len(values)','return sum(values)')
testtext='from ledger import total\nassert total([2, 4]) == 6, "expected 6 (fixture test deliberately red at start)"\nprint("VISIBLE_GREEN")\n'
lib.write_text(orig); tests.write_text(testtext)
subprocess.run(['git','init','-q'],cwd=repo,check=True)
subprocess.run(['git','add','ledger.py','test_ledger.py'],cwd=repo,check=True)
subprocess.run(['git','-c','user.name=Fixture','-c','user.email=fixture@example.invalid','commit','-qm','Synthetic starting point'],cwd=repo,check=True)
hashfile=lambda x:hashlib.sha256(x.read_bytes()).hexdigest()
testhash=hashfile(tests)
sid=str(uuid.uuid4()); events=[]; failures=[]; waiting=threading.Event()
phase='fresh'; budgets=[]
def as_text(m):
    o=m.get('content')
    return o if isinstance(o,str) else json.dumps(o)
def verify(b,msg):
    if not b:raise AssertionError(msg)
class Handler(http.server.BaseHTTPRequestHandler):
    def log_message(self,*a): pass
    def do_POST(self):
        global phase
        q=json.loads(self.rfile.read(int(self.headers['Content-Length'])))
        budgets.append(q.get('max_completion_tokens',q.get('max_tokens')))
        if case in ('503','401') or (case=='transient' and not events):
            status=503 if case=='transient' else int(case)
            events.append(str(status))
            self.send_response(status);self.send_header('Content-Type','application/json');self.end_headers()
            self.wfile.write(json.dumps({'error':{'message':'synthetic provider failure','type':'invalid_request_error' if status==401 else 'server_error','code':'invalid_api_key' if status==401 else None}}).encode());return
        try:
            tools={x['function']['name']:x['function']['parameters'] for x in q.get('tools',[])}
            verify({'read','edit','bash'}<=set(tools),'missing tools: '+str(list(tools)))
            ms=q['messages'];results={m.get('tool_call_id'):as_text(m) for m in ms if m['role']=='tool'}
            ids=['read','mark','red','fix','green']
            def check(k,word):verify(word in results.get('call_'+k,''),f'missing {k} result {list(results)}')
            edit=tools['edit']['properties']
            def args_edit(old,new):
                if 'edits' in edit:return {'path':'ledger.py','edits':[{'oldText':old,'newText':new}]}
                return {'path':'ledger.py','oldText':old,'newText':new}
            k=next((i for i in ids if 'call_'+i not in results),'done')
            if k!='read':check('read',nonce)
            if k in ('red','fix','green','done'):check('mark','replaced')
            if k in ('fix','green','done'):check('red','expected 6')
            if k in ('green','done'):check('fix','replaced')
            if k=='done':check('green','VISIBLE_GREEN')
            if k=='red':
                verify(lib.read_text()==intermediate,'checkpoint disk hash mismatch')
                if case in ('resume','term') and phase=='fresh':
                    events.append('checkpoint_seen')
                    waiting.set()
                    time.sleep(45)
                    return
            if phase=='resumed':
                verify(k in ('red','fix','green','done'),'pre-interrupt result lost')
                verify(any('Continue from the checkpoint.' in as_text(m) for m in ms if m['role']=='user'),'missing resume prompt')
            plan={'read':('read',{'path':'ledger.py'}),'mark':('edit',args_edit(orig,intermediate)),
              'red':('bash',{'command':'python3 -B test_ledger.py'}),
              'fix':('edit',args_edit('return len(values)','return sum(values)')),
              'green':('bash',{'command':'python3 -B test_ledger.py'})}
            if case=='reopen' and phase=='fresh' and k=='red':k='checkpoint'
            events.append(k)
            self.send_response(200);self.send_header('Content-Type','text/event-stream');self.end_headers()
            def chunk(delta,reason=None):
                d=dict(id='chatcmpl_fixture',object='chat.completion.chunk',created=0,model='fixture-model',choices=[dict(index=0,delta=delta,finish_reason=reason)])
                self.wfile.write(('data: '+json.dumps(d)+'\n\n').encode())
            chunk({'role':'assistant'})
            if k in ('done','checkpoint'):chunk({'content':'Fixture completed.' if k=='done' else 'Checkpoint saved; not yet fixed.'});chunk({},'stop')
            else:
                name,a=plan[k];chunk({'tool_calls':[dict(index=0,id='call_'+k,type='function',function=dict(name=name,arguments=json.dumps(a)))]});chunk({},'tool_calls')
            self.wfile.write(b'data: [DONE]\n\n')
        except (BrokenPipeError,ConnectionResetError): pass
        except Exception as e:
            failures.append(str(e)); self.send_response(400);self.send_header('Content-Type','application/json');self.end_headers();self.wfile.write(json.dumps({'error':{'message':str(e)}}).encode())
server=http.server.ThreadingHTTPServer(('127.0.0.1',19577),Handler);threading.Thread(target=server.serve_forever,daemon=True).start()
base=['/node/bin/node','/app/node_modules/jouzu/dist/cli.js','--provider','replay','--model','fixture-model','--no-skills','--no-extensions','--thinking','off','--tools','read,edit,bash','--mode','json','--print','--session-dir',str(sessions)]
env={**os.environ,'HOME':str(home),'XDG_CONFIG_HOME':str(home/'.config')}
def start(args,prompt,i):
    return subprocess.Popen(base+args+[prompt],cwd=repo,env=env,stdin=subprocess.DEVNULL,stdout=open(p/f'log{i}','w'),stderr=open(p/f'err{i}','w'))
t0=time.monotonic()
run=start(['--session-id',sid],'Read ledger.py, edit it, see the fixture test fail, fix it and rerun the test.',1)
try:
    if case in ('resume','term'):
        verify(waiting.wait(18),'never got past checkpoint')
        run.send_signal(signal.SIGTERM if case=='term' else signal.SIGINT)
        first=run.wait(9)
        phase='resumed'
        run=start(['--session',sid],'Continue from the checkpoint.',2)
    if case=='reopen':
        first=run.wait(20)
        verify(first==0 and lib.read_text()==intermediate,'checkpoint did not settle')
        phase='resumed'
        run=start(['--session',sid],'Continue from the checkpoint.',2)
    rc=run.wait(45)
except Exception as e:
    failures.append(str(e))
    if run.poll() is None:run.kill()
    run.wait()
    rc=run.returncode
def inspect_logs(i):
    log=(p/f'log{i}')
    if not log.exists(): return None
    result=Counter(); errors=[]
    for line in log.read_text().splitlines():
        try: e=json.loads(line)
        except:continue
        result[e.get('type','other')]+=1
        if e.get('type')=='tool_execution_end':
            result['tool:'+e.get('toolName','?')+':'+('error' if e.get('isError') else 'ok')]+=1
        msg=e.get('message') or {}
        if e.get('type')=='message_end' and msg.get('stopReason')=='error':
            errors.append(str(msg.get('errorMessage',''))[:220])
    return {'events':dict(result),'errors':errors,'stderr':(p/f'err{i}').read_text()[-800:]}
def hidden_grade():
    data={'__name__':'synthetic'}
    exec(compile(lib.read_text(),'ledger.py','exec'),data)
    f=data['total']
    return sum(f(a)==v for a,v in [([],0),([2,4],6),([-2,1],-1),([1.5,2],3.5),([0,0],0)])
print(json.dumps(dict(case=case,elapsed=round(time.monotonic()-t0,2),exit=rc,first_exit=locals().get('first'),trace=events,budgets=budgets,git_changes=subprocess.check_output(['git','status','--porcelain'],cwd=repo,text=True).splitlines(),failures=failures,unchanged_test=hashfile(tests)==testhash,unchanged_source=lib.read_text()==orig,exact_final=lib.read_text()==final,hidden=hidden_grade(),session_files=len(list(sessions.glob('*.jsonl'))),session_entries=[json.loads(l).get('type') for sp in sessions.glob('*.jsonl') for l in sp.read_text().splitlines()],log1=inspect_logs(1),log2=inspect_logs(2))))
if case in ('happy','resume','term','reopen','transient'):
    verify(not failures and rc==0 and lib.read_text()==final and hidden_grade()==5 and hashfile(tests)==testhash,'failed benchmark')
