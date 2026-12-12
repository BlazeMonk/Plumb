export type ReplyStatus = 'queued' | 'answering' | 'waiting' | 'answered' | 'failed' | 'dismissed' | 'needs_clarification'

export interface ConversationMessage {
  message_id: string
  submission_id?: string
  role: 'user' | 'assistant' | 'system'
  text: string
  kind: string
  status: string
  reply_status?: ReplyStatus
  reply_to?: string[]
  reply_id?: string
  content_format?: 'plain_text'
  response_format?: 'native_text_v2' | 'legacy_json_v1'
  message_phase?: string | null
  reason?: string
  reply_error?: string
  frozen_task_id?: string | null
  routing_state?: string
  dialogue_turn_id?: string | null
  action_status?: 'proposed' | 'needs_authorization' | 'applying' | 'applied' | 'rejected' | 'uncertain' | 'dismissed'
    | 'superseded' | 'needs_clarification'
  action_proposal?: {
    action: ConversationAction['action']
    goal: string
    goal_mode?: boolean
    acceptance: string[]
    reason?: string
  }
  action_reason?: string | null
  action_run_required?: boolean
  offline_restore?: { reason: string }
  created_at: number
}

export interface ConversationSummary {
  conversation_id: string
  title: string
  task_id: string | null
  status: string
}

export interface ConversationView extends ConversationSummary {
  messages: ConversationMessage[]
  linked_tasks: { task_id: string; linked_at?: number; source_message_id?: string }[]
  pending_reply: boolean
  response_status: 'idle' | ReplyStatus
  active_turn_id?: string | null
  active_turn_owner_id?: string | null
  response_reason?: string | null
}

export interface ConversationFrame {
  session_id: string
  seq: number
  message_id?: string
  reply_id?: string
  reply_to?: string[]
  content_format?: 'plain_text'
  response_format?: 'native_text_v2' | 'legacy_json_v1'
  message_phase?: string | null
  wall?: number
  item_id?: string
  kind: string
  event?: string
  text?: string
  status?: string
}

export interface ConversationStream {
  events: ConversationFrame[]
  cursors: Record<string, number>
}

export interface ConversationAction {
  action: 'start' | 'continue' | 'pause' | 'stop'
  text?: string
  goal_mode?: boolean
  goal_criteria?: string[]
  message_id?: string
  proposal_turn_id?: string | null
  settings?: { scope: string; read_roots: string[] }
}

export interface ConversationActionResult {
  action_id: string
  status: string
  reason?: string
  task_id?: string
  run_required?: boolean
  resume_dispatch?: boolean
  conversation: ConversationView
}

export interface ConversationResponse {
  status: 'idle' | 'waiting' | 'responded' | 'failed'
  reason?: string
  action_proposals: ConversationAction[]
}
