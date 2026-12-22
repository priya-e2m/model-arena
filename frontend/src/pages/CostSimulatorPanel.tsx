import { useEffect, useMemo, useState } from 'react';
import { AlertCircle, ChevronDown, ChevronUp, Info, RefreshCw, Sparkles } from 'lucide-react';
import { apiFetch, parseErrorMessage } from '../lib/api';
import { categories, type Category } from '../mockApi';

export interface CostSimulatorModel {
  model: string;
  provider?: string;
  avg_input_tokens: number;
  avg_output_tokens: number;
  cost_per_request: number;
  monthly_cost_typical: number;
  monthly_cost_high: number;
  monthly_input_cost: number;
  monthly_output_cost: number;
  win_rate: number | null;
  sample_size: number;
  is_free_tier?: boolean;
}

export interface CostSimulatorResponse {
  category: string;
  monthly_volume: number;
  prices_as_of: string;
  models: CostSimulatorModel[];
}

export interface CostSimulatorPanelProps {
  /** Optional custom fetcher for testing or storybook usage. */
  fetchSimulation?: (params: {
    category: Category | 'All';
    monthly_volume: number;
    avg_input_tokens?: number;
    retry_rate?: number;
  }) => Promise<CostSimulatorResponse>;
}

const VOLUME_PRESETS = [1_000, 5_000, 20_000, 100_000] as const;
const MIN_RELIABLE_SAMPLE = 10;
const DEBOUNCE_MS = 250;

const tabularStyle = { fontVariantNumeric: 'tabular-nums' } as const;

function formatCurrency(amount: number | null | undefined, decimals = 2): string {
  if (amount == null || Number.isNaN(amount)) return '—';
  return `$${amount.toLocaleString('en-US', {
    minimumFractionDigits: decimals,
    maximumFractionDigits: decimals,
  })}`;
}

function categoryNoun(category: Category | 'All'): string {
  switch (category) {
    case 'Summarization':
      return 'summaries';
    case 'Coding':
      return 'coding tasks';
    case 'Reasoning':
      return 'reasoning tasks';
    case 'Ad copy':
      return 'ad copy prompts';
    case 'Data extraction':
      return 'data extractions';
    default:
      return 'requests';
  }
}

export function findBestValueModel(models: CostSimulatorModel[]): string | null {
  const reliable = models.filter(
    (m) => m.sample_size >= MIN_RELIABLE_SAMPLE && m.win_rate !== null,
  );
  if (reliable.length === 0) return null;

  const topWinRate = Math.max(...reliable.map((m) => m.win_rate ?? 0));
  const contenders = reliable.filter((m) => (m.win_rate ?? 0) >= topWinRate - 10);
  if (contenders.length === 0) return null;

  const cheapestContender = [...contenders].sort(
    (a, b) => a.monthly_cost_typical - b.monthly_cost_typical,
  )[0];
  return cheapestContender.model;
}

function buildHeadline(
  sortedModels: CostSimulatorModel[],
  volume: number,
  category: Category | 'All',
): string {
  if (sortedModels.length === 0) return '';
  const cheapest = sortedModels[0];
  const noun = categoryNoun(category);
  const volText = volume.toLocaleString('en-US');

  if (sortedModels.length === 1) {
    return `At ${volText} ${noun} a month, ${cheapest.model} would cost about ${formatCurrency(cheapest.monthly_cost_typical)} (up to ${formatCurrency(cheapest.monthly_cost_high)}).`;
  }

  const mostExpensive = sortedModels[sortedModels.length - 1];
  return `At ${volText} ${noun} a month, ${cheapest.model} would cost about ${formatCurrency(cheapest.monthly_cost_typical)} (up to ${formatCurrency(cheapest.monthly_cost_high)}), versus ${formatCurrency(mostExpensive.monthly_cost_typical)} for ${mostExpensive.model}.`;
}

async function defaultFetchSimulation(params: {
  category: Category | 'All';
  monthly_volume: number;
  avg_input_tokens?: number;
  retry_rate?: number;
}): Promise<CostSimulatorResponse> {
  const query = new URLSearchParams({
    requests_per_month: String(params.monthly_volume),
  });
  if (params.category !== 'All') {
    query.set('category', params.category.toLowerCase().replace(/\s+/g, '_'));
  }
  if (params.avg_input_tokens !== undefined && params.avg_input_tokens > 0) {
    query.set('avg_input_tokens', String(params.avg_input_tokens));
  }
  if (params.retry_rate !== undefined && params.retry_rate > 0) {
    query.set('retry_rate', String(params.retry_rate));
  }

  const res = await apiFetch(`/api/insights/cost-simulator?${query.toString()}`);
  if (!res.ok) {
    throw new Error(await parseErrorMessage(res, 'Could not load cost simulation.'));
  }
  const raw = (await res.json()) as CostSimulatorResponse & {
    models: Array<
      CostSimulatorModel & {
        display_name?: string;
        price_in?: number;
        price_out?: number;
      }
    >;
  };
  const effReq = params.monthly_volume * (1 + (params.retry_rate ?? 0) / 100);
  return {
    ...raw,
    models: (raw.models ?? []).map((m) => {
      const inTokens = params.avg_input_tokens && params.avg_input_tokens > 0 ? params.avg_input_tokens : (m.avg_input_tokens ?? 0);
      const outTokens = m.avg_output_tokens ?? 0;
      const calcIn = m.monthly_cost_input ?? (effReq * inTokens * (m.price_in ?? 0)) / 1_000_000;
      const calcOut = m.monthly_cost_output ?? (effReq * outTokens * (m.price_out ?? 0)) / 1_000_000;
      return {
        ...m,
        model_name: m.model_name ?? m.display_name ?? m.model_id,
        win_rate: m.win_rate !== null && m.win_rate <= 1 ? Number((m.win_rate * 100).toFixed(1)) : m.win_rate,
        monthly_cost_input: calcIn,
        monthly_cost_output: calcOut,
      };
    }),
  };
}

function Skeleton() {
  return (
    <div
      className="panel"
      role="status"
      aria-live="polite"
      aria-label="Loading cost simulation"
      style={{ padding: '1.25rem', display: 'grid', gap: '1rem' }}
    >
      <div className="skeleton-line medium" />
      <div className="skeleton-line" />
      <div className="skeleton-line" />
      <div className="skeleton-line short" />
    </div>
  );
}

export function CostSimulatorPanel({ fetchSimulation }: CostSimulatorPanelProps) {
  const [category, setCategory] = useState<Category | 'All'>('All');
  const [volume, setVolume] = useState<number>(5_000);
  const [showAdvanced, setShowAdvanced] = useState(false);
  const [avgInputTokens, setAvgInputTokens] = useState<string>('');
  const [retryRate, setRetryRate] = useState<string>('0');
  const [reloadTick, setReloadTick] = useState(0);

  const [data, setData] = useState<CostSimulatorResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string>('');

  const fetcher = fetchSimulation ?? defaultFetchSimulation;

  useEffect(() => {
    let active = true;
    const timer = setTimeout(() => {
      setLoading(true);
      setError('');

      const parsedTokens = avgInputTokens.trim() ? Number(avgInputTokens) : undefined;
      const parsedRetry = retryRate.trim() ? Number(retryRate) : undefined;

      fetcher({
        category,
        monthly_volume: Math.max(1, volume || 1),
        avg_input_tokens:
          parsedTokens !== undefined && Number.isFinite(parsedTokens) && parsedTokens > 0
            ? parsedTokens
            : undefined,
        retry_rate:
          parsedRetry !== undefined && Number.isFinite(parsedRetry) && parsedRetry >= 0
            ? parsedRetry
            : undefined,
      })
        .then((res) => {
          if (active) setData(res);
        })
        .catch((err: unknown) => {
          if (active) {
            setError(err instanceof Error ? err.message : 'Cost simulation failed to load.');
          }
        })
        .finally(() => {
          if (active) setLoading(false);
        });
    }, DEBOUNCE_MS);

    return () => {
      active = false;
      clearTimeout(timer);
    };
  }, [category, volume, avgInputTokens, retryRate, reloadTick, fetcher]);

  const sortedModels = useMemo(() => {
    if (!data?.models) return [];
    return [...data.models].sort((a, b) => a.monthly_cost_typical - b.monthly_cost_typical);
  }, [data]);

  const cheapestModelName = sortedModels[0]?.model ?? null;
  const bestValueModelName = useMemo(() => findBestValueModel(sortedModels), [sortedModels]);
  const maxMonthlyCost = useMemo(
    () => Math.max(0.01, ...sortedModels.map((m) => m.monthly_cost_typical)),
    [sortedModels],
  );

  const headline = useMemo(
    () => buildHeadline(sortedModels, volume, category),
    [sortedModels, volume, category],
  );

  return (
    <div style={{ display: 'grid', gap: '1.25rem' }}>
      {/* Controls */}
      <section
        className="panel"
        aria-label="Cost simulator controls"
        style={{ padding: '1.25rem', display: 'grid', gap: '1rem' }}
      >
        <div
          style={{
            display: 'grid',
            gridTemplateColumns: 'repeat(auto-fit, minmax(220px, 1fr))',
            gap: '1rem',
            alignItems: 'end',
          }}
        >
          <label style={{ display: 'grid', gap: '0.35rem' }}>
            <span className="section-kicker">CATEGORY</span>
            <select
              aria-label="Task category"
              value={category}
              onChange={(e) => setCategory(e.target.value as Category | 'All')}
              style={{
                padding: '0.55rem 0.75rem',
                borderRadius: 'var(--radius)',
                border: '1px solid var(--line)',
                background: 'var(--surface)',
                color: 'var(--ink)',
              }}
            >
              <option value="All">All categories</option>
              {categories.map((cat) => (
                <option key={cat} value={cat}>
                  {cat}
                </option>
              ))}
            </select>
          </label>

          <label style={{ display: 'grid', gap: '0.35rem' }}>
            <span className="section-kicker">MONTHLY VOLUME (REQUESTS)</span>
            <input
              type="number"
              min={1}
              step={100}
              aria-label="Monthly volume"
              value={volume}
              onChange={(e) => setVolume(Math.max(1, Number(e.target.value) || 0))}
              style={{
                ...tabularStyle,
                padding: '0.55rem 0.75rem',
                borderRadius: 'var(--radius)',
                border: '1px solid var(--line)',
                background: 'var(--surface)',
                color: 'var(--ink)',
              }}
            />
          </label>
        </div>

        <div style={{ display: 'flex', flexWrap: 'wrap', gap: '0.5rem', alignItems: 'center' }}>
          <span style={{ fontSize: 'var(--text-xs)', color: 'var(--ink-3)', marginRight: '0.25rem' }}>
            Presets:
          </span>
          {VOLUME_PRESETS.map((preset) => {
            const active = volume === preset;
            return (
              <button
                key={preset}
                type="button"
                onClick={() => setVolume(preset)}
                style={{
                  ...tabularStyle,
                  padding: '0.35rem 0.7rem',
                  borderRadius: 'var(--radius)',
                  border: `1px solid ${active ? 'var(--accent)' : 'var(--line)'}`,
                  background: active ? 'var(--accent-wash)' : 'var(--sunk)',
                  color: active ? 'var(--accent)' : 'var(--ink-2)',
                  fontSize: 'var(--text-xs)',
                  fontWeight: active ? 600 : 500,
                  cursor: 'pointer',
                }}
              >
                {preset.toLocaleString('en-US')}
              </button>
            );
          })}

          <button
            type="button"
            onClick={() => setShowAdvanced((prev) => !prev)}
            style={{
              marginLeft: 'auto',
              display: 'inline-flex',
              alignItems: 'center',
              gap: '0.3rem',
              background: 'transparent',
              border: 'none',
              color: 'var(--ink-2)',
              fontSize: 'var(--text-xs)',
              cursor: 'pointer',
            }}
          >
            Advanced {showAdvanced ? <ChevronUp size={14} /> : <ChevronDown size={14} />}
          </button>
        </div>

        {showAdvanced && (
          <div
            style={{
              display: 'grid',
              gridTemplateColumns: 'repeat(auto-fit, minmax(200px, 1fr))',
              gap: '1rem',
              paddingTop: '0.75rem',
              borderTop: '1px solid var(--line)',
            }}
          >
            <label style={{ display: 'grid', gap: '0.35rem' }}>
              <span className="section-kicker">AVG INPUT TOKENS OVERRIDE</span>
              <input
                type="number"
                min={1}
                placeholder="Use arena average"
                aria-label="Average input tokens override"
                value={avgInputTokens}
                onChange={(e) => setAvgInputTokens(e.target.value)}
                style={{
                  ...tabularStyle,
                  padding: '0.5rem 0.75rem',
                  borderRadius: 'var(--radius)',
                  border: '1px solid var(--line)',
                  background: 'var(--surface)',
                  color: 'var(--ink)',
                }}
              />
            </label>

            <label style={{ display: 'grid', gap: '0.35rem' }}>
              <span className="section-kicker">RETRY RATE (%)</span>
              <input
                type="number"
                min={0}
                max={100}
                step={1}
                aria-label="Retry rate percentage"
                value={retryRate}
                onChange={(e) => setRetryRate(e.target.value)}
                style={{
                  ...tabularStyle,
                  padding: '0.5rem 0.75rem',
                  borderRadius: 'var(--radius)',
                  border: '1px solid var(--line)',
                  background: 'var(--surface)',
                  color: 'var(--ink)',
                }}
              />
            </label>
          </div>
        )}
      </section>

      {loading && <Skeleton />}

      {!loading && error && (
        <div
          className="panel"
          role="alert"
          style={{
            padding: '1.25rem',
            borderColor: 'var(--bad)',
            background: 'var(--bad-bg)',
            color: 'var(--bad)',
            display: 'flex',
            alignItems: 'center',
            justifyContent: 'space-between',
            gap: '1rem',
          }}
        >
          <span style={{ display: 'inline-flex', alignItems: 'center', gap: '0.5rem' }}>
            <AlertCircle size={16} />
            {error}
          </span>
          <button
            type="button"
            onClick={() => setReloadTick((t) => t + 1)}
            style={{
              display: 'inline-flex',
              alignItems: 'center',
              gap: '0.35rem',
              padding: '0.4rem 0.75rem',
              borderRadius: 'var(--radius)',
              border: '1px solid var(--bad)',
              background: 'var(--surface)',
              color: 'var(--bad)',
              cursor: 'pointer',
            }}
          >
            <RefreshCw size={14} /> Retry
          </button>
        </div>
      )}

      {!loading && !error && sortedModels.length === 0 && (
        <div className="panel empty-table" style={{ padding: '2rem', textAlign: 'center' }}>
          No cost data available for this category yet.
        </div>
      )}

      {!loading && !error && sortedModels.length > 0 && (
        <>
          {/* Headline */}
          <div
            className="panel"
            style={{
              padding: '1rem 1.25rem',
              background: 'var(--surface)',
              borderLeft: '3px solid var(--accent)',
              fontSize: 'var(--text-md)',
              color: 'var(--ink)',
              ...tabularStyle,
            }}
          >
            {headline}
          </div>

          {/* Ranked Table */}
          <div className="panel leaderboard-panel">
            <div className="table-heading">
              <div>
                <div className="section-kicker">ESTIMATED MONTHLY SPEND</div>
                <h2>Model cost comparison</h2>
              </div>
              <span className="table-count" style={tabularStyle}>
                {volume.toLocaleString('en-US')} req/mo
              </span>
            </div>

            <div className="table-scroll">
              <table>
                <thead>
                  <tr>
                    <th>MODEL</th>
                    <th>AVG TOKENS (IN / OUT)</th>
                    <th>COST / REQ</th>
                    <th>EST. MONTHLY (TYPICAL / HIGH)</th>
                    <th>WIN RATE</th>
                    <th>DATA QUALITY</th>
                  </tr>
                </thead>
                <tbody>
                  {sortedModels.map((row) => {
                    const isCheapest = row.model === cheapestModelName;
                    const isBestValue = row.model === bestValueModelName;
                    return (
                      <tr
                        key={row.model}
                        style={
                          isBestValue
                            ? { background: 'var(--ok-bg)' }
                            : isCheapest
                              ? { background: 'var(--accent-wash)' }
                              : undefined
                        }
                      >
                        <td>
                          <div style={{ display: 'flex', flexWrap: 'wrap', gap: '0.4rem', alignItems: 'center' }}>
                            <b>{row.model}</b>
                            {isCheapest && (
                              <span
                                style={{
                                  fontSize: '0.7rem',
                                  fontWeight: 600,
                                  padding: '0.15rem 0.45rem',
                                  borderRadius: 'var(--radius)',
                                  background: 'var(--accent)',
                                  color: 'var(--on-accent)',
                                }}
                              >
                                Cheapest
                              </span>
                            )}
                            {isBestValue && (
                              <span
                                style={{
                                  display: 'inline-flex',
                                  alignItems: 'center',
                                  gap: '0.2rem',
                                  fontSize: '0.7rem',
                                  fontWeight: 600,
                                  padding: '0.15rem 0.45rem',
                                  borderRadius: 'var(--radius)',
                                  background: 'var(--ok)',
                                  color: 'var(--on-accent)',
                                }}
                              >
                                <Sparkles size={11} /> Best value
                              </span>
                            )}
                          </div>
                        </td>
                        <td style={tabularStyle}>
                          {(row.avg_input_tokens ?? 0).toLocaleString('en-US')} /{' '}
                          {(row.avg_output_tokens ?? 0).toLocaleString('en-US')}
                        </td>
                        <td style={tabularStyle}>{formatCurrency(row.cost_per_request, 4)}</td>
                        <td style={tabularStyle}>
                          <b>{formatCurrency(row.monthly_cost_typical)}</b>{' '}
                          <small style={{ color: 'var(--ink-3)' }}>
                            (up to {formatCurrency(row.monthly_cost_high)})
                          </small>
                        </td>
                        <td style={tabularStyle}>
                          {row.win_rate !== null ? (
                            <>
                              <b>{row.win_rate}%</b>{' '}
                              <small style={{ color: 'var(--ink-3)' }}>(n={row.sample_size})</small>
                            </>
                          ) : (
                            <span style={{ color: 'var(--ink-3)' }}>—</span>
                          )}
                        </td>
                        <td>
                          {row.sample_size === 0 ? (
                            <span
                              style={{
                                fontSize: 'var(--text-xs)',
                                padding: '0.15rem 0.5rem',
                                borderRadius: 'var(--radius)',
                                background: 'var(--sunk)',
                                color: 'var(--ink-3)',
                              }}
                            >
                              No data yet
                            </span>
                          ) : row.sample_size < MIN_RELIABLE_SAMPLE ? (
                            <span
                              style={{
                                display: 'inline-flex',
                                alignItems: 'center',
                                gap: '0.25rem',
                                fontSize: 'var(--text-xs)',
                                padding: '0.15rem 0.5rem',
                                borderRadius: 'var(--radius)',
                                background: 'var(--warn-bg)',
                                color: 'var(--warn)',
                              }}
                            >
                              <Info size={12} /> Low sample (n={row.sample_size})
                            </span>
                          ) : (
                            <span
                              style={{
                                fontSize: 'var(--text-xs)',
                                padding: '0.15rem 0.5rem',
                                borderRadius: 'var(--radius)',
                                background: 'var(--ok-bg)',
                                color: 'var(--ok)',
                              }}
                            >
                              Reliable (n={row.sample_size})
                            </span>
                          )}
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          </div>

          {/* Horizontal Bar Chart: Input vs Output Cost Breakdown */}
          <div className="panel" style={{ padding: '1.25rem', display: 'grid', gap: '0.85rem' }}>
            <div style={{ display: 'flex', justifyContent: 'space-between', flexWrap: 'wrap', gap: '0.5rem' }}>
              <span className="section-kicker">MONTHLY COST BREAKDOWN (INPUT VS OUTPUT)</span>
              <div style={{ display: 'flex', gap: '1rem', fontSize: 'var(--text-xs)', color: 'var(--ink-2)' }}>
                <span style={{ display: 'inline-flex', alignItems: 'center', gap: '0.35rem' }}>
                  <i style={{ width: 10, height: 10, background: 'var(--info)', display: 'inline-block', borderRadius: 2 }} />
                  Input cost
                </span>
                <span style={{ display: 'inline-flex', alignItems: 'center', gap: '0.35rem' }}>
                  <i style={{ width: 10, height: 10, background: 'var(--accent)', display: 'inline-block', borderRadius: 2 }} />
                  Output cost
                </span>
              </div>
            </div>

            {sortedModels.map((row) => {
              const inputPct = (row.monthly_input_cost / maxMonthlyCost) * 100;
              const outputPct = (row.monthly_output_cost / maxMonthlyCost) * 100;
              return (
                <div
                  key={row.model}
                  style={{
                    display: 'grid',
                    gridTemplateColumns: 'minmax(140px, 200px) 1fr auto',
                    gap: '0.75rem',
                    alignItems: 'center',
                  }}
                >
                  <span style={{ fontSize: 'var(--text-sm)', fontWeight: 500 }}>{row.model}</span>
                  <div
                    style={{
                      height: '12px',
                      background: 'var(--sunk)',
                      borderRadius: 'var(--radius)',
                      overflow: 'hidden',
                      display: 'flex',
                    }}
                    aria-label={`${row.model} monthly cost breakdown`}
                  >
                    <span
                      style={{
                        width: `${Math.max(0, inputPct)}%`,
                        background: 'var(--info)',
                        height: '100%',
                      }}
                      title={`Input: ${formatCurrency(row.monthly_input_cost)}`}
                    />
                    <span
                      style={{
                        width: `${Math.max(0, outputPct)}%`,
                        background: 'var(--accent)',
                        height: '100%',
                      }}
                      title={`Output: ${formatCurrency(row.monthly_output_cost)}`}
                    />
                  </div>
                  <b style={{ ...tabularStyle, fontSize: 'var(--text-sm)' }}>
                    {formatCurrency(row.monthly_cost_typical)}
                  </b>
                </div>
              );
            })}
          </div>

          {/* Footnotes */}
          <footer
            style={{
              fontSize: 'var(--text-xs)',
              color: 'var(--ink-3)',
              display: 'grid',
              gap: '0.25rem',
              padding: '0 0.25rem',
            }}
          >
            <div>• Token averages are based on past arena prompts in the selected category.</div>
            <div>• Free-tier models cost $0 today; paid-tier rates apply once quotas are exceeded.</div>
            <div>• Provider prices change over time; reasoning tokens are included in output estimates.</div>
            <div>• Prices as of {data?.prices_as_of ?? 'N/A'}.</div>
          </footer>
        </>
      )}
    </div>
  );
}
