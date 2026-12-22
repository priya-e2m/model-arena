import { apiFetch as baseApiFetch } from './lib/api';
import { parseRateLimitError } from './lib/rateLimit';

export const categories = ['Ad copy', 'Summarization', 'Data extraction', 'Coding', 'Reasoning'] as const;
export type Category = (typeof categories)[number];
export type Choice = 'A' | 'B' | 'C' | 'tie' | 'none';
export type Status = 'success' | 'timeout' | 'unavailable';

export interface PromptItem { id: string; category: Category; title: string; prompt: string }
export interface BlindAnswer { anonymous_id: string; label: 'A' | 'B' | 'C'; text: string; status: Status }
export interface RevealedAnswer extends BlindAnswer {
  model: string;
  model_id: string;
  provider: string;
  latency_ms: number;
  input_tokens: number;
  output_tokens: number;
  actual_cost: number;
  estimated_cost: number;
}
export interface Judge { choice: Choice; reasoning: string; model: string; status: Status }
export interface RoundRecord {
  round_id: string;
  category: Category;
  prompt: string;
  date: string;
  answers: RevealedAnswer[];
  human_choice: Choice | null;
  judge: Judge;
  agreement: 'same' | 'different' | 'unavailable';
}
export interface ModelStats {
  rank: number;
  model: string;
  provider: string;
  win_rate: number;
  judge_win_rate: number;
  evaluations: number;
  avg_latency: number;
  avg_cost: number;
  success_rate: number;
}

const API_BASE = ((import.meta as any).env?.VITE_API_BASE_URL || 'http://localhost:8000/api').replace(/\/$/, '');

const CAT_TO_API: Record<Category, string> = {
  'Ad copy': 'ad_copy',
  Summarization: 'summarization',
  'Data extraction': 'data_extraction',
  Coding: 'coding',
  Reasoning: 'reasoning',
};

const API_TO_CAT: Record<string, Category> = {
  ad_copy: 'Ad copy',
  summarization: 'Summarization',
  data_extraction: 'Data extraction',
  coding: 'Coding',
  reasoning: 'Reasoning',
};

function getEvaluatorId(): string {
  const key = 'model_arena_evaluator_id';
  let id = localStorage.getItem(key);
  if (!id) {
    id = `eval-${Math.random().toString(36).slice(2, 10)}`;
    localStorage.setItem(key, id);
  }
  return id;
}

async function apiFetch<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await baseApiFetch(`${API_BASE}${path}`, {
    ...init,
    headers: {
      'Content-Type': 'application/json',
      ...((init?.headers as Record<string, string>) || {}),
    },
  });
  if (res.status === 429) {
    throw await parseRateLimitError(res);
  }
  if (!res.ok) {
    const text = await res.text();
    throw new Error(text || `HTTP ${res.status}`);
  }
  return res.json() as Promise<T>;
}

function mapStatus(s: string): Status {
  if (s === 'success') return 'success';
  if (s === 'timeout') return 'timeout';
  return 'unavailable';
}

export function armProviderTimeout() {
  // Handled by backend FORCE_TIMEOUT_MODEL_KEY env var
}

export async function getPrompts(category: Category): Promise<PromptItem[]> {
  const apiCat = CAT_TO_API[category];
  const rows = await apiFetch<Array<{ id: string; category: string; title: string; prompt_text: string }>>(
    `/prompts?category=${encodeURIComponent(apiCat)}`
  );
  return rows.map((r) => ({
    id: r.id,
    category: API_TO_CAT[r.category] || category,
    title: r.title,
    prompt: r.prompt_text,
  }));
}

export async function postRound(input: { category: Category; prompt: string }): Promise<{ round_id: string; answers: BlindAnswer[] }> {
  const data = await apiFetch<{
    round_id: string;
    responses: Array<{ response_id: string; anonymous_label: 'A' | 'B' | 'C'; text: string | null; status: string; error_message?: string | null }>;
  }>('/rounds', {
    method: 'POST',
    body: JSON.stringify({
      category: CAT_TO_API[input.category],
      custom_prompt_text: input.prompt,
    }),
  });

  return {
    round_id: data.round_id,
    answers: data.responses.map((r) => ({
      anonymous_id: r.response_id,
      label: r.anonymous_label,
      text: r.text ?? (r.error_message ? `[${r.status}] ${r.error_message}` : ''),
      status: mapStatus(r.status),
    })),
  };
}

export async function postVote(roundId: string, choice: Choice): Promise<{
  reveal: RevealedAnswer[];
  judge: Judge;
  agreement: 'same' | 'different' | 'unavailable';
}> {
  const data = await apiFetch<{
    responses: Array<{
      response_id: string;
      anonymous_label: 'A' | 'B' | 'C';
      model_key: string;
      provider: string;
      vendor?: string | null;
      model_id: string;
      text: string | null;
      status: string;
      latency_ms: number | null;
      input_tokens: number | null;
      output_tokens: number | null;
      actual_cost: number | null;
      estimated_cost: number | null;
    }>;
    judge_verdict: {
      judge_model_id: string;
      status: string;
      choice: Choice | null;
      reasoning: string | null;
      error_message: string | null;
    } | null;
    agreement: 'same' | 'different' | 'unavailable';
  }>(`/rounds/${roundId}/vote`, {
    method: 'POST',
    body: JSON.stringify({
      evaluator_id: getEvaluatorId(),
      choice,
    }),
  });

  const reveal: RevealedAnswer[] = data.responses.map((r) => ({
    anonymous_id: r.response_id,
    label: r.anonymous_label,
    text: r.text ?? '',
    status: mapStatus(r.status),
    model: r.vendor ? `${r.model_id} (${r.vendor})` : r.model_id,
    model_id: r.model_id,
    provider: r.provider,
    latency_ms: r.latency_ms ?? 0,
    input_tokens: r.input_tokens ?? 0,
    output_tokens: r.output_tokens ?? 0,
    actual_cost: r.actual_cost ?? 0,
    estimated_cost: r.estimated_cost ?? 0,
  }));

  const jv = data.judge_verdict;
  const judge: Judge = jv
    ? {
        choice: (jv.choice ?? 'none') as Choice,
        reasoning: jv.reasoning ?? jv.error_message ?? '',
        model: jv.judge_model_id,
        status: mapStatus(jv.status),
      }
    : { choice: 'none', reasoning: 'Judge unavailable', model: 'unknown', status: 'unavailable' };

  return { reveal, judge, agreement: data.agreement };
}

export async function getLeaderboard(filters: { category?: Category | 'All'; from?: string; to?: string } = {}) {
  const cat = filters.category && filters.category !== 'All' ? CAT_TO_API[filters.category] : '';
  const q = cat ? `?category=${encodeURIComponent(cat)}` : '';
  const data = await apiFetch<{
    rows: Array<{
      display_name: string;
      provider: string;
      win_rate: number;
      judge_win_rate: number;
      evaluated_rounds: number;
      avg_latency_ms: number | null;
      avg_estimated_cost: number | null;
      success_rate: number;
    }>;
    tie_rounds: number;
    negative_rounds: number;
  }>(`/leaderboard${q}`);

  const human: ModelStats[] = data.rows.map((r, idx) => ({
    rank: idx + 1,
    model: r.display_name,
    provider: r.provider,
    win_rate: Math.round(r.win_rate * 100),
    judge_win_rate: Math.round(r.judge_win_rate * 100),
    evaluations: r.evaluated_rounds,
    avg_latency: Math.round(r.avg_latency_ms ?? 0),
    avg_cost: r.avg_estimated_cost ?? 0,
    success_rate: Math.round(r.success_rate * 100),
  }));
  const judge: ModelStats[] = [...human]
    .sort((a, b) => b.judge_win_rate - a.judge_win_rate)
    .map((m, idx) => ({ ...m, rank: idx + 1, win_rate: m.judge_win_rate }));

  return {
    human,
    judge,
    count: data.rows.reduce((acc, r) => Math.max(acc, r.evaluated_rounds), 0),
  };
}

export async function getComparison(category?: Category | 'All', _from?: string, _to?: string) {
  const cat = category && category !== 'All' ? CAT_TO_API[category] : '';
  const q = cat ? `?category=${encodeURIComponent(cat)}` : '';
  const data = await apiFetch<{
    overall_comparable_rounds: number;
    overall_agreements: number;
    overall_agreement_rate: number;
    per_category_agreement: Array<{ category: string; agreement_rate: number; comparable_rounds: number }>;
    models: Array<{
      display_name: string;
      human_win_rate: number;
      judge_win_rate: number;
    }>;
    rounds: Array<{
      round_id: string;
      category: string;
      prompt_text: string;
      created_at: string;
      human_pick: Choice;
      human_model_key: string | null;
      judge_pick: Choice | null;
      judge_model_key: string | null;
      judge_model_id: string | null;
      judge_reasoning: string | null;
      agreement: 'same' | 'different' | 'unavailable';
      responses: Array<{
        response_id: string;
        anonymous_label: 'A' | 'B' | 'C';
        provider: string;
        vendor?: string | null;
        model_id: string;
        text: string | null;
        status: string;
        latency_ms: number | null;
        input_tokens: number | null;
        output_tokens: number | null;
        actual_cost: number | null;
        estimated_cost: number | null;
      }>;
    }>;
  }>(`/leaderboard/comparison${q}`);

  return {
    agreement_rate: Math.round(data.overall_agreement_rate * 100),
    rounds_compared: data.overall_comparable_rounds,
    disagreement_count: data.overall_comparable_rounds - data.overall_agreements,
    human_non_winner_count: data.rounds.filter((r) => r.human_pick === 'tie' || r.human_pick === 'none').length,
    per_model: data.models.map((m) => ({
      model: m.display_name,
      human_win_rate: Math.round(m.human_win_rate * 100),
      judge_win_rate: Math.round(m.judge_win_rate * 100),
    })),
    per_category: data.per_category_agreement.map((c) => ({
      category: API_TO_CAT[c.category] || (c.category as Category),
      agreement_rate: Math.round(c.agreement_rate * 100),
      count: c.comparable_rounds,
    })),
    rounds: data.rounds.map((r) => ({
      round_id: r.round_id,
      category: API_TO_CAT[r.category] || ('Reasoning' as Category),
      prompt: r.prompt_text,
      date: r.created_at.slice(0, 10),
      answers: (r.responses || []).map((resp) => ({
        anonymous_id: resp.response_id,
        label: resp.anonymous_label,
        text: resp.text ?? '',
        status: mapStatus(resp.status),
        model: resp.vendor ? `${resp.model_id} (${resp.vendor})` : resp.model_id,
        model_id: resp.model_id,
        provider: resp.provider,
        latency_ms: resp.latency_ms ?? 0,
        input_tokens: resp.input_tokens ?? 0,
        output_tokens: resp.output_tokens ?? 0,
        actual_cost: resp.actual_cost ?? 0,
        estimated_cost: resp.estimated_cost ?? 0,
      })),
      human_choice: r.human_pick,
      human_model: r.human_model_key,
      judge_model: r.judge_model_key,
      judge: {
        choice: (r.judge_pick ?? 'none') as Choice,
        reasoning: r.judge_reasoning ?? '',
        model: r.judge_model_id ?? '',
        status: r.agreement === 'unavailable' ? ('unavailable' as Status) : ('success' as Status),
      },
      agreement: r.agreement,
    })),
  };
}

export async function getRounds(): Promise<RoundRecord[]> {
  const rows = await apiFetch<
    Array<{
      id: string;
      category: string;
      prompt_text: string;
      created_at: string;
      human_choice?: Choice | null;
      judge_choice?: Choice | null;
      agreement?: 'same' | 'different' | 'unavailable';
    }>
  >('/rounds');
  return rows.map((r) => ({
    round_id: r.id,
    category: API_TO_CAT[r.category] || ('Reasoning' as Category),
    prompt: r.prompt_text,
    date: r.created_at.slice(0, 10),
    answers: [],
    human_choice: r.human_choice ?? null,
    judge: {
      choice: r.judge_choice ?? 'none',
      reasoning: '',
      model: '',
      status: r.judge_choice ? 'completed' : 'unavailable',
    },
    agreement: r.agreement ?? 'unavailable',
  }));
}

export async function getRound(roundId: string): Promise<RoundRecord> {
  const data = await apiFetch<{
    round_id: string;
    category: string;
    prompt_text: string;
    created_at: string;
    choice?: Choice | null;
    agreement?: 'same' | 'different' | 'unavailable';
    judge_verdict?: {
      judge_model_id: string;
      status: string;
      choice: Choice | null;
      reasoning: string | null;
      error_message: string | null;
    } | null;
    responses: Array<{
      response_id: string;
      anonymous_label: 'A' | 'B' | 'C';
      model_key?: string;
      provider?: string;
      model_id?: string;
      text: string | null;
      status: string;
      latency_ms?: number | null;
      input_tokens?: number | null;
      output_tokens?: number | null;
      actual_cost?: number | null;
      estimated_cost?: number | null;
    }>;
  }>(`/rounds/${encodeURIComponent(roundId)}?evaluator_id=${encodeURIComponent(getEvaluatorId())}`);

  const jv = data.judge_verdict;
  return {
    round_id: data.round_id,
    category: API_TO_CAT[data.category] || ('Reasoning' as Category),
    prompt: data.prompt_text,
    date: data.created_at.slice(0, 10),
    answers: data.responses.map((r) => ({
      anonymous_id: r.response_id,
      label: r.anonymous_label,
      text: r.text ?? '',
      status: mapStatus(r.status),
      model: r.model_id ?? r.model_key ?? 'Anonymous',
      model_id: r.model_id ?? '',
      provider: r.provider ?? '',
      latency_ms: r.latency_ms ?? 0,
      input_tokens: r.input_tokens ?? 0,
      output_tokens: r.output_tokens ?? 0,
      actual_cost: r.actual_cost ?? 0,
      estimated_cost: r.estimated_cost ?? 0,
    })),
    human_choice: data.choice ?? null,
    judge: jv
      ? {
          choice: (jv.choice ?? 'none') as Choice,
          reasoning: jv.reasoning ?? jv.error_message ?? '',
          model: jv.judge_model_id,
          status: mapStatus(jv.status),
        }
      : { choice: 'none', reasoning: 'Judge unavailable for this round.', model: 'Judge unavailable', status: 'unavailable' },
    agreement: data.agreement ?? 'unavailable',
  };
}

export function describeChoice(choice: Choice | null, _round?: RoundRecord) {
  if (!choice) return 'No vote';
  if (choice === 'tie') return 'Tie';
  if (choice === 'none') return 'None is good';
  return `Answer ${choice}`;
}

export async function retryResponse(roundId: string, responseId: string): Promise<BlindAnswer> {
  const r = await apiFetch<{
    response_id: string;
    anonymous_label: 'A' | 'B' | 'C';
    text: string | null;
    status: string;
    error_message?: string | null;
  }>(`/rounds/${roundId}/responses/${responseId}/retry`, { method: 'POST' });
  return {
    anonymous_id: r.response_id,
    label: r.anonymous_label,
    text: r.text ?? (r.error_message ? `[${r.status}] ${r.error_message}` : ''),
    status: mapStatus(r.status),
  };
}
