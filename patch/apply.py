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
