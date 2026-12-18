export type Category = 'ad_copy' | 'summarization' | 'data_extraction' | 'coding' | 'reasoning'

export const CATEGORIES: { value: Category; label: string; guidelines: string }[] = [
  { value: 'ad_copy', label: 'Ad Copy', guidelines: 'Creativity, relevance, clear CTA, and character-limit compliance.' },
  { value: 'summarization', label: 'Summarization', guidelines: 'Accuracy, completeness, and conciseness.' },
  { value: 'data_extraction', label: 'Data Extraction', guidelines: 'Correct fields, valid JSON, and no invented data.' },
  { value: 'coding', label: 'Coding', guidelines: 'Correctness, readability, and efficiency.' },
  { value: 'reasoning', label: 'Reasoning', guidelines: 'Logical consistency and correct final answer.' },
]

export interface PromptItem {
  id: string
  title: string
  category: Category
  prompt_text: string
  evaluation_guidelines: string
  is_seeded: boolean
}

export interface AnonResponse {
  response_id: string
  anonymous_label: string
  display_position: number
  text: string | null
  status: 'success' | 'timeout' | 'rate_limited' | 'error' | 'invalid_key'
  error_message: string | null
}

export interface RoundCreated {
  round_id: string
  category: Category
  prompt_text: string
  evaluation_guidelines: string
  responses: AnonResponse[]
  all_failed: boolean
  message?: string | null
}

export interface RevealedResponse extends AnonResponse {
  model_key: string
  provider: string
  model_id: string
  latency_ms: number | null
  input_tokens: number | null
  output_tokens: number | null
  actual_cost: number | null
  estimated_cost: number | null
  is_winner: boolean
}

export interface VoteResult {
  round_id: string
  category: Category
  prompt_text: string
  your_vote_response_id: string | null
  is_tie: boolean
  responses: RevealedResponse[]
}

export interface LeaderboardRow {
  model_key: string
  provider: string
  model_id: string
  display_name: string
  evaluated_rounds: number
  wins: number
  win_rate: number
  avg_latency_ms: number | null
  avg_estimated_cost: number | null
  avg_actual_cost: number | null
  success_rate: number
  failure_count: number
  timeout_count: number
  success_count: number
  total_responses: number
}

export interface LeaderboardResponse {
  category: Category | null
  rows: LeaderboardRow[]
  note: string
}
