"""Offline RPC integration probe. Prints only synthetic observations."""
import http.server,json,os,pathlib,queue,subprocess,sys,threading,time
p=pathlib.Path('/case');home=p/'home';conf=home/'.config/jouzu/agent';conf.mkdir(parents=True);sessions=p/'sessions';sessions.mkdir()
model='fixture-model'; ok='復帰できました。Ready again.'
(conf/'models.json').write_text(json.dumps({'providers':{'replay':{'baseUrl':'http://127.0.0.1:19577/v1','api':'openai-completions','apiKey':'dummy','models':[{'id':model,'name':'Fixture','input':['text'],'contextWindow':16384,'maxTokens':2048}]}}}))
received=[]; blocked=threading.Event(); release=threading.Event()
class Handler(http.server.BaseHTTPRequestHandler):
 def log_message(self,*args):pass
 def do_POST(self):
  data=json.loads(self.rfile.read(int(self.headers['Content-Length'])))
  users=[m['content'] for m in data['messages'] if m['role']=='user']
  latest=json.dumps(users[-1],ensure_ascii=False); mode='error' if 'ERR_401' in latest else 'block' if 'HOLD_REQUEST' in latest else 'ok';received.append(mode)
  if mode=='error':
   msg=json.dumps({'error':{'message':'Synthetic authentication failure.','type':'invalid_request_error','code':'invalid_api_key'}}).encode()
   self.send_response(401);self.send_header('Content-Type','application/json');self.end_headers();self.wfile.write(msg);return
  if mode=='block':blocked.set();release.wait(12);return
  self.send_response(200);self.send_header('Content-Type','text/event-stream');self.end_headers()
  for delta,reason in [({'role':'assistant'},None),({'content':ok},None),({},'stop')]:
   chunk=dict(id='fixture',object='chat.completion.chunk',created=0,model=model,choices=[dict(delta=delta,index=0,finish_reason=reason)])
   self.wfile.write(('data: '+json.dumps(chunk)+'\n\n').encode())
  self.wfile.write(b'data: [DONE]\n\n')
srv=http.server.ThreadingHTTPServer(('127.0.0.1',19577),Handler);threading.Thread(target=srv.serve_forever,daemon=True).start()
cmd=['/node/bin/node','/app/node_modules/jouzu/dist/cli.js','--provider','replay','--model',model,'--no-skills','--no-extensions','--thinking','off','--no-tools','--mode','rpc','--session-dir',str(sessions)]
if sys.argv[1:] == ['terminal']:
 import terminal_probe
 terminal_probe.run(cmd,home,ok,received,release)
 raise SystemExit(0)
proc=subprocess.Popen(cmd,env={**os.environ,'HOME':str(home),'XDG_CONFIG_HOME':str(home/'.config')},stdin=-1,stdout=-1,stderr=-3,text=True,encoding='utf-8')
q=queue.Queue(); history=[]
def read():
 for line in proc.stdout:
  try:q.put(json.loads(line))
  except ValueError:pass
threading.Thread(target=read,daemon=True).start()
def send(kind,**kwargs):
 ident='cmd'+str(time.monotonic_ns());proc.stdin.write(json.dumps(dict(type=kind,id=ident,**kwargs))+'\n');proc.stdin.flush();return ident
def wait(fn,timeout=9):
 for e in history:
  if fn(e):return e
 end=time.monotonic()+timeout
 while 1:
  e=q.get(timeout=max(0.001,end-time.monotonic()));history.append(e)
  if fn(e):return e
def resp(kind,**kw):
 ident=send(kind,**kw);return wait(lambda e:e.get('id')==ident)
def finish(after):
 return wait(lambda e:e.get('type')=='agent_end' and sum(x.get('type')=='agent_end' for x in history)>after)
out={}
try:
 first=resp('get_state')['data'];sid=first['sessionId'];out['idle_at_start']=first['isStreaming'] is False
 for n,(mode,msg) in enumerate([('error','ERR_401'),('block','HOLD_REQUEST'),('ok','復帰を確認。Please reply.')]):
  b=resp('prompt',message=msg); obs={'prompt_ack_success':b.get('success')}
  if mode=='block':
   obs['provider_received']=blocked.wait(8)
   obs['streaming_while_blocked']=resp('get_state')['data']['isStreaming']
   obs['abort_ack_success']=resp('abort').get('success')
  finish(n);state=resp('get_state')['data'];messages=resp('get_messages')['data']['messages'];m=messages[-1]
  obs.update(same_session=state['sessionId']==sid,idle_after=state['isStreaming'] is False,last_role=m.get('role'),stop_reason=m.get('stopReason'),error_detail=m.get('errorMessage'))
  if mode=='ok':
   obs['japanese_in_history']=any('復帰を確認' in json.dumps(a,ensure_ascii=False) for a in messages if a.get('role')=='user')
   obs['japanese_reply']=any(x.get('text')==ok for x in m['content'] if isinstance(x,dict))
  out[mode]=obs
 out['requests']=received;out['expected']=out['error']['stop_reason']=='error' and out['block']['stop_reason']=='aborted' and out['ok']['japanese_reply'] and all(out[n]['same_session'] and out[n]['idle_after'] for n in ('error','block','ok')); print(json.dumps(out,ensure_ascii=False,indent=2))
 if not out['expected']:raise SystemExit(1)
finally:
 release.set();proc.kill();proc.wait();srv.shutdown()
