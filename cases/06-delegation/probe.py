"""Offline, real CLI subagent and completion transport probe."""
import argparse
from collections import Counter
from datetime import datetime, timezone
import http.server
import json
import os
from pathlib import Path
import secrets
import subprocess
import threading
import time
import uuid

parser=argparse.ArgumentParser()
parser.add_argument("mode",choices=["parallel","serial"])
args=parser.parse_args()
mode=args.mode
stamp=datetime.now(timezone.utc).isoformat()
nonce=secrets.token_hex(5)
clock=time.monotonic()
root=Path("/case")
repo=root/"fixture"
home=root/"home"
config=home/".config/jouzu"
sessions=root/"sessions"
port=19531
for p in [repo, config/"agent",sessions]:
    p.mkdir(parents=True)
port_a,port_b=threading.Event(),threading.Event()
allow_a=threading.Event()
receipt={key:f"{key}-read-{secrets.token_hex(7)}" for key in "AB"}
role_hint={key:f"role-only-{key}-{nonce}" for key in "AB"}
assignment={key:f"fixture-task-{key}-{nonce}" for key in "AB"}
main_hint=f"parent-only-{nonce}"
for key in "AB":
    path=repo/key
    path.mkdir()
    (path/"receipt.txt").write_text(receipt[key]+"\n")
starting_hashes={k:(repo/k/"receipt.txt").read_bytes().hex() for k in "AB"}
configfile={"providers":{"replay":{"api":"openai-completions","baseUrl":f"http://127.0.0.1:{port}/v1","apiKey":"synthetic-fixture-only","models":[{"id":"fixture-model","name":"Fixture Model","input":["text"],"reasoning":False,"contextWindow":32768,"maxTokens":2048,"cost":{"input":0,"output":0,"cacheRead":0,"cacheWrite":0},"compat":{"supportsStore":False,"supportsDeveloperRole":False,"supportsReasoningEffort":False}}]}}}
(config/"agent/models.json").write_text(json.dumps(configfile))
(config/"agents.json").write_text(json.dumps({"schemaVersion":1,"maxConcurrent":2 if mode=="parallel" else 1,"workspaceWriters":"serialize","roles":[{"id":"review-"+k.lower(),"description":"Fixture review "+k,
   "model":"same","thinking":"off","placement":"child","judging":True,"instructions":role_hint[k],
   "tools":["read"],"timeoutSeconds":35,"maxTurns":8} for k in "AB"]}))
trace=[]
responses=Counter()
errors=[]
launches={}
states=[]
terminal_reads={}
roles_payload={}
visible_tools={}
child_pot=[]
context_checks={}
parent_frames=[]
guard=threading.Lock()
parent_id=str(uuid.uuid4())

def record(who,event,**fields):
    with guard:
        trace.append({"ms":round(1000*(time.monotonic()-clock)), "lane":who, "event":event, **fields})

def require(v,msg):
    if not v:
        raise AssertionError(msg)

def msg(m):
    value=m.get("content")
    if isinstance(value,str):
        return value
    if isinstance(value,list):
        return "\n".join(x.get("text","") for x in value if isinstance(x,dict))
    return ""

def record_state(rows):
    summary={x["role"][-1].upper():{"id":x["id"],"session_id":x.get("childSessionId"),"status":x["status"]} for x in rows}
    if not states or states[-1]!=summary:
        states.append(summary)
        record("parent","state",roles=summary)
    return summary

def unpack(r,k):
    require("call_"+k in r, f"tool result missing: {k}")
    try:
        return json.JSONDecoder().raw_decode(r["call_"+k].lstrip())[0]
    except Exception as exc:
        raise AssertionError(f"{k}: {r['call_'+k][:230]}") from exc

class Handler(http.server.BaseHTTPRequestHandler):
    def log_message(self,*_):
        pass

    def do_POST(self):
        try:
            payload=json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            messages=payload["messages"]
            txt="\n".join(msg(m) for m in messages)
            users="\n".join(msg(m) for m in messages if m["role"]=="user")
            results={m.get("tool_call_id"): msg(m) for m in messages if m.get("role")=="tool"}
            ts=sorted(x["function"]["name"] for x in payload.get("tools",[]))
            who=next((k for k in "AB" if assignment[k] in users and main_hint not in users),"parent")
            visible_tools[who]=ts
            responses[who]+=1
            name=tool_args=output=None
            if who in "AB":
                other="B" if who=="A" else "A"
                require(role_hint[who] in txt,f"{who}: own role instructions missing")
                require(not any(v in txt for v in [main_hint,role_hint[other],assignment[other],receipt[other]]),f"{who}: cross-context marker")
                require("read" in ts and not set(ts)&{"edit","write","bash","powershell","subagent"},f"{who}: wrong built-in tool scope")
                context_checks[who]={"role_instruction_seen":True,"own_assignment_seen":True,"parent_and_sibling_markers_absent":True,"restricted_builtin_tools":True}
                record(who,"provider_request",n=responses[who])
                if "call_reader" not in results:
                    (port_a if who=="A" else port_b).set()
                    if who=="A":
                        require(allow_a.wait(24),"A timed out waiting for parent release")
                    if who=="B" and mode=="parallel":
                        require(port_a.is_set() and not allow_a.is_set(),"B did not start with A still blocked")
                    step,name,tool_args="reader","read",{"path":"receipt.txt"}
                else:
                    require(receipt[who] in results["call_reader"], f"{who}: failed own workspace read")
                    step="finish"
                    output=f"CONFIRMED {who}: {receipt[who]}"
                    child_pot.append(who)
            else:
                require(main_hint in users,"unexpected parent/provider context")
                require("subagent" in ts,"native subagent tool not exposed")
                record("parent","provider_request",n=responses[who])
                # Track tool-result-free copies of a child answer separately, rather than counting
                # duplicate strings intrinsically present in the tool payload's trace and summary.
                notifications=[{k:msg(m).count(receipt[k]) for k in "AB"} for m in messages
                    if m["role"] in {"user","system"} and any(receipt[k] in msg(m) for k in "AB")]
                parent_frames.append({"request":responses[who],"notifications":notifications})
                name="subagent"
                if "call_roles" not in results:
                    step,tool_args="roles",{"op":"roles"}
                elif "call_launchA" not in results:
                    rr=unpack(results,"roles")
                    require(rr["enabled"] and rr["maxConcurrent"]==(2 if mode=="parallel" else 1),"incorrect native concurrency settings")
                    roles_payload.update({"enabled":rr["enabled"],"maxConcurrent":rr["maxConcurrent"],"workspaceWriters":rr["workspaceWriters"]})
                    roles_payload["roles"]={r["id"]:{"tools":r["tools"],"judging":r.get("judging")} for r in rr["roles"]}
                    step,tool_args="launchA",{"op":"launch","role":"review-a","task":assignment["A"],"workspace":"A"}
                elif "call_launchB" not in results:
                    row=unpack(results,"launchA")
                    launches["A"]={"id":row["id"],"status":row["status"]}
                    require(port_a.wait(12),"first child never reached provider")
                    require(assignment["B"] not in users,"child B prompt crossed into parent user messages")
                    step,tool_args="launchB",{"op":"launch","role":"review-b","task":assignment["B"],"workspace":"B"}
                else:
                    bb=unpack(results,"launchB")
                    launches["B"]={"id":bb["id"],"status":bb["status"]}
                    require(launches["A"]["id"]!=launches["B"]["id"],"run IDs overlap")
                    # The held A and at least one native list response are required to show
                    # a running/queued scheduler state, not multiple launches in name only.
                    polls=sorted(int(k.split("list")[-1]) for k in results if k and k.startswith("call_list"))
                    status={}
                    if polls:
                        status=record_state(unpack(results,"list"+str(polls[-1]))["runs"])
                        if not allow_a.is_set():
                            if mode=="serial" and status.get("B",{}).get("status")=="queued":
                                record("A","release_after_B_queued")
                                require(not port_b.is_set(),"serial B responded before A released")
                                allow_a.set()
                            if mode=="parallel" and status.get("B",{}).get("status")=="completed":
                                record("A","release_after_B_completed")
                                allow_a.set()
                    observed = {k:unpack(results,"read"+k) for k in "AB" if "call_read"+k in results}
                    if len(observed)==2:
                        name=None
                        step="finish"
                        lines=[]
                        for k,data in observed.items():
                            other="B" if k=="A" else "A"
                            terminal=data.get("terminal") or {}
                            require(terminal.get("status")=="completed" and data["nextOffset"] is None, f"{k}: incomplete native terminal read")
                            require(receipt[k] in terminal["summary"] and receipt[other] not in json.dumps(data),f"{k}: swapped or mixed result")
                            terminal_reads[k]={"id":launches[k]["id"],"session_id":status[k]["session_id"],"status":terminal["status"],"summary":terminal["summary"],"total_bytes":data["totalBytes"],"next_offset":data["nextOffset"]}
                            lines.append(f"{k}: {receipt[k]}")
                        require(len({x["session_id"] for x in terminal_reads.values()}|{parent_id})==3 and all(x["session_id"] for x in terminal_reads.values()),"session IDs not distinct")
                        output="\n".join(lines)
                    elif all(status.get(k,{}).get("status")=="completed" for k in "AB"):
                        k=next(k for k in "AB" if k not in observed)
                        step,tool_args="read"+k,{"op":"read","id":launches[k]["id"],"offset":0}
                    else:
                        require(len(polls)<35,"native scheduler did not settle")
                        if polls:
                            time.sleep(0.13)
                        step,tool_args="list"+str(len(polls)),{"op":"list"}
            self.send_response(200)
            self.send_header("Content-Type","text/event-stream")
            self.end_headers()
            def chunk(delta,reason=None):
                p={"id":f"local-{nonce}-{who}-{responses[who]}","object":"chat.completion.chunk","created":0,
                   "model":"fixture-model","choices":[{"index":0,"delta":delta,"finish_reason":reason}]}
                self.wfile.write(("data: "+json.dumps(p)+"\n\n").encode())
            record(who,"send_"+step, tool=name, op=tool_args.get("op") if tool_args else None,
                   run_id=tool_args.get("id") if tool_args else None)
            chunk({"role":"assistant"})
            if name:
                chunk({"tool_calls":[{"index":0,"id":"call_"+step,"type":"function","function":{"name":name,"arguments":json.dumps(tool_args)}}]})
                chunk({},"tool_calls")
            else:
                chunk({"content":output})
                chunk({},"stop")
            self.wfile.write(b"data: [DONE]\n\n")
        except (BrokenPipeError,ConnectionResetError):
            pass
        except Exception as exc:
            errors.append(str(exc))
            self.send_error(400,str(exc))

provider=http.server.ThreadingHTTPServer(("127.0.0.1",port),Handler)
threading.Thread(target=provider.serve_forever,daemon=True).start()
cli=["/node/bin/node","/app/node_modules/jouzu/dist/cli.js","--provider","replay","--model","fixture-model",
     "--no-skills","--no-extensions","--thinking","off","--mode","json","--print","--session-dir",str(sessions),
     "--session-id",parent_id,
     "Run two independent, read-only fixture checks using subagent. "+main_hint]
env={**os.environ,"HOME":str(home),"XDG_CONFIG_HOME":str(home/".config"),"PI_SKIP_VERSION_CHECK":"1"}
result=subprocess.run(cli,cwd=repo,env=env,capture_output=True,text=True,timeout=60)
events=[]
for line in result.stdout.splitlines():
    try:
        row=json.loads(line)
    except ValueError:
        continue
    events.append(row)
parents=[]
cli_errors=[]
for e in events:
    if e.get("type")=="message_end":
        m=e.get("message",{})
        if m.get("role")=="assistant" and not m.get("toolCalls") and all(receipt[k] in msg(m) for k in "AB"):
            parents.append(msg(m))
        if m.get("stopReason")=="error":
            cli_errors.append(str(m.get("errorMessage",""))[:250])
files_unchanged=starting_hashes=={k:(repo/k/"receipt.txt").read_bytes().hex() for k in "AB"}
order=child_pot==(["B","A"] if mode=="parallel" else ["A","B"])
pass_=result.returncode==0 and not errors and not cli_errors and files_unchanged and order and len(parents)==1 and all(parents[0].count(receipt[k])==1 for k in "AB") and len(terminal_reads)==2
parent_log=[e for p in sessions.glob("*.jsonl") for e in (json.loads(line) for line in p.read_text().splitlines())]
explicit_receipts=[e for e in parent_log if e.get("customType")=="jouzu-subagent-read-receipt"]
completion_messages=[e for e in parent_log if e.get("customType")=="jouzu-subagent-result" or (e.get("message") or {}).get("customType")=="jouzu-subagent-result"]
received=Counter(call["run_id"] for call in trace if call.get("op")=="read")
session_records={}
for p in home.rglob("run.json"):
    record_json=json.loads(p.read_text())
    run_id=record_json.get("id")
    if run_id in received:
        session_records[run_id]={"handled":(record_json.get("completion") or {}).get("handled"),"status":record_json.get("status")}
pass_=pass_ and len(received)==2 and list(received.values())==[1,1] and not completion_messages
evidence=dict(mode=mode,started_utc=stamp,fixture_id=nonce,parent_session_id=parent_id,cli_exit=result.returncode,
    roles=roles_payload,launch=launches,states=states,reads=terminal_reads,child_finish_order=child_pot,
    completions_in_parent=len(parents),parent_result=parents,provider_request_counts=dict(responses),
    parent_receive_frames=parent_frames,available_tools=visible_tools,files_unchanged=files_unchanged,
    child_context_checks=context_checks,automatic_completion_messages=len(completion_messages),
    terminal_observation_receipts=len(explicit_receipts),persisted_run_status=session_records,
    traces=trace,errors=errors,cli_errors=cli_errors,pass_=pass_)
if not pass_:
    evidence["stderr"]=result.stderr[-600:].replace(str(root),"<sandbox>")
print(json.dumps(evidence))
if not pass_:
    raise SystemExit(1)
