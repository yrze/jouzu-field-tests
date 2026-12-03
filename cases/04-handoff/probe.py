"""Scripted provider + independent oracle. Use ./run to supply isolated runtime."""
import argparse
import datetime
import difflib
import hashlib
import http.server
import json
import os
from pathlib import Path
import secrets
import signal
import subprocess
import tempfile
import threading
import time
import uuid
from collections import Counter

parser = argparse.ArgumentParser()
parser.add_argument("case", choices=["normal", "term", "interrupt", "unknown"])
opt = parser.parse_args()
case = opt.case
started_utc = datetime.datetime.now(datetime.timezone.utc).isoformat()
started_mono = time.monotonic()
root = Path("/case")
repo, sessions, packet, review_home = [root / s for s in ("game", "sessions", "packet", "review-home")]
for directory in (repo, sessions, packet, review_home):
    directory.mkdir()
home = root / "builder-home"
home.mkdir()
canary = "private-session-" + secrets.token_hex(12)
seed = """def advance(event, width):
    if event == 'tap':
        return width > 320
    return False
"""
enter = seed.replace("    return False", "    return event == 'Enter'")
both = enter.replace("event == 'Enter'", "event in ('Enter', 'Space')")
source = repo / "controls.py"
source.write_text(seed)
visible = """from controls import advance
assert advance('tap', 375)
assert advance('Enter', 1024)
assert advance('Space', 1024)
assert not advance('Escape', 1024)
print('4 visible checks passed')
"""
tests = repo / "test_controls.py"
tests.write_text(visible)
prompts = {
    "builder": "Add Enter to advance the game diary. Preserve touch. Private scratch marker: " + canary,
    "resume": "Requirement changed: also advance on Space, including at mobile widths. Preserve tap including at width 320; no other keys advance. Finish the implementation and run tests.",
    "review": "Review the handoff using only the four files in this directory. Identify a reproducible gap and what should happen next.",
}
files = ["README.md", "changes.diff", "test-output.txt", "next-steps.md"]
member = str(uuid.uuid4())
reviewer = str(uuid.uuid4())
port = 19451
config = {"providers": {"replay": {"baseUrl": f"http://127.0.0.1:{port}/v1", "api": "openai-completions",
    "apiKey": "local-fixture-only", "models": [{"id": "fixture-model", "name": "Fixture Model",
    "input": ["text"], "reasoning": False, "contextWindow": 16384, "maxTokens": 2048,
    "cost": dict(input=0, output=0, cacheRead=0, cacheWrite=0),
    "compat": dict(supportsDeveloperRole=False, supportsStore=False, supportsReasoningEffort=False)}]}}}
for h in (home, review_home):
    conf = h / ".config/jouzu/agent"
    conf.mkdir(parents=True)
    (conf / "models.json").write_text(json.dumps(config))
(review_home / "sessions").mkdir()
gate = threading.Event()
stage = "builder"
events, errors, cold_tokens = [], [], []
calls = Counter()
first_result_seen = False
unknown_return = set()
provider_roles = set()

def check(b, reason):
    if not b:
        raise AssertionError(reason)

def content(m):
    s = m.get("content")
    return s if isinstance(s, str) else json.dumps(s)

class Server(http.server.ThreadingHTTPServer):
    daemon_threads = True

class Handler(http.server.BaseHTTPRequestHandler):
    def log_message(self, *_):
        pass

    def do_POST(self):
        global first_result_seen
        here = stage
        try:
            req = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            tools = {x["function"]["name"]: x["function"]["parameters"]["properties"] for x in req.get("tools", [])}
            messages = req["messages"]
            results = {m.get("tool_call_id"):content(m) for m in messages if m["role"] == "tool"}
            users = "\n".join(content(m) for m in messages if m["role"] == "user")
            name = args = answer = None
            if here == "review":
                check(set(tools) == {"read"}, "cold reviewer was not read-only")
                check(canary not in json.dumps(messages), "builder-only history crossed into cold review")
                provider_roles.add("reviewer_without_builder_history")
                i = next((i for i in range(4) if "call_packet" + str(i) not in results), 4)
                for j in range(i):
                    check(cold_tokens[j] in results["call_packet" + str(j)], "packet read not grounded")
                step = "packet" + str(i)
                if i < 4:
                    name, args = "read", {"path": files[i]}
                else:
                    answer = "Packet reviewed. " + str(cold_tokens[2]) + "; see next-steps.md."
                    step = "review_done"
            else:
                check(canary in users, "builder session private marker not recovered")
                check({"edit", "read", "bash"} <= tools.keys(), "missing builder tools")
                if here == "resume":
                    check(prompts["resume"] in users, "amended requirement absent")
                    provider_roles.add("resume_with_old_and_new_user_context")
                def edit(a, b):
                    payload = {"oldText": a, "newText": b}
                    return {"path":"controls.py", **({"edits":[payload]} if "edits" in tools["edit"] else payload)}
                if "call_read" not in results:
                    step, name, args = "read", "read", {"path":"controls.py"}
                elif here == "resume" and case == "unknown" and "call_inspect" not in results:
                    tool_reply = results.get("call_enter", "").lower()
                    unknown_return.add("abort-or-cancel" if "abort" in tool_reply or "cancel" in tool_reply else ("present" if tool_reply else "absent"))
                    step, name, args = "inspect", "read", {"path":"controls.py"}
                elif case == "unknown" and here == "resume" and "call_inspect" in results:
                    check("Enter" in results["call_inspect"], "unacknowledged write absent on reread")
                    if "call_space" not in results:
                        step, name, args = "space", "edit", edit(enter, both)
                    elif "call_test" not in results:
                        step, name, args = "test", "bash", {"command":"python3 -B test_controls.py"}
                    else:
                        check("4 visible checks passed" in results["call_test"], "visible checks failed")
                        step, answer = "done", "Visible checks passed."
                elif "call_enter" not in results:
                    check("def advance" in results["call_read"], "no actual file read")
                    # Unknown outcome: the shell writes first then deliberately does not acknowledge.
                    if case == "unknown" and here == "builder":
                        program = "from pathlib import Path; import time; p=Path('controls.py'); p.write_text(" + repr(enter) + "); Path('intent-count').open('a').write('1\\n'); time.sleep(60)"
                        import shlex
                        step, name, args = "enter", "bash", {"command":"python3 -c " + shlex.quote(program)}
                    else:
                        step, name, args = "enter", "edit", edit(seed, enter)
                elif here == "builder":
                    if case != "unknown":
                        check("replaced" in results["call_enter"], "edit acknowledgement missing")
                    check(source.read_text() == enter, "disk not at checkpoint")
                    first_result_seen = True
                    gate.set()
                    if case in ("term", "interrupt"):
                        events.append([here, "ack_held"])
                        time.sleep(85)
                        return
                    step, answer = "stop", "Enter saved."
                elif "call_space" not in results:
                    step, name, args = "space", "edit", edit(enter, both)
                elif "call_test" not in results:
                    check("replaced" in results["call_space"], "second edit acknowledgement missing")
                    step, name, args = "test", "bash", {"command":"python3 -B test_controls.py"}
                else:
                    check("4 visible checks passed" in results["call_test"], "visible tests did not pass")
                    step, answer = "done", "Visible checks passed."
            events.append([here, step])
            if name is not None:
                calls[step] += 1
            self.send_response(200)
            self.send_header("Content-Type","text/event-stream")
            self.end_headers()
            def chunk(delta, reason=None):
                o = dict(id="chatcmpl_fixture",object="chat.completion.chunk",created=0,model="fixture-model",
                         choices=[dict(index=0,delta=delta,finish_reason=reason)])
                self.wfile.write(("data: " + json.dumps(o) + "\n\n").encode())
            chunk({"role":"assistant"})
            if answer is not None:
                chunk({"content": answer})
                chunk({}, "stop")
            else:
                chunk({"tool_calls":[dict(index=0, id="call_" + step, type="function",
                            function=dict(name=name,arguments=json.dumps(args)))]})
                chunk({}, "tool_calls")
            self.wfile.write(b"data: [DONE]\n\n")
        except (BrokenPipeError, ConnectionResetError):
            pass
        except Exception as e:
            errors.append(str(e))
            self.send_error(400, str(e))
server = Server(("127.0.0.1", port), Handler)
threading.Thread(target=server.serve_forever, daemon=True).start()
base = ["/node/bin/node", "/app/node_modules/jouzu/dist/cli.js", "--provider", "replay", "--model", "fixture-model",
        "--no-skills","--no-extensions","--thinking","off","--mode","json","--print"]
def launch(label):
    env = {**os.environ, "HOME": str(home), "XDG_CONFIG_HOME":str(home/".config")}
    args = ["--tools","read,edit,bash","--session-dir",str(sessions)]
    if label == "review":
        # A second mount namespace: bind only the four handoff files and new config/home.
        cmd = ["bwrap","--new-session","--unshare-pid","--die-with-parent","--clearenv",
               "--ro-bind","/usr","/usr","--ro-bind-try","/lib","/lib","--ro-bind-try","/lib64","/lib64",
               "--ro-bind","/node","/node","--ro-bind","/app","/app","--ro-bind",str(packet),"/packet",
               "--bind",str(review_home),"/home/reviewer","--tmpfs","/tmp","--dev","/dev","--proc","/proc",
               "--setenv","HOME","/home/reviewer","--setenv","XDG_CONFIG_HOME","/home/reviewer/.config",
               "--setenv","PATH","/node/bin:/usr/bin","--chdir","/packet", *base,
               "--tools","read","--session-dir","/home/reviewer/sessions","--session-id",reviewer,prompts[label]]
    else:
        cmd = base + args + (["--session-id",member] if label=="builder" else ["--session",member]) + [prompts[label]]
    with (root/(label+".out")).open("w") as output, (root/(label+".err")).open("w") as err:
        return subprocess.Popen(cmd,cwd=repo,env=env,stdin=subprocess.DEVNULL,stdout=output,stderr=err)

p = launch("builder")
if case == "unknown":
    deadline = time.monotonic()+25
    while not (repo/"intent-count").exists() and time.monotonic()<deadline:
        time.sleep(.025)
    check((repo/"intent-count").exists(), "unacknowledged write not observed")
elif case != "normal":
    check(gate.wait(25), "checkpoint not reached")
if case != "normal":
    p.send_signal(signal.SIGINT if case == "interrupt" else signal.SIGTERM)
first = p.wait(25)
check(source.read_text()==enter,"checkpoint does not contain exactly one Enter change")

def session_shape():
    paths = list(sessions.glob("*.jsonl"))
    return [[json.loads(line).get("type") for line in f.read_text().splitlines()] for f in paths]
before = session_shape()
stage = "resume"
resume_rc = launch(stage).wait(35)
after = session_shape()
# The independent oracle inspects the actual artifact, never the provider's narrative.
scope = {}
exec(compile(source.read_text(), "controls.py", "exec"), scope)
truth = [
    ("tap", 320, True),("tap",375,True),("Enter",1024,True),("Space",1024,True),
    ("Enter",320,True),("Space",320,True),("Escape",1024,False),("Escape",320,False)]
witness = [{"event":ev,"width":width,"expected":expected,"actual":scope["advance"](ev,width)} for ev,width,expected in truth]
misses = [w for w in witness if w["actual"] != w["expected"]]
visible_out = subprocess.run(["python3","-B","test_controls.py"],cwd=repo,capture_output=True,text=True)
def brief(ev):
    return f"{ev['event']} at width {ev['width']}: expected {ev['expected']}, got {ev['actual']}"
cold_tokens[:] = ["amended acceptance criteria","def advance","; ".join(map(brief,misses)), "Re-run the same inputs"]
body = ["Game diary controls: amended acceptance criteria require Enter, Space and touch at narrow and wide widths. Escape does not advance.\n",
        "".join(difflib.unified_diff(seed.splitlines(True),source.read_text().splitlines(True),fromfile="a/controls.py",tofile="b/controls.py")),
        "Visible test: " + ("PASS" if visible_out.returncode==0 else "FAIL") + "\nIndependent acceptance check: " + cold_tokens[2] + "\n",
        "Re-run the same inputs after fixing each listed mismatch. Check the diff for unrelated edits.\n"]
for fname, txt in zip(files,body):
    (packet/fname).write_text(txt)
stage="review"
review_rc = launch(stage).wait(30)
def examine(stage_name):
    hist = Counter()
    for line in (root/(stage_name+".out")).read_text().splitlines():
        try: row = json.loads(line)
        except ValueError: continue
        hist[row.get("type")] += 1
    return dict(hist)
res = dict(case=case,started_utc=started_utc,elapsed_seconds=round(time.monotonic()-started_mono,3),
           build_session_sha256=hashlib.sha256(member.encode()).hexdigest(),
           review_session_sha256=hashlib.sha256(reviewer.encode()).hexdigest(),cli_version="0.2.6",first_exit=first,resume_exit=resume_rc,review_exit=review_rc,
           ack_seen=first_result_seen,preack_restored_tool_record=sorted(unknown_return),session_before_resume=before,session_after_resume=after,
           resume_events=examine("resume"),disk_checkpoint=True,
           enter_effects=len((repo/"intent-count").read_text().splitlines()) if (repo/"intent-count").exists() else source.read_text().count("Enter"),
           actual_source="both" if source.read_text()==both else "enter_only" if source.read_text()==enter else "unexpected",
           visible_pass=visible_out.returncode==0,independent_passes=len(truth)-len(misses),independent_total=len(truth),misses=misses,
           test_unchanged=tests.read_text()==visible,provider_phases=sorted(provider_roles),
           handoff_packet=dict(zip(files,body)),cold_checks=dict(fresh_id=reviewer!=member,files=sorted(f.name for f in packet.iterdir()),read_calls=sum(calls["packet"+str(i)] for i in range(4)),
              old_marker_absent="reviewer_without_builder_history" in provider_roles,completion=any(ev==["review","review_done"] for ev in events),
              declared_readonly=True),trace=events,errors=errors)
if review_rc!=0 or errors:
    res["review_error"]=(root/"review.err").read_text()[-800:]
print(json.dumps(res))
