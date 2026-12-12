import { useRef, useState } from 'react'
import * as api from './api'
import type { TaskStatus } from './types'

// Sending advice must remain available while a long-running research request is pending.
export function useLeaderInputs(taskId: string, epoch: { current: number },
  onStatus: (status: TaskStatus) => void) {
  const selected = useRef(taskId)
  selected.current = taskId
  const gate = useRef(false)
  const [sendingNote, setSending] = useState(false)
  const [failure, setFailure] = useState<{ taskId: string; text: string } | null>(null)
  const sendNote = async (note: string): Promise<boolean> => {
    if (!taskId || gate.current) return false
    gate.current = true
    const token = epoch.current
    setSending(true)
    setFailure(null)
    let recorded = false
    try {
      await api.injectNote(taskId, note)
      recorded = true
      const status = await api.getStatus(taskId)
      if (selected.current === taskId && epoch.current === token) onStatus(status)
    } catch (error) {
      const reason = error instanceof Error ? error.message : String(error)
      setFailure({ taskId, text: recorded ? `建议已记录，回执刷新失败：${reason}` : `发送失败：${reason}` })
    } finally {
      gate.current = false
      setSending(false)
    }
    return recorded
  }
  return { sendNote, sendingNote, noteError: failure?.taskId === taskId ? failure.text : null }
}
