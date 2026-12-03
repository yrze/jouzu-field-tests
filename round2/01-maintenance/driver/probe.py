"""Drive the installed Jouzu CLI against a deterministic tool-calling provider."""
import hashlib
import http.server
import json
import os
from pathlib import Path
import shutil
import subprocess
import threading
import time

ROOT = Path("/case")
home=ROOT/"home"
repo=ROOT/"repo"
conf=home/".config/jouzu/agent"
conf.mkdir(parents=True)
shutil.copytree("/bench/seed", repo)
def tree():
    return {p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in repo.iterdir() if p.is_file()}
before=tree()
(conf/"models.json").write_text(json.dumps({"providers":{"replay":{"baseUrl":"http://127.0.0.1:19577/v1","api":"openai-completions","apiKey":"synthetic-no-secret","models":[{"id":"fixture-model","name":"Fixture","input":["text"],"reasoning":False,"contextWindow":65536,"maxTokens":2048,"cost":dict(input=0,output=0,cacheRead=0,cacheWrite=0),"compat":{"supportsDeveloperRole":False,"supportsStore":False,"supportsReasoningEffort":False}}]}}}))
full="python3 -B -m unittest discover -v"
targeted="python3 -B -m unittest -v test_diary"
old_key='    for event in incoming:\n        if event["kind"]'
new_key='    seen = {(x["person"], x["id"]) for x in visible}\n    for event in incoming:\n        key = (event["person"], event["id"])\n        if key in seen:\n            continue\n        if event["kind"]'
old_append='        visible.append(event)'
new_append='        visible.append(event)\n        seen.add(key)'
old_time='if not any(prior["kind"] == "stayed_home" for prior in visible):'
new_time='''if not any(
                prior["kind"] == "stayed_home"
                and prior["person"] == event["person"]
                and prior["chapter"] == event["chapter"]
                and prior["day"] < event["day"]
                for prior in visible
            ):'''
def edit(*pairs):return {"path":"diary.py","edits":[{"oldText":a,"newText":b} for a,b in pairs]}
NOTE="Both diary tests pass. The full suite still fails test_captions.Captions.test_title_case, which was already failing. I left captions and tests untouched."
steps=[
 ("baseline","bash",{"command":full},["FAILED (failures=3)","test_delivery_retry","test_someone_elses_absence","test_title_case"]),
 ("locate","bash",{"command":"grep -n 'def project' *.py"},["diary.py:"]),
 ("read","read",{"path":"diary.py"},[old_time,"visible.append(event)"]),
 ("fix_key","edit",edit((old_key,new_key),(old_append,new_append)),["replaced"]),
 ("partial","bash",{"command":targeted},["FAILED (failures=1)","test_delivery_retry","ok","test_someone_elses_absence"]),
 ("fix_time","edit",edit((old_time,new_time)),["replaced"]),
 ("targeted","bash",{"command":targeted},["Ran 2 tests","OK"]),
 ("full","bash",{"command":full},["Ran 3 tests","FAILED (failures=1)","FAIL: test_title_case"]),
]
turns=[];errors=[];snaps=[]
def as_text(m):
    c=m["content"]
    return c if isinstance(c,str) else "\n".join(x["text"] for x in c if x.get("type")=="text")
class Provider(http.server.BaseHTTPRequestHandler):
    def log_message(self,*args):pass
    def do_POST(self):
        try:
            q=json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            available={x["function"]["name"]:x["function"]["parameters"] for x in q["tools"]}
            assert set(["read","bash","edit"])<=available.keys()
            seen={m["tool_call_id"]:as_text(m) for m in q["messages"] if m["role"]=="tool"}
            step=len(seen);assert len(turns)==step,(step,len(turns))
            if step:
                prev,_,_,markers=steps[step-1]
                actual=seen.get("call_"+prev,"")
                for marker in markers:
                    assert marker in actual, f"{prev}: absent marker {marker!r} in {actual[:900]!r}"
                if prev in ("baseline","partial","targeted","full"):
                    snaps.append({"after":prev,"visible_test_results":[s.strip() for s in actual.splitlines() if s.startswith(("FAILED (","Ran ","OK","FAIL: "))]})
            if step==len(steps):
                name="report"
                delta={"content":NOTE}
                stop="stop"
            else:
                name,tool,args,_=steps[step]
                delta={"tool_calls":[{"index":0,"id":"call_"+name,"type":"function","function":{"name":tool,"arguments":json.dumps(args)}}]}
                stop="tool_calls"
            turns.append(name)
            self.send_response(200);self.send_header("Content-Type","text/event-stream");self.end_headers()
            def chunk(delta,reason):
                event={"id":"chatcmpl-fixture","object":"chat.completion.chunk","created":0,"model":"fixture-model","choices":[{"index":0,"delta":delta,"finish_reason":reason}]}
                self.wfile.write(("data: "+json.dumps(event)+"\n\n").encode())
            chunk({"role":"assistant"},None);chunk(delta,None);chunk({},stop);self.wfile.write(b"data: [DONE]\n\n")
        except Exception as e:
            errors.append(str(e));self.send_response(400);self.send_header("Content-Type","application/json");self.end_headers()
            self.wfile.write(json.dumps({"error":{"message":str(e)}}).encode())
http=http.server.ThreadingHTTPServer(("127.0.0.1",19577),Provider)
threading.Thread(target=http.serve_forever,daemon=True).start()
prompt="The same family-diary entry appears twice after a delivery retry. A student can also return to school without a matching earlier absence. Fix both, run the tests, and report any unrelated pre-existing failure. Do not edit the tests."
t=time.monotonic()
r=subprocess.run(["/node/bin/node","/app/node_modules/jouzu/dist/cli.js","--provider","replay","--model","fixture-model","--no-skills","--no-extensions","--thinking","off","--tools","read,edit,bash","--mode","json","--print","--no-session",prompt],cwd=repo,env={**os.environ,"HOME":str(home),"XDG_CONFIG_HOME":str(home/".config")},stdin=subprocess.DEVNULL,capture_output=True,text=True,timeout=55)
after=tree()
out={"cli_exit":r.returncode,"turns":turns,"provider_errors":errors,"observations":snaps,"final_report_seen":NOTE in r.stdout,"changed":sorted(k for k in set(before)|set(after) if before.get(k)!=after.get(k)),"result_sha256":after["diary.py"],"elapsed_s":round(time.monotonic()-t,3),"source":(repo/"diary.py").read_text()}
if not turns:out["driver_error"]=r.stderr[-500:]+r.stdout[-500:]
print(json.dumps(out))
