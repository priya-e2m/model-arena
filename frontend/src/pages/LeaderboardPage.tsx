import { useEffect, useState } from 'react'
import { api } from '../api/client'
import { buildModelColors, EfficiencyCharts, ReliabilityChart, WinRateChart } from '../components/LeaderboardCharts'
import { CATEGORIES, type Category, type LeaderboardResponse } from '../types'

export default function LeaderboardPage() {
  const [category, setCategory] = useState<Category | ''>('')
  const [data, setData] = useState<LeaderboardResponse | null>(null)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState<string | null>(null)

  async function load() {
    setLoading(true)
    setError(null)
    try {
      const res = await api.getLeaderboard(category)
      setData(res)
    } catch (e: any) {
      setError(e.message || 'Failed to load leaderboard')
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => { void load() }, [category])

  const chartRows = data?.rows ?? []
  const chartColors = buildModelColors(chartRows)

  return (
    <div className="space-y-5">
      <section className="bg-white/80 border border-ink/10 rounded-2xl shadow-card p-5">
        <div className="flex flex-col gap-4 sm:flex-row sm:items-end sm:justify-between">
          <div>
            <h2 className="text-2xl font-bold text-ink">Leaderboard</h2>
            <p className="text-sm text-ink/70">Aggregated results from blind votes. Quality metrics use complete 3-model voted rounds only.</p>
          </div>
          <div className="flex gap-3 items-end">
            <div>
              <label className="block text-sm font-semibold text-ink mb-1">Filter by task type</label>
              <select value={category} onChange={(e) => setCategory(e.target.value as Category | '')} className="rounded-lg border border-ink/15 bg-white px-3 py-2 min-w-[220px]">
                <option value="">Overall (all categories)</option>
                {CATEGORIES.map(c => <option key={c.value} value={c.value}>{c.label}</option>)}
              </select>
            </div>
            <button onClick={() => void load()} className="rounded-lg border border-ink/20 px-3 py-2 text-sm hover:bg-sand">Refresh</button>
          </div>
        </div>
        {data?.note && <p className="mt-3 text-xs text-ink/60">{data.note}</p>}
        {error && <div className="mt-3 rounded-lg border border-rose-200 bg-rose-50 px-3 py-2 text-sm text-rose-800">{error}</div>}
      </section>

      {!loading && chartRows.length > 0 && (
        <>
          <section className="grid gap-4 xl:grid-cols-2">
            <WinRateChart rows={chartRows} colors={chartColors} />
            <ReliabilityChart rows={chartRows} colors={chartColors} />
          </section>
          <EfficiencyCharts rows={chartRows} colors={chartColors} />
        </>
      )}

      <section className="bg-white border border-ink/10 rounded-2xl shadow-card overflow-hidden">
        <div className="overflow-x-auto">
          <table className="min-w-full text-sm">
            <thead className="bg-sand/80 text-ink/80">
              <tr>
                <th className="text-left px-4 py-3 font-semibold">Model</th>
                <th className="text-left px-4 py-3 font-semibold">Provider</th>
                <th className="text-left px-4 py-3 font-semibold">Win rate (sample)</th>
                <th className="text-left px-4 py-3 font-semibold">Wins</th>
                <th className="text-left px-4 py-3 font-semibold">Avg latency (success)</th>
                <th className="text-left px-4 py-3 font-semibold">Avg est. cost</th>
                <th className="text-left px-4 py-3 font-semibold">Avg actual cost</th>
                <th className="text-left px-4 py-3 font-semibold">Success rate</th>
                <th className="text-left px-4 py-3 font-semibold">Failures / timeouts</th>
              </tr>
            </thead>
            <tbody>
              {loading && (
                <tr><td colSpan={9} className="px-4 py-8 text-center text-ink/60">Loading leaderboard...</td></tr>
              )}
              {!loading && (data?.rows?.length ?? 0) === 0 && (
                <tr><td colSpan={9} className="px-4 py-8 text-center text-ink/60">No data yet. Run and vote on a few rounds first.</td></tr>
              )}
              {!loading && data?.rows?.map((r) => (
                <tr key={r.model_key} className="border-t border-ink/10 align-top">
                  <td className="px-4 py-3">
                    <div className="font-semibold text-ink">{r.display_name}</div>
                    <div className="text-xs text-ink/60 font-mono">{r.model_id}</div>
                    <div className="text-xs text-ink/50">{r.model_key}</div>
                  </td>
                  <td className="px-4 py-3 capitalize">{r.provider}</td>
                  <td className="px-4 py-3">
                    <div className="font-semibold text-ink">{(r.win_rate * 100).toFixed(1)}%</div>
                    <div className="text-xs text-ink/60">n={r.evaluated_rounds} evaluated rounds</div>
                  </td>
                  <td className="px-4 py-3">{r.wins}</td>
                  <td className="px-4 py-3">{r.avg_latency_ms != null ? `${r.avg_latency_ms.toFixed(0)} ms` : '—'}</td>
                  <td className="px-4 py-3">{r.avg_estimated_cost != null ? `$${r.avg_estimated_cost.toFixed(6)}` : '—'}</td>
                  <td className="px-4 py-3">${(r.avg_actual_cost ?? 0).toFixed(6)}</td>
                  <td className="px-4 py-3">
                    <div>{(r.success_rate * 100).toFixed(1)}%</div>
                    <div className="text-xs text-ink/60">{r.success_count}/{r.total_responses} responses</div>
                  </td>
                  <td className="px-4 py-3">
                    <div>{r.failure_count} failures</div>
                    <div className="text-xs text-ink/60">{r.timeout_count} timeouts</div>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>
    </div>
  )
}
