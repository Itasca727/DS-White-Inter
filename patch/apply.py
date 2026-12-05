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
