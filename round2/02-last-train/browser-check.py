"""Black-box browser checks; inspect visible content/controls, not game JS variables."""
import argparse,asyncio,json,pathlib
from playwright.async_api import async_playwright
ap=argparse.ArgumentParser();ap.add_argument('working');ap.add_argument('--chromium',required=True);opts=ap.parse_args()
async def run():
 work=pathlib.Path(opts.working).resolve()
 async with async_playwright() as pw:
  b=await pw.chromium.launch(executable_path=opts.chromium,args=['--no-sandbox','--disable-dev-shm-usage']); version=b.version
  async def one(run_id,width):
   ctx=await b.new_context(viewport={'width':width,'height':640 if width==360 else 680},reduced_motion='reduce',has_touch=width<700,is_mobile=width<700)
   await ctx.set_offline(True)
   p=await ctx.new_page();errors=[];external=[];p.on('pageerror',lambda e:errors.append(str(e)));p.on('request',lambda req:external.append(req.url) if req.url.startswith(('http:','https:')) else None)
   openings=set();ending_names=set();ending_descriptions=set();seeds=[]; end_checks=0;restart_checks=0;layout_checks=0;keyboard_tests=0;touch_runs=0
   async def snapshot():return [await p.locator(x).inner_text() for x in ['#scene','#status','#detail','#moves']]
   async def layout():
    nonlocal layout_checks
    ok=await p.evaluate('''() => {const items=[...document.querySelectorAll("button,h1,h2,p,.bar")];return document.documentElement.scrollWidth===innerWidth && items.every(e=>{const r=e.getBoundingClientRect();return r.left>=0 && r.right<=innerWidth+0.1})}''');assert ok;layout_checks+=1
   async def click(i):await p.locator('#moves button').nth(i-1).click(timeout=2000)
   for seed in range(1,9):
    await p.goto((work/str(run_id)/'repo'/'index.html').as_uri()+'?seed='+str(seed));op=await snapshot();assert '3 min' in op[1] and 'last train' in (await p.locator('main>p').first.inner_text()).lower();openings.add(op[2]);await layout()
    # Pointer bridge → loss. Assert the player sees the cost on the next screen.
    await click(1);mid=await snapshot();assert mid[0]=='Footbridge' and mid[1]!=op[1];await layout()
    await p.keyboard.press('r');assert await snapshot()==op;restart_checks+=1
    await click(1);await click(2);lose=await snapshot();assert lose[0]=='Empty platform' and '0 min' in lose[1];end_checks+=1;await layout()
    await p.get_by_role('button',name='Restart this seed (R)').click();assert await snapshot()==op;restart_checks+=1
    await p.reload();assert await snapshot()==op
    await p.keyboard.press('1');assert await snapshot()==mid
    await p.keyboard.press('2');assert await snapshot()==lose;keyboard_tests+=1;end_checks+=1
    # Keyboard: all remaining branch pairs, and use native Tab / Enter to select.
    found={}
    for a,c in [(1,1),(2,1),(2,2)]:
     await p.keyboard.press('r');await p.keyboard.press(str(a));await p.keyboard.press(str(c));result=await snapshot();assert result[0]=='Doors closing';await layout();found[str(a)+str(c)]=result[2];ending_names.add(result[0]);ending_descriptions.add(result[2]);end_checks+=1
    assert len(set(found.values()))==3
    await p.reload();await p.keyboard.press('Tab');assert (await p.locator(':focus').inner_text()).startswith('1.');await p.keyboard.press('Enter');assert await snapshot()==mid;keyboard_tests+=1
    if width < 700:
     await p.get_by_role('button',name='Restart this seed (R)').tap(); assert await snapshot()==op
     for k in [1,0]:
      btn=p.locator('#moves button').nth(k);rect=await btn.bounding_box();assert rect['height']>=44;await btn.tap()
     assert (await snapshot())[0]=='Doors closing';touch_runs+=1
    ending_names.add(lose[0]);ending_descriptions.add(lose[2]);seeds.append(seed)
   await ctx.close()
   assert not errors and not external and len(openings)==2
   return dict(run=run_id,width_px=width,height_px=640 if width==360 else 680,seeds=seeds,distinct_opening_descriptions=len(openings),distinct_ending_titles=sorted(ending_names),distinct_ending_descriptions=len(ending_descriptions),ending_checks=end_checks,restart_checks=restart_checks,keyboard_checks=keyboard_tests,layout_checks=layout_checks,touch_runs=touch_runs,external_requests=len(external),browser_errors=errors)
  groups=[]
  for run_id in (1,2,3):groups.extend(await asyncio.gather(*(one(run_id,w) for w in [320,360,390,1280])))
  await b.close()
 print(json.dumps({'chromium':version,'engine':'playwright Chromium; fresh offline context per width/build','groups':groups},indent=2))
asyncio.run(run())
