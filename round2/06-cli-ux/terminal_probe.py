"""A PTY input/output check, not a terminal emulator or a visual endorsement."""
import fcntl,json,os,pty,re,select,shutil,struct,subprocess,termios,time
def clean(raw):
 s=raw.decode('utf-8',errors='replace')
 s=re.sub(r'\x1b\][^\x07]*(?:\x07|\x1b\\)','',s)
 s=re.sub(r'\x1b\[[?=>0-9;:<>]*[ -/]*[@-~]','',s)
 return s.replace('\r','\n')
def run(cmd,home,ok,received,release):
 del ok,release
 results=[]
 for w,h in [(80,24),(120,40)]:
  for lang in ('en','ja'):
   target=home.parent/('terminal'+str(w)+lang);shutil.copytree(home,target)
   a,b=pty.openpty();fcntl.ioctl(b,termios.TIOCSWINSZ,struct.pack('HHHH',h,w,0,0))
   args=cmd.copy();i=args.index('--mode');del args[i:i+2]
   pp=subprocess.Popen(args,env={**os.environ,'HOME':str(target),'XDG_CONFIG_HOME':str(target/'.config')},stdin=b,stdout=b,stderr=b,start_new_session=True)
   os.close(b)
   def drain(sec,until=None):
    end=time.monotonic()+sec;raw=b''
    while time.monotonic()<end:
     if not select.select([a],[],[],max(0,end-time.monotonic()))[0]:break
     try:s=os.read(a,65536)
     except OSError:break
     if not s:break
     raw+=s
     if until and until in clean(raw):break
    return clean(raw)
   def enter(s):
    os.write(a,s.encode());drain(.22);os.write(a,b'\r')
   try:
    start=len(received)
    opening=drain(12,'Interface language (')
    os.write(a,b'1\r' if lang=='en' else b'2\r');second=drain(4,'Response language (');os.write(a,b'\r');invite=drain(4,'/login shisa')
    os.write(a,b'n\r');boot=drain(20,'/hotkeys')
    enter('ERR_401');error=drain(10,'401');drain(.3)
    enter('/status');target_string='TextGuard';status=drain(8,target_string)+drain(.35)
    if os.environ.get('UX_DEBUG'):print(lang,w,repr(error[-170:]),repr(status[-1600:]),flush=True)
    entry=dict(cols=w,rows=h,selected_ui_language=lang,initial_language_prompt='Interface language' in opening,response_language_prompt_in_english='Response language' in second,shisa_connect_prompt_localized=('今すぐ接続' in invite) if lang=='ja' else ('Connect now?' in invite),booted='/hotkeys' in boot,showed_401='401' in error,status_panel_emitted='TextGuard' in status,provider_requests=received[start:].copy(),active=pp.poll() is None)
    results.append(entry)
    if os.environ.get('UX_DEBUG'):print(entry,flush=True)
   finally:pp.kill();pp.wait();os.close(a)
 print(json.dumps(results,ensure_ascii=False,indent=2))
 if not all(v['initial_language_prompt'] and v['booted'] and v['showed_401'] and v['status_panel_emitted'] and v['provider_requests']==['error'] for v in results):raise SystemExit(1)
