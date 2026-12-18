import type { ReactNode } from 'react'
import type { LeaderboardRow } from '../types'

const PALETTE = ['#0f766e', '#2563eb', '#d97706', '#7c3aed', '#be123c']

type ChartProps = {
  rows: LeaderboardRow[]
  colors: Record<string, string>
}

function percent(value: number) {
  return `${(value * 100).toFixed(1)}%`
}

export function buildModelColors(rows: LeaderboardRow[]): Record<string, string> {
  return Object.fromEntries(rows.map((row, index) => [row.model_key, PALETTE[index % PALETTE.length]]))
}

function Panel({ title, subtitle, children }: { title: string; subtitle: string; children: ReactNode }) {
  return (
    <div className="rounded-2xl border border-ink/10 bg-white p-5 shadow-card">
      <div className="flex flex-wrap items-baseline justify-between gap-2">
        <h3 className="text-lg font-bold text-ink">{title}</h3>
        <span className="text-xs text-ink/60">{subtitle}</span>
      </div>
      <div className="mt-4">{children}</div>
    </div>
  )
}

function Axis() {
  return (
    <div className="mt-3 flex items-center gap-3 text-[10px] text-ink/50">
      <div className="w-32 shrink-0 sm:w-40" />
      <div className="flex flex-1 justify-between">
        <span>0%</span><span>25%</span><span>50%</span><span>75%</span><span>100%</span>
      </div>
      <div className="w-16 shrink-0" />
    </div>
  )
}

export function WinRateChart({ rows, colors }: ChartProps) {
  const sorted = [...rows].sort((a, b) => b.win_rate - a.win_rate || b.evaluated_rounds - a.evaluated_rounds)
  return (
    <Panel title="Win rate by model" subtitle="Share of voted rounds won — higher is better">
      <div className="space-y-2.5">
        {sorted.map((row) => (
          <div key={row.model_key} className="flex items-center gap-3">
            <div className="w-32 shrink-0 min-w-0 sm:w-40">
              <div className="truncate text-sm font-medium text-ink" title={row.display_name}>{row.display_name}</div>
              <div className="text-[11px] text-ink/50">n={row.evaluated_rounds} evaluated</div>
            </div>
            <div
              className="relative h-6 flex-1 overflow-hidden rounded-md bg-slate-100"
              style={{
                backgroundImage: 'linear-gradient(to right, rgba(15,23,42,0.09) 1px, transparent 1px)',
                backgroundSize: '25% 100%',
              }}
            >
              <div
                className="h-full rounded-md transition-all duration-500"
                style={{
                  width: `${row.wins > 0 ? Math.max(row.win_rate * 100, 1.5) : 0}%`,
                  backgroundColor: colors[row.model_key],
                }}
              />
            </div>
            <div className="w-16 shrink-0 text-right text-sm font-semibold tabular-nums text-ink">{percent(row.win_rate)}</div>
          </div>
        ))}
      </div>
      <Axis />
    </Panel>
  )
}

export function ReliabilityChart({ rows }: ChartProps) {
  const sorted = [...rows].sort((a, b) => b.success_rate - a.success_rate)
  return (
    <Panel title="Response reliability" subtitle="Successful responses vs timeouts vs other errors">
      <div className="space-y-2.5">
        {sorted.map((row) => {
          const total = row.total_responses || 1
          const success = row.success_count / total
          const timeouts = row.timeout_count / total
          const errors = Math.max(0, 1 - success - timeouts)
          return (
            <div key={row.model_key} className="flex items-center gap-3">
              <div className="w-32 shrink-0 min-w-0 sm:w-40">
                <div className="truncate text-sm font-medium text-ink" title={row.display_name}>{row.display_name}</div>
                <div className="text-[11px] text-ink/50">{row.success_count}/{row.total_responses} responses</div>
              </div>
              <div className="flex h-6 flex-1 overflow-hidden rounded-md bg-slate-100">
                <div className="h-full" style={{ width: `${success * 100}%`, backgroundColor: '#10b981' }} />
                <div className="h-full" style={{ width: `${timeouts * 100}%`, backgroundColor: '#f59e0b' }} />
                <div className="h-full" style={{ width: `${errors * 100}%`, backgroundColor: '#f43f5e' }} />
              </div>
              <div className="w-16 shrink-0 text-right text-sm font-semibold tabular-nums text-ink">{percent(row.success_rate)}</div>
            </div>
          )
        })}
      </div>
      <div className="mt-3 flex flex-wrap items-center gap-3 text-[11px] text-ink/60">
        <span className="inline-flex items-center gap-1"><i className="h-2 w-2 rounded-full bg-emerald-500" /> Success</span>
        <span className="inline-flex items-center gap-1"><i className="h-2 w-2 rounded-full bg-amber-500" /> Timeout</span>
        <span className="inline-flex items-center gap-1"><i className="h-2 w-2 rounded-full bg-rose-500" /> Other error</span>
      </div>
    </Panel>
  )
}

type MiniRow = { key: string; label: string; value: number; display: string; color: string }

function MiniBars({
  title,
  subtitle,
  rows,
  max,
  emptyText,
}: {
  title: string
  subtitle: string
  rows: MiniRow[]
  max: number
  emptyText: string
}) {
  return (
    <Panel title={title} subtitle={subtitle}>
      {rows.length === 0 ? (
        <p className="py-6 text-center text-sm text-ink/60">{emptyText}</p>
      ) : (
        <div className="space-y-2.5">
          {rows.map((row) => (
            <div key={row.key} className="flex items-center gap-3">
              <div className="w-32 shrink-0 truncate text-sm text-ink/80 sm:w-40" title={row.label}>{row.label}</div>
              <div className="h-5 flex-1 overflow-hidden rounded-md bg-slate-100">
                <div
                  className="h-full rounded-md transition-all duration-500"
                  style={{ width: `${Math.max(2, (row.value / max) * 100)}%`, backgroundColor: row.color }}
                />
              </div>
              <div className="w-16 shrink-0 text-right text-sm font-semibold tabular-nums text-ink">{row.display}</div>
            </div>
          ))}
        </div>
      )}
    </Panel>
  )
}

export function EfficiencyCharts({ rows, colors }: ChartProps) {
  const latencyRows: MiniRow[] = rows
    .filter((row) => row.avg_latency_ms != null)
    .map((row) => ({
      key: row.model_key,
      label: row.display_name,
      value: row.avg_latency_ms ?? 0,
      display: `${(row.avg_latency_ms ?? 0).toFixed(0)} ms`,
      color: colors[row.model_key],
    }))
    .sort((a, b) => a.value - b.value)

  const costRows: MiniRow[] = rows
    .filter((row) => row.avg_estimated_cost != null)
    .map((row) => ({
      key: row.model_key,
      label: row.display_name,
      value: row.avg_estimated_cost ?? 0,
      display: `$${(row.avg_estimated_cost ?? 0).toFixed(6)}`,
      color: colors[row.model_key],
    }))
    .sort((a, b) => a.value - b.value)

  return (
    <div className="grid gap-4 lg:grid-cols-2">
      <MiniBars
        title="Average latency"
        subtitle="Successful responses only — lower is better"
        rows={latencyRows}
        max={Math.max(...latencyRows.map((row) => row.value), 1)}
        emptyText="No successful responses yet."
      />
      <MiniBars
        title="Estimated paid cost"
        subtitle="Per successful response — lower is better"
        rows={costRows}
        max={Math.max(...costRows.map((row) => row.value), 0.000001)}
        emptyText="No cost data yet."
      />
    </div>
  )
}
