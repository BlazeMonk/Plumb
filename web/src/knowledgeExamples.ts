// Examples show the public contract; evidence and candidate ids must come from the current task.
export const knowledgeExamples: Record<string, Record<string, unknown>> = {
  promote: { candidate_id: 'candidate-id-from-report' },
  freeze: { fact_id: 'fact-id-from-search', version: 'capability-version' },
  retract: { fact_id: 'fact-id-from-search', reason: '撤销原因及证据' },
}

export const learningExamples: Record<string, Record<string, unknown>> = {
  create: {
    study_id: 'study-1',
    baseline: { version: 'rules-1', rules: [{ id: 'rule-1', contains: 'baseline literal' }] },
    candidate: { version: 'rules-2', rules: [{ id: 'rule-1', contains: 'candidate literal' }] },
    cases: [
      { id: 'case-1', split: 'train', evidence_id: 'train-evidence-id', expected: true },
      { id: 'case-2', split: 'validation', evidence_id: 'validation-evidence-id', expected: false },
      { id: 'case-3', split: 'holdout', evidence_id: 'holdout-evidence-id', expected: true },
    ],
  },
  evaluate: { study_id: 'study-1' },
  publish: { study_id: 'study-1', reason: '评测与发布审查原因' },
  rollback: { version: 'rules-1', reason: '回滚原因' },
  list: {},
}
