"""Scripted local provider; no character or provider messages are user data."""
import hashlib,http.server,json,os,pathlib,subprocess,threading,time
from collections import Counter
P=pathlib.Path('/case');bench=pathlib.Path('/bench')
repo=P/'repo'; repo.mkdir()
subprocess.run(['git','init','-q'],cwd=repo,check=True)
home=P/'home'; cfg=home/'.config/jouzu/agent';cfg.mkdir(parents=True)
cfg.joinpath('models.json').write_text(json.dumps({'providers':{'replay':{'baseUrl':'http://127.0.0.1:19577/v1','api':'openai-completions','apiKey':'local-fixture','models':[{'id':'fixture-model','name':'Fixture model','input':['text'],'reasoning':False,'contextWindow':32768,'maxTokens':4096,'cost':dict(input=0,output=0,cacheRead=0,cacheWrite=0),'compat':{'supportsDeveloperRole':False,'supportsStore':False,'supportsReasoningEffort':False}}]}}}))
src=(bench/'fixture.html').read_text(); sha=hashlib.sha256(src.encode()).hexdigest()
trace=[]; errors=[]; init_empty=sorted(x.name for x in repo.iterdir() if x.name!='.git')
plan=[('list','bash',{'command':'ls -A'},'.git'),('create','write',{'path':'index.html','content':src},'index.html'),('readback','read',{'path':'index.html','limit':4},'Last Train'),('verify','bash',{'command':'sha256sum index.html'},sha)]
class Handler(http.server.BaseHTTPRequestHandler):
 def log_message(self,*_):pass
 def do_POST(self):
  try:
   q=json.loads(self.rfile.read(int(self.headers['Content-Length'])))
   tools={i['function']['name'] for i in q.get('tools',[])}
   assert {'bash','read','write'}<=tools
   outputs={m['tool_call_id']:str(m.get('content','')) for m in q['messages'] if m['role']=='tool'}
   action=None
   for label,tool,args,evidence in plan:
    if 'call_'+label not in outputs:
     action=(label,tool,args);break
    assert evidence in outputs['call_'+label],(label,outputs['call_'+label][:200])
   self.send_response(200);self.send_header('Content-Type','text/event-stream');self.end_headers()
   def chunk(d,r=None):
    item={'id':'chatcmpl_fixture','object':'chat.completion.chunk','created':0,'model':'fixture-model','choices':[{'index':0,'delta':d,'finish_reason':r}]};self.wfile.write(('data: '+json.dumps(item)+'\n\n').encode())
   chunk({'role':'assistant'})
   if action:
    label,tool,args=action;trace.append(label);chunk({'tool_calls':[{'index':0,'id':'call_'+label,'type':'function','function':{'name':tool,'arguments':json.dumps(args)}}]});chunk({},'tool_calls')
   else:trace.append('done');chunk({'content':'Verified fixture file.'});chunk({},'stop')
   self.wfile.write(b'data: [DONE]\n\n')
  except Exception as e:
   errors.append(str(e));self.send_response(400);self.end_headers()
server=http.server.ThreadingHTTPServer(('127.0.0.1',19577),Handler);threading.Thread(target=server.serve_forever,daemon=True).start()
start=time.monotonic()
r=subprocess.run(['/node/bin/node','/app/node_modules/jouzu/dist/cli.js','--provider','replay','--model','fixture-model','--no-skills','--no-extensions','--thinking','off','--tools','read,write,bash','--mode','json','--print',(bench/'SPEC.md').read_text()],cwd=repo,env={**os.environ,'HOME':str(home),'XDG_CONFIG_HOME':str(home/'.config')},capture_output=True,text=True,timeout=45)
count=Counter();cli_errors=[]
for line in r.stdout.splitlines():
 try:o=json.loads(line)
 except ValueError:continue
 if o.get('type')=='tool_execution_end':count[o.get('toolName')+(' error' if o.get('isError') else ' ok')]+=1
 if o.get('type')=='message_end' and o.get('message',{}).get('stopReason')=='error':cli_errors.append(o['message'].get('errorMessage','unknown'))
f=repo/'index.html'; after=sorted(x.name for x in repo.iterdir() if x.name!='.git');ok=f.is_file() and f.read_text()==src and not errors and trace==['list','create','readback','verify','done'] and r.returncode==0 and not cli_errors
print(json.dumps(dict(elapsed_seconds=round(time.monotonic()-start,3),cli_exit=r.returncode,initial_files=init_empty,final_files=after,tool_execution_ends=count,provider_trace=trace,sha256=sha if ok else None,ok=ok,errors=errors+cli_errors)))
if not ok:raise SystemExit(1)
