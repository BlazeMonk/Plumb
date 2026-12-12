import { useState, type FormEvent } from 'react'
import type { useTaskBoard } from '../useTaskBoard'
import { JsonDetails } from './ProductResearchPanel'
import { knowledgeExamples, learningExamples } from '../knowledgeExamples'

export function KnowledgePanel({ board }: { board: ReturnType<typeof useTaskBoard> }) {
  const [query, setQuery] = useState('')
  return <details className="card">
    <summary>知识沉淀与学习发布</summary>
    <p className="subtle">只使用有证据及适用版本的研究记录。知识晋升、评测和版本发布分别经过门禁。</p>
    <form className="row" onSubmit={(e) => { e.preventDefault(); void board.actions.knowledge(query) }}>
      <label>查询<input type="text" value={query} onChange={(e) => setQuery(e.target.value)} /></label>
      <button disabled={board.busy}>检索适用知识</button>
    </form>
    <KnowledgeActionForm board={board} />
    {board.operation && <JsonDetails title="操作回执" value={board.operation} open />}
  </details>
}

function KnowledgeActionForm({ board }: { board: ReturnType<typeof useTaskBoard> }) {
  const [domain, setDomain] = useState<'knowledge' | 'learning'>('knowledge')
  const [action, setAction] = useState('promote'), [payload, setPayload] = useState('{}')
  const [error, setError] = useState('')
  const examples = domain === 'knowledge' ? knowledgeExamples : learningExamples
  const options = Object.keys(examples)
  const submit = (event: FormEvent) => {
    event.preventDefault()
    try {
      const body: unknown = JSON.parse(payload)
      if (!body || typeof body !== 'object' || Array.isArray(body)) throw new Error('操作参数必须是 JSON 对象。')
      setError('')
      void board.actions.knowledgeAction(domain, action, body as Record<string, unknown>)
    } catch (failure) { setError(failure instanceof Error ? failure.message : String(failure)) }
  }
  return <form className="stack" onSubmit={submit}>
    <div className="row"><label>领域 <select value={domain} onChange={(e) => {
      const next = e.target.value as 'knowledge' | 'learning'
      setDomain(next); setAction(next === 'knowledge' ? 'promote' : 'create')
    }}><option value="knowledge">知识事实</option><option value="learning">学习版本</option></select></label>
    <label>操作 <select value={action} onChange={(e) => setAction(e.target.value)}>
      {options.map((name) => <option key={name}>{name}</option>)}
    </select></label></div>
    <p className="subtle">学习评测比较确定性文本匹配规则，不代表模型研究能力的验证。
      请将示例 ID 替换为当前任务的真实证据或候选，训练、验证和保留集使用不同证据。</p>
    <JsonDetails title="操作参数格式" value={examples[action]} />
    <div><button type="button" onClick={() => setPayload(JSON.stringify(examples[action], null, 2))}>将格式示例填入参数</button></div>
    <label>操作参数 JSON<textarea rows={8} value={payload} onChange={(e) => setPayload(e.target.value)} /></label>
    {error && <p className="error" role="alert">{error}</p>}
    <div><button disabled={board.busy}>提交 {action}</button></div>
  </form>
}
