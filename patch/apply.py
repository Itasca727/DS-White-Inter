"""Apply the Inter overlay after the exact pinned Min workflow's existing patch."""
import sys, shutil, base64, re
from pathlib import Path
from xml.sax.saxutils import escape
root=Path(sys.argv[1]).resolve(); here=Path(__file__).resolve().parent

def edit(rel,old,new):
    p=root/rel; s=p.read_text(encoding='utf-8'); n=s.count(old)
    if n!=1: raise RuntimeError(f'{rel}: expected one anchor, got {n}: {old[:100]}')
    p.write_text(s.replace(old,new,1),encoding='utf-8')

def copy(src,dst):
    shutil.copyfile(here/src,root/dst)

# Branding only: keep original WHITE art, handoff, animation and greeting.
for rel in ('src/index.html','src/components/base/Signature.tsx','src/components/base/Signature.module.css','public/manifest.webmanifest','public/sw.js'):
    p=root/rel;s=p.read_text(encoding='utf-8')
    for a,b in [('WHITE Min','WHITE Inter'),('signature-min.svg','signature-inter.svg'),('icon-min','icon-inter'),('apple-touch-icon-min','apple-touch-icon-inter'),('?v=min2','?v=inter1'),('min-v3','inter-v1')]:s=s.replace(a,b)
    # Longer handwritten word, original alignment and choreography preserved.
    if rel in ('src/index.html','src/components/base/Signature.module.css'):
        s=re.sub(r'(\.min-label\s*\{|\.minLabel\s*\{)([^}]*?)width:\s*34%;',r'\1\2width: 42%;',s)
    p.write_text(s,encoding='utf-8')
icons=root/'public/icons';copy('signature-inter.svg','public/icons/signature-inter.svg')
# The original logo is embedded unchanged; the Inter suffix is the new hand-lettered vector.
original=base64.b64encode((icons/'signature.png').read_bytes()).decode('ascii')
label=(icons/'signature-inter.svg').read_text().strip()
label=re.sub(r'^<svg[^>]*>','',label).removesuffix('</svg>')
svg=f'''<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" viewBox="0 0 512 512"><rect x="0" y="0" width="512" height="512" rx="112" fill="#f3f5fb"/><image x="45" y="139" width="422" height="167" xlink:href="data:image/png;base64,{original}"/><g transform="translate(275 304) scale(.88)">{label}</g></svg>'''
(icons/'icon-inter.svg').write_text(svg,encoding='utf-8')
import cairosvg
for size,name in [(192,'icon-inter-192.png'),(512,'icon-inter-512.png'),(180,'apple-touch-icon-inter.png')]:
    cairosvg.svg2png(bytestring=svg.encode(),write_to=str(icons/name),output_width=size,output_height=size)
# Make the new app name visible in common metadata without touching other UI strings.
# CSS module class names deliberately unchanged: purely internal names.

c='src/services/chat/compaction.ts'
edit(c,"import { buildSummary, estimateTokens } from './context.js'", "import { estimateTextTokens } from '../api/contextEstimate.js'\nimport { outputBudget, verifyReduction, parseEvents } from './inter-core.js'\nconst estimateTokens = estimateTextTokens")
# Preserve trigger and debug overrides, recent rounds, exclusion and branch semantics.
edit(c,'const SUMMARIZE_INPUT_MAX = 760_000','const MIN_COMPACT_ROUNDS = 10')
edit(c,'if (remaining <= keep) {','if (remaining <= keep && picked.length >= MIN_COMPACT_ROUNDS) {')
edit(c,'  return picked\n}', '  return picked.length >= MIN_COMPACT_ROUNDS ? picked : []\n}')
edit(c,'  compaction\n    ? `【更早的对话（已整理为摘要，原文不再逐条提供）】\\n${compaction.text}`','  compaction?.text.trim()\n    ? `【早期对话事件记录】\\n${compaction.text}`')
p=root/c;s=p.read_text();marker='const SUMMARIZER_SYSTEM =';assert s.count(marker)==1;s=s[:s.index(marker)]+(here/'auto-summary.ts.txt').read_text();p.write_text(s)
copy('inter-core.ts','src/services/chat/inter-core.ts')
edit('src/services/chat/types.ts','  fallback?: boolean\n}', '  fallback?: boolean\n  interStats?: { before:number; after:number; rounds:number; skipped:number; requestBefore:number; requestAfter:number }\n}')
store='src/services/chat/store.ts'
edit(store,"import { contextShape, recordEstimate } from '../api/contextEstimate.js'", "import { contextShape, recordEstimate, measure } from '../api/contextEstimate.js'\nimport { verifyRequest } from './inter-core.js'\nimport type { InterProgress } from './compaction.js'")
edit(store,'  compacting: Record<string, boolean>','  compacting: Record<string, boolean>\n  interProgress: Record<string, InterProgress>')
edit(store,'  compacting: {},','  compacting: {},\n  interProgress: {},')
# Stage progress tied to actual model calls, validation and state commit; errors propagate to original error handler.
p=root/store;s=p.read_text();a=s.index('          if (\n            estimateNextRequest(history, prepared.question, current, excluded) >');b=s.index('          const compaction = validCompaction(getSession(sessionId), history)',a)
s=s[:a]+'''          if (
            estimateNextRequest(history, prepared.question, current, excluded) > getCompactionTrigger()
          ) {
            const setProgress = (p: InterProgress) => set(state => ({interProgress:{...state.interProgress,[sessionId]:p}}))
            let percent = 5
            const report = (p: InterProgress) => { percent=p.percent; setProgress(p) }
            report({percent,status:'running',detail:'检查窗口和可压缩轮次'})
            set(state => ({compacting:{...state.compacting,[sessionId]:true}}))
            try {
              const previous = validCompaction(current, history)
              const rounds = pickRoundsToCompact(history, current, excluded)
              if (!rounds.length) throw new Error('可压缩的早期完整轮次不足 10 轮（保留最近 4 轮）；请缩小发送范围')
              const estimateRequest = (candidate: typeof previous) => {
                const remaining=withoutCompacted(history,candidate)
                const built=buildRequestMessages(remaining,prepared.question,prepared.prefix,initial.thinking??false,latestReminder,current)
                const budget=measure({model:initial.model??MODEL,system:[SYSTEM_PROMPT,compactionSystem(candidate),built.system].filter(Boolean).join('\\n\\n'),messages:built.messages,thinking:{type:initial.thinking?'enabled':'disabled'},safety_check:SAFETY_CHECK,tools:serverTools(initial.search??false)},[...remaining.flatMap(m=>m.role==='user'?m.files:[]),...prepared.question.files])
                return budget.visible+budget.opaque
              }
              const requestBefore=estimateRequest(previous)
              const compaction=await summarizeRounds(useSettings.getState().apiKey??'',previous,rounds,controller.signal,report)
              const requestAfter=estimateRequest(compaction)
              verifyRequest(requestBefore,requestAfter,getCompactionTrigger())
              if(controller.signal.aborted)throw new Error('压缩已取消')
              if(compaction.interStats){compaction.interStats.requestBefore=requestBefore;compaction.interStats.requestAfter=requestAfter}
              report({percent:95,status:'running',detail:'验证通过，正在提交会话压缩结果'})
              updateSession(sessionId,session=>({...session,compaction}))
              await persist(sessionId)
              if(get().sessionSaveErrors[sessionId] || !getSession(sessionId)){
                if(getSession(sessionId)?.compaction===compaction) updateSession(sessionId,session=>({...session,compaction:current?.compaction}))
                throw new Error('压缩结果本地保存失败，已回退到原先的摘要')
              }
              report({percent:100,status:'success',detail:'压缩已生效，已覆盖原文不会再次发送（仍可在历史中查看）'})
            } catch(error) {
              report({percent,status:'failed',detail:error instanceof Error?error.message:String(error)})
              throw error
            } finally {
              set(state=>({compacting:Object.fromEntries(Object.entries(state.compacting).filter(([id])=>id!==sessionId))}))
            }
          }
'''+s[b:];p.write_text(s)
# UI additions are inside the original context panel card, no redesign.
cp='src/components/session/ContextPanel.tsx'
edit(cp,'import styles from "./ContextPanel.module.css";', 'import styles from "./ContextPanel.module.css";\nimport { InterCompactionStatus } from "./InterCompactionStatus.js";')
edit(cp,'            {/* 两种压缩同时开着时，说明它们怎么叠加 */}','            <InterCompactionStatus session={session} />\n            {/* 两种压缩同时开着时，说明它们怎么叠加 */}')
copy('InterCompactionStatus.tsx','src/components/session/InterCompactionStatus.tsx');copy('inter-status.css','src/components/session/inter-status.css')
# GitHub Pages project paths share one origin. Isolate IndexedDB, localStorage and PWA caches.
edit('src/services/chat/db.ts', "openDB<ChatDB>('chat-demo',", "openDB<ChatDB>('white-inter-chat',")
edit('public/sw.js', "const PREFIX = 'white-min-pwa-'", "const PREFIX = 'white-inter-pwa-'")
for p in [* (root/'src').rglob('*.ts'), * (root/'src').rglob('*.tsx'), root/'src/index.html']:
    s=p.read_text(encoding='utf-8')
    # Only namespaces, not official system prompts or role names.
    t=s.replace('chat-demo:', 'white-inter:').replace('white:min:', 'white:inter:').replace('white:debug-compact-', 'white:inter:debug-compact-')
    if s!=t:p.write_text(t,encoding='utf-8')
p=root/'tests/min-v3-context.test.mjs'
if p.exists(): p.write_text(p.read_text().replace('white:min:', 'white:inter:'),encoding='utf-8')
print('WHITE Inter overlay applied; original Min source/branch untouched.')

# Inter V2: manual and automatic compaction share one persisted event summary.
# Legacy contextCompress is only a suggested initial selection, never an active text-clipping mode.
edit('public/sw.js', "const CACHE = PREFIX + 'inter-v1'", "const CACHE = PREFIX + 'inter-v2'")
context='src/services/chat/context.ts'
p=root/context;s=p.read_text(encoding='utf-8');a=s.index('  const compress = Math.max(0, session?.contextCompress ?? 0)',s.index('export const buildRequestMessages ='));s=s[:a]+'''  return {
    messages: toRequestMessages(history, question, prefix, thinking, latestReminder, excluded),
    system: '',
  }
}
''';p.write_text(s,encoding='utf-8')
# Apply a saved manual/automatic summary even when automatic triggering is switched off.
edit(store,'''          const compaction = validCompaction(getSession(sessionId), history)
          history = withoutCompacted(history, compaction)
          compactionText = compactionSystem(compaction)
        }''','''        }
        const compaction = validCompaction(getSession(sessionId), history)
        history = withoutCompacted(history, compaction)
        compactionText = compactionSystem(compaction)''')
# Empty event summaries still cover the original rounds, so use validCompaction, not text truthiness.
p=root/store;s=p.read_text(encoding='utf-8');s=s.replace('contextShape(estimateSession?.contextCompress ?? 0, compactionText ? validCompaction(estimateSession, prepared.history)?.msgIds ?? [] : [],','contextShape(0, validCompaction(estimateSession, prepared.history)?.msgIds ?? [],');p.write_text(s,encoding='utf-8')
# Make manual operation own the same session-level stream lock as a reply; existing send/edit/delete guards apply.
manual=r'''
export const runInterManualCompaction = async (sessionId: string, count: number): Promise<boolean> => {
  const current = getSession(sessionId)
  if (!current || get().importingHistory || deletingSessions.has(sessionId) || getStreamController(sessionId)) return false
  const controller = new AbortController()
  const epoch = historyEpoch
  let percent = 5
  const report = (p: InterProgress) => {
    percent = p.percent
    set(state => ({interProgress:{...state.interProgress,[sessionId]:p}}))
  }
  set(state => ({streaming:{...state.streaming,[sessionId]:controller},compacting:{...state.compacting,[sessionId]:true}}))
  report({percent,status:'running',detail:'读取当前分支和待压缩轮次'})
  try {
    const apiKey = useSettings.getState().apiKey
    if (!apiKey) throw new Error('尚未配置 API Key')
    const history = getVisibleMessages(current)
    const previous = validCompaction(current,history)
    const excluded = new Set(current.contextExcluded ?? [])
    const available = getContextRounds(withoutCompacted(history,previous)).filter(([u])=>!excluded.has(u.id))
    if (!Number.isSafeInteger(count) || count < 10) throw new Error('手动压缩每次至少选择 10 轮完整对话')
    if (count > available.length) throw new Error(`仅有 ${available.length} 轮未压缩且已纳入的完整对话，请减少轮数`)
    const rounds = available.slice(0,count)
    const settings = useSettings.getState()
    const draft = getDraft(sessionId)
    const question: UserMessage = {id:'inter-manual-preview',role:'user',createdAt:Date.now(),content:draft.text.trim(),files:draft.attachments.map(a=>({id:a.id,serverId:'preview:'+a.id,name:a.file.name,size:a.file.size,mimeType:a.file.type,isImage:a.isImage}))}
    const reminder = createLatestReminder(settings)
    const estimate = (candidate: typeof previous) => {
      const remaining = withoutCompacted(history,candidate)
      const built = buildRequestMessages(remaining,question,undefined,settings.thinking,reminder,current)
      const budget = measure({model:MODEL,system:[SYSTEM_PROMPT,compactionSystem(candidate),built.system].filter(Boolean).join('\n\n'),messages:built.messages,thinking:{type:settings.thinking?'enabled':'disabled'},safety_check:SAFETY_CHECK,tools:serverTools(settings.search)},[...remaining.flatMap(m=>m.role==='user'?m.files:[]),...question.files])
      return budget.visible+budget.opaque
    }
    const requestBefore = estimate(previous)
    const compaction = await summarizeRounds(apiKey,previous,rounds,controller.signal,report)
    const requestAfter = estimate(compaction)
    // Unlike automatic compression, manual partial compression is allowed above the trigger;
    // it must still actually shrink the request, and the common algorithm enforces >=80% reduction.
    verifyRequest(requestBefore,requestAfter,Infinity)
    controller.signal.throwIfAborted()
    const latest = getSession(sessionId)
    if (epoch!==historyEpoch || deletingSessions.has(sessionId) || get().importingHistory || !latest || latest.compaction!==current.compaction || JSON.stringify(latest.contextExcluded??[])!==JSON.stringify(current.contextExcluded??[]) || JSON.stringify(getVisibleMessages(latest).map(m=>m.id))!==JSON.stringify(history.map(m=>m.id))) throw new Error('压缩期间会话分支或发送范围发生变化，请重新压缩')
    if(compaction.interStats){compaction.interStats.requestBefore=requestBefore;compaction.interStats.requestAfter=requestAfter}
    report({percent:95,status:'running',detail:'校验通过，正在保存压缩结果'})
    updateSession(sessionId,session=>({...session,contextCompress:0,compaction}))
    await persist(sessionId)
    if(get().sessionSaveErrors[sessionId] || !getSession(sessionId)){
      if(getSession(sessionId)?.compaction===compaction) updateSession(sessionId,session=>({...session,contextCompress:current.contextCompress,compaction:current.compaction}))
      throw new Error('本地保存失败，已恢复原有压缩状态')
    }
    report({percent:100,status:'success',detail:requestAfter>=getCompactionTrigger()?'手动压缩已生效；预计仍接近窗口上限，可继续压缩。':'手动压缩已生效；已覆盖原文不再重复发送。'})
    return true
  } catch(error) {
    report({percent,status:'failed',detail:controller.signal.aborted?'压缩已取消':error instanceof Error?error.message:String(error)})
    return false
  } finally {
    set(state=>({compacting:Object.fromEntries(Object.entries(state.compacting).filter(([id])=>id!==sessionId)),streaming:Object.fromEntries(Object.entries(state.streaming).filter(([id,ctrl])=>id!==sessionId || ctrl!==controller))}))
  }
}

export const clearInterCompaction = async (sessionId:string) => {
  const current=getSession(sessionId)
  if(!current || get().importingHistory || deletingSessions.has(sessionId) || getStreamController(sessionId))return
  updateSession(sessionId,session=>({...session,contextCompress:0,compaction:undefined}))
  await persist(sessionId)
  if(get().sessionSaveErrors[sessionId]){
    updateSession(sessionId,session=>({...session,contextCompress:current.contextCompress,compaction:current.compaction}))
    set(state=>({interProgress:{...state.interProgress,[sessionId]:{percent:0,status:'failed',detail:'恢复原文失败：本地保存异常'}}}))
  }else set(state=>({interProgress:Object.fromEntries(Object.entries(state.interProgress).filter(([id])=>id!==sessionId))}))
}
'''
p=root/store;s=p.read_text(encoding='utf-8');p.write_text(s+'\n'+manual,encoding='utf-8')
# Context preview must use the same persisted compaction as the send path; no fake legacy manual preview.
ce='src/components/session/ContextEstimate.tsx'
edit(ce,'settings.autoCompact?validCompaction(session,path):undefined,[session,path,settings.autoCompact]','validCompaction(session,path),[session,path]')
edit(ce,'contextShape(session.contextCompress??0,compaction?.msgIds??[],session.contextExcluded??[])','contextShape(0,compaction?.msgIds??[],session.contextExcluded??[])')
p=root/ce;s=p.read_text(encoding='utf-8');a=s.index('    let manualPreview:');b=s.index('    return {budget,estimate,usage,archived,manualPreview,reference}',a);s=s[:a]+s[b:].replace('archived,manualPreview,reference','archived,reference',1);p.write_text(s,encoding='utf-8')
# Keep existing stepper and presets. Selection alone does not modify request history.
edit(cp,'  setContextCompress,','  runInterManualCompaction,\n  clearInterCompaction,\n  stopReply,\n  useChatStore,')
edit(cp,'  const compress = session.contextCompress ?? 0;','  const [compress, setCompress] = useState(Math.max(10, session.contextCompress || 10));\n  const interBusy = useChatStore(state => !!state.streaming[session.id]);\n  const interRunning = useChatStore(state => state.interProgress[session.id]?.status === "running");')
edit(cp,'''    () =>
      autoCompact
        ? validCompaction(session, getVisibleMessages(session))
        : undefined,
    [session, autoCompact],''','''    () => validCompaction(session, getVisibleMessages(session)),
    [session],''')
edit(cp,'    const manual = live.slice(0, compress);','    const manual = live.slice(0, 0);')
edit(cp,'  const { before, after } = accounting.manualPreview ?? { before: 0, after: 0 };','  const available = stats.includedCount - stats.compactedIncluded;')
edit(cp,'''    const next = Math.max(0, Math.min(rounds.length, Math.floor(value) || 0));
    setContextCompress(session.id, next);''','''    if (!interBusy) setCompress(Math.max(0, Math.min(available, Math.floor(value) || 0)));''')
# Remove the old instant-estimate result and add explicit real API action.
p=root/cp;s=p.read_text(encoding='utf-8');a=s.index('            {stats.manualCount > 0 ? (');b=s.index('            <div className={styles.divider} />',a)
s=s[:a]+'''            <div className="inter-manual-actions">
              <button type="button" className="inter-manual-start" disabled={interBusy || compress < 10 || compress > available} onClick={() => {setTyped(null); void runInterManualCompaction(session.id,compress);}}>
                {interRunning ? "正在压缩…" : `开始压缩 ${compress} 轮`}
              </button>
              {interRunning && <button type="button" className={styles.resultClear} onClick={() => stopReply(session.id)}>取消压缩</button>}
              {!interBusy && compaction && <button type="button" className={styles.resultClear} onClick={() => {if(window.confirm("恢复全部已压缩对话原文？自动压缩开启时可能在下一次发送重新触发。")) void clearInterCompaction(session.id);}}>清除摘要 · 恢复原文</button>}
              <div className="inter-muted">剩余可压缩 {available} 轮 · 每次至少 10 轮 · 选择轮数后点击开始，成功后才生效。</div>
              <div className="inter-muted">压缩会调用 API；筛选无事件轮次，并按实际处理进度显示。</div>
            </div>
'''+s[b:]
# Old stack-note describes legacy instant clipping; remove it.
a=s.index('            {/* 两种压缩同时开着时，说明它们怎么叠加 */}');b=s.index('          </section>',a);s=s[:a]+s[b:];p.write_text(s,encoding='utf-8')
# Keep original layout, add only a native-looking action.
p=root/'src/components/session/inter-status.css';p.write_text(p.read_text(encoding='utf-8')+'''\n.inter-manual-actions{display:flex;flex-direction:column;gap:8px;margin-top:12px;font-size:12px;line-height:1.55}.inter-manual-start{width:100%;min-height:42px;border:0;border-radius:13px;background:var(--white-indigo,#5c6bfe);color:#fff;font:inherit;font-size:14px;font-weight:600;cursor:pointer}.inter-manual-start:disabled{opacity:.5;cursor:not-allowed}\n''',encoding='utf-8')
print('WHITE Inter V2: manual action, real progress, persistent compressed request even with auto off.')

# Inter V3: preserve the exact V2.1 classifier and retry behavior. Only the
# incremental reduction, persistence, and summary editor are changed.
edit('public/sw.js', "const CACHE = PREFIX + 'inter-v2'", "const CACHE = PREFIX + 'inter-v3'")
edit('src/services/chat/types.ts', '  interStats?: { before:number; after:number; rounds:number; skipped:number; requestBefore:number; requestAfter:number }', '  editedAt?: number\n  interStats?: { before:number; after:number; rounds:number; skipped:number; requestBefore:number; requestAfter:number; incremental?: boolean }')
# Leave the repository's old core tests intact; new V3 exports are added to the generated source.
v3core=r'''
/** No arbitrary cumulative limit: validate the NEW contribution independently. */
export const incrementalBudget = (before:number,retry=false) => Math.max(0,Math.floor(before*(retry?0.05:0.1)))
export const verifyIncrementalReduction = (before:number,after:number) => {
  if(!Number.isFinite(before)||!Number.isFinite(after)||before<=0||after<0||after>Math.floor(before*0.2)) throw new Error(`新增内容压缩率不足：${before} → ${after}（估算 tokens，至少减少 80%）`)
}
export const appendEventSummary = (old:string, fresh:string) => fresh ? (old ? old+'\n'+fresh : fresh) : old
'''
p=root/'src/services/chat/inter-core.ts';p.write_text(p.read_text(encoding='utf-8')+'\n'+v3core,encoding='utf-8')
edit(c,"import { outputBudget, verifyReduction, parseEvents } from './inter-core.js'", "import { incrementalBudget, verifyIncrementalReduction, appendEventSummary, parseEvents } from './inter-core.js'")
edit(c,'const MERGE_SYSTEM = `将历史事实和新增事件合并去重，','const MERGE_SYSTEM = `只精简本次新增的事件，')
edit(c,'''  // The budget includes the old summary that is being replaced, not all historical original text.
  const before = estimateTextTokens(compactionSystem(previous)) + rounds.reduce((s,r)=>s+roundTokens(r),0)
  const cap=outputBudget(before)''','''  // Existing coverage is never re-submitted, even if a caller accidentally passes covered IDs.
  const already=new Set(previous?.msgIds??[])
  const unique=new Set<string>()
  rounds=rounds.filter(([u])=>{if(already.has(u.id)||unique.has(u.id))return false;unique.add(u.id);return true})
  if(rounds.length<10)throw new Error('新增未压缩完整轮次不足 10 轮')
  const before = rounds.reduce((s,r)=>s+roundTokens(r),0)
  const cap=incrementalBudget(before)''')
p=root/c;s=p.read_text(encoding='utf-8');a=s.index("  const merged=[previous?.text||'',...events]");s=s[:a]+r'''  const newEvents=events.join('\n')
  const oldText=previous?.text??''
  const textCost=(text:string)=>estimateTextTokens(compactionSystem({text,msgIds:[],coveredTokens:0,createdAt:0}))
  const oldCost=textCost(oldText)
  const newCost=(fresh:string)=>Math.max(0,textCost(appendEventSummary(oldText,fresh))-oldCost)
  emit(65,'只精简本次新增事件；已有摘要保持原样')
  let fresh=newEvents
  if(newCost(fresh)>cap){
    let accepted=false; let why=''
    for(let attempt=0;attempt<2;attempt++){
      const target=incrementalBudget(before,attempt>0)
      try {
        // Crucially, oldText is never included in the model input.
        const candidate=await callText(apiKey,MERGE_SYSTEM,`仅压缩这批新增事件，目标最多 ${target} 估算 tokens，宁可舍弃次要细节。\n${newEvents}`,signal,target)
        fresh=candidate==='NONE'?'':candidate
        if(!fresh && newEvents)throw new Error('模型把本批实质事件全部删除')
        verifyIncrementalReduction(before,newCost(fresh));accepted=true;break
      }catch(e){why=e instanceof Error?e.message:String(e);if(signal.aborted)throw e}
    }
    if(!accepted)throw new Error(`新增事件两次精简未达标：${why}`)
  }
  signal.throwIfAborted()
  emit(85,'校验新增压缩率；保留此前全部压缩成果')
  const after=newCost(fresh)
  verifyIncrementalReduction(before,after)
  const text=appendEventSummary(oldText,fresh)
  return {text,msgIds:[...new Set([...(previous?.msgIds??[]),...rounds.map(([u])=>u.id)])],coveredTokens:(previous?.coveredTokens??0)+before,createdAt:Date.now(),editedAt:previous?.editedAt,interStats:{before,after,rounds:rounds.length,skipped:rounds.length-kept,requestBefore:0,requestAfter:0,incremental:true}}
}
''';p.write_text(s,encoding='utf-8')
# Fix the initial progress count to reflect actual newly eligible rounds.
edit(c,'  emit(10,`读取 ${rounds.length} 轮早期对话`)\n','')
edit(c,"  if(rounds.length<10)throw new Error('新增未压缩完整轮次不足 10 轮')", "  if(rounds.length<10)throw new Error('新增未压缩完整轮次不足 10 轮')\n  emit(10,`读取 ${rounds.length} 轮新增未压缩对话`)")
# An oversized protected summary is a visible error, not a reason to rewrite it.
edit(store,'import { verifyRequest } from \'./inter-core.js\'', "import { verifyRequest, verifyIncrementalReduction } from './inter-core.js'\nimport { estimateTextTokens } from '../api/contextEstimate.js'\nimport type { Compaction } from './types.js'")
edit(store,'              verifyRequest(requestBefore,requestAfter,getCompactionTrigger())', '''              if(requestAfter>=getCompactionTrigger())throw new Error('压缩后仍超过窗口触发线；已有摘要已保护，不会自动改写。请人工精简摘要或缩小发送范围。')
              verifyRequest(requestBefore,requestAfter,getCompactionTrigger())''')
# Manual edit is transactional. Reuse the stream lock and the actual request estimator.
editor=r'''
export const saveInterSummary = async (sessionId:string, expected:Compaction, value:string):Promise<void> => {
  const current=getSession(sessionId)
  if(!current || get().importingHistory || deletingSessions.has(sessionId) || getStreamController(sessionId))throw new Error('会话正在处理其他操作，请稍后再保存')
  const history=getVisibleMessages(current)
  const previous=validCompaction(current,history)
  if(!previous || previous!==expected)throw new Error('摘要或会话分支已经变化，请取消编辑后重新打开')
  const text=value.trim()
  if(text===previous.text)return
  const now=Date.now()
  const candidate:Compaction={...previous,text,createdAt:now,editedAt:now}
  const oldCost=estimateTextTokens(compactionSystem(previous))
  const newCost=estimateTextTokens(compactionSystem(candidate))
  // No fixed cumulative cap. Retain the minimum 80% compression on the covered text.
  // Always permit shortening existing summaries, even legacy ones already over budget.
  if(newCost>oldCost)verifyIncrementalReduction(previous.coveredTokens,newCost)
  const settings=useSettings.getState()
  const draft=getDraft(sessionId)
  const question:UserMessage={id:'inter-summary-preview',role:'user',createdAt:Date.now(),content:draft.text.trim(),files:draft.attachments.map(a=>({id:a.id,serverId:'preview:'+a.id,name:a.file.name,size:a.file.size,mimeType:a.file.type,isImage:a.isImage}))}
  const remaining=withoutCompacted(history,previous)
  const built=buildRequestMessages(remaining,question,undefined,settings.thinking,createLatestReminder(settings),current)
  const measureSummary=(summary:Compaction)=>{const b=measure({model:MODEL,system:[SYSTEM_PROMPT,compactionSystem(summary),built.system].filter(Boolean).join('\n\n'),messages:built.messages,thinking:{type:settings.thinking?'enabled':'disabled'},safety_check:SAFETY_CHECK,tools:serverTools(settings.search)},[...remaining.flatMap(m=>m.role==='user'?m.files:[]),...question.files]);return b.visible+b.opaque}
  const before=measureSummary(previous),after=measureSummary(candidate)
  if(after>before && after>=getCompactionTrigger())throw new Error('修改后预计请求超过安全触发线，请先精简摘要')
  const controller=new AbortController()
  const epoch=historyEpoch
  set(state=>({streaming:{...state.streaming,[sessionId]:controller}}))
  try{
    updateSession(sessionId,session=>({...session,compaction:candidate}))
    await persist(sessionId)
    if(get().sessionSaveErrors[sessionId]){
      if(getSession(sessionId)?.compaction===candidate)updateSession(sessionId,session=>({...session,compaction:previous}))
      throw new Error('保存失败，原摘要已保留；请重试')
    }
    if(epoch!==historyEpoch || deletingSessions.has(sessionId) || !getSession(sessionId))throw new Error('会话已变更，无法确认保存')
  }finally{
    set(state=>({streaming:Object.fromEntries(Object.entries(state.streaming).filter(([id,ctrl])=>id!==sessionId||ctrl!==controller))}))
  }
}
'''
p=root/store;p.write_text(p.read_text(encoding='utf-8')+'\n'+editor,encoding='utf-8')
# Editor lives within the existing result disclosure, preserving other UI.
ui='src/components/session/InterCompactionStatus.tsx'
edit(ui,"import { useChatStore } from '../../services/chat/store.js'", "import { useState } from 'react'\nimport { useChatStore, saveInterSummary } from '../../services/chat/store.js'")
edit(ui,"import { validCompaction } from '../../services/chat/compaction.js'", "import { validCompaction, compactionSystem } from '../../services/chat/compaction.js'")
edit(ui,"import type { Session } from '../../services/chat/types.js'", "import type { Session, Compaction } from '../../services/chat/types.js'")
edit(ui,'  const stats = saved?.interStats',r'''  const stats = saved?.interStats
  const busy=useChatStore(s=>!!s.streaming[session.id])
  const [editing,setEditing]=useState<{base:Compaction;text:string}|null>(null)
  const [saving,setSaving]=useState(false)
  const [feedback,setFeedback]=useState('')
  const [error,setError]=useState(false)
  const savedCost=saved?estimateTextTokens(compactionSystem(saved)):0
  const draftCost=editing?estimateTextTokens(compactionSystem({...editing.base,text:editing.text.trim()})):0
  const save=async()=>{
    if(!editing||saving||busy)return
    if(!editing.text.trim()&&editing.base.text.trim()&&!window.confirm('清空摘要正文？已覆盖的原文仍不会发送；可另用恢复原文撤销全部压缩。'))return
    setSaving(true);setFeedback('');setError(false)
    try{await saveInterSummary(session.id,editing.base,editing.text);setEditing(null);setFeedback('已保存；后续压缩不会重写这段内容。')}
    catch(e){setError(true);setFeedback(e instanceof Error?e.message:String(e))}
    finally{setSaving(false)}
  }''')
edit(ui,"        <div className={styles.resultSub}>{failed?'上一次成功的压缩成果':'已生效的早期对话压缩成果'}</div>",'''        <div className={styles.resultSub}>{failed?'上一次成功的压缩成果':'已生效的早期对话压缩成果'}</div>
        <div className={styles.resultSub}>累计已覆盖 {saved.msgIds.length} 轮 · 当前累计摘要 {fmt(savedCost)} tokens（估算，无固定容量上限）</div>
        {saved.editedAt && <div className={styles.resultSub}>已人工修改 · 后续只追加新事件，不改写旧内容</div>}
        {stats && <div className={styles.resultSub}>{stats.incremental?'最近一次新增压缩（不含已有摘要）':'升级前最后一次压缩统计'}</div>}''')
edit(ui,'整个请求（预估）：','压缩当时的整个请求（预估）：')
edit(ui,'''    </div><details><summary>查看压缩成果</summary><div className="inter-summary">{saved.text || '无实质事件，已跳过原文，不新增摘要。'}</div>{saved.text && <button type="button" className={styles.resultClear} onClick={()=>void navigator.clipboard.writeText(saved.text).catch(()=>{})}>复制</button>}</details></>}''',r'''    </div><details><summary>查看压缩成果</summary>
      {editing?<>
        <textarea className="inter-summary-editor" aria-label="编辑压缩成果" value={editing.text} disabled={saving} onChange={e=>setEditing({...editing,text:e.target.value})}/>
        <div className="inter-muted">编辑后约 {fmt(draftCost)} tokens · 原摘要 {fmt(savedCost)} tokens · 不调用 API</div>
        {editing.base!==saved&&<div className="inter-error">摘要已变化，请取消后重新编辑。</div>}
        <div className="inter-editor-actions"><button type="button" className={styles.resultClear} disabled={saving} onClick={()=>{setEditing(null);setFeedback('');setError(false)}}>取消</button><button type="button" className="inter-manual-start" disabled={saving||busy||editing.base!==saved} onClick={()=>void save()}>{saving?'保存中…':'保存修改'}</button></div>
      </>:<><div className="inter-summary">{saved.text || '无实质事件，已跳过原文，不新增摘要。'}</div><div className="inter-editor-actions"><button type="button" className={styles.resultClear} disabled={busy} onClick={()=>{setEditing({base:saved,text:saved.text});setFeedback('');setError(false)}}>编辑成果</button>{saved.text && <button type="button" className={styles.resultClear} onClick={()=>void navigator.clipboard.writeText(saved.text).then(()=>{setError(false);setFeedback('已复制')}).catch(()=>{setError(true);setFeedback('复制失败，请手动选择文本')})}>复制</button>}</div></>}
      {feedback && <div role="status" className={error?'inter-error':'inter-muted'}>{feedback}</div>}
    </details></>}''')
p=root/'src/components/session/inter-status.css';p.write_text(p.read_text(encoding='utf-8')+'''\n.inter-summary-editor{display:block;box-sizing:border-box;width:100%;min-height:200px;resize:vertical;margin:10px 0;padding:12px;border:1px solid var(--dsw-alias-border-l2,#d9d9e3);border-radius:12px;background:var(--dsw-alias-bg-base,#fff);color:var(--dsw-alias-label-primary,#20212a);font:inherit;line-height:1.6}.inter-editor-actions{display:flex;align-items:center;gap:10px;margin-top:8px}.inter-editor-actions .inter-manual-start{flex:1}.inter-editor-actions button:disabled{opacity:.5;cursor:not-allowed}\n''',encoding='utf-8')
edit(cp,'剩余可压缩 {available} 轮 · 每次至少 10 轮 · 选择轮数后点击开始，成功后才生效。','剩余可压缩 {available} 轮 · 每次至少 10 轮 · 只处理尚未压缩的轮次，已有摘要不重写。')
print('WHITE Inter V3: append-only incremental summaries; local editable results; original storage retained.')

# Re-run V3 invariants in the existing CI test step without changing deploy.yml.
p=root/'tests/min-v3-context.test.mjs'
if p.exists():
    p.write_text(p.read_text(encoding='utf-8')+r'''
import { incrementalBudget, verifyIncrementalReduction, appendEventSummary } from '../src/services/chat/inter-core.ts'
test('Inter V3 cumulative summary has no fixed cap and old content is immutable',()=>{
  const old='人工确认的旧事件'.repeat(5000)
  assert.equal(appendEventSummary(old,'新事件'),old+'\n新事件')
  assert.equal(appendEventSummary(old,''),old)
  assert.equal(incrementalBudget(100000),10000)
  assert.doesNotThrow(()=>verifyIncrementalReduction(100000,10000))
  assert.throws(()=>verifyIncrementalReduction(100000,20001))
})
''',encoding='utf-8')

# Inter V3.1: report large imported windows AFTER successful local commit.
# Do not touch export functions, archive representation, or any compression algorithm.
edit('public/sw.js', "const CACHE = PREFIX + 'inter-v3'", "const CACHE = PREFIX + 'inter-v3.1'")

risk='src/services/chat/importWindowRisk.ts'
(root/risk).write_text(r'''/** A local advisory only. Historical server usage is not current request usage. */
export const importWindowRisk = (estimated:number, archived:number|undefined, trigger:number, window:number) => {
  if (!Number.isFinite(estimated) || estimated < 0) throw new Error('Invalid local context estimate')
  if (estimated >= window) return 'over' as const
  if (estimated > trigger) return 'near' as const
  if (archived !== undefined && Number.isFinite(archived) && archived >= window) return 'historical' as const
  return null
}
''',encoding='utf-8')
(root/'src/services/chat/importWindow.ts').write_text(r'''import { getVisibleMessages } from './branches.js'
import { CONTEXT_WINDOW, estimateNextRequest, getCompactionTrigger } from './compaction.js'
import { importWindowRisk } from './importWindowRisk.js'
import type { Session, UserMessage } from './types.js'

export type ImportWindowNotice = {
  id:string; title:string; estimated:number; archived?:number;
  risk:NonNullable<ReturnType<typeof importWindowRisk>>
}
export const inspectImportedWindow = (session:Session):ImportWindowNotice|null => {
  const history=getVisibleMessages(session)
  const question:UserMessage={id:'import-window-preview',role:'user',content:'',files:[],createdAt:Date.now()}
  const estimated=estimateNextRequest(history,question,session,new Set(session.contextExcluded??[]))
  let archived:number|undefined
  for(let i=history.length-1;i>=0;i--){
    const m=history[i]
    if(m?.role==='assistant' && Number.isSafeInteger(m.archivedContextTokens) && (m.archivedContextTokens??0)>0){archived=m.archivedContextTokens;break}
  }
  const risk=importWindowRisk(estimated,archived,getCompactionTrigger(),CONTEXT_WINDOW)
  return risk ? {id:session.id,title:session.title||'未命名对话',estimated,archived,risk}:null
}
// Ephemeral UI navigation only: never written into chat history or archives.
let target:string|null=null
export const requestImportedContext=(id:string)=>{target=id}
export const consumeImportedContext=(id:string)=>{
  if(target!==id)return false
  target=null
  return true
}
''',encoding='utf-8')
# A read-only observation during the existing staged import, not a second read of the archive.
imp='src/services/chat/history/importArchive.ts'
edit(imp,"import * as db from '../db.js'", "import * as db from '../db.js'\nimport type { Session } from '../types.js'")
edit(imp,'  onProgress?: (fraction: number) => void\n): Promise<void> => {','  onProgress?: (fraction: number) => void,\n  onImportedSession?: (session: Session) => void\n): Promise<void> => {')
edit(imp,'        await db.addStagingSession(local.session)','        await db.addStagingSession(local.session)\n        onImportedSession?.(local.session)')
backup='src/services/chat/backup.ts'
edit(backup,'  onProgress?: (fraction: number) => void\n}', '  onProgress?: (fraction: number) => void\n  /** Optional read-only inspection; must not change imported messages. */\n  onImportedSession?: (session: Session) => void\n}')
edit(backup,'return replaceHistory(() => importArchive(file, options.onProgress)).catch(explainStorage)', 'return replaceHistory(() => importArchive(file, options.onProgress, options.onImportedSession)).catch(explainStorage)')
# Clear stale ephemeral compression indicators when a replacement archive is committed.
edit(store,'      sessionSaveErrors: {},\n      activeId: null,','      sessionSaveErrors: {},\n      interProgress: {},\n      activeId: null,')

settings='src/components/settings/SettingsDialog.tsx'
edit(settings,"import { useChatStore } from '../../services/chat/store.js'", "import { useChatStore, selectSession } from '../../services/chat/store.js'\nimport { inspectImportedWindow, requestImportedContext, type ImportWindowNotice } from '../../services/chat/importWindow.js'\nimport { CONTEXT_WINDOW, getCompactionTrigger } from '../../services/chat/compaction.js'")
edit(settings,'  const importing = useRef(false)\n\n  const confirm', '''  const importing = useRef(false)
  const [windowNotice,setWindowNotice]=useState<{items:ImportWindowNotice[];unchecked:number}|null>(null)
  const confirm''')
edit(settings,'    let lastPercent = 0\n    try {\n      const count = await importHistory(current, {\n        skipSnapshot,','''    let lastPercent = 0
    const notices:ImportWindowNotice[]=[]
    let unchecked=0
    setWindowNotice(null)
    try {
      const count = await importHistory(current, {
        skipSnapshot,
        onImportedSession: session=>{
          try{const notice=inspectImportedWindow(session);if(notice)notices.push(notice)}
          catch{unchecked++}
        },''')
edit(settings,"      setStatus({ key: count === 1 ? 'historyImportedOne' : 'historyImported', params: { count } })", "      setStatus({ key: count === 1 ? 'historyImportedOne' : 'historyImported', params: { count } })\n      if(notices.length||unchecked)setWindowNotice({items:notices.sort((a,b)=>Math.max(b.estimated,b.archived??0)-Math.max(a.estimated,a.archived??0)),unchecked})")
edit(settings,'  return { file, skipSnapshot, busy, status, select: setFile, cancel, confirm }','  return { file, skipSnapshot, busy, status, select: setFile, cancel, confirm, windowNotice, dismissWindowNotice:()=>setWindowNotice(null) }')
# Keep the settings surface open until the import result can be shown.
edit(settings,'          if (!historyDelete.busy) {\n            closeSettings()', '          if (!historyDelete.busy && !historyImport.busy) {\n            closeSettings()')
edit(settings,'      {historyImport.file ? <ImportConfirm historyImport={historyImport} /> : null}', '''      {historyImport.file ? <ImportConfirm historyImport={historyImport} /> : null}
      {historyImport.windowNotice && <ImportedWindowModal notice={historyImport.windowNotice} onClose={historyImport.dismissWindowNotice} />}''')
# Separate, dismissible prompt, visible only after a successful import.
p=root/settings
p.write_text(p.read_text(encoding='utf-8')+r'''

const ImportedWindowModal=({notice,onClose}:{notice:{items:ImportWindowNotice[];unchecked:number};onClose:()=>void})=>{
  const fmt=(n:number)=>Math.round(n).toLocaleString('en-US')
  const open=(id:string)=>{
    requestImportedContext(id)
    selectSession(id)
    onClose()
    closeSettings()
  }
  const first=notice.items[0]
  return <Modal title="历史导入完成 · 上下文容量提醒" onClose={onClose} footer={<>
    <Button variant="outlined" onClick={onClose}>暂时只阅读</Button>
    {first&&<Button onClick={()=>open(first.id)}>前往手动压缩</Button>}
  </>}>
    <div style={{display:'flex',flexDirection:'column',gap:12,lineHeight:1.55}}>
      <div>完整聊天记录已按原版格式导入。本次仅在本地估算容量，没有调用压缩 API，也没有自动压缩或删除原文。</div>
      {notice.items.length>0&&<div>以下 {notice.items.length} 个会话接近或可能超过上下文窗口。建议先压缩早期对话，再发送新消息。</div>}
      <div style={{maxHeight:'40vh',overflowY:'auto',display:'flex',flexDirection:'column',gap:12}}>
        {notice.items.map(item=><div key={item.id} style={{padding:12,border:'1px solid var(--dsw-alias-border-l2, #ccc)',borderRadius:12}}>
          <strong style={{overflowWrap:'anywhere'}}>{item.title}</strong>
          <div style={{fontSize:13,marginTop:4}}>{item.risk==='over'?'预计已超出窗口':item.risk==='near'?'已接近或超过自动压缩触发线':'历史用量曾达到窗口上限'}</div>
          <div style={{fontSize:21,fontWeight:600,marginTop:4}}>{fmt(item.estimated)} <span style={{fontSize:12,fontWeight:400}}>tokens · 本地预估</span></div>
          <progress style={{width:'100%'}} max={CONTEXT_WINDOW} value={Math.min(item.estimated,CONTEXT_WINDOW)} aria-label="预估上下文占用"/>
          <div style={{fontSize:12}}>模型窗口 {fmt(CONTEXT_WINDOW)} · 预计占用 {(item.estimated/CONTEXT_WINDOW*100).toFixed(1)}%</div>
          {item.archived!==undefined&&<div style={{fontSize:12}}>归档最近记录的累计用量：{fmt(item.archived)}（历史参考，非当前实际输入）</div>}
          <button type="button" style={{marginTop:8,textDecoration:'underline',cursor:'pointer',font:'inherit',color:'inherit',border:0,background:'transparent',padding:0}} onClick={()=>open(item.id)}>打开此对话的上下文管理</button>
        </div>)}
      </div>
      {notice.unchecked>0&&<div>有 {notice.unchecked} 个会话无法完成本地估算，但导入已成功。请在上下文管理中查看。</div>}
      <div style={{fontSize:12}}>当前自动压缩触发线：{fmt(getCompactionTrigger())} tokens。自动压缩开关维持原设置，只有后续发送时才可能触发；暂时只阅读不会产生压缩费用。</div>
    </div>
  </Modal>
}
''',encoding='utf-8')
# Opening the chosen imported session routes to the existing context panel, never starts a compression.
view='src/components/session/SessionView.tsx'
edit(view,"import { ContextPanel } from './ContextPanel.js'", "import { ContextPanel } from './ContextPanel.js'\nimport { consumeImportedContext } from '../../services/chat/importWindow.js'")
edit(view,'  const [contextOpen, setContextOpen] = useState(false)', '''  const [contextOpen, setContextOpen] = useState(false)
  useEffect(()=>{if(consumeImportedContext(session.id))setContextOpen(true)},[session.id])''')

# Add boundary tests to the existing CI test command. No deployment workflow changes.
p=root/'tests/min-v3-context.test.mjs'
if p.exists():
    p.write_text(p.read_text(encoding='utf-8')+r'''
import { importWindowRisk } from '../src/services/chat/importWindowRisk.ts'
test('Inter V3.1 import warning distinguishes local estimates and archived history',()=>{
  assert.equal(importWindowRisk(500000,undefined,880000,1000000),null)
  assert.equal(importWindowRisk(880000,undefined,880000,1000000),null)
  assert.equal(importWindowRisk(880001,undefined,880000,1000000),'near')
  assert.equal(importWindowRisk(1000000,undefined,880000,1000000),'over')
  assert.equal(importWindowRisk(2000000,undefined,880000,1000000),'over')
  assert.equal(importWindowRisk(400000,1500000,880000,1000000),'historical')
  assert.throws(()=>importWindowRisk(NaN,undefined,880000,1000000))
})
''',encoding='utf-8')
print('WHITE Inter V3.1: post-import local window advisory; export and compaction logic unchanged.')


# WHITE Inter V3.2: local favorites hierarchy only; leave compaction and exports of chat history unchanged.
edit('public/sw.js', "const CACHE = PREFIX + 'inter-v3.1'", "const CACHE = PREFIX + 'inter-v3.2.1'")
p=root/'src/services/favorites.ts'
assert p.is_file(), 'Expected Min favorites source'
p.write_text(r'''import { create } from 'zustand'
export type Favorite = { sessionId:string; messageId:string; title:string; text:string; savedAt:number }
export type FavoriteFolder = { id:string; sessionId:string; name:string; title:string }
type Placement = { sessionId:string; messageId:string; groupId:string }
type GroupState = { folders:FavoriteFolder[]; placements:Placement[] }
type FavoriteState = GroupState & { items:Favorite[] }
// Keep the original favorite storage key and array format unchanged for upgrades and rollback.
const KEY = 'white:inter:reply-favorites:v1'
const GROUP_KEY = 'white:inter:reply-favorite-groups:v1'
const valid = (x:any):x is Favorite => !!x && typeof x.sessionId==='string' && typeof x.messageId==='string' && typeof x.title==='string' && typeof x.text==='string' && Number.isFinite(x.savedAt)
const validFolder = (x:any):x is FavoriteFolder => !!x && typeof x.id==='string' && !!x.id && typeof x.sessionId==='string' && typeof x.name==='string' && !!x.name.trim() && typeof x.title==='string'
const validPlacement = (x:any):x is Placement => !!x && typeof x.sessionId==='string' && typeof x.messageId==='string' && typeof x.groupId==='string'
const keyOf = (x:{sessionId:string;messageId:string})=>JSON.stringify([x.sessionId,x.messageId])
const loadItems = (strict=false):Favorite[]=>{try{
  const rows=JSON.parse(localStorage.getItem(KEY)??'[]')
  if(strict&&(!Array.isArray(rows)||!rows.every(valid)))throw new Error('本地收藏格式异常，已停止写入以保护原有收藏')
  return Array.isArray(rows)?rows.filter(valid):[]
}catch(error){if(strict)throw error;return []}}
const loadGroups = (items:Favorite[],strict=false):GroupState=>{try{
  const stored=localStorage.getItem(GROUP_KEY)
  const raw=JSON.parse(stored??'null')
  if(strict&&stored!==null&&(!Array.isArray(raw?.folders)||!raw.folders.every(validFolder)||!Array.isArray(raw?.placements)||!raw.placements.every(validPlacement)))throw new Error('本地收藏分组格式异常，已停止写入以保护原有收藏')
  const folders:FavoriteFolder[]=Array.isArray(raw?.folders)?raw.folders.filter(validFolder):[]
  const ids=new Set(items.map(keyOf))
  const placements:Placement[]=Array.isArray(raw?.placements)?raw.placements.filter(validPlacement).filter((p:Placement)=>ids.has(keyOf(p))&&folders.some(f=>f.id===p.groupId&&f.sessionId===p.sessionId)):[]
  return {folders,placements}
}catch(error){if(strict)throw error;return {folders:[],placements:[]}}}
const loadState=(strict=false):FavoriteState=>{const items=loadItems(strict);return {items,...loadGroups(items,strict)}}
export const useFavorites=create<FavoriteState>(()=>loadState())
// Serialize the entire read-modify-write across same-origin tabs and frames.
const LOCK = KEY + ':transaction'
const locked = async <T>(fn:()=>T):Promise<T>=>{
  if(!globalThis.navigator?.locks)throw new Error('当前浏览器不支持安全的收藏写入，请使用支持 Web Locks 的 HTTPS 浏览器')
  return navigator.locks.request(LOCK,{mode:'exclusive'},fn)
}
const latestState=()=>loadState(true)
const refresh=()=>{void locked(()=>useFavorites.setState(latestState())).catch(()=>{ /* preserve last readable state */ })}
if(typeof window!=='undefined'){
  window.addEventListener('storage',event=>{
    if(event.storageArea!==localStorage||(event.key!==null&&event.key!==KEY&&event.key!==GROUP_KEY))return
    if(globalThis.navigator?.locks)refresh()
    else try{useFavorites.setState(latestState())}catch{ /* read-only fallback */ }
  })
  refresh()
}
const groupPart=(s:FavoriteState):GroupState=>({folders:s.folders,placements:s.placements})
const commit=(next:FavoriteState,writeItems:boolean,writeGroups:boolean)=>{
  // Write group metadata first; if updating the legacy array fails, restore previous metadata.
  // Serialize both values before touching storage. Rollback is inside the same lock.
  const old=writeGroups?localStorage.getItem(GROUP_KEY):null
  const groups=writeGroups?JSON.stringify(groupPart(next)):null
  const items=writeItems?JSON.stringify(next.items):null
  if(groups!==null)localStorage.setItem(GROUP_KEY,groups)
  try{if(items!==null)localStorage.setItem(KEY,items)}
  catch(error){
    if(groups!==null){try{if(old===null)localStorage.removeItem(GROUP_KEY);else localStorage.setItem(GROUP_KEY,old)}catch{
      // Do not claim rollback succeeded when storage itself is unavailable.
      throw new Error('收藏写入失败，分组回滚也失败；请保留备份并检查本机存储')
    }}
    throw error
  }
  useFavorites.setState(next)
}
const removeFrom=(s:FavoriteState,sessionId:string,messageId:string)=>{
  const key=keyOf({sessionId,messageId})
  const placements=s.placements.filter(p=>keyOf(p)!==key)
  commit({...s,items:s.items.filter(x=>keyOf(x)!==key),placements},true,placements.length!==s.placements.length)
}
export const removeFavorite=(sessionId:string,messageId:string)=>locked(()=>removeFrom(latestState(),sessionId,messageId))
export const toggleFavorite=(sessionId:string,messageId:string,title:string,text:string)=>locked(()=>{
  const s=latestState(),key=keyOf({sessionId,messageId})
  if(s.items.some(x=>keyOf(x)===key)){removeFrom(s,sessionId,messageId);return false}
  if(!text.trim())return false
  const placements=s.placements.filter(p=>keyOf(p)!==key)
  commit({...s,items:[{sessionId,messageId,title,text,savedAt:Date.now()},...s.items],placements},true,placements.length!==s.placements.length);return true
})
const checkName=(name:string)=>{const n=name.trim();if(!n||n.length>80||n==='未分组')throw new Error('请输入 1–80 字的分组名称，不能使用“未分组”');return n}
const newId=()=>crypto.randomUUID()
export const createFavoriteFolder=(sessionId:string,title:string,name:string)=>locked(()=>{
  const s=latestState(),n=checkName(name)
  if(s.folders.some(f=>f.sessionId===sessionId&&f.name===n))throw new Error('该分组已存在')
  const folder={id:newId(),sessionId,name:n,title}
  commit({...s,folders:[...s.folders,folder]},false,true);return folder.id
})
export const renameFavoriteFolder=(id:string,name:string)=>locked(()=>{
  const s=latestState(),folder=s.folders.find(f=>f.id===id),n=checkName(name)
  if(!folder)throw new Error('分组已不存在')
  if(s.folders.some(f=>f.id!==id&&f.sessionId===folder.sessionId&&f.name===n))throw new Error('该分组已存在')
  commit({...s,folders:s.folders.map(f=>f.id===id?{...f,name:n}:f)},false,true)
})
export const deleteFavoriteFolder=(id:string)=>locked(()=>{
  const s=latestState()
  commit({...s,folders:s.folders.filter(f=>f.id!==id),placements:s.placements.filter(p=>p.groupId!==id)},false,true)
})
export const moveFavorites=(sessionId:string,messageIds:string[],groupId:string|null)=>locked(()=>{
  const s=latestState()
  if(groupId!==null&&!s.folders.some(f=>f.id===groupId&&f.sessionId===sessionId))throw new Error('目标分组不存在')
  const ids=new Set(s.items.filter(x=>x.sessionId===sessionId&&messageIds.includes(x.messageId)).map(x=>x.messageId))
  const placements=s.placements.filter(p=>p.sessionId!==sessionId||!ids.has(p.messageId))
  if(groupId!==null)for(const messageId of ids)placements.push({sessionId,messageId,groupId})
  commit({...s,placements},false,true)
})
export const exportFavorites=()=>locked(()=>{const s=latestState();return JSON.stringify({version:2,items:s.items,...groupPart(s)},null,2)})
export const importFavorites=(raw:string)=>locked(()=>{
  const data=JSON.parse(raw)
  if(![1,2].includes(data?.version)||!Array.isArray(data.items)||!data.items.every(valid))throw new Error('收藏文件格式无效')
  if(data.version===2&&(!Array.isArray(data.folders)||!data.folders.every(validFolder)||!Array.isArray(data.placements)||!data.placements.every(validPlacement)))throw new Error('收藏分组文件格式无效')
  const s=latestState(),items:Favorite[]=[],folders=[...s.folders],placements=[...s.placements]
  const seen=new Set<string>()
  // Existing entries win, including their original text and timestamp.
  for(const x of s.items){const k=keyOf(x);if(!seen.has(k)){seen.add(k);items.push(x)}}
  let added=0, skipped=0
  for(const x of data.items as Favorite[]){const k=keyOf(x);if(seen.has(k)){skipped++;continue}seen.add(k);items.push({sessionId:x.sessionId,messageId:x.messageId,title:x.title,text:x.text,savedAt:x.savedAt});added++}
  if(data.version===2){
    const mapped=new Map<string,string>(), imported=new Set<string>()
    for(const f of data.folders as FavoriteFolder[]){
      const k=JSON.stringify([f.sessionId,f.id]);if(imported.has(k))throw new Error('收藏文件包含重复分组编号');imported.add(k)
      const name=checkName(f.name)
      let dest=folders.find(x=>x.sessionId===f.sessionId&&x.name===name)
      if(!dest){dest={id:newId(),sessionId:f.sessionId,name,title:f.title};folders.push(dest)}
      mapped.set(k,dest.id)
    }
    const placed=new Set(placements.map(keyOf))
    for(const p of data.placements as Placement[]){const k=keyOf(p),id=mapped.get(JSON.stringify([p.sessionId,p.groupId]));if(id&&seen.has(k)&&!placed.has(k)){placements.push({...p,groupId:id});placed.add(k)}}
  }
  commit({items:items.sort((a,b)=>b.savedAt-a.savedAt),folders,placements},true,data.version===2)
  return {added,skipped,total:items.length}
})
''',encoding='utf-8')
p=root/'src/components/session/FavoritesDialog.tsx'
assert p.is_file(), 'Expected Min favorites source'
p.write_text(r'''import { useRef,useState } from 'react'
import { openFavoriteAt,useChatStore } from '../../services/chat/store.js'
import { exportFavorites,importFavorites,removeFavorite,useFavorites,createFavoriteFolder,renameFavoriteFolder,deleteFavoriteFolder,moveFavorites,type Favorite } from '../../services/favorites.js'
import { saveFile } from '../../utils/saveFile.js'
import { Modal } from '../base/Modal.js'
import { Button } from '../base/Button.js'
export const FavoritesDialog=({onClose}:{onClose:()=>void})=>{
  const items=useFavorites(s=>s.items),folders=useFavorites(s=>s.folders),placements=useFavorites(s=>s.placements),sessions=useChatStore(s=>s.sessions)
  const [sessionId,setSessionId]=useState<string|null>(null),[groupId,setGroupId]=useState<string|null>(null)
  const [query,setQuery]=useState(''),[notice,setNotice]=useState(''),[busy,setBusy]=useState(false)
  const [bulk,setBulk]=useState(false),[selected,setSelected]=useState<string[]>([]),[destination,setDestination]=useState('')
  const input=useRef<HTMLInputElement>(null)
  const titleOf=(id:string)=>sessions.find(s=>s.id===id)?.title||items.find(x=>x.sessionId===id)?.title||folders.find(f=>f.sessionId===id)?.title||'未命名对话'
  const groupOf=(item:Favorite)=>placements.find(p=>p.sessionId===item.sessionId&&p.messageId===item.messageId)?.groupId||''
  const ids=[...new Set([...items.map(x=>x.sessionId),...folders.map(f=>f.sessionId)])]
  const needle=query.trim().toLowerCase()
  const matches=(item:Favorite)=>(titleOf(item.sessionId)+'\n'+(folders.find(f=>f.id===groupOf(item))?.name||'未分组')+'\n'+item.text).toLowerCase().includes(needle)
  const selectedSession=sessionId!==null&&ids.includes(sessionId)?sessionId:null
  const sessionFolders=folders.filter(f=>f.sessionId===selectedSession)
  const selectedGroup=groupId!==null&&(groupId===''||sessionFolders.some(f=>f.id===groupId))?groupId:null
  const activeItems=items.filter(x=>x.sessionId===selectedSession)
  const visible=needle?items.filter(matches):selectedGroup!==null?activeItems.filter(x=>groupOf(x)===selectedGroup):[]
  const resetSelection=()=>{setBulk(false);setSelected([]);setDestination('')}
  const navigate=(id:string|null,g:string|null)=>{setSessionId(id);setGroupId(g);setQuery('');resetSelection()}
  const act=(fn:()=>void,success:string)=>{try{fn();setNotice(success)}catch(e){setNotice(e instanceof Error?e.message:'保存失败')}}
  const jump=async(item:Favorite)=>{setBusy(true);setNotice('');try{await openFavoriteAt(item.sessionId,item.messageId);onClose()}catch(e){setNotice(e instanceof Error?e.message:'无法跳转')}finally{setBusy(false)}}
  const actions={display:'flex',flexWrap:'wrap' as const,gap:8,alignItems:'center',paddingTop:8}
  const field={boxSizing:'border-box' as const,border:'1px solid var(--dsw-alias-border-l2)',borderRadius:8,padding:8,background:'var(--dsw-alias-bg-base)',color:'var(--dsw-alias-label-primary)',maxWidth:'100%'}
  const tile={...field,width:'100%',display:'flex',alignItems:'center',justifyContent:'space-between',gap:10,textAlign:'left' as const,cursor:'pointer',padding:12}
  const addFolder=()=>{if(selectedSession===null)return;const name=window.prompt('新建分组名称');if(name===null)return;act(()=>{createFavoriteFolder(selectedSession,titleOf(selectedSession),name)},'分组已创建')}
  const chosen=selected.filter(id=>visible.some(x=>x.sessionId===selectedSession&&x.messageId===id))
  return <Modal title="回复收藏夹" closable motion="sheet" onClose={onClose}>
    <div data-no-sheet-drag style={{display:'grid',gap:12,maxHeight:'65dvh',overflowY:'auto'}}>
      <input type="search" aria-label="搜索全部收藏" placeholder="搜索对话、分组或收藏内容" value={query} onChange={e=>{setQuery(e.target.value);resetSelection()}} style={{...field,width:'100%'}}/>
      <small>共 {items.length} 条收藏 · 仅存本机，不发送给 API</small>
      <div style={actions}><Button size="s" variant="outlined" onClick={()=>{void Promise.resolve().then(()=>saveFile(new File([exportFavorites()],'white-favorites.json',{type:'application/json'}))).catch(e=>setNotice(e instanceof Error?e.message:'导出失败'))}}>导出收藏</Button><Button size="s" variant="outlined" onClick={()=>input.current?.click()}>合并导入收藏</Button><input ref={input} type="file" accept=".json,application/json" hidden onChange={e=>{const f=e.target.files?.[0];e.target.value='';if(f)void f.text().then(raw=>{const result=importFavorites(raw);setNotice(`合并完成：新增 ${result.added} 条，跳过重复 ${result.skipped} 条，现有 ${result.total} 条收藏`)}).catch(e=>setNotice(e instanceof Error?e.message:'导入失败'))}}/></div>
      {notice&&<small role="status">{notice}</small>}
      {needle?<div style={actions}><strong>全部收藏搜索 · {visible.length} 条</strong><Button size="s" variant="outlined" onClick={()=>setQuery('')}>退出搜索</Button></div>:selectedSession===null?<>
        <strong>按对话查看</strong>
        {!ids.length&&<p>还没有收藏。在 AI 回复下方点击 ☆ 添加。</p>}
        {ids.map(id=><button type="button" key={id} style={tile} onClick={()=>navigate(id,null)}><span style={{overflowWrap:'anywhere'}}><strong>▱ {titleOf(id)}</strong><br/><small>{folders.filter(f=>f.sessionId===id).length} 个分组 · {items.filter(x=>x.sessionId===id).length} 条收藏</small></span><span aria-hidden="true">›</span></button>)}
      </>:<>
        <div style={actions}><Button size="s" variant="outlined" onClick={()=>navigate(selectedGroup===null?null:selectedSession,null)}>‹ {selectedGroup===null?'全部对话':'返回分组'}</Button><strong style={{overflowWrap:'anywhere'}}>{titleOf(selectedSession)}{selectedGroup!==null?' / '+(sessionFolders.find(f=>f.id===selectedGroup)?.name||'未分组'):''}</strong></div>
        {!sessions.some(s=>s.id===selectedSession)&&<small>原会话不在当前设备，仍可查看收藏内容。</small>}
        {selectedGroup===null?<>
          <Button size="s" variant="outlined" onClick={addFolder}>＋ 新建分组</Button>
          <button type="button" style={tile} onClick={()=>navigate(selectedSession,'')}><span>▱ 未分组 · {activeItems.filter(x=>!groupOf(x)).length} 条</span><span aria-hidden="true">›</span></button>
          {sessionFolders.map(f=><div key={f.id} style={{display:'grid',gap:4}}><button type="button" style={tile} onClick={()=>navigate(selectedSession,f.id)}><span style={{overflowWrap:'anywhere'}}>▱ {f.name} · {activeItems.filter(x=>groupOf(x)===f.id).length} 条</span><span aria-hidden="true">›</span></button><div style={actions}><Button size="s" variant="outlined" onClick={()=>{const name=window.prompt('重命名分组',f.name);if(name!==null)act(()=>renameFavoriteFolder(f.id,name),'分组已重命名')}}>重命名</Button><Button size="s" variant="outlined" onClick={()=>{if(window.confirm('删除分组？其中的收藏将移到未分组，不会删除收藏。'))act(()=>deleteFavoriteFolder(f.id),'分组已删除，收藏已回到未分组')}}>删除分组</Button></div></div>)}
        </>:<>
          <div style={actions}><small>{visible.length} 条收藏</small><Button size="s" variant="outlined" onClick={()=>{if(bulk)resetSelection();else setBulk(true)}}>{bulk?'退出多选':'批量移动'}</Button>{bulk&&<Button size="s" variant="outlined" onClick={()=>setSelected(chosen.length===visible.length?[]:visible.map(x=>x.messageId))}>{chosen.length===visible.length?'取消全选':'全选'}</Button>}</div>
          {bulk&&<div style={actions}><small>已选 {chosen.length} 条</small><select aria-label="批量移动目标" style={field} value={destination} onChange={e=>setDestination(e.target.value)}><option value="">选择目标分组</option><option value="__ungrouped">未分组</option>{sessionFolders.filter(f=>f.id!==selectedGroup).map(f=><option key={f.id} value={f.id}>{f.name}</option>)}</select><Button size="s" disabled={!chosen.length||!destination} onClick={()=>act(()=>{moveFavorites(selectedSession,chosen,destination==='__ungrouped'?null:destination);resetSelection()},'已移动收藏')}>移动</Button></div>}
          {!visible.length&&<p>这个分组还没有收藏。</p>}
        </>}
      </>}
      {(needle||selectedGroup!==null)&&visible.map(item=><article key={JSON.stringify([item.sessionId,item.messageId])} style={{borderTop:'1px solid var(--dsw-alias-border-l2)',padding:'10px 0'}}>
        {bulk&&!needle&&<label><input type="checkbox" checked={chosen.includes(item.messageId)} onChange={e=>setSelected(prev=>e.target.checked?[...prev,item.messageId]:prev.filter(id=>id!==item.messageId))}/> 选择此收藏 </label>}
        <small>{needle?titleOf(item.sessionId)+' / '+(folders.find(f=>f.id===groupOf(item))?.name||'未分组')+' · ':''}{new Date(item.savedAt).toLocaleString()}</small>
        <details><summary style={{cursor:'pointer',overflowWrap:'anywhere'}}>{item.text.slice(0,80)}{item.text.length>80?'…':''}</summary><div style={{whiteSpace:'pre-wrap',overflowWrap:'anywhere',padding:'8px 0'}}>{item.text}</div></details>
        <div style={actions}><Button size="s" variant="outlined" disabled={busy||!sessions.some(s=>s.id===item.sessionId)} onClick={()=>{void jump(item)}}>跳转到原对话</Button><select aria-label="移动收藏到分组" style={field} value={groupOf(item)} onChange={e=>act(()=>moveFavorites(item.sessionId,[item.messageId],e.target.value||null),'已移动收藏')}><option value="">未分组</option>{folders.filter(f=>f.sessionId===item.sessionId).map(f=><option key={f.id} value={f.id}>{f.name}</option>)}</select><Button size="s" variant="outlined" onClick={()=>{if(window.confirm('取消收藏？不会删除原回复。'))act(()=>removeFavorite(item.sessionId,item.messageId),'已取消收藏')}}>取消收藏</Button></div>
      </article>)}
    </div>
  </Modal>
}
''',encoding='utf-8')
print('WHITE Inter V3.2: favorites hierarchy, compatible local data and grouped backups.')

# V3.2.2: Web Locks make the favorites APIs asynchronous; await all UI mutations.
D='src/components/session/FavoritesDialog.tsx'
edit(D, 'const act=(fn:()=>void,success:string)=>{try{fn();setNotice(success)}', 'const act=async(fn:()=>Promise<unknown>,success:string)=>{try{await fn();setNotice(success)}')
edit(D, 'act(()=>{createFavoriteFolder(selectedSession,titleOf(selectedSession),name)}', 'act(()=>createFavoriteFolder(selectedSession,titleOf(selectedSession),name)')
edit(D, 'Promise.resolve().then(()=>saveFile(new File([exportFavorites()]', 'Promise.resolve().then(async()=>saveFile(new File([await exportFavorites()]')
edit(D, 'f.text().then(raw=>{const result=importFavorites(raw);', 'f.text().then(async raw=>{const result=await importFavorites(raw);')
edit(D, "act(()=>{moveFavorites(selectedSession,chosen,destination==='__ungrouped'?null:destination);resetSelection()}", "act(async()=>{await moveFavorites(selectedSession,chosen,destination==='__ungrouped'?null:destination);resetSelection()}")
A='src/components/messages/AssistantMessage.tsx'
edit(A, "onClick={()=>{try{const title=useChatStore.getState().sessions.find(s=>s.id===sessionId)?.title||'未命名对话';showToast(toggleFavorite(", "onClick={async()=>{try{const title=useChatStore.getState().sessions.find(s=>s.id===sessionId)?.title||'未命名对话';showToast(await toggleFavorite(")
edit('public/sw.js', "const CACHE = PREFIX + 'inter-v3.2.1'", "const CACHE = PREFIX + 'inter-v3.2.2'")
