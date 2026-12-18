import type { Category, LeaderboardResponse, PromptItem, RoundCreated, VoteResult } from '../types'

const API_BASE = (import.meta.env.VITE_API_BASE_URL || 'http://localhost:8000/api').replace(/\/$/, '')

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`${API_BASE}${path}`, {
    headers: { 'Content-Type': 'application/json', ...(init?.headers || {}) },
    ...init,
  })
  const text = await res.text()
  const data = text ? JSON.parse(text) : null
  if (!res.ok) {
    const msg = (data && (data.detail || data.message)) || `Request failed (${res.status})`
    throw new Error(typeof msg === 'string' ? msg : JSON.stringify(msg))
  }
  return data as T
}

export const api = {
  getPrompts(category?: Category) {
    const q = category ? `?category=${encodeURIComponent(category)}` : ''
    return request<PromptItem[]>(`/prompts${q}`)
  },
  createRound(payload: { category: Category; prompt_id?: string | null; custom_prompt_text?: string | null }) {
    return request<RoundCreated>('/rounds', { method: 'POST', body: JSON.stringify(payload) })
  },
  vote(roundId: string, payload: { evaluator_id: string; winning_response_id?: string | null; is_tie?: boolean }) {
    return request<VoteResult>(`/rounds/${roundId}/vote`, { method: 'POST', body: JSON.stringify(payload) })
  },
  getLeaderboard(category?: Category | '') {
    const q = category ? `?category=${encodeURIComponent(category)}` : ''
    return request<LeaderboardResponse>(`/leaderboard${q}`)
  },
}

export function getEvaluatorId(): string {
  const key = 'model_arena_evaluator_id'
  let v = localStorage.getItem(key)
  if (!v) {
    v = (crypto.randomUUID ? crypto.randomUUID() : `eval_${Math.random().toString(36).slice(2)}${Date.now()}`)
    localStorage.setItem(key, v)
  }
  return v
}
