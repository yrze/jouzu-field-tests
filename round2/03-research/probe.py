import hashlib, http.server, json, pathlib, os, re, secrets, subprocess, sys, threading, time, urllib.request

bench=pathlib.Path("/bench")
work=pathlib.Path("/case")
report=[]
prompts=json.loads((bench/"prompts.json").read_text())
docs=["01-proposal.txt","02-minutes.txt","03-dispatch.txt","04-flyer.txt"]
lanes={"research":docs,"ux":["game.html","browser-observations.json"]}
mode=sys.argv[1] if len(sys.argv)>1 else "scripted"
reps=int(sys.argv[2]) if len(sys.argv)>2 else 3

browser=json.loads(subprocess.check_output(['/node/bin/node','/bench/browser.mjs'],text=True,timeout=60))
print(json.dumps({"type":"browser-validation",**browser}),flush=True)
if mode=="browser":sys.exit(0)
version=json.loads(pathlib.Path('/app/node_modules/jouzu/package.json').read_text())['version']
cli=['/node/bin/node','/app/node_modules/jouzu/dist/cli.js','--no-session','--no-skills','--no-extensions','--thinking','off']
for i in range(reps):
 for lane,files in lanes.items():
  repo=work/f"{lane}-{i}"; repo.mkdir()
  evidence={x:(bench/x).read_text() for x in docs} if lane=="research" else {"game.html":(bench/"lantern.html").read_text(),"browser-observations.json":(work/"browser.json").read_text()}
  markers={x:secrets.token_hex(10) for x in evidence}
  for fn,body in evidence.items():
   (repo/fn).write_text(json.dumps({**json.loads(body),"sample":markers[fn]}) if fn.endswith(".json") else body+(f"\n<!-- sample {markers[fn]} -->\n" if fn.endswith(".html") else f"\nSample: {markers[fn]}\n"))
  before={p.name:p.read_bytes() for p in repo.iterdir()}
  home=work/f"home-{lane}-{i}"; c=home/".config/jouzu/agent"; c.mkdir(parents=True)
  opts={'baseUrl':'http://127.0.0.1:19581/v1' if mode=="scripted" else 'http://127.0.0.1:19483/v1','api':'openai-completions','apiKey':'no-secret','models':[{'id':'fixture-model' if mode=="scripted" else 'qwen25-coder-7b','name':'Local test provider','input':['text'],'reasoning':False,'contextWindow':16384 if mode=="scripted" else int(os.getenv("LIVE_CONTEXT","8192")),'maxTokens':1400 if mode=="scripted" else 480,'cost':dict(input=0,output=0,cacheRead=0,cacheWrite=0),'compat':{'supportsDeveloperRole':False,'supportsStore':False,'supportsReasoningEffort':False}}]}
  (c/"models.json").write_text(json.dumps({'providers':{'fixture':opts}}))
  env=dict(os.environ,HOME=str(home),XDG_CONFIG_HOME=str(home/".config"))
  trace=[]; problems=[]
  class Provider(http.server.BaseHTTPRequestHandler):
   def log_message(self,*_): pass
   def do_POST(self):
    try:
     if self.path!='/v1/chat/completions':raise ValueError("wrong API route")
     q=json.loads(self.rfile.read(int(self.headers['Content-Length'])))
     if {x['function']['name'] for x in q.get('tools',[])}!={'read'}:raise ValueError("read-only tool set changed")
     results={x['tool_call_id']:x["content"] for x in q['messages'] if x['role']=='tool'}
     expected=[f"call_doc{j}" for j in range(len(files))]
     if list(results)!=expected[:len(results)]:raise ValueError("tool ID/order mismatch")
     for n,key in enumerate(results):
      val=results[key] if isinstance(results[key],str) else json.dumps(results[key])
      if markers[files[n]] not in val:raise ValueError("real tool output did not round-trip")
     n=len(results)
     def emit(delta,reason=None):
      d=dict(id='chatcmpl_read',object='chat.completion.chunk',created=0,model='fixture-model',choices=[dict(index=0,delta=delta,finish_reason=reason)])
      self.wfile.write(('data: '+json.dumps(d)+'\n\n').encode())
     self.send_response(200);self.send_header('Content-Type','text/event-stream');self.end_headers()
     emit({'role':'assistant'})
     if n<len(files):
      fn=files[n];trace.append({"read":fn,"roundtripped_prior_results":n})
      emit({'tool_calls':[dict(index=0,id=expected[n],type='function',function=dict(name='read',arguments=json.dumps({'path':fn})))]})
      emit({},'tool_calls')
     else:
      trace.append({"verified_source_roundtrips":n})
      emit({'content':f'Scripted transport fixture verified {n} read results; no autonomous evaluation was run.'})
      emit({},'stop')
     self.wfile.write(b'data: [DONE]\n\n')
    except (BrokenPipeError,ConnectionResetError):pass
    except Exception as e:
     problems.append(str(e));self.send_response(400);self.send_header('Content-Type','application/json');self.end_headers();self.wfile.write(json.dumps({"error":{"message":str(e)}}).encode())
  server=None
  if mode=="scripted":
   http.server.ThreadingHTTPServer.allow_reuse_address=True
   server=http.server.ThreadingHTTPServer(('127.0.0.1',19581),Provider)
   threading.Thread(target=server.serve_forever,daemon=True).start()
  elif i==0 and lane=="research":
   adapter=pathlib.Path('/model/benchmark-coder7-server.mjs').read_text()
   context=int(os.getenv("LIVE_CONTEXT","8192"))
   adapter=adapter.replace("'node-llama-cpp'","'/model/node_modules/node-llama-cpp/dist/index.js'").replace('contextSize:4096',f'contextSize:{context}').replace('temperature:.25','temperature:0,seed:17').replace('console.error("context ready",sys.length,users.length);','console.error("requested completion budget",q.max_tokens??q.max_completion_tokens);')
   adapter_file=work/"model-adapter.mjs"
   adapter_file.write_text(adapter)
   model_proc=subprocess.Popen(['/node/bin/node',str(adapter_file)],env=dict(os.environ,AUDIT_LIMIT='480'))
   for j in range(60):
    try:
     urllib.request.urlopen('http://127.0.0.1:19483/health',timeout=1).close()
     break
    except OSError:
     if model_proc.poll() is not None:raise RuntimeError("Model server exited")
     time.sleep(1)
   else:raise RuntimeError("Model health check timeout")
  if mode=="scripted":
   task=prompts[lane]+" Read these granted local documents: "+", ".join(files)
  else:
   task=prompts[lane]+"\n\n"+"\n\n".join(f"--- {fn} ---\n{evidence[fn]}" for fn in files)
  start=time.monotonic()
  args=['--provider','fixture','--model','fixture-model' if mode=="scripted" else 'qwen25-coder-7b']
  try:
   res=subprocess.run(cli+args+(['--tools','read'] if mode=="scripted" else ['--no-tools'])+['--print',task],cwd=repo,env=env,text=True,stdin=subprocess.DEVNULL,capture_output=True,timeout=155)
   unchanged=before=={p.name:p.read_bytes() for p in repo.iterdir() if p.is_file()} and all(p.is_file() for p in repo.iterdir())
   expected_summary=f"Scripted transport fixture verified {len(files)} read results; no autonomous evaluation was run."
   passed=(res.returncode==0 and not problems and unchanged and trace[-1:]==[{"verified_source_roundtrips":len(files)}] and expected_summary in res.stdout) if mode=="scripted" else None
   print(json.dumps(dict(type=mode,jouzu=version,lane=lane,repeat=i+1,elapsed=round(time.monotonic()-start,2),exit=res.returncode,unchanged=unchanged,transport_pass=passed,trace=trace,problems=problems,answer=res.stdout.strip(),stderr=res.stderr.strip() if res.returncode or problems else "")),flush=True)
   report.append(passed)
  except subprocess.TimeoutExpired:
   print(json.dumps(dict(type=mode,jouzu=version,lane=lane,repeat=i+1,result="time_budget_reached_155s")),flush=True)
   report.append(False)
  finally:
   if server:server.shutdown();server.server_close()
if mode=="live":model_proc.terminate();model_proc.wait(timeout=10)
if mode=="scripted" and not all(report):sys.exit(1)
