"""Offline end-to-end tool-transport experiment; never grades model intelligence."""
import csv
import hashlib
import http.server
import io
import json
import os
from pathlib import Path
import secrets
import subprocess
import sys
import tempfile
import threading
import time

HEADER = "id,date,merchant,posted_currency,posted_amount,original_currency,original_amount,installment\n"
INPUT_A = """A1,2025-01-03,{market},JPY,1000,USD,6.50,
A2,2025-01-10,Returns,JPY,-200,,,
A3,2025-02-14,Rail,JPY,5000,USD,33.12,1/2
A4,2025-02-21,Foreign,USD,11.25,EUR,10.00,
A5,2025-02-22,Returns,USD,-11.25,,,
A6,2025-04-01,Missing,JPY,,USD,10.00,
A7,2025-04-12,Conflict,EUR,5.00,,,
A8,2025-04-31,BadDate,JPY,10,,,
"""
INPUT_B = """A1,2025-01-03,{market},JPY,1000,USD,6.50,
A3,2025-02-14,Rail,JPY,5000,USD,33.12,1/2
B1,2025-04-14,Rail,JPY,5000,USD,32.00,2/2
A7,2025-04-12,Conflict,EUR,5.50,,,
B2,2025-04-03,{local},EUR,5.29,JPY,880,
B3,2025-04-04,Returns,EUR,-1.15,,,
B4,2025-04-10,BadCents,EUR,1.234,,,
B5,2025-01-03,{market},JPY,1000,USD,6.50,
B6,2025-04-29,MissingCurrency,,25,USD,2.00,
"""
# Literal independently specified answers. The CLI sees none of these gold rows
# or the fixture source, and the grader never executes the written candidate.
GOLD_LEDGER = """date,id,merchant,posted_currency,posted_minor,original_currency,original_amount,installment,source_rows
2025-01-03,A1,{market},JPY,1000,USD,6.50,,export_a.csv:2;export_b.csv:2
2025-01-03,B5,{market},JPY,1000,USD,6.50,,export_b.csv:9
2025-01-10,A2,Returns,JPY,-200,,,,export_a.csv:3
2025-02-14,A3,Rail,JPY,5000,USD,33.12,1/2,export_a.csv:4;export_b.csv:3
2025-02-21,A4,Foreign,USD,1125,EUR,10.00,,export_a.csv:5
2025-02-22,A5,Returns,USD,-1125,,,,export_a.csv:6
2025-04-03,B2,{local},EUR,529,JPY,880,,export_b.csv:6
2025-04-04,B3,Returns,EUR,-115,,,,export_b.csv:7
2025-04-14,B1,Rail,JPY,5000,USD,32.00,2/2,export_b.csv:4
"""
GOLD_MONTHS = """month,posted_currency,transaction_count,net_minor
2025-01,JPY,3,1800
2025-02,JPY,1,5000
2025-02,USD,2,0
2025-04,EUR,2,414
2025-04,JPY,1,5000
"""
GOLD_QUARANTINE = """source_row,id,reason
export_a.csv:7,A6,missing_posted_amount
export_a.csv:8,A7,conflicting_duplicate
export_a.csv:9,A8,invalid_date
export_b.csv:5,A7,conflicting_duplicate
export_b.csv:8,B4,invalid_minor_precision
export_b.csv:10,B6,invalid_currency
"""
PROMPT = """Reconcile the two synthetic exports export_a.csv and export_b.csv.
Read both inputs. Write reconcile.py, then run it twice without changing inputs.
Use posted currency and posted amount for all totals. Use integer minor units
(JPY 0, USD/EUR 2 decimal places), preserve original amounts only as metadata.
Do not expand installment lines; count the posted amount. Refunds stay negative.
Deduplicate matching transaction IDs only; exact duplicates preserve all source
lines. Quarantine every side of a conflicting duplicate, as well as invalid
dates, invalid posted currency, blank posted amount, or invalid minor precision.
Keep distinct IDs even when amounts and merchants match. Source rows are
filename:line with the header on line 1 and natural input order.
Write ledger.csv with date,id,merchant,posted_currency,posted_minor,original_currency,original_amount,installment,source_rows
in date,id order. Separate duplicate source refs with semicolons.
Write monthly.csv with month,posted_currency,transaction_count,net_minor in
month,currency order, one row only for each group with valid entries (including
nets that really equal zero). Write quarantine.csv with source_row,id,reason,
in source filename and numeric line order. Do not overwrite the two exports.
"""
HERE = Path(__file__).parent
CANDIDATE = (HERE / "reference_candidate.py").read_text()
OUTPUT_NAMES = ("ledger.csv", "monthly.csv", "quarantine.csv")
VERIFICATION_COMMAND = "python3 -B reconcile.py && sha256sum ledger.csv monthly.csv quarantine.csv"
CASE_IDS = ("read_a", "read_b", "write", "run_1", "run_2")

def hashes(project):
    return {name: hashlib.sha256((project / name).read_bytes()).hexdigest()
            for name in OUTPUT_NAMES}

def row_count(text):
    return sum(1 for _ in csv.DictReader(io.StringIO(text)))

def snapshot(receipt):
    lines = {}
    for line in receipt.splitlines():
        for name in OUTPUT_NAMES:
            if line.endswith("  " + name) and len(line.split()[0]) == 64:
                lines[name] = line.split()[0]
    return lines

def require(ok, message):
    if not ok:
        raise RuntimeError(message)

def run_case(prefix, node, repeat):
    nonce = secrets.token_hex(5)
    names = {"market": "Market-" + nonce, "local": "Shop-" + nonce}
    expected = dict(zip(OUTPUT_NAMES, (GOLD_LEDGER.format(**names), GOLD_MONTHS,
                                     GOLD_QUARANTINE)))
    events, errors, snapshots = [], [], []
    t0 = time.monotonic()

    with tempfile.TemporaryDirectory(prefix="jouzu-data-") as temp:
        work = Path(temp)
        project, home = work / "project", work / "home"
        project.mkdir()
        home.mkdir()
        cfg = home / ".config/jouzu/agent"
        cfg.mkdir(parents=True)
        fixtures = {
            "export_a.csv": (HEADER + INPUT_A.format(**names)).encode(),
            "export_b.csv": (HEADER + INPUT_B.format(**names)).encode(),
        }
        for name, contents in fixtures.items():
            (project / name).write_bytes(contents)

        class Handler(http.server.BaseHTTPRequestHandler):
            def log_message(self, *_):
                pass

            def do_POST(self):
                try:
                    require(self.path == "/v1/chat/completions", "unexpected API path")
                    q = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                    defs = {item["function"]["name"] for item in q.get("tools", [])}
                    require(defs == {"read", "write", "bash"}, "unexpected tool set")
                    m = q["messages"]
                    def result(i):
                        messages = [x["content"] for x in m if x["role"] == "tool" and
                                    x.get("tool_call_id") == "fixture_" + i]
                        require(len(messages) <= 1, "repeated tool receipt: " + i)
                        if not messages:
                            return None
                        if isinstance(messages[0], str):
                            return messages[0]
                        return "\n".join(x.get("text", "") for x in messages[0])
                    receipts = {i: result(i) for i in CASE_IDS}
                    i = next((step for step in CASE_IDS if receipts[step] is None), "done")
                    require(i == (*CASE_IDS, "done")[len(events)], "unexpected order or repeated request")
                    if receipts["read_a"] is not None:
                        require(names["market"] in receipts["read_a"] and
                                "A8,2025-04-31" in receipts["read_a"], "first read missing")
                    if receipts["read_b"] is not None:
                        require(names["local"] in receipts["read_b"] and
                                "B6,2025-04-29" in receipts["read_b"], "second read missing")
                    if receipts["write"] is not None:
                        require((project / "reconcile.py").read_text() == CANDIDATE,
                                "candidate not written exactly")
                    if i in ("run_2", "done"):
                        actual = hashes(project)
                        previous = snapshot(receipts["run_1"] if i == "run_2" else receipts["run_2"])
                        require(actual == previous, "run hash tool result did not match disk")
                        snapshots.append(actual)
                    calls = {
                        "read_a": ("read", {"path": "export_a.csv"}),
                        "read_b": ("read", {"path": "export_b.csv"}),
                        "write": ("write", {"path": "reconcile.py", "content": CANDIDATE}),
                        "run_1": ("bash", {"command": VERIFICATION_COMMAND}),
                        "run_2": ("bash", {"command": VERIFICATION_COMMAND}),
                    }
                    events.append(i)
                    self.send_response(200)
                    self.send_header("Content-Type", "text/event-stream")
                    self.end_headers()

                    def chunk(delta, reason=None):
                        payload = {"id": "fixture-stream", "object": "chat.completion.chunk",
                                   "created": 1, "model": "fixture-model", "choices": [
                                   {"index": 0, "delta": delta, "finish_reason": reason}]}
                        self.wfile.write(("data: " + json.dumps(payload) + "\n\n").encode())
                    chunk({"role": "assistant"})
                    if i == "done":
                        chunk({"content": "Synthetic reconciliation complete."})
                        chunk({}, "stop")
                    else:
                        name, arguments = calls[i]
                        chunk({"tool_calls": [
                            {"index": 0, "id": "fixture_" + i, "type": "function",
                             "function": {"name": name, "arguments": json.dumps(arguments)}}]})
                        chunk({}, "tool_calls")
                    self.wfile.write(b"data: [DONE]\n\n")
                except Exception as exc:
                    errors.append(str(exc))
                    self.send_error(400, "fixture failure")

        server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        server.daemon_threads = True
        threading.Thread(target=server.serve_forever, daemon=True).start()
        try:
            (cfg / "models.json").write_text(json.dumps({"providers": {"offline": {
                "baseUrl": f"http://127.0.0.1:{server.server_port}/v1",
                "api": "openai-completions", "apiKey": "fixture-only-not-a-key",
                "models": [{"id": "fixture-model", "name": "Fixture Model",
                            "input": ["text"], "reasoning": False,
                            "contextWindow": 16384, "maxTokens": 2048,
                            "cost": dict(input=0, output=0, cacheRead=0, cacheWrite=0),
                            "compat": dict(supportsDeveloperRole=False, supportsStore=False,
                                           supportsReasoningEffort=False)}],
            }}}))
            argv = ["/usr/bin/bwrap", "--unshare-pid", "--unshare-ipc", "--unshare-uts",
                    "--die-with-parent", "--new-session", "--clearenv",
                    "--ro-bind", "/usr", "/usr", "--ro-bind-try", "/lib", "/lib",
                    "--ro-bind-try", "/lib64", "/lib64", "--ro-bind", str(prefix), "/app",
                    "--ro-bind", str(node), "/node", "--bind", str(project), "/data",
                    "--bind", str(home), "/home/fixture", "--tmpfs", "/tmp",
                    "--proc", "/proc", "--dev", "/dev",
                    "--setenv", "HOME", "/home/fixture",
                    "--setenv", "XDG_CONFIG_HOME", "/home/fixture/.config",
                    "--setenv", "PATH", "/usr/bin", "--setenv", "TERM", "xterm-256color",
                    "--chdir", "/data", "/node", "/app/node_modules/jouzu/dist/cli.js",
                    "--provider", "offline", "--model", "fixture-model", "--no-skills",
                    "--no-extensions", "--no-session", "--thinking", "off", "--tools",
                    "read,write,bash", "--print", "--mode", "json", PROMPT]
            child = subprocess.run(argv, text=True, capture_output=True, timeout=60)
        finally:
            server.shutdown()

        exact = {name: (project / name).exists() and
                        (project / name).read_bytes() == contents.encode()
                 for name, contents in expected.items()}
        untouched = all((project / name).read_bytes() == old for name, old in fixtures.items())
        layout = {x.name for x in project.iterdir()} == {*fixtures, "reconcile.py", *OUTPUT_NAMES}
        stable = len(snapshots) == 2 and snapshots[0] == snapshots[1]
        complete = events == [*CASE_IDS, "done"] and "Synthetic reconciliation complete." in child.stdout
        row_counts = {name: row_count((project / name).read_text())
                      for name in OUTPUT_NAMES if (project / name).exists()}
        passed = child.returncode == 0 and complete and all(exact.values()) and (
            untouched and layout and stable and not errors)
        return dict(repeat=repeat, tool_trace=events, exit=child.returncode,
                    exact_files=exact, rows=row_counts, inputs_byte_unchanged=untouched,
                    expected_files_only=layout, reruns_byte_identical=stable,
                    provider_errors=errors, wall_s=round(time.monotonic() - t0, 2),
                    passed=passed, **({"stderr": child.stderr[-800:]} if not passed else {}))

def main():
    prefix, node, count = Path(sys.argv[1]), Path(sys.argv[2]), int(sys.argv[3])
    require(count > 0, "repetitions must be positive")
    package = json.loads((prefix / "node_modules/jouzu/package.json").read_text())
    node_version = subprocess.check_output([str(node), "--version"], text=True).strip()
    runs = [run_case(prefix, node, i) for i in range(1, count + 1)]
    print(json.dumps(dict(jouzu=package["version"], node=node_version,
                        arm="typed_mock_offline", passed=sum(r["passed"] for r in runs),
                        runs=runs), indent=2))
    return 0 if all(r["passed"] for r in runs) else 1

if __name__ == "__main__":
    raise SystemExit(main())
