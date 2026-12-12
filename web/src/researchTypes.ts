export type ResearchVerdict = 'supported' | 'rejected' | 'unresolved'

export interface SourceAssessment {
  source_id: string
  verdict: ResearchVerdict
  statement: string
  evidence_refs: string[]
  start_line: number
  end_line: number
  excerpt: string
}

export interface ResearchStage {
  accepted: boolean
  work_order_id?: string
  delivery_id?: string | null
  session_id?: string | null
  parent_delivery?: string | null
  reason?: string
  receipt_evidence_id?: string | null
}

export interface ResearchBase {
  task_id: string
  simulation: boolean
  complete: boolean
  resolved: boolean
  coverage_limits: string[]
  open_items: string[]
  artifact_refs?: Record<string, { evidence_id: string; path?: string }>
}

export interface SourceResearchReport extends ResearchBase {
  question: string
  sources: { source_id: string; path: string; line_count: number }[]
  candidates: SourceAssessment[]
  independent_reviews: SourceAssessment[]
  conclusions: {
    source_id: string
    verdict: ResearchVerdict
    statement: string
    evidence_refs: string[]
  }[]
  stages: Record<string, ResearchStage>
}

export interface ExperimentReceipt {
  instance_id: string
  image_id: string
  exit_code: number | null
  cleanup_confirmed: boolean
  stop_reason: string
  observations: {
    source_id: string
    case: string
    outcome: string
    value: unknown
    error_type: string
  }[]
}

export interface SourceExperimentReport extends ResearchBase {
  static_research: SourceResearchReport
  stages: Record<string, ResearchStage>
  receipts: Record<string, ExperimentReceipt | null>
  dynamic_conclusions: {
    source_id: string
    verdict: ResearchVerdict
    reason: string
    static_verdict: ResearchVerdict | null
    primary_verdict: ResearchVerdict | null
    review_verdict: ResearchVerdict | null
    evidence_refs: string[]
  }[]
  recovery_attempts?: { session_id: string; cleanup_confirmed: boolean; evidence_id: string }[]
  failure_history?: string[]
}

export interface ExperimentRequest {
  source_ids: string[]
  image: string
  scope: string
  authorize_execution: true
}

export interface RecoveryResult {
  task_id: string
  status: string
  recovered: boolean
  attempts: unknown[]
  report: SourceExperimentReport | null
}
