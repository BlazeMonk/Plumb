import type { ConversationAction, ConversationMessage } from './conversationTypes'

export function messageAction(row: ConversationMessage): ConversationAction | null {
  if (!row.action_proposal) return null
  return { action: row.action_proposal.action, text: row.action_proposal.goal,
    goal_mode: Boolean(row.action_proposal.goal_mode),
    goal_criteria: row.action_proposal.acceptance, message_id: row.message_id,
    proposal_turn_id: row.dialogue_turn_id ?? null }
}

export function pendingAuthorization(messages: ConversationMessage[], selected: ConversationAction | null) {
  const rows = messages.filter(row => row.action_status === 'needs_authorization')
  const row = rows.find(row => row.message_id === selected?.message_id) ?? rows.at(-1)
  return row ? messageAction(row) : null
}
