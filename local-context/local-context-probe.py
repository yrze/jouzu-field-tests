#!/usr/bin/env python3
"""Probe Jouzu's outbound completion budget. Requires installed Jouzu, Node and Python 3. No API key, GPU, wallets, cloud provider, or project checkout."""
import argparse, http.server, json, os, pathlib, shutil, subprocess, tempfile, threading
from itertools import count
def main():
    pa=argparse.ArgumentParser(description=__doc__);pa.add_argument("--jouzu",default="jouzu");args=pa.parse_args()
    exe=shutil.which(args.jouzu)
    if not exe:raise SystemExit("Jouzu command not found. Install Jouzu or use --jouzu /path/to/jouzu")
    seen=[]
    class Handler(http.server.BaseHTTPRequestHandler):
        def do_POST(self):
            if self.path!="/v1/chat/completions":return self.send_error(404)
            body=json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            cap=body.get("max_completion_tokens",body.get("max_tokens"));seen.append(cap)
            self.send_response(200);self.send_header("Content-Type","text/event-stream");self.end_headers()
            def chunk(delta,stop=None):
                return "data: "+json.dumps({"id":"local-probe","object":"chat.completion.chunk","created":1,"model":"probe","choices":[{"index":0,"delta":delta,"finish_reason":stop}]})+"\n\n"
            text=chunk({"role":"assistant"})+chunk({"content":"OK"})+chunk({},"length" if cap==1 else "stop")+"data: [DONE]\n\n"
            self.wfile.write(text.encode())
        def log_message(self,*args):pass
    server=http.server.ThreadingHTTPServer(("127.0.0.1",0),Handler);server.daemon_threads=True
    threading.Thread(target=server.serve_forever,daemon=True).start()
    try:
        with tempfile.TemporaryDirectory() as tmp:
            for w in [4096,8192]:
                root=pathlib.Path(tmp)/str(w); cfg=root/".config/jouzu/agent";cfg.mkdir(parents=True)
                work=root/"work";work.mkdir()
                model={"id":"probe","name":"probe","input":["text"],"reasoning":False,"maxTokens":480,"contextWindow":w,"cost":dict(input=0,output=0,cacheRead=0,cacheWrite=0),"compat":{"supportsDeveloperRole":False,"supportsStore":False,"supportsReasoningEffort":False}}
                pd={"baseUrl":"http://127.0.0.1:%d/v1"%server.server_port,"api":"openai-completions","apiKey":"local-only-not-a-key","models":[model]}
                (cfg/"models.json").write_text(json.dumps({"providers":{"offline":{"api":"openai-completions",**pd}}}))
                cmd=[exe,"--provider","offline","--model","probe","--no-session","--no-tools","--thinking","off","--no-skills","--system-prompt","Answer plainly.","--print","Write two short sentences about clouds."]
                env={"HOME":str(root),"PATH":os.environ["PATH"],"TERM":"xterm-256color","NO_PROXY":"127.0.0.1,localhost","XDG_CONFIG_HOME":str(root/".config"),"XDG_CACHE_HOME":str(root/".cache")}
                n=len(seen);p=subprocess.run(cmd,cwd=work,env=env,capture_output=True,text=True,timeout=60)
                print(json.dumps({"context":w,"configuredMaxTokens":480,"wireCaps":seen[n:],"exit":p.returncode,"stdout":p.stdout.strip(),"stderr":p.stderr.strip()}))
    finally:server.shutdown()
if __name__=="__main__":main()
