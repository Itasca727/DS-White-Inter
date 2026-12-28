#!/usr/bin/env python3
"""Real Chromium pages, real localStorage/Web Locks. Only Zustand is shimmed.
Run: python tests/favorites.py [--baseline PATH] [--source PATH] [--chromium PATH]
--source accepts a checkout's patch/apply.py or generated favorites.ts; default tests the current generator. For --source, expectations are fixed behavior.
"""
import argparse, asyncio, json, os, re, subprocess, tempfile, threading, functools
from pathlib import Path
from http.server import ThreadingHTTPServer, SimpleHTTPRequestHandler
from playwright.async_api import async_playwright

HERE=Path(__file__).resolve().parent
KEY='white:inter:reply-favorites:v1'
GROUP='white:inter:reply-favorite-groups:v1'
LOCK=KEY+':transaction'
STUB="""export function create(init){let state=init();const hook=fn=>fn(state);hook.getState=()=>state;hook.setState=next=>{state={...state,...next}};return hook;}"""
DECL='export declare function create<T>(init:()=>T): {<U>(fn:(state:T)=>U):U;getState():T;setState(next:Partial<T>):void};'
class Server(ThreadingHTTPServer):
    daemon_threads=True
    def __init__(self, addr, handler):
        super().__init__(addr,handler); self.barriers={}; self.mutex=threading.Lock()
class Handler(SimpleHTTPRequestHandler):
    def log_message(self,*args): pass
    def do_GET(self):
        if self.path.startswith('/barrier/'):
            with self.server.mutex:
                b=self.server.barriers.setdefault(self.path.split('?')[0],threading.Barrier(2,timeout=6))
            try: b.wait(); self.send_response(200)
            except threading.BrokenBarrierError: self.send_response(504)
            self.end_headers();return
        super().do_GET()

def build(source, out, name):
    text=source.read_text()
    if source.suffix=='.py':
        text=text.split("p=root/'src/services/favorites.ts'",1)[1].split("p.write_text(r'''",1)[1].split("''',encoding='utf-8')",1)[0]
    text=text.replace("from 'zustand'", "from './zustand.js'")
    (out/'zustand.js').write_text(STUB); (out/'zustand.d.ts').write_text(DECL)
    (out/f'{name}.ts').write_text(text)
    js=subprocess.run(['node','-e',"process.stdout.write(require('node:module').stripTypeScriptTypes(require('fs').readFileSync(0,'utf8')))"],input=text,check=True,stdout=subprocess.PIPE,text=True).stdout
    (out/f'{name}.js').write_text(js)
    (out/f'{name}.html').write_text(f'<script type="module">import * as f from "./{name}.js";window.f=f;</script>')

async def call(p,name,*args):
    return await p.evaluate('async ([name,args])=>await f[name](...args)',[name,args])
async def raw(p):
    return await p.evaluate('([k,g])=>[localStorage.getItem(k),localStorage.getItem(g)]',[KEY,GROUP])
async def state(p):
    return json.loads(await call(p,'exportFavorites'))
async def toggle(p,id,text=None):
    return await call(p,'toggleFavorite','s',id,'title',text or id)
def row(id,text=None): return dict(sessionId='s',messageId=id,title='title',text=text or id,savedAt=10)
def backup(ids, v=1): return json.dumps(dict(version=v,items=[row(i) for i in ids],**({'folders':[],'placements':[]} if v==2 else {})))
async def rejected(coro,contains=None):
    try: await coro
    except Exception as e:
        if contains: assert contains in str(e),str(e)
        return
    raise AssertionError('expected rejection')
async def pair(ctx,base,name):
    a,b=await ctx.new_page(),await ctx.new_page()
    for p in (a,b): await p.goto(f'{base}/{name}.html'); await p.wait_for_function('!!window.f')
    return a,b
async def hook_barrier(p,token,key):
    # Both pages take a real storage snapshot before either is allowed to commit.
    # Sync XHR runs on independent page renderer threads, only in baseline test.
    await p.evaluate('''([token,key])=>{const old=Storage.prototype.getItem;let used=false;
      Storage.prototype.getItem=function(k){const v=old.call(this,k);if(k===key&&!used){used=true;const x=new XMLHttpRequest();x.open('GET','/barrier/'+token+'?'+crypto.randomUUID(),false);x.send();if(x.status!==200)throw Error('barrier timeout')}return v}}''',[token,key])
async def baseline_race(browser,base):
    for case in ['items','folders']:
        ctx=await browser.new_context();a,b=await pair(ctx,base,'baseline')
        await toggle(a,'seed')
        for p in (a,b): await hook_barrier(p,case,GROUP) # last read in latestState
        if case=='items':
            await asyncio.gather(toggle(a,'A'),toggle(b,'B'))
            s=await state(a); ids={x['messageId'] for x in s['items']}; assert 'seed' in ids and len(ids)==2,ids
            print('BASELINE reproduced lost favorite:',sorted(ids),flush=True)
        else:
            await asyncio.gather(call(a,'createFavoriteFolder','s','t','A'),call(b,'createFavoriteFolder','s','t','B'))
            s=await state(a); assert len(s['folders'])==1,s
            print('BASELINE reproduced lost folder:',[x['name'] for x in s['folders']],flush=True)
        await ctx.close()
async def suite(browser,base,name):
    ctx=await browser.new_context();a,b=await pair(ctx,base,name)
    async def check(label,fn):
        await fn(); print('PASS',label,flush=True)
    async def concurrent():
        # Hold the *real* named lock in a third page, queue both writers, then release.
        gate=await ctx.new_page();await gate.goto(base+'/'+name+'.html');await gate.wait_for_function('!!window.f')
        await gate.evaluate('''lock=>{window.held=false;void navigator.locks.request(lock,()=>new Promise(r=>{window.release=r;window.held=true}))}''',LOCK)
        await gate.wait_for_function('window.held')
        async def wait_for_writers():
            while True:
                count=await gate.evaluate('async lock=>(await navigator.locks.query()).pending.filter(x=>x.name===lock && x.mode==="exclusive").length',LOCK)
                if count>=2: return
                await asyncio.sleep(0.02)
        tasks=[asyncio.create_task(toggle(a,'A')),asyncio.create_task(toggle(b,'B'))]
        try:
            # Await the actual count. A pending JavaScript Promise is itself truthy.
            await asyncio.wait_for(wait_for_writers(),timeout=5)
            assert not any(task.done() for task in tasks), 'writer bypassed the held lock'
        finally:
            await gate.evaluate('window.release()')
            results=await asyncio.gather(*tasks,return_exceptions=True)
        assert results==[True,True],results
        await gate.close()
        assert {x['messageId'] for x in (await state(a))['items']}=={'A','B'}, (await raw(a),await raw(b))
        await b.wait_for_function('f.useFavorites.getState().items.length===2')
    await check('two real queued writers; storage event refresh',concurrent)
    async def groups():
        ids=await asyncio.gather(call(a,'createFavoriteFolder','s','t','A'),call(b,'createFavoriteFolder','s','t','B'))
        duplicate=await asyncio.gather(call(a,'createFavoriteFolder','s','t','same'),call(b,'createFavoriteFolder','s','t','same'),return_exceptions=True)
        assert sum(isinstance(x,Exception) for x in duplicate)==1,duplicate
        await asyncio.gather(call(a,'moveFavorites','s',['A'],ids[0]),call(b,'moveFavorites','s',['B'],ids[1]))
        s=await state(a);assert len(s['folders'])==3 and len(s['placements'])==2,s
        await asyncio.gather(call(a,'renameFavoriteFolder',ids[0],'renamed'),call(b,'deleteFavoriteFolder',ids[1]))
        s=await state(a);assert len(s['items'])==2 and len(s['placements'])==1 and {x['name'] for x in s['folders']}=={'renamed','same'},s
        await rejected(call(b,'moveFavorites','s',['B'],ids[1]),'目标分组不存在')
        await call(a,'moveFavorites','s',['A'],None);assert not (await state(a))['placements']
        await call(a,'moveFavorites','s',['A','B'],ids[0]);assert len((await state(a))['placements'])==2
        await call(b,'removeFavorite','s','A');assert len((await state(a))['placements'])==1
        assert await toggle(a,'B') is False;assert not (await state(a))['items'] and not (await state(a))['placements']
    await check('create/duplicate name/rename/delete/bulk move/remove/toggle',groups)
    async def imports():
        v1=backup(['x','x','y'])
        r=await call(a,'importFavorites',v1);assert r==dict(added=2,skipped=1,total=2),r
        await call(b,'importFavorites',json.dumps(dict(version=1,items=[row('x','changed')])))
        assert next(x for x in (await state(a))['items'] if x['messageId']=='x')['text']=='x'
        v2=json.dumps(dict(version=2,items=[row('z')],folders=[dict(id='source',sessionId='s',title='t',name='imported')],placements=[dict(sessionId='s',messageId='z',groupId='source')]))
        results=await asyncio.gather(call(a,'importFavorites',v2),call(b,'importFavorites',v2))
        assert sorted(x['added'] for x in results)==[0,1],results
        before=await raw(a);r=await call(a,'importFavorites',v2);assert r==dict(added=0,skipped=1,total=3) and await raw(a)==before
        s=await state(a);assert len([x for x in s['folders'] if x['name']=='imported'])==1 and len(s['placements'])==1
        await asyncio.gather(call(a,'importFavorites',backup(['p'])),call(b,'importFavorites',backup(['q'])))
        assert {x['messageId'] for x in (await state(a))['items']}=={'x','y','z','p','q'}
        before=await raw(a);bad=json.loads(v2);bad['folders']*=2
        await rejected(call(a,'importFavorites',json.dumps(bad)),'重复分组编号');assert await raw(a)==before
    await check('v1/v2 import, concurrent duplicate, original wins, disjoint imports, malformed duplicate folders',imports)
    async def failures():
        async def fail(key):
            await a.evaluate('''key=>{window.originalSet=Storage.prototype.setItem;Storage.prototype.setItem=function(k,v){if(k===key)throw new DOMException('injected','QuotaExceededError');return window.originalSet.call(this,k,v)}}''',key)
        async def restore(): await a.evaluate('()=>{Storage.prototype.setItem=window.originalSet}')
        before=await raw(a);store=await a.evaluate('f.useFavorites.getState()')
        await fail(GROUP)
        try: await rejected(call(a,'createFavoriteFolder','s','t','fail'),'injected')
        finally: await restore()
        assert await raw(a)==before and await a.evaluate('f.useFavorites.getState()')==store
        await fail(KEY)
        try: await rejected(call(a,'importFavorites',backup(['fail'],2)),'injected')
        finally: await restore()
        assert await raw(a)==before and await a.evaluate('f.useFavorites.getState()')==store
        # force groups actually change, plus competing writer
        v2=json.dumps(dict(version=2,items=[row('fail')],folders=[dict(id='f',sessionId='s',title='t',name='new')],placements=[dict(sessionId='s',messageId='fail',groupId='f')]))
        await fail(KEY)
        try:
            r=await asyncio.gather(call(a,'importFavorites',v2),call(b,'createFavoriteFolder','s','t','other'),return_exceptions=True)
            assert isinstance(r[0],Exception) and isinstance(r[1],str),r
        finally: await restore()
        s=await state(b);assert 'other' in {x['name'] for x in s['folders']} and 'new' not in {x['name'] for x in s['folders']} and 'fail' not in {x['messageId'] for x in s['items']}
        # absent group key restored as absent
        await a.evaluate('localStorage.clear()');await fail(KEY)
        try: await rejected(call(a,'importFavorites',v2),'injected')
        finally: await restore()
        assert await raw(a)==[None,None]
        # rollback itself fails: error must be explicit; legacy array stays unchanged
        await a.evaluate('''([k,g])=>{window.originalSet=Storage.prototype.setItem;window.originalRemove=Storage.prototype.removeItem;Storage.prototype.setItem=function(key,v){if(key===k)throw Error('items failure');return window.originalSet.call(this,key,v)};Storage.prototype.removeItem=function(key){if(key===g)throw Error('rollback failure');return window.originalRemove.call(this,key)}}''',[KEY,GROUP])
        try: await rejected(call(a,'importFavorites',v2),'分组回滚也失败');assert (await raw(a))[0] is None
        finally: await restore();await a.evaluate('Storage.prototype.removeItem=window.originalRemove;localStorage.clear()')
    await check('first/second write failure; exact rollback; competing writer; absent key; double failure',failures)
    async def compatibility():
        await a.evaluate('([k,g,v])=>{localStorage.clear();localStorage.setItem(k,JSON.stringify([v]))}',[KEY,GROUP,row('legacy')]);await b.reload();await b.wait_for_function('!!window.f')
        assert (await state(b))['items']==[row('legacy')]
        await toggle(b,'new');assert isinstance(json.loads((await raw(b))[0]),list)
        await a.evaluate('(k)=>localStorage.setItem(k,"broken")',KEY);before=await raw(a)
        await rejected(toggle(b,'no'));assert await raw(a)==before
        await a.evaluate('localStorage.clear()');await a.evaluate('Object.defineProperty(navigator,"locks",{configurable:true,value:undefined})')
        await rejected(call(a,'exportFavorites'),'不支持安全的收藏写入');await rejected(toggle(a,'no'),'不支持安全的收藏写入');assert await raw(a)==[None,None]
    await check('legacy storage, strict malformed data, unsupported Web Locks fails closed',compatibility)
    await ctx.close()

async def embedded(browser,base):
    ctx=await browser.new_context()
    a,b=await pair(ctx,base,'fixed')
    await toggle(a,'standalone')
    async def frame(p):
        await p.evaluate("()=>{const f=document.createElement('iframe');f.src='embedded.html';document.body.append(f)}")
        f=p.frames[-1]
        await f.wait_for_function('!!window.f')
        return f
    left,right=await asyncio.gather(frame(a),frame(b))
    for i in range(20):
        await asyncio.gather(toggle(left,'a'+str(i)),toggle(right,'b'+str(i)))
    expected={prefix+str(i) for prefix in 'ab' for i in range(20)}
    for f in (left,right):
        assert {item['messageId'] for item in (await state(f))['items']}==expected
    assert [item['messageId'] for item in (await state(a))['items']]==['standalone']
    await ctx.close()
    print('PASS namespaced iframe pairs: 40 writes, standalone unchanged')

async def run(args,out,base):
    async with async_playwright() as pw:
        browser=await pw.chromium.launch(executable_path=args.chromium,args=['--site-per-process'])
        print('Chromium',browser.version,flush=True)
        try:
            if args.baseline: await baseline_race(browser,base)
            await suite(browser,base,'fixed')
            await embedded(browser,base)
        finally: await browser.close()
def main():
    ap=argparse.ArgumentParser();ap.add_argument('--source',type=Path,default=HERE.parent/'patch/apply.py');ap.add_argument('--chromium',default=os.environ.get('CHROMIUM'));ap.add_argument('--baseline',type=Path);args=ap.parse_args()
    with tempfile.TemporaryDirectory() as d:
        out=Path(d)
        if args.baseline: build(args.baseline,out,'baseline')
        build(args.source,out,'fixed')
        # Apply the same prefix as InternalBeyond-White/build.py.
        source=out/'fixed.js'
        (out/'embedded.js').write_text(source.read_text().replace('white:inter:','ibw1-white:inter:'))
        (out/'embedded.html').write_text((out/'fixed.html').read_text().replace('fixed.js','embedded.js'))
        server=Server(('127.0.0.1',0),functools.partial(Handler,directory=d));threading.Thread(target=server.serve_forever,daemon=True).start()
        try: asyncio.run(run(args,out,f'http://127.0.0.1:{server.server_port}'))
        finally: server.shutdown()
if __name__=='__main__':main()
