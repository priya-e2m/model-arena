import { useEffect, useMemo, useState } from 'react'
import { api, getEvaluatorId } from '../api/client'
import { CATEGORIES, type Category, type PromptItem, type RevealedResponse, type RoundCreated, type VoteResult } from '../types'

const DEFAULT_CATEGORY: Category = 'ad_copy'

function statusBadge(status: string) {
  const map: Record<string, string> = {
    success: 'bg-emerald-100 text-emerald-800',
    timeout: 'bg-amber-100 text-amber-800',
    rate_limited: 'bg-orange-100 text-orange-800',
    invalid_key: 'bg-rose-100 text-rose-800',
    error: 'bg-rose-100 text-rose-800',
  }
  return map[status] || 'bg-slate-100 text-slate-700'
}

export default function ArenaPage() {
  const [category, setCategory] = useState<Category>(DEFAULT_CATEGORY)
  const [prompts, setPrompts] = useState<PromptItem[]>([])
  const [promptId, setPromptId] = useState<string>('')
  const [customPrompt, setCustomPrompt] = useState('')
  const [loadingPrompts, setLoadingPrompts] = useState(false)
  const [running, setRunning] = useState(false)
  const [voting, setVoting] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [round, setRound] = useState<RoundCreated | null>(null)
  const [reveal, setReveal] = useState<VoteResult | null>(null)
  const [votedResponseId, setVotedResponseId] = useState<string | null>(null)
  const [roundPromptId, setRoundPromptId] = useState<string | null>(null)

  const evaluatorId = useMemo(() => getEvaluatorId(), [])
  const selectedPrompt = prompts.find((p) => p.id === promptId)
  const guidelines = selectedPrompt?.evaluation_guidelines || CATEGORIES.find(c => c.value === category)?.guidelines || ''

  useEffect(() => {
    let mounted = true
    setLoadingPrompts(true)
    setError(null)
    api.getPrompts(category)
      .then((data) => {
        if (!mounted) return
        setPrompts(data)
        // auto-pick first seeded prompt for convenience
        if (data.length > 0) setPromptId((prev) => data.some(p => p.id === prev) ? prev : data[0].id)
        else setPromptId('')
      })
      .catch((e) => mounted && setError(e.message))
      .finally(() => mounted && setLoadingPrompts(false))
    return () => { mounted = false }
  }, [category])

  const canRun = !running && (promptId || customPrompt.trim().length > 0) && customPrompt.trim().length <= 6000

  async function startRound(payload: { category: Category; prompt_id: string | null; custom_prompt_text: string | null }) {
    setError(null)
    setReveal(null)
    setVotedResponseId(null)
    setRunning(true)
    try {
      const data = await api.createRound(payload)
      setRound(data)
      if (data.all_failed) setError(data.message || 'All models failed for this round. Please retry.')
    } catch (e: any) {
      setError(e.message || 'Failed to run round')
      setRound(null)
    } finally {
      setRunning(false)
    }
  }

  async function onRun() {
    const trimmed = customPrompt.trim()
    if (!promptId && !trimmed) { setError('Please pick a seeded prompt or enter a custom prompt.'); return }
    if (trimmed.length > 6000) { setError('Prompt is too long (max 6000 characters).'); return }
    setRoundPromptId(trimmed ? null : promptId)
    await startRound({
      category,
      prompt_id: trimmed ? null : promptId,
      custom_prompt_text: trimmed || null,
    })
  }

  async function onNewRound() {
    if (running || loadingPrompts) return
    const currentId = roundPromptId || promptId
    const candidates = prompts.length > 1 ? prompts.filter((p) => p.id !== currentId) : prompts
    const next = candidates[Math.floor(Math.random() * candidates.length)]
    if (!next) {
      setError('No other seeded prompt is available in this category.')
      return
    }
    setPromptId(next.id)
    setCustomPrompt('')
    setRoundPromptId(next.id)
    await startRound({ category, prompt_id: next.id, custom_prompt_text: null })
  }

  async function onVote(responseId: string | null, isTie = false) {
    if (!round || voting || reveal) return
    setVoting(true)
    setError(null)
    try {
      const result = await api.vote(round.round_id, {
        evaluator_id: evaluatorId,
        winning_response_id: responseId,
        is_tie: isTie,
      })
      setReveal(result)
      setVotedResponseId(responseId)
    } catch (e: any) {
      setError(e.message || 'Failed to submit vote')
    } finally {
      setVoting(false)
    }
  }

  const visibleResponses = reveal ? reveal.responses : round?.responses || []

  return (
    <div className="space-y-6">
      <section className="bg-white/80 border border-ink/10 rounded-2xl shadow-card p-5">
        <div className="flex flex-col gap-4 lg:flex-row lg:items-end">
          <div className="flex-1">
            <label className="block text-sm font-semibold text-ink mb-1">Task category</label>
            <select
              value={category}
              onChange={(e) => { setCategory(e.target.value as Category); setCustomPrompt(''); setRound(null); setReveal(null); setVotedResponseId(null); setRoundPromptId(null); }}
              className="w-full rounded-lg border border-ink/15 bg-white px-3 py-2"
            >
              {CATEGORIES.map((c) => <option key={c.value} value={c.value}>{c.label}</option>)}
            </select>
          </div>
          <div className="flex-[2]">
            <label className="block text-sm font-semibold text-ink mb-1">Seeded prompt</label>
            <select
              value={promptId}
              onChange={(e) => setPromptId(e.target.value)}
              className="w-full rounded-lg border border-ink/15 bg-white px-3 py-2"
              disabled={loadingPrompts}
            >
              <option value="">{loadingPrompts ? 'Loading prompts...' : 'Choose a seeded prompt (or use custom below)'}</option>
              {prompts.map((p) => <option key={p.id} value={p.id}>{p.title}</option>)}
            </select>
          </div>
          <div>
            <button
              onClick={onRun}
              disabled={!canRun}
              className="w-full lg:w-auto rounded-lg bg-ink text-white px-5 py-2.5 font-semibold disabled:opacity-50 disabled:cursor-not-allowed hover:bg-ink/90"
            >
              {running ? 'Running 3 models...' : 'Run Arena'}
            </button>
          </div>
        </div>

        <div className="mt-4 grid gap-4 lg:grid-cols-2">
          <div>
            <label className="block text-sm font-semibold text-ink mb-1">Custom prompt (optional, overrides seeded selection)</label>
            <textarea
              value={customPrompt}
              onChange={(e) => setCustomPrompt(e.target.value)}
              rows={5}
              maxLength={6000}
              placeholder="Type a real team prompt here..."
              className="w-full rounded-lg border border-ink/15 bg-white px-3 py-2"
            />
            <div className="mt-1 text-xs text-ink/60 flex justify-between">
              <span>Max 6000 chars. No empty prompt.</span>
              <span>{customPrompt.length}/6000</span>
            </div>
          </div>
          <div className="rounded-xl bg-sand border border-ink/10 p-4">
            <div className="text-sm font-semibold text-ink mb-1">Prompt preview</div>
            <p className="text-sm text-ink/80 whitespace-pre-wrap">
              {customPrompt.trim() || selectedPrompt?.prompt_text || 'Select a prompt or type your own.'}
            </p>
            <div className="mt-4">
              <div className="text-sm font-semibold text-ink mb-1">Evaluation guidelines (shown before voting)</div>
              <p className="text-sm text-ink/75">{guidelines}</p>
            </div>
          </div>
        </div>

        {error && (
          <div className="mt-4 rounded-lg border border-rose-200 bg-rose-50 px-4 py-3 text-sm text-rose-800 flex items-start justify-between gap-3">
            <span>{error}</span>
            {round?.all_failed && (
              <button onClick={onRun} className="shrink-0 rounded-md bg-rose-700 text-white px-3 py-1.5 text-xs font-semibold">Retry</button>
            )}
          </div>
        )}
      </section>

      {round && (
        <section className="space-y-4">
          <div className="flex flex-col gap-2 sm:flex-row sm:items-center sm:justify-between">
            <div>
              <h2 className="text-xl font-bold text-ink">Blind comparison</h2>
              <p className="text-sm text-ink/70">
                {reveal ? 'Vote recorded. Model identities and metrics are revealed.' : 'Answers are anonymized. Pick the best one before seeing model identities.'}
              </p>
              <p className="mt-1 text-xs text-ink/60">
                <span className="font-semibold">Prompt:</span>{' '}
                {prompts.find((p) => p.id === roundPromptId)?.title
                  ?? (round.prompt_text.length > 90 ? `${round.prompt_text.slice(0, 90)}…` : round.prompt_text)}
              </p>
            </div>
            <div className="flex gap-2">
              <button
                onClick={() => void onNewRound()}
                disabled={running || loadingPrompts}
                title="Load another prompt in this category and start a fresh blind vote"
                className="rounded-lg border border-ink/20 px-3 py-2 text-sm hover:bg-white disabled:opacity-50 disabled:cursor-not-allowed"
              >
                {running ? 'Loading next prompt...' : 'New round (next prompt)'}
              </button>
            </div>
          </div>

          <div className="grid gap-4 lg:grid-cols-3">
            {visibleResponses.map((r) => {
              // Identity is only ever rendered after this browser has recorded its vote.
              const revealed: RevealedResponse | null = reveal ? (r as RevealedResponse) : null
              const isWinner = revealed?.is_winner
              return (
                <div key={r.response_id} className={`rounded-2xl border bg-white shadow-card p-4 flex flex-col ${isWinner ? 'border-emerald-400 ring-2 ring-emerald-100' : 'border-ink/10'}`}>
                  <div className="flex items-center justify-between gap-2 mb-3">
                    <div className="flex items-center gap-2">
                      <div className="h-9 w-9 rounded-full bg-ink text-white flex items-center justify-center font-bold">{r.anonymous_label}</div>
                      <div>
                        <div className="font-semibold text-ink">Answer {r.anonymous_label}</div>
                        <div className="text-xs text-ink/60">Position {r.display_position}</div>
                      </div>
                    </div>
                    <span className={`text-xs px-2 py-1 rounded-full font-medium ${statusBadge(r.status)}`}>{r.status}</span>
                  </div>

                  {r.status === 'success' ? (
                    <pre className="text-sm text-ink/85 whitespace-pre-wrap flex-1 min-h-[180px] bg-sand/60 rounded-lg p-3 border border-ink/5">{r.text}</pre>
                  ) : (
                    <div className="flex-1 min-h-[180px] rounded-lg border border-amber-200 bg-amber-50 p-3 text-sm text-amber-900">
                      <div className="font-semibold mb-1">This model did not return a usable answer.</div>
                      <div>{r.error_message || 'Unknown error.'}</div>
                    </div>
                  )}

                  {revealed && (
                    <div className="mt-3 rounded-lg border border-ink/10 bg-slate-50 p-3 text-xs text-ink/80 space-y-1">
                      <div className="font-semibold text-ink text-sm">{revealed.model_key} {isWinner ? <span className="ml-1 text-emerald-700">(Winner)</span> : null}</div>
                      <div><span className="font-medium">Provider:</span> {revealed.provider}</div>
                      <div><span className="font-medium">Model ID:</span> <span className="font-mono">{revealed.model_id}</span></div>
                      <div><span className="font-medium">Latency:</span> {revealed.latency_ms ?? '—'} ms</div>
                      <div><span className="font-medium">Tokens:</span> in {revealed.input_tokens ?? '—'} / out {revealed.output_tokens ?? '—'}</div>
                      <div><span className="font-medium">Actual cost:</span> ${Number(revealed.actual_cost ?? 0).toFixed(6)}</div>
                      <div><span className="font-medium">Estimated paid cost:</span> ${Number(revealed.estimated_cost ?? 0).toFixed(6)}</div>
                    </div>
                  )}

                  {!reveal && (
                    <button
                      onClick={() => onVote(r.response_id, false)}
                      disabled={voting || r.status !== 'success' || round.all_failed}
                      className="mt-3 rounded-lg bg-mint text-white px-3 py-2 text-sm font-semibold disabled:opacity-50 disabled:cursor-not-allowed hover:bg-mint/90"
                    >
                      {voting && votedResponseId === r.response_id ? 'Saving vote...' : `Vote for ${r.anonymous_label}`}
                    </button>
                  )}
                </div>
              )
            })}
          </div>

          {!reveal && (
            <div className="flex flex-col sm:flex-row gap-3 sm:items-center sm:justify-between rounded-xl border border-ink/10 bg-white p-4">
              <div className="text-sm text-ink/70">
                One vote per evaluator per round. Your evaluator ID (local): <span className="font-mono text-xs">{evaluatorId}</span>
              </div>
              <div className="flex gap-2">
                <button
                  onClick={() => onVote(null, true)}
                  disabled={voting || !!round.all_failed}
                  className="rounded-lg border border-ink/20 px-3 py-2 text-sm font-medium hover:bg-sand disabled:opacity-50"
                  title="Optional tie vote"
                >
                  {voting && votedResponseId === null ? 'Saving...' : 'Tie / equally good'}
                </button>
              </div>
            </div>
          )}

          {reveal && (
            <div className="rounded-xl border border-emerald-200 bg-emerald-50 p-4 text-sm text-emerald-900">
              Vote saved. {reveal.is_tie ? 'You marked this round as a tie.' : 'Winner recorded.'} Metrics above were hidden before voting and are now revealed.
            </div>
          )}
        </section>
      )}
    </div>
  )
}
