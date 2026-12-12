type Submission = { text: string; submissionId: string }

const key = (conversationId: string) => `plumb.message-submissions:${conversationId}`
const read = (conversationId: string): Submission[] =>
  JSON.parse(sessionStorage.getItem(key(conversationId)) ?? '[]')

export function beginSubmission(conversationId: string, text: string): string {
  const pending = read(conversationId)
  const previous = pending.find(row => row.text === text)
  if (previous) return previous.submissionId
  const submissionId = crypto.randomUUID()
  // Keep an unconfirmed draft's identity across refreshes and history switches.
  sessionStorage.setItem(key(conversationId), JSON.stringify([...pending, { text, submissionId }]))
  return submissionId
}

export function confirmSubmission(conversationId: string, submissionId: string) {
  const pending = read(conversationId).filter(row => row.submissionId !== submissionId)
  if (pending.length) sessionStorage.setItem(key(conversationId), JSON.stringify(pending))
  else sessionStorage.removeItem(key(conversationId))
}
