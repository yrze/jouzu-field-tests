"""Test bundled VCC through the unmodified Jouzu RPC frontend, offline."""
from datetime import UTC, datetime
import hashlib
import http.server
import json
import os
from pathlib import Path
import queue
import re
import secrets
import subprocess
import sys
import threading
import time
import uuid

CASE = Path("/case")
MODEL = "fixture-model"
ARCHIVE = "archive-fixture.txt"
LABEL = "archive-id"
STALE = "fixture-has-no-original-record\n"
FILLER = "One quiet afternoon a traveler recorded a turn in the imaginary route journal. "
JOUZU = Path("/app/node_modules/jouzu")
SCOPES = ["INITIAL_READ", "FILLER_ONE", "FILLER_TWO", "FILLER_THREE",
          "LAST_TAIL", "MISSING_CHECK", "RECALL_CHECK"]

def msg_text(content):
    if isinstance(content, str):
        return content
    return "\n".join(i.get("text", "") for i in content if isinstance(i, dict))

def require(value, description):
    if not value:
        raise RuntimeError(description)

def read_jsonl(path):
    return [json.loads(line) for line in path.read_text().splitlines() if line]

def run_case(repeat, twice=False):
    t0 = time.monotonic()
    started = datetime.now(UTC).isoformat(timespec="milliseconds")
    root = CASE / str(repeat); repo = root / "repo"; home = root / "home"
    cfg = home / ".config/jouzu/agent"; sessions = root / "sessions"
    for p in (cfg, repo, sessions):
        p.mkdir(parents=True)
    nonce = "nonce-" + secrets.token_hex(16)
    absent = "never-present-" + secrets.token_hex(10)
    fixture = repo / ARCHIVE
    fixture.write_text(("Old synthetic notes; no current route.\n" * 20) +
                       f"{LABEL}: {nonce}\n" + ("Historical route metadata.\n" * 110))
    t = {"requests": [], "errors": []}
    rpc_events = []
    active = {"tag": None}
    trace_lock = threading.Lock()

    class Provider(http.server.BaseHTTPRequestHandler):
        def log_message(self, *_):
            pass

        def do_POST(self):
            try:
                require(self.path == "/v1/chat/completions", "unexpected provider path")
                req = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                messages = req["messages"]
                user = [msg_text(m["content"]) for m in messages if m["role"] == "user"]
                tag = next((q for q in SCOPES if user and user[-1].startswith(q)), None)
                if active["tag"] == "COMPACTION" or tag is None:
                    with trace_lock:
                        t["requests"].append({"tag": "unexpected_provider_during_compaction_or_unknown"})
                    self.send_error(400, "Compaction unexpectedly called the provider")
                    return
                require(tag == active["tag"], "provider turn does not match RPC turn")
                tools = {x["function"]["name"] for x in req.get("tools", [])}
                receipts = {x.get("tool_call_id"): msg_text(x["content"]) for x in messages if x["role"] == "tool"}
                wire = json.dumps(messages, ensure_ascii=False, separators=(",", ":"))
                sent_read = "fixture_initial_read" in receipts
                info = {"tag": tag, "messages_utf8_bytes": len(wire.encode()),
                        "message_count": len(messages), "has_nonce": nonce in wire,
                        "has_initial_read_receipt": sent_read, "vcc_tool_advertised": "vcc_recall" in tools}
                if tag in ("MISSING_CHECK", "RECALL_CHECK"):
                    require(fixture.read_text() == STALE, "read-source negative control was not replaced")
                    require(not sent_read, "original read receipt survived in current context")
                call = None
                response = None
                if tag == "INITIAL_READ":
                    if "fixture_initial_read" not in receipts:
                        require(not info["has_nonce"] and "read" in tools,
                                "nonce leaked to first prompt, or read tool missing")
                        call = ("fixture_initial_read", "read", {"path": ARCHIVE})
                    else:
                        require(f"{LABEL}: {nonce}" in receipts["fixture_initial_read"],
                                "no exact value in original read receipt")
                        info["initial_receipt_exact"] = True
                        response = "The synthetic note was read."
                elif tag == "MISSING_CHECK":
                    require(not info["has_nonce"], "nonce appears before positive recall")
                    if "fixture_missing_recall" not in receipts:
                        require("vcc_recall" in tools, "bundled vcc_recall tool is not advertised")
                        call = ("fixture_missing_recall", "vcc_recall", {"query": absent})
                    else:
                        info["no_match_from_tool"] = "No matches" in receipts["fixture_missing_recall"]
                        require(info["no_match_from_tool"], "missing-label lookup did not return no-match")
                        response = "NOT_FOUND"
                elif tag == "RECALL_CHECK":
                    # The scripted provider chooses the tool, but the final
                    # nonce value is extracted from its actual reply only.
                    if "fixture_positive_recall" not in receipts:
                        require(not info["has_nonce"], "nonce survived in compact summary or current messages")
                        require("vcc_recall" in tools, "bundled vcc_recall tool is not advertised")
                        call = ("fixture_positive_recall", "vcc_recall", {"query": LABEL})
                    else:
                        match = re.search(r"archive-id:\s*(nonce-[0-9a-f]{32})\b",
                                          receipts["fixture_positive_recall"])
                        info["exact_nonce_in_recall_reply"] = bool(match and match.group(1) == nonce)
                        info["recall_receipt_sha256"] = hashlib.sha256(receipts["fixture_positive_recall"].encode()).hexdigest()
                        require(info["exact_nonce_in_recall_reply"],
                                "recall evidence did not contain nonce (possible result clipping)")
                        response = match.group(1)
                else:
                    response = "Synthetic filler acknowledged."
                info["outgoing_call"] = call[1] if call else None
                with trace_lock:
                    t["requests"].append(info)

                self.send_response(200)
                self.send_header("Content-Type", "text/event-stream")
                self.end_headers()

                def stream(delta, reason=None):
                    chunk = dict(id="vcc-fixture", object="chat.completion.chunk", created=1,
                                 model=MODEL, choices=[dict(index=0, delta=delta, finish_reason=reason)])
                    self.wfile.write(("data: " + json.dumps(chunk) + "\n\n").encode())

                stream({"role": "assistant"})
                if call:
                    k, name, args = call
                    stream({"tool_calls": [{"index": 0, "id": k, "type": "function",
                                            "function": {"name": name, "arguments": json.dumps(args)}}]})
                    stream({}, "tool_calls")
                else:
                    stream({"content": response})
                    stream({}, "stop")
                self.wfile.write(b"data: [DONE]\n\n")
            except Exception as exc:
                with trace_lock:
                    t["errors"].append(str(exc))
                self.send_error(400, "fixture check failed")

    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Provider)
    srv.daemon_threads = True
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    (cfg / "models.json").write_text(json.dumps({"providers": {"replay": {
        "baseUrl": f"http://127.0.0.1:{srv.server_port}/v1", "api": "openai-completions",
        "apiKey": "fixture-no-credentials",
        "models": [{"id": MODEL, "name": "Test fixture", "input": ["text"],
                    "contextWindow": 32768, "maxTokens": 256, "reasoning": False,
                    "compat": {"supportsDeveloperRole": False, "supportsStore": False,
                               "supportsReasoningEffort": False}}]}}}))
    (cfg / "settings.json").write_text(json.dumps({"compaction": {"enabled": False,
                                      "keepRecentTokens": 1300, "reserveTokens": 4096}}))
    sid = str(uuid.uuid4())
    cmd = ["/node", str(JOUZU / "dist/cli.js"), "--provider", "replay", "--model", MODEL,
           "--no-skills", "--thinking", "off", "--tools", "read,vcc_recall",
           "--mode", "rpc", "--session-dir", str(sessions), "--session-id", sid]
    env = {**os.environ, "HOME": str(home), "XDG_CONFIG_HOME": str(home / ".config")}
    proc = subprocess.Popen(cmd, cwd=repo, env=env, text=True, encoding="utf-8",
                            stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                            stderr=subprocess.PIPE)
    events = queue.Queue()
    stderr = []

    def listen():
        for line in proc.stdout:
            try:
                events.put(json.loads(line))
            except ValueError:
                pass

    def errlog():
        for line in proc.stderr:
            stderr.append(line)

    threading.Thread(target=listen, daemon=True).start()
    threading.Thread(target=errlog, daemon=True).start()

    def wait(predicate, timeout=20):
        deadline = time.monotonic() + timeout
        for e in rpc_events:
            if predicate(e):
                return e
        while time.monotonic() < deadline:
            try:
                e = events.get(timeout=max(0.001, deadline - time.monotonic()))
            except queue.Empty:
                break
            rpc_events.append(e)
            if predicate(e):
                return e
        raise RuntimeError("RPC event deadline expired")

    def rpc(kind, **kwargs):
        req_id = uuid.uuid4().hex
        proc.stdin.write(json.dumps({"type": kind, "id": req_id, **kwargs}) + "\n")
        proc.stdin.flush()
        return wait(lambda e: e.get("id") == req_id and e.get("type") == "response")

    def ask(tag, prompt):
        active["tag"] = tag
        n = sum(e.get("type") == "agent_end" for e in rpc_events)
        require(rpc("prompt", message=tag+" "+prompt).get("success"), "prompt failed to queue")
        wait(lambda e: e.get("type") == "agent_end" and sum(
            a.get("type") == "agent_end" for a in rpc_events) > n)

    out = {"repeat": repeat, "started_utc": started}
    try:
        available = rpc("get_commands")
        commands = {c["name"] for c in (available.get("data") or {}).get("commands", [])}
        out["pi_vcc_command_advertised"] = "pi-vcc" in commands
        require(out["pi_vcc_command_advertised"], "Jouzu RPC did not register bundled pi-vcc")
        require(rpc("set_auto_compaction", enabled=False).get("success"), "could not toggle auto compaction")
        ask("INITIAL_READ", f"Read {ARCHIVE} and acknowledge it without repeating its contents.")
        for mode in ("FILLER_ONE", "FILLER_TWO", "FILLER_THREE"):
            ask(mode, FILLER * 42)
        ask("LAST_TAIL", "This short marker belongs to the newest turn. Acknowledge it.")
        fixture.write_text(STALE)
        pre = next(row for row in reversed(t["requests"]) if row["tag"] == "LAST_TAIL")
        require(pre["has_nonce"] and pre["has_initial_read_receipt"],
                "the seed tool response was missing before compaction")

        active["tag"] = "COMPACTION"
        before = len(t["requests"])
        compact = rpc("compact", customInstructions="__pi_vcc__ keep:1")
        out["compaction_provider_requests"] = len(t["requests"]) - before
        out["compact_rpc_success"] = bool(compact.get("success"))
        require(compact.get("success"), "compaction RPC failed: " + str(compact.get("error")))
        events_end = [e for e in rpc_events if e.get("type") == "compaction_end"]
        out["compaction_end_seen"] = len(events_end) == 1 and not events_end[0].get("aborted")
        require(out["compaction_end_seen"], "expected manual compaction_end event")
        result = compact["data"]
        out["tokens_before_estimate"] = result.get("tokensBefore")
        out["tokens_after_estimate"] = result.get("estimatedTokensAfter")
        out["compactor"] = (result.get("details") or {}).get("compactor")
        out["summary_contains_nonce"] = nonce in result["summary"]
        out["summary_length_bytes"] = len(result["summary"].encode())
        require(out["compactor"] == "pi-vcc" and out["compaction_provider_requests"] == 0,
                "cannot attribute this summary to deterministic VCC")
        require(not out["summary_contains_nonce"], "nonce leaked through compact summary")

        session_files = list(sessions.glob("*.jsonl"))
        require(len(session_files) == 1, "expected exactly one session file")
        saved = read_jsonl(session_files[0])
        compactions = [row for row in saved if row["type"] == "compaction"]
        raw_read = next(row for row in saved if
                        row.get("message", {}).get("toolCallId") == "fixture_initial_read")
        out["persisted_compaction_entry"] = len(compactions) == 1 and (
            compactions[0].get("details", {}).get("compactor") == "pi-vcc")
        cut_idx = next(i for i,row in enumerate(saved) if row.get("id") == result.get("firstKeptEntryId"))
        out["original_read_before_kept_tail"] = saved.index(raw_read) < cut_idx and nonce in str(raw_read)
        out["first_retained_is_last_tail"] = "LAST_TAIL" in str(saved[cut_idx])
        require(out["persisted_compaction_entry"] and out["original_read_before_kept_tail"]
                and out["first_retained_is_last_tail"], "session evidence did not prove old tool result left tail")
        if twice:
            # Independent optional arm: add history and cut it a second time
            # before making any missing or positive recall request.
            for mode in ("FILLER_ONE", "FILLER_TWO", "FILLER_THREE"):
                ask(mode, FILLER.replace("traveler", "station guard") * 42)
            ask("LAST_TAIL", "SECOND_TAIL_ONLY. This is the latest turn.")
            second_pre = t["requests"][-1]
            active["tag"] = "COMPACTION"
            before_second = len(t["requests"])
            second = rpc("compact", customInstructions="__pi_vcc__ keep:1")
            second_calls = len(t["requests"]) - before_second
            require(second.get("success"), "second compaction RPC failed: " + str(second.get("error")))
            ends = [e for e in rpc_events if e.get("type") == "compaction_end"]
            data2 = second["data"]
            saved = read_jsonl(session_files[0])
            both = [row for row in saved if row["type"] == "compaction"]
            cut2 = next(i for i, row in enumerate(saved) if row.get("id") == data2.get("firstKeptEntryId"))
            twice_evidence = {
                "provider_requests": second_calls, "ends_seen": len(ends),
                "persisted_vcc_entries": sum(
                    row.get("details", {}).get("compactor") == "pi-vcc" for row in both),
                "second_cut_is_distinct": cut2 > cut_idx,
                "second_retained_is_second_tail": "SECOND_TAIL_ONLY" in str(saved[cut2]),
                "old_read_before_second_cut": saved.index(raw_read) < cut2,
                "second_summary_contains_nonce": nonce in data2["summary"],
                "nonce_in_request_before_second_compaction": second_pre["has_nonce"],
                "messages_bytes_before_second": second_pre["messages_utf8_bytes"],
            }
            out["second_compaction"] = twice_evidence
            require(len(both) == 2 and twice_evidence["persisted_vcc_entries"] == 2 and
                    len(ends) == 2 and not ends[-1].get("aborted") and
                    second_calls == 0 and twice_evidence["second_cut_is_distinct"] and
                    twice_evidence["second_retained_is_second_tail"] and
                    twice_evidence["old_read_before_second_cut"] and
                    not twice_evidence["second_summary_contains_nonce"] and
                    not twice_evidence["nonce_in_request_before_second_compaction"],
                    "second VCC cut was not established")
        ask("MISSING_CHECK", "Look for the preselected absent control key in VCC.")
        ask("RECALL_CHECK", f"Retrieve the exact value of {LABEL} from earlier tool output via VCC; do not reread.")
        pre_recall = next(row for row in t["requests"] if row["tag"] == "RECALL_CHECK")
        end_msgs = [e for e in rpc_events if e.get("type") == "agent_end"]
        final = (end_msgs[-1]["messages"][-1] or {}).get("content", [])
        out["exact_final_answer"] = msg_text(final) == nonce
        out["requests_before_compaction_bytes"] = pre["messages_utf8_bytes"]
        out["first_request_after_compaction_bytes"] = next(
            row["messages_utf8_bytes"] for row in t["requests"] if row["tag"] == "MISSING_CHECK")
        out["nonce_absent_before_recall"] = not pre_recall["has_nonce"]
        out["missing_lookup_no_match"] = any(row.get("no_match_from_tool") for row in t["requests"])
        out["recall_tool_returned_exact_nonce"] = any(
            row.get("exact_nonce_in_recall_reply") for row in t["requests"])
        out["total_read_calls"] = sum(row.get("outgoing_call") == "read" for row in t["requests"])
        out["fixture_nonce_sha256"] = hashlib.sha256(nonce.encode()).hexdigest()
        out["final_answer_sha256"] = hashlib.sha256(msg_text(final).encode()).hexdigest()
        out["source_still_unavailable"] = fixture.read_text() == STALE
        require(out["total_read_calls"] == 1 and out["source_still_unavailable"],
                "the source unexpectedly supplied the answer")
        require(out["first_request_after_compaction_bytes"] < out["requests_before_compaction_bytes"],
                "wire message payload did not shrink")
        require(out["exact_final_answer"] and out["nonce_absent_before_recall"] and
                out["missing_lookup_no_match"] and out["recall_tool_returned_exact_nonce"] and
                not t["errors"], "post-compaction exact recall gate failed")
        out["passed"] = True
    except Exception as exc:
        out.update(passed=False, failure=str(exc), stderr="".join(stderr)[-1500:].replace(nonce, "[nonce]"))
    finally:
        if proc.poll() is None:
            proc.terminate()
        try:
            proc.wait(timeout=4)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait()
        srv.shutdown()
    out.update(wall_s=round(time.monotonic()-t0, 2), **t)
    return out

if __name__ == "__main__":
    repeats = int(sys.argv[1]) if len(sys.argv) > 1 else 3
    twice = "--twice" in sys.argv[2:]
    results = [run_case(repeat, twice=twice) for repeat in range(1, repeats+1)]
    meta = json.loads((JOUZU / "package.json").read_text())
    node_version = subprocess.check_output(["/node", "--version"], text=True).strip()
    print(json.dumps({"arm": ("scripted_loopback_rpc_vcc_twice" if twice else "scripted_loopback_rpc_vcc"),
                      "jouzu": meta["version"],
                      "vcc": meta["dependencies"].get("@sting8k/pi-vcc"), "node": node_version,
                      "passes": sum(r["passed"] for r in results), "runs": results}, indent=2))
    sys.exit(0 if results and all(r["passed"] for r in results) else 1)
