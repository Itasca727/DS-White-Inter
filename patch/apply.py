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
