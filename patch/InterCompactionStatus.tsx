import { useChatStore } from '../../services/chat/store.js'
import { validCompaction } from '../../services/chat/compaction.js'
import { getVisibleMessages } from '../../services/chat/branches.js'
import { estimateTextTokens } from '../../services/api/contextEstimate.js'
import type { Session } from '../../services/chat/types.js'
import styles from './ContextPanel.module.css'
import './inter-status.css'
const fmt = (n:number) => Math.round(n).toLocaleString('en-US')
export const InterCompactionStatus = ({session}:{session:Session}) => {
  const p = useChatStore(s=>s.interProgress[session.id])
  const saved = validCompaction(session,getVisibleMessages(session))
  const stats = saved?.interStats
  if (!p && !saved) return null
  const failed = p?.status === 'failed'
  const running = p?.status === 'running'
  return <div className="inter-compaction" aria-live="polite">
    {p && <><div className="inter-status-head"><strong>{failed?'压缩失败':running?'正在压缩早期对话':'压缩完成'}</strong><span>{p.percent}%</span></div>
    <progress className={failed?'inter-failed':''} max={100} value={p.percent}/><div className={failed?'inter-error':'inter-muted'}>{p.detail}</div>
    {failed && <div className="inter-muted">本次压缩未提交；历史记录及原有摘要保持不变。请缩小发送范围或重试。</div>}</>}
    {saved && !running && <><div className={styles.result}>
      <div className={styles.resultText}>
        <div className={styles.resultSub}>{failed?'上一次成功的压缩成果':'已生效的早期对话压缩成果'}</div>
        {stats ? <><div className={styles.resultMain}>{fmt(stats.before)} → {fmt(stats.after)}</div><div className={styles.resultSub}>处理 {stats.rounds} 轮 · 跳过 {stats.skipped} 轮 · 保留事件轮次 {stats.rounds-stats.skipped} · 减少 {((1-stats.after/stats.before)*100).toFixed(1)}%</div><div className={styles.resultSub}>整个请求（预估）：{fmt(stats.requestBefore)} → {fmt(stats.requestAfter)}，节省 {fmt(stats.requestBefore-stats.requestAfter)} tokens</div></> : <div className={styles.resultSub}>历史已覆盖 {saved.msgIds.length} 轮 · 摘要约 {fmt(estimateTextTokens(saved.text))} tokens（旧版无本次统计）</div>}
      </div>
    </div><details><summary>查看压缩成果</summary><div className="inter-summary">{saved.text || '无实质事件，已跳过原文，不新增摘要。'}</div>{saved.text && <button type="button" className={styles.resultClear} onClick={()=>void navigator.clipboard.writeText(saved.text).catch(()=>{})}>复制</button>}</details></>}
  </div>
}
