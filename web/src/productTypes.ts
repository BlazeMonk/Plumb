import type { StartRequest } from './types'

export type ResearchRegime = 'A' | 'B' | 'C' | 'DAG'

export interface ArtifactInput {
  path: string
  artifact_type: 'source' | 'jar' | 'elf'
  version: string
}

export interface ProductResearchRequest extends StartRequest {
  artifacts: ArtifactInput[]
  source_receipts?: string[]
  regime: ResearchRegime
  max_cycles: number
  deployment: Record<string, unknown> | null
  authorize_execution: boolean
}

export interface ProductResearchState {
  task_id: string
  regime: ResearchRegime
  simulation: boolean
  complete: boolean
  artifacts: Record<string, unknown>[]
  stages: Record<string, unknown> | unknown[]
  candidates: Record<string, unknown>[]
  deployment: Record<string, unknown> | null
  cleanup?: Record<string, unknown>
  blockers: string[]
  coverage_limits?: string[]
  open_items?: string[]
  conclusions?: Record<string, unknown>[]
  independent_reviews?: Record<string, unknown>[]
  artifact_refs?: Record<string, { evidence_id: string; path?: string }>
  artifacts_current?: boolean
}

export type OperatorResult = Record<string, unknown>
