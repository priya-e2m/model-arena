import { useEffect, useMemo, useState } from 'react';
import type { ReactNode } from 'react';
import ReactMarkdown from 'react-markdown';
import remarkGfm from 'remark-gfm';
import rehypeHighlight from 'rehype-highlight';
import {
  Activity, AlertCircle, ArrowDownRight, ArrowRight, BarChart3, Check, ChevronDown,
  ChevronRight, CircleHelp, Clock3, Code2, Copy, DollarSign, FlaskConical,
  History as HistoryIcon, Info, LoaderCircle, LogOut, Moon, Play, RotateCcw,
  Scale, Settings2, Sun, Monitor, Trophy, User as UserIcon, X,
} from 'lucide-react';
import { AUTH_ENABLED } from './config/auth';
import { COST_SIMULATOR_ENABLED } from './config/costSimulator';
import { CostSimulatorPanel } from './pages/CostSimulatorPanel';
import { AuthProvider, useAuth } from './context/AuthContext';
import { ProtectedRoute } from './components/ProtectedRoute';
import { LoginPage } from './pages/LoginPage';
import { RegisterPage } from './pages/RegisterPage';
import { AccountPage } from './pages/AccountPage';
import { subscribeRateLimitInfo } from './lib/api';
import { RateLimitError, sanitizeNextPath } from './lib/rateLimit';
import type { RateLimitInfo } from './lib/rateLimit';
import { useRateLimitCountdown } from './hooks/useRateLimitCountdown';
import { useDelayedLoading } from './hooks/useDelayedLoading';
import { Skeleton, SkeletonRegion } from './components/Skeleton';
import {
  categories, describeChoice, getComparison, getLeaderboard,
  getPrompts, getRound, getRounds, postRound, postVote, retryResponse,
} from './mockApi';
import type {
  BlindAnswer, Category, Choice, Judge, ModelStats, PromptItem, RevealedAnswer, RoundRecord,
} from './mockApi';

function RetryTimer({ seconds = 30 }: { seconds?: number }) {
  const [remaining, setRemaining] = useState(seconds);
  useEffect(() => {
    setRemaining(seconds);
    const id = setInterval(() => {
      setRemaining((prev) => (prev > 0 ? prev - 1 : 0));
    }, 1000);
    return () => clearInterval(id);
  }, [seconds]);
  return (
    <span style={{ display: 'block', marginTop: 4, fontSize: 12, fontWeight: 500 }}>
      {remaining > 0 ? `You can re-run in ${remaining}s` : 'Ready to re-run'}
    </span>
  );
}

const guidelines: Record<Category, string[]> = {
  'Ad copy': ['Creative and memorable', 'Relevant to the audience and brief', 'A clear, natural CTA', 'Respect the requested character limit'],
  Summarization: ['Factually accurate', 'Complete on the important points', 'Concise and easy to scan'],
  'Data extraction': ['Correct requested fields', 'Valid, parseable JSON', 'No invented or inferred data'],
  Coding: ['Correct for the stated requirements', 'Readable and maintainable', 'Efficient for the use case'],
  Reasoning: ['Logically consistent', 'Uses only supported information', 'States a clear, correct final answer'],
};
const choiceLabel: Record<Choice, string> = { A: 'A is best', B: 'B is best', C: 'C is best', tie: 'Tie', none: 'None is good' };
const shortChoice: Record<Choice, string> = { A: 'Answer A', B: 'Answer B', C: 'Answer C', tie: 'Tie', none: 'None' };
const prettyDate = (date: string) => new Intl.DateTimeFormat('en', { month: 'short', day: 'numeric', year: 'numeric' }).format(new Date(date));
const duration = (ms: number) => ms ? `${(ms / 1000).toFixed(2)}s` : '—';
const currency = (amount: number) => `$${amount.toFixed(4)}`;

function Mark() {
  return <span className="brand-mark" aria-hidden="true"><i /><i /></span>;
}

function MarkdownAnswer({ text }: { text: string }) {
  return <div className="markdown-body"><ReactMarkdown remarkPlugins={[remarkGfm]} rehypePlugins={[rehypeHighlight]}>{text}</ReactMarkdown></div>;
}

function App() {
  return (
    <AuthProvider>
      <AppShell />
    </AuthProvider>
  );
}

function AppShell() {
  const { user, isLoading: authLoading, logout } = useAuth();
  const [route, setRoute] = useState(window.location.pathname);
  const [intendedPath, setIntendedPath] = useState('/');
  const [userMenuOpen, setUserMenuOpen] = useState(false);
  const [themePref, setThemePref] = useState<'light' | 'dark' | 'system'>(() => {
    const saved = localStorage.getItem('theme');
    return saved === 'light' || saved === 'dark' || saved === 'system' ? saved : 'system';
  });
  const [drawer, setDrawer] = useState<RoundRecord | null>(null);

  useEffect(() => {
    const pop = () => setRoute(window.location.pathname);
    window.addEventListener('popstate', pop);
    return () => window.removeEventListener('popstate', pop);
  }, []);
  useEffect(() => {
    localStorage.setItem('theme', themePref);
    const applyTheme = () => {
      const isDark =
        themePref === 'dark' ||
        (themePref === 'system' && window.matchMedia?.('(prefers-color-scheme: dark)').matches);
      document.documentElement.dataset.theme = isDark ? 'dark' : 'light';
    };
    applyTheme();
    if (themePref !== 'system' || !window.matchMedia) return;
    const mq = window.matchMedia('(prefers-color-scheme: dark)');
    mq.addEventListener('change', applyTheme);
    return () => mq.removeEventListener('change', applyTheme);
  }, [themePref]);

  const cycleTheme = () => {
    setThemePref((prev) => (prev === 'light' ? 'dark' : prev === 'dark' ? 'system' : 'light'));
  };

  const navigate = (path: string) => {
    window.history.pushState({}, '', path);
    setRoute(path);
    setUserMenuOpen(false);
    window.scrollTo({ top: 0, behavior: 'smooth' });
  };

  const handleRedirectToLogin = (fromPath: string) => {
    const safeFrom = sanitizeNextPath(fromPath, '/');
    setIntendedPath(safeFrom);
    navigate(`/login?next=${encodeURIComponent(safeFrom)}`);
  };

  const handleAuthSuccess = (nextPath?: string) => {
    const target = sanitizeNextPath(nextPath ?? intendedPath, '/');
    setIntendedPath('/');
    navigate(target === '/login' ? '/' : target);
  };

  const handleLogout = async () => {
    setUserMenuOpen(false);
    await logout();
    if (route.startsWith('/me')) {
      navigate('/');
    }
  };

  const openHistoryRound = (round: RoundRecord) => {
    setDrawer(round);
    if (round.answers.length === 0) {
      getRound(round.round_id)
        .then((full) => {
          setDrawer((curr) => (curr?.round_id === round.round_id ? full : curr));
        })
        .catch(() => {
          // Keep summary round if detail fetch fails
        });
    }
  };
  const isAuthRoute = AUTH_ENABLED && (route.startsWith('/login') || route.startsWith('/register') || route.startsWith('/me'));
  const routeName = isAuthRoute
    ? ''
    : route.startsWith('/leaderboard')
      ? 'Leaderboard'
      : route.startsWith('/history')
        ? 'History'
        : 'Arena';

  return <div className="app-shell">
    <header className="topbar">
      <button className="brand" onClick={() => navigate('/')} aria-label="Model Arena home"><Mark /><span>model arena</span><span className="internal-tag">INTERNAL</span></button>
      <nav className="topnav" aria-label="Main navigation">
        {[
          { name: 'Arena', path: '/', icon: <FlaskConical size={15} /> },
          { name: 'Leaderboard', path: '/leaderboard', icon: <BarChart3 size={15} /> },
          { name: 'History', path: '/history', icon: <HistoryIcon size={15} /> },
        ].map((item) => <button key={item.name} className={`nav-link ${routeName === item.name ? 'active' : ''}`} onClick={() => navigate(item.path)} aria-current={routeName === item.name ? 'page' : undefined}>{item.icon}<span>{item.name}</span></button>)}
      </nav>
      <div className="top-actions">
        <button
          className="icon-button"
          aria-label={`Theme: ${themePref}. Click to switch theme`}
          title={`Theme: ${themePref}`}
          onClick={cycleTheme}
        >
          {themePref === 'light' ? <Sun size={17} /> : themePref === 'dark' ? <Moon size={17} /> : <Monitor size={17} />}
        </button>
        {AUTH_ENABLED ? (
          authLoading ? null : user ? (
            <div className="user-menu-wrap">
              <button
                type="button"
                className="user-menu-trigger"
                aria-expanded={userMenuOpen}
                onClick={() => setUserMenuOpen((prev) => !prev)}
              >
                <span className="avatar" title={user.displayName}>{user.displayName.charAt(0).toUpperCase()}</span>
                <span className="user-display-name">{user.displayName}</span>
                <ChevronDown size={14} />
              </button>
              {userMenuOpen && (
                <div className="user-menu-dropdown" role="menu">
                  <button type="button" role="menuitem" onClick={() => navigate('/me')}>
                    <UserIcon size={15} />
                    <span>My Account</span>
                  </button>
                  <button type="button" role="menuitem" onClick={handleLogout}>
                    <LogOut size={15} />
                    <span>Logout</span>
                  </button>
                </div>
              )}
            </div>
          ) : (
            <div className="auth-nav-actions">
              <button type="button" className="nav-link" onClick={() => navigate('/login')}>Login</button>
              <button type="button" className="primary-button nav-register-btn" onClick={() => navigate('/register')}>Register</button>
            </div>
          )
        ) : (
          <div className="avatar" title="Agency workspace">A</div>
        )}
      </div>
    </header>
    <main className="main-content">
      {AUTH_ENABLED && route.startsWith('/login') && (
        <LoginPage onSuccess={handleAuthSuccess} onNavigate={navigate} />
      )}
      {AUTH_ENABLED && route.startsWith('/register') && (
        <RegisterPage onSuccess={handleAuthSuccess} onNavigate={navigate} />
      )}
      {AUTH_ENABLED && route.startsWith('/me') && (
        <ProtectedRoute currentPath={route} onRedirectToLogin={handleRedirectToLogin}>
          <AccountPage />
        </ProtectedRoute>
      )}
      {routeName === 'Arena' && (
        AUTH_ENABLED ? (
          authLoading ? (
            <SkeletonRegion label="Loading Model Arena" className="arena-gate-skeleton">
              <Skeleton width="35%" height={12} />
              <Skeleton width="72%" height={24} />
              <Skeleton width="100%" height={14} />
              <Skeleton width="60%" height={14} />
            </SkeletonRegion>
          ) : user ? (
            <Arena key="arena" onRunStarted={() => {}} />
          ) : (
            <ArenaLoginGate onNavigate={navigate} />
          )
        ) : (
          <Arena key="arena" onRunStarted={() => {}} />
        )
      )}
      {routeName === 'Leaderboard' && <Leaderboard onOpenRound={openHistoryRound} />}
      {routeName === 'History' && (
        AUTH_ENABLED ? (
          <ProtectedRoute currentPath={route} onRedirectToLogin={handleRedirectToLogin}>
            <History onOpenRound={openHistoryRound} />
          </ProtectedRoute>
        ) : (
          <History onOpenRound={openHistoryRound} />
        )
      )}
    </main>
    <footer className="footer"><span>MODEL ARENA <b>·</b> INTERNAL EVALUATION</span><span>Human votes are the ground truth.</span></footer>
    {drawer && <RoundDrawer round={drawer} onClose={() => setDrawer(null)} />}
  </div>;
}

function PageHeading({ eyebrow, title, description, right }: { eyebrow: string; title: string; description: string; right?: ReactNode }) {
  return <div className="page-heading"><div><div className="eyebrow">{eyebrow}</div><h1>{title}</h1><p>{description}</p></div>{right && <div className="heading-action">{right}</div>}</div>;
}

export function ArenaLoginGate({ onNavigate }: { onNavigate: (path: string) => void }) {
  return (
    <section className="arena-gate" aria-labelledby="arena-gate-heading">
      <div className="arena-gate-card">
        <div className="eyebrow">BLIND MODEL EVALUATION</div>
        <h1 id="arena-gate-heading">Sign in to use Model Arena</h1>
        <p>Votes are tied to your account so you can track your evaluations.</p>
        <div className="arena-gate-actions">
          <button
            type="button"
            className="primary-button"
            onClick={() => onNavigate('/login?next=/')}
          >
            Log in
          </button>
          <button
            type="button"
            className="secondary-button"
            onClick={() => onNavigate('/register?next=/')}
          >
            Create account
          </button>
        </div>
      </div>
    </section>
  );
}

const UNSENT_PROMPT_KEY = 'arena_unsent_prompt';

function Arena({ onRunStarted }: { onRunStarted: () => void }) {
  const [category, setCategory] = useState<Category>('Ad copy');
  const [prompt, setPrompt] = useState(() => {
    if (AUTH_ENABLED && typeof window !== 'undefined') {
      return window.sessionStorage.getItem(UNSENT_PROMPT_KEY) ?? '';
    }
    return '';
  });
  const [rateLimitInfo, setRateLimitInfo] = useState<RateLimitInfo | null>(null);
  const {
    isLimited: arenaRateLimited,
    formattedCountdown: arenaCountdown,
    announcement: arenaAnnouncement,
    startCountdown: startArenaCountdown,
  } = useRateLimitCountdown();

  useEffect(() => {
    if (!AUTH_ENABLED || typeof window === 'undefined') return;
    if (prompt) {
      window.sessionStorage.setItem(UNSENT_PROMPT_KEY, prompt);
    } else {
      window.sessionStorage.removeItem(UNSENT_PROMPT_KEY);
    }
  }, [prompt]);

  useEffect(() => {
    return subscribeRateLimitInfo((info) => {
      setRateLimitInfo(info);
    });
  }, []);
  const [promptItems, setPromptItems] = useState<PromptItem[]>([]);
  const [loadingPrompts, setLoadingPrompts] = useState(false);
  const [promptError, setPromptError] = useState('');
  const [promptRetry, setPromptRetry] = useState(0);
  const [promptMenu, setPromptMenu] = useState(false);
  const [running, setRunning] = useState(false);
  const [runError, setRunError] = useState('');
  const [roundId, setRoundId] = useState('');
  const [answers, setAnswers] = useState<BlindAnswer[]>([]);
  const [reveal, setReveal] = useState<RevealedAnswer[] | null>(null);
  const [judge, setJudge] = useState<Judge | null>(null);
  const [agreement, setAgreement] = useState<'same' | 'different' | 'unavailable' | null>(null);
  const [selectedChoice, setSelectedChoice] = useState<Choice | null>(null);
  const [voting, setVoting] = useState(false);
  const [voteError, setVoteError] = useState('');
  const [guidelinesOpen, setGuidelinesOpen] = useState(false);

  useEffect(() => {
    let alive = true;
    setLoadingPrompts(true);
    setPromptError('');
    getPrompts(category).then((items) => { if (alive) setPromptItems(items); }).catch(() => { if (alive) setPromptError('Could not load seeded prompts. Try again.'); }).finally(() => { if (alive) setLoadingPrompts(false); });
    return () => { alive = false; };
  }, [category, promptRetry]);

  const [retryingId, setRetryingId] = useState<string | null>(null);
  const completed = Boolean(reveal);
  const successful = answers.filter((answer) => answer.status === 'success');
  const canRun = prompt.trim().length > 0 && prompt.length <= 4000 && !running && !arenaRateLimited;
  const run = async () => {
    if (!canRun) return;
    onRunStarted();
    setRunning(true); setRunError(''); setAnswers([]); setReveal(null); setJudge(null); setSelectedChoice(null); setAgreement(null); setVoteError(''); setRoundId('');
    try {
      const result = await postRound({ category, prompt: prompt.trim() });
      if (AUTH_ENABLED && typeof window !== 'undefined') {
        window.sessionStorage.removeItem(UNSENT_PROMPT_KEY);
      }
      setRoundId(result.round_id);
      setAnswers(result.answers);
      if (!result.answers.some((answer) => answer.status === 'success')) {
        setRunError('All providers failed or were rate-limited. See each card below.');
      }
    } catch (err) {
      if (err instanceof RateLimitError) {
        startArenaCountdown(err.retryAfterSeconds);
      } else {
        setRunError('The comparison could not be completed. Please try again.');
      }
    }
    finally { setRunning(false); }
  };
  const confirmVote = async () => {
    if (!roundId || !selectedChoice || arenaRateLimited) return;
    setVoting(true); setVoteError('');
    try {
      const result = await postVote(roundId, selectedChoice);
      setReveal(result.reveal); setJudge(result.judge); setAgreement(result.agreement);
    } catch (error) {
      if (error instanceof RateLimitError) {
        startArenaCountdown(error.retryAfterSeconds);
      } else {
        setVoteError(error instanceof Error ? error.message : 'Vote could not be saved. Try again.');
      }
    }
    finally { setVoting(false); }
  };
  const startNewRound = () => { setAnswers([]); setRoundId(''); setReveal(null); setJudge(null); setAgreement(null); setSelectedChoice(null); setRunError(''); setVoteError(''); setPrompt(''); window.scrollTo({ top: 0, behavior: 'smooth' }); };
  const copy = async (text: string) => { try { await navigator.clipboard.writeText(text); } catch { /* Browser clipboard may be disabled in an embedded preview. */ } };

  return <>
    <PageHeading eyebrow="BLIND MODEL EVALUATION" title="Arena" description="Run a prompt against three models. Vote before identities are revealed." right={<span className="round-indicator"><span className="live-dot" /> {completed ? 'Round complete' : 'New round'}</span>} />
    <section className="panel setup-panel">
      <div className="section-top"><div><div className="section-kicker">01 <span>·</span> TASK TYPE</div><h2>Choose a category</h2></div><span className="step-note">Pick the lens for your evaluation</span></div>
      <div className="category-tabs" role="tablist" aria-label="Task category">{categories.map((item) => <button key={item} className={`category-tab ${category === item ? 'selected' : ''}`} role="tab" aria-selected={category === item} onClick={() => { setCategory(item); setAnswers([]); setReveal(null); setRoundId(''); setSelectedChoice(null); setRunError(''); }}>{item}</button>)}</div>
      <div className="prompt-header"><div className="section-kicker">02 <span>·</span> YOUR PROMPT</div><div className="prompt-tools"><div className="prompt-menu-wrap"><button className="prompt-menu-button" onClick={() => { setPromptMenu(!promptMenu); setPromptError(''); }} aria-expanded={promptMenu} disabled={loadingPrompts}><span>{loadingPrompts ? 'Loading prompts…' : 'Seeded prompts'}</span><ChevronDown size={14} /></button>{promptMenu && <div className="prompt-dropdown"><div className="menu-title">{category} prompts</div>{promptError ? <button className="prompt-item error-item" onClick={() => setPromptRetry((value) => value + 1)}>Retry loading prompts <RotateCcw size={13} /></button> : promptItems.length ? promptItems.map((item) => <button key={item.id} className="prompt-item" onClick={() => { setPrompt(item.prompt); setPromptMenu(false); }}>{item.title}<ArrowRight size={14} /></button>) : <div className="menu-empty">No prompts available.</div>}</div>}</div></div></div>
      <label className="sr-only" htmlFor="arena-prompt">Enter a prompt</label>
      <textarea id="arena-prompt" className="prompt-input" maxLength={4000} value={prompt} onChange={(event) => setPrompt(event.target.value)} placeholder="Write a prompt to compare across models…" rows={5} />
      <div className="prompt-footer"><span>{prompt.length.toLocaleString()} / 4,000 characters</span><button className="guidelines-toggle" aria-expanded={guidelinesOpen} onClick={() => setGuidelinesOpen(!guidelinesOpen)}><CircleHelp size={14} /> Evaluation guidelines <ChevronDown size={14} className={guidelinesOpen ? 'rotate' : ''} /></button></div>
      {guidelinesOpen && <div className="guidelines"><div className="guidelines-title">{category} evaluation</div>{guidelines[category].map((item) => <span key={item}><Check size={13} />{item}</span>)}</div>}
      {arenaRateLimited && (
        <div className="arena-rate-limit-banner" role="alert">
          <AlertCircle size={16} />
          <span>You&apos;re running comparisons too quickly. You can run again in {arenaCountdown}</span>
        </div>
      )}
      <div className="sr-only" role="status" aria-live="polite">
        {arenaAnnouncement}
      </div>
      <div className="run-row">
        <div className="run-hint"><Info size={14} /> Model identities stay hidden until after your vote.</div>
        <div className="run-actions">
          {rateLimitInfo && (
            <span className={`quota-indicator ${rateLimitInfo.remaining <= 2 ? 'quota-warn' : ''}`}>
              Runs left this minute: {rateLimitInfo.remaining}/{rateLimitInfo.limit}
            </span>
          )}
          <button className="primary-button" onClick={run} disabled={!canRun}>{running ? <><LoaderCircle size={15} className="spin" /> Running comparison</> : <><Play size={14} fill="currentColor" /> Run comparison</>}</button>
        </div>
      </div>
    </section>

    {running && !runError && !arenaRateLimited && (
      <ArenaSkeleton running={running} />
    )}

    {runError && !running && <div className="alert error-alert" role="alert"><AlertCircle size={17} /><div><strong>Comparison unavailable</strong><p>{runError}</p><RetryTimer seconds={30} /></div><button className="text-button" onClick={run}>Retry <RotateCcw size={13} /></button></div>}

    {answers.length > 0 && !running && <section className="results-block" aria-live="polite">
      <div className="results-heading"><div><div className="section-kicker">03 <span>·</span> RESPONSES</div><h2>{completed ? 'The reveal' : 'Compare the answers'}</h2></div><span className="blind-status">{completed ? <><Check size={13} /> Identities revealed</> : <><span className="lock-dot" /> Blind · {successful.length} responses</>}</span></div>
      <div className="answer-grid">{answers.map((answer) => {
        const data = reveal?.find((item) => item.label === answer.label);
        const isChosen = completed && selectedChoice === answer.label;
        return <article key={answer.anonymous_id} className={`answer-card ${isChosen ? 'chosen-card' : ''} ${answer.status !== 'success' ? 'failed-card' : ''}`}>
          <div className="answer-card-top"><span className="answer-label">Answer {answer.label}</span><div className="answer-card-badges">{isChosen && <span className="chosen-badge"><Check size={11} /> Your pick</span>}<span className={`status-pill ${answer.status === 'success' ? 'status-good' : 'status-fail'}`}>{answer.status === 'success' ? 'Complete' : answer.status === 'timeout' ? 'Timed out' : 'Unavailable'}</span></div></div>
          {answer.status === 'success' ? <><div className="answer-copy-row"><div className="answer-text"><MarkdownAnswer text={answer.text} /></div><button className="copy-button" onClick={() => copy(answer.text)} aria-label={`Copy answer ${answer.label}`} title="Copy answer"><Copy size={14} /></button></div>
            {completed && data && <div className="model-reveal"><div className="model-name-line"><div><div className="reveal-eyebrow">MODEL</div><strong>{data.model}</strong><span>{data.provider} · {data.model_id}</span></div><Code2 size={16} /></div><div className="meta-grid"><div><small>Latency</small><b>{duration(data.latency_ms)}</b></div><div><small>Tokens in / out</small><b>{data.input_tokens.toLocaleString()} / {data.output_tokens.toLocaleString()}</b></div><div><small>Actual cost</small><b>{currency(data.actual_cost)}</b></div><div><small>Est. paid cost</small><b>{currency(data.estimated_cost)}</b></div></div></div>}
          </> : <div className="timeout-message"><Clock3 size={18} /><div><strong>{answer.status === 'timeout' ? 'No response (timed out)' : 'Provider unavailable'}</strong><span>{answer.text || 'This provider did not return an answer. It cannot be selected.'}</span><RetryTimer seconds={30} />{roundId && !completed && <button type="button" className="text-button" style={{ marginTop: 6 }} disabled={retryingId === answer.anonymous_id} onClick={async () => { setRetryingId(answer.anonymous_id); try { const updated = await retryResponse(roundId, answer.anonymous_id); setAnswers((prev) => prev.map((a) => (a.anonymous_id === answer.anonymous_id ? updated : a))); if (updated.status === 'success') setRunError(''); } catch {} finally { setRetryingId(null); } }}>{retryingId === answer.anonymous_id ? 'Re-running...' : 'Re-run this model'} <RotateCcw size={12} /></button>}</div></div>}
        </article>;
      })}</div>

      {!completed && <div className="voting-area"><div className="vote-intro"><div><div className="section-kicker">04 <span>·</span> YOUR VOTE</div><h2>Which answer did it best?</h2></div><span className="step-note">Your vote is final after confirmation</span></div>
        <div className="vote-options" role="radiogroup" aria-label="Choose your vote">{(['A', 'B', 'C'] as Choice[]).map((choice) => { const disabled = voting || arenaRateLimited || !answers.some((answer) => answer.label === choice && answer.status === 'success'); return <button key={choice} className={`vote-button ${selectedChoice === choice ? 'vote-selected' : ''}`} role="radio" aria-checked={selectedChoice === choice} disabled={disabled} onClick={() => { setSelectedChoice(choice); setVoteError(''); }}><span className="vote-letter">{choice}</span>{choiceLabel[choice]}{selectedChoice === choice && <Check size={15} />}</button>; })}</div>
        <div className="secondary-votes"><button disabled={voting || arenaRateLimited} className={`secondary-vote ${selectedChoice === 'tie' ? 'vote-selected' : ''}`} role="radio" aria-checked={selectedChoice === 'tie'} onClick={() => { setSelectedChoice('tie'); setVoteError(''); }}><Scale size={15} /><span><b>Tie</b><small>Two or more are equally good</small></span><span title="Choose when multiple responses meet the brief equally well."><CircleHelp size={14} /></span></button><button disabled={voting || arenaRateLimited} className={`secondary-vote ${selectedChoice === 'none' ? 'vote-selected' : ''}`} role="radio" aria-checked={selectedChoice === 'none'} onClick={() => { setSelectedChoice('none'); setVoteError(''); }}><ArrowDownRight size={15} /><span><b>None is good</b><small>All answers are poor</small></span><span title="Choose when no response meets a useful quality bar."><CircleHelp size={14} /></span></button></div>
        {selectedChoice && <div className="confirm-vote"><div><span className="confirm-mark"><AlertCircle size={16} /></span><span><b>Confirm your vote: {choiceLabel[selectedChoice]}</b><small>This can’t be changed. Model identities will be revealed.</small></span></div><button className="primary-button" disabled={voting || arenaRateLimited} onClick={confirmVote}>{voting ? <><LoaderCircle size={14} className="spin" /> Confirming</> : 'Confirm vote'}</button></div>}
        {voteError && <div className="inline-error" role="alert">{voteError}</div>}
      </div>}

      {completed && <div className="judge-panel"><div className="judge-header"><div className="judge-title"><span className="judge-icon"><Scale size={17} /></span><div><div className="section-kicker">LLM-AS-A-JUDGE</div><h3>Judge verdict</h3></div></div><span className={`agreement-badge ${agreement === 'same' ? 'same' : agreement === 'different' ? 'different' : 'pending'}`}>{agreement === 'same' ? <><Check size={13} /> Judge agrees with you</> : agreement === 'different' ? <><AlertCircle size={13} /> Judge disagrees</> : 'Judge unavailable'}</span></div><div className="judge-body"><div className="judge-picks"><div><small>YOUR PICK</small><strong>{selectedChoice ? shortChoice[selectedChoice] : '—'}</strong></div><ArrowRight size={15} /><div><small>JUDGE PICK</small><strong>{judge ? shortChoice[judge.choice] : 'Unavailable'}</strong></div></div>{judge?.status === 'success' ? <p className="judge-reason">“{judge.reasoning}”</p> : <p className="judge-reason">The judge could not evaluate this round. Your vote is saved.</p>}<div className="judge-model"><span className="model-dot" /> {judge?.model ?? 'Judge unavailable'} <span>·</span> automated evaluation</div></div><button className="secondary-button new-round-button" onClick={startNewRound}>Start new round <ArrowRight size={14} /></button></div>}
    </section>}
    {!answers.length && !running && <div className="empty-hint"><div className="empty-icon"><FlaskConical size={20} /></div><p>Your comparison will appear here.</p><span>Enter a prompt or choose a seeded one to begin.</span></div>}
  </>;
}

type LeaderboardTab = 'human' | 'judge' | 'comparison' | 'cost';
function Leaderboard({ onOpenRound }: { onOpenRound: (round: RoundRecord) => void }) {
  const [tab, setTab] = useState<LeaderboardTab>('human');
  const [category, setCategory] = useState<Category | 'All'>('All');
  const [from, setFrom] = useState('');
  const [to, setTo] = useState('');
  const [stats, setStats] = useState<{ human: ModelStats[]; judge: ModelStats[]; count: number } | null>(null);
  const [comparison, setComparison] = useState<Awaited<ReturnType<typeof getComparison>> | null>(null);
  const [loading, setLoading] = useState(true);
  const showSkeleton = useDelayedLoading(loading);
  const [error, setError] = useState('');
  const [reload, setReload] = useState(0);
  const [roundFilter, setRoundFilter] = useState<'all' | 'same' | 'different'>('all');
  const [roundCategory, setRoundCategory] = useState<Category | 'All'>('All');
  useEffect(() => {
    let alive = true;
    setLoading(true); setError('');
    Promise.all([getLeaderboard({ category, from, to }), getComparison(category, from, to)]).then(([nextStats, nextComparison]) => { if (alive) { setStats(nextStats); setComparison(nextComparison); } }).catch(() => { if (alive) setError('Leaderboard data could not be loaded.'); }).finally(() => { if (alive) setLoading(false); });
    return () => { alive = false; };
  }, [category, from, to, reload]);
  const tableStats = tab === 'judge' ? stats?.judge : stats?.human;
  const rows = useMemo(() => (comparison?.rounds ?? []).filter((round) => (roundCategory === 'All' || round.category === roundCategory) && (roundFilter === 'all' || round.agreement === roundFilter)), [comparison, roundCategory, roundFilter]);

  return <>
    <PageHeading eyebrow="PERFORMANCE OVERVIEW" title="Leaderboard" description="See how human evaluations and the judge compare over time." right={<div className="sample-badge"><span className="live-dot" /> {stats?.count ?? '—'} rounds</div>} />
    <div className="filters-bar"><div className="filter-select"><Settings2 size={15} /><select aria-label="Filter by category" value={category} onChange={(e) => setCategory(e.target.value as Category | 'All')}><option>All</option>{categories.map((item) => <option key={item}>{item}</option>)}</select><ChevronDown size={13} /></div><div className="filter-date"><span>Date range</span><input type="date" aria-label="From date" value={from} onChange={(e) => setFrom(e.target.value)} /><span className="date-dash">—</span><input type="date" aria-label="To date" value={to} onChange={(e) => setTo(e.target.value)} /></div></div>
    <div className="leaderboard-tabs" role="tablist" aria-label="Leaderboard view">{[
      { id: 'human', label: 'Human votes', icon: <Trophy size={14} /> },
      { id: 'judge', label: 'LLM judge', icon: <Scale size={14} /> },
      { id: 'comparison', label: 'Human vs Judge', icon: <Activity size={14} /> },
      ...(COST_SIMULATOR_ENABLED ? [{ id: 'cost', label: 'Cost', icon: <DollarSign size={14} /> }] : []),
    ].map((item) => <button key={item.id} role="tab" aria-selected={tab === item.id} className={tab === item.id ? 'active' : ''} onClick={() => setTab(item.id as LeaderboardTab)}>{item.icon}{item.label}</button>)}</div>
    {tab === 'cost' && COST_SIMULATOR_ENABLED ? <CostSimulatorPanel /> : <>
    {loading && <div className="loading-state"><LoaderCircle className="spin" size={20} /> Loading leaderboard…</div>}
    {error && !loading && <div className="alert error-alert"><AlertCircle size={17} /><p>{error}</p><button className="text-button" onClick={() => setReload((value) => value + 1)}>Retry</button></div>}
    {showSkeleton && !error && <LeaderboardSkeleton tab={tab} />}
    {!loading && !error && tab !== 'comparison' && <div className="panel leaderboard-panel"><div className="table-heading"><div><div className="section-kicker">{tab === 'human' ? 'HUMAN VOTES' : 'AUTOMATED JUDGE'}</div><h2>Model performance</h2></div><span className="table-count">{stats?.count ?? 0} evaluated rounds</span></div>{(tableStats?.length ?? 0) === 0 ? <div className="empty-table">No evaluations match these filters.</div> : <div className="table-scroll"><table><thead><tr><th>RANK</th><th>MODEL</th><th>WIN RATE <span className="th-sub">· EVALUATIONS</span></th><th>AVG. LATENCY</th><th>AVG. COST</th><th>SUCCESS</th></tr></thead><tbody>{tableStats?.map((row) => <tr key={row.model}><td><span className={`rank ${row.rank === 1 ? 'rank-first' : ''}`}>{String(row.rank).padStart(2, '0')}</span></td><td><div className="model-cell"><span className={`model-dot dot-${row.rank}`} /><span><b>{row.model}</b><small>{row.model.includes('Gemini') ? 'Google' : row.model.includes('GPT') ? 'OpenAI' : 'Alibaba'}</small></span></div></td><td><div className="win-cell"><div className="mini-bar"><span style={{ width: `${row.win_rate}%` }} /></div><b>{row.win_rate}%</b><small>({row.evaluations})</small>{row.evaluations < 10 && <span className="sample-warning" title="Low sample size: fewer than 10 evaluations"><Info size={13} /></span>}</div></td><td>{duration(row.avg_latency)}</td><td>${row.avg_cost.toFixed(4)}</td><td><span className="success-rate"><i />{row.success_rate}%</span></td></tr>)}</tbody></table></div>}<div className="chart-foot"><span>WIN RATE DISTRIBUTION</span>{(tableStats ?? []).map((row) => <div className="chart-row" key={row.model}><span>{row.model}</span><div className="horizontal-track"><span style={{ width: `${row.win_rate}%` }} /></div><b>{row.win_rate}%</b></div>)}</div></div>}
    {!loading && !error && tab === 'comparison' && comparison && <div className="comparison-view">
      <div className="kpi-grid"><Kpi label="Overall agreement" value={`${comparison.agreement_rate}%`} detail="Human and judge chose the same outcome" icon={<Check size={16} />} accent="purple" /><Kpi label="Rounds compared" value={String(comparison.rounds_compared)} detail="Rounds with a completed judge verdict" icon={<BarChart3 size={16} />} /><Kpi label="Disagreements" value={String(comparison.disagreement_count)} detail="Different answer or outcome selected" icon={<ArrowDownRight size={16} />} accent="amber" /><Kpi label="Human Tie / None" value={String(comparison.human_non_winner_count)} detail="Non-model outcomes count as picks" icon={<Scale size={16} />} /></div>
      <div className="chart-grid"><section className="panel chart-panel"><div className="panel-title"><div><div className="section-kicker">MODEL WIN RATE</div><h2>Human vs judge</h2></div><div className="legend"><span><i className="legend-human" />Human</span><span><i className="legend-judge" />Judge</span></div></div><div className="group-chart">{comparison.per_model.map((item) => <div className="group-column" key={item.model}><div className="bar-pair"><div className="bar-wrap"><b>{item.human_win_rate}%</b><span className="bar-human" style={{ height: `${Math.max(item.human_win_rate, 2)}%` }} /></div><div className="bar-wrap"><b>{item.judge_win_rate}%</b><span className="bar-judge" style={{ height: `${Math.max(item.judge_win_rate, 2)}%` }} /></div></div><div className="group-label">{item.model}</div></div>)}</div><div className="axis-label"><span>0%</span><span>25%</span><span>50%</span><span>75%</span><span>100%</span></div></section>
        <section className="panel chart-panel category-agreement"><div className="panel-title"><div><div className="section-kicker">AGREEMENT BY TASK</div><h2>Where do they align?</h2></div></div>{comparison.per_category.map((item) => <div className="agreement-row" key={item.category}><div className="agreement-label"><span>{item.category}</span><small>{item.count} rounds</small></div><div className="agreement-track"><span style={{ width: `${item.agreement_rate}%` }} /></div><b>{item.agreement_rate}%</b></div>)}</section></div>
      <section className="panel rounds-panel"><div className="table-heading"><div><div className="section-kicker">ROUND-LEVEL AGREEMENT</div><h2>Comparison history</h2></div><div className="round-filters"><select aria-label="Filter rounds by outcome" value={roundFilter} onChange={(e) => setRoundFilter(e.target.value as typeof roundFilter)}><option value="all">All outcomes</option><option value="same">Same</option><option value="different">Different</option></select><select aria-label="Filter rounds by category" value={roundCategory} onChange={(e) => setRoundCategory(e.target.value as Category | 'All')}><option>All</option>{categories.map((item) => <option key={item}>{item}</option>)}</select></div></div><RoundTable rounds={rows} onOpen={onOpenRound} /></section>
      <div className="ground-truth-note"><Info size={15} /><span><b>Human votes are the ground truth.</b> The judge is an automated check, not a replacement.</span></div>
    </div>}
    </>}
  </>;
}

function Kpi({ label, value, detail, icon, accent = '' }: { label: string; value: string; detail: string; icon: ReactNode; accent?: string }) {
  return <div className="panel kpi-card"><span className={`kpi-icon ${accent}`}>{icon}</span><span className="kpi-label">{label}</span><strong>{value}</strong><small>{detail}</small></div>;
}

function RoundTable({ rounds, onOpen }: { rounds: (RoundRecord & { human_model?: string | null; judge_model?: string | null })[]; onOpen: (round: RoundRecord) => void }) {
  if (!rounds.length) return <div className="empty-table">No rounds match these filters.</div>;
  return <div className="table-scroll"><table className="rounds-table"><thead><tr><th>DATE</th><th>CATEGORY</th><th>PROMPT</th><th>HUMAN PICK</th><th>JUDGE PICK</th><th>AGREEMENT</th><th /></tr></thead><tbody>{rounds.map((round) => <tr key={round.round_id} onClick={() => onOpen(round)} tabIndex={0} onKeyDown={(e) => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); onOpen(round); } }}><td>{prettyDate(round.date)}</td><td><span className="category-chip">{round.category}</span></td><td className="prompt-snippet">{round.prompt.replace(/\s+/g, ' ').slice(0, 68)}{round.prompt.length > 68 ? '…' : ''}</td><td><PickCell choice={round.human_choice} model={round.human_model ?? undefined} /></td><td><PickCell choice={round.judge?.choice ?? null} model={round.judge_model ?? undefined} /></td><td><span className={`agreement-pill ${round.agreement === 'same' ? 'same' : 'different'}`}>{round.agreement === 'same' ? 'Same' : 'Different'}</span></td><td><ChevronRight size={15} className="row-chevron" /></td></tr>)}</tbody></table></div>;
}
function PickCell({ choice, model }: { choice: Choice | null; model?: string }) {
  const outcome = choice === 'tie' ? 'Tie' : choice === 'none' ? 'None' : choice ? `Answer ${choice}` : '—';
  return <span className="pick-cell"><b>{outcome}</b><small>{model ?? (choice === 'tie' || choice === 'none' ? 'Shared outcome' : '—')}</small></span>;
}

function History({ onOpenRound }: { onOpenRound: (round: RoundRecord) => void }) {
  const [rounds, setRounds] = useState<RoundRecord[]>([]);
  const [loading, setLoading] = useState(true);
  const showSkeleton = useDelayedLoading(loading);
  const [error, setError] = useState('');
  const [category, setCategory] = useState<Category | 'All'>('All');
  useEffect(() => { let alive = true; getRounds().then((items) => { if (alive) setRounds(items); }).catch(() => { if (alive) setError('Could not load round history.'); }).finally(() => { if (alive) setLoading(false); }); return () => { alive = false; }; }, []);
  const filtered = rounds.filter((round) => category === 'All' || round.category === category);
  const enriched = filtered.map((round) => ({ ...round, human_model: round.human_choice ? round.answers.find((a) => a.label === round.human_choice)?.model ?? null : null, judge_model: round.judge?.choice ? round.answers.find((a) => a.label === round.judge?.choice)?.model ?? null : null }));
  return <>
    <PageHeading eyebrow="PAST EVALUATIONS" title="History" description="Review previous rounds, outcomes, and judge alignment." right={<div className="sample-badge"><HistoryIcon size={14} /> {rounds.length} rounds</div>} />
    <div className="history-filters"><div><div className="section-kicker">ROUND ARCHIVE</div><h2>All evaluations</h2></div><div className="filter-select"><Settings2 size={15} /><select aria-label="Filter history by category" value={category} onChange={(e) => setCategory(e.target.value as Category | 'All')}><option>All</option>{categories.map((item) => <option key={item}>{item}</option>)}</select><ChevronDown size={13} /></div></div>
    {error && !loading && <div className="alert error-alert"><AlertCircle size={16} />{error}<button className="text-button" onClick={() => { setLoading(true); setError(''); getRounds().then(setRounds).catch(() => setError('Could not load round history.')).finally(() => setLoading(false)); }}>Retry</button></div>}
    {showSkeleton && !error && <HistorySkeleton />}
    {!loading && !error && <section className="panel history-panel"><RoundTable rounds={enriched} onOpen={onOpenRound} /></section>}
  </>;
}

function RoundDrawer({ round, onClose }: { round: RoundRecord; onClose: () => void }) {
  useEffect(() => { const key = (event: KeyboardEvent) => { if (event.key === 'Escape') onClose(); }; window.addEventListener('keydown', key); return () => window.removeEventListener('keydown', key); }, [onClose]);
  const humanName = round.human_choice && ['A', 'B', 'C'].includes(round.human_choice) ? round.answers.find((answer) => answer.label === round.human_choice)?.model : undefined;
  const judgeName = round.judge?.choice && ['A', 'B', 'C'].includes(round.judge.choice) ? round.answers.find((answer) => answer.label === round.judge?.choice)?.model : undefined;
  return <div className="drawer-overlay" onMouseDown={(event) => { if (event.target === event.currentTarget) onClose(); }}><aside className="round-drawer" role="dialog" aria-modal="true" aria-label="Round details"><div className="drawer-head"><div><div className="section-kicker">ROUND DETAILS</div><h2>Evaluation</h2></div><button className="icon-button" onClick={onClose} aria-label="Close details"><X size={18} /></button></div><div className="drawer-meta"><span className="category-chip">{round.category}</span><span>{prettyDate(round.date)}</span><span className={`agreement-pill ${round.agreement === 'same' ? 'same' : 'different'}`}>{round.agreement === 'same' ? 'Same' : 'Different'}</span></div><div className="drawer-prompt"><small>PROMPT</small><p>{round.prompt}</p></div><div className="drawer-picks"><div><small>HUMAN PICK</small><b>{round.human_choice ? describeChoice(round.human_choice, round) : 'Not voted'}</b>{humanName && <span>{humanName}</span>}</div><div><small>JUDGE PICK</small><b>{round.judge?.choice ? describeChoice(round.judge.choice, round) : 'Unavailable'}</b>{judgeName && <span>{judgeName}</span>}</div></div><div className="drawer-answer-title"><div className="section-kicker">ALL RESPONSES</div><span>Identities revealed</span></div><div className="drawer-answers">{round.answers.map((answer) => <article className="drawer-answer" key={answer.label}><div className="drawer-answer-head"><b>Answer {answer.label}</b><span className={answer.status === 'success' ? 'answer-state-ok' : 'answer-state-fail'}>{answer.status === 'success' ? answer.model : 'Timed out'}</span></div>{answer.status === 'success' ? <div className="drawer-answer-text"><MarkdownAnswer text={answer.text} /></div> : <p className="drawer-fail">No response (timed out)</p>}</article>)}</div><div className="drawer-reason"><small>JUDGE REASONING</small><p>{round.judge?.reasoning ?? 'Judge unavailable for this round.'}</p><span>{round.judge?.model ?? 'Judge unavailable'}</span></div></aside></div>;
}

function ArenaSkeleton({ running }: { running: boolean }) {
  const showSkeleton = useDelayedLoading(running);
  const [elapsed, setElapsed] = useState(0);

  useEffect(() => {
    if (!running) {
      setElapsed(0);
      return;
    }
    setElapsed(0);
    const id = window.setInterval(() => {
      setElapsed((prev) => prev + 1);
    }, 1000);
    return () => window.clearInterval(id);
  }, [running]);

  if (!showSkeleton) return null;

  return (
    <section className="results-block" aria-live="polite">
      <div className="results-heading">
        <div>
          <div className="section-kicker">03 <span>·</span> RESPONSES</div>
          <h2>Comparing three models</h2>
        </div>
        <span className="progress-label">
          <LoaderCircle size={14} className="spin" /> Asking 3 models... · {elapsed}s
        </span>
      </div>
      <SkeletonRegion label="Asking 3 models..." className="answer-grid">
        {['A', 'B', 'C'].map((label) => (
          <div className="answer-card skeleton-card" key={label}>
            <div className="answer-card-top">
              <span className="answer-label">Answer {label}</span>
              <Skeleton width={68} height={18} radius={999} />
            </div>
            <Skeleton width="100%" height={10} />
            <Skeleton width="92%" height={10} />
            <Skeleton width="68%" height={10} />
            <Skeleton width="96%" height={10} />
            <Skeleton width="42%" height={10} />
          </div>
        ))}
      </SkeletonRegion>
    </section>
  );
}

function LeaderboardSkeleton({ tab }: { tab: LeaderboardTab }) {
  if (tab === 'comparison') {
    return (
      <SkeletonRegion label="Loading leaderboard comparison" className="comparison-view">
        <div className="kpi-grid">
          {[0, 1, 2, 3].map((i) => (
            <div className="panel kpi-card" key={i}>
              <Skeleton width={28} height={28} radius={7} />
              <Skeleton width="55%" height={11} style={{ marginTop: 10 }} />
              <Skeleton width="40%" height={26} style={{ marginTop: 8 }} />
              <Skeleton width="80%" height={11} style={{ marginTop: 8 }} />
            </div>
          ))}
        </div>
        <div className="chart-grid">
          <section className="panel chart-panel">
            <div className="panel-title">
              <div>
                <Skeleton width={110} height={10} />
                <Skeleton width={160} height={20} style={{ marginTop: 6 }} />
              </div>
            </div>
            <div className="skeleton-chart-bars">
              {[0, 1, 2].map((i) => (
                <div className="skeleton-bar-pair" key={i}>
                  <Skeleton width={24} height="70%" radius={4} />
                  <Skeleton width={24} height="55%" radius={4} />
                </div>
              ))}
            </div>
          </section>
          <section className="panel chart-panel category-agreement">
            <div className="panel-title">
              <div>
                <Skeleton width={120} height={10} />
                <Skeleton width={180} height={20} style={{ marginTop: 6 }} />
              </div>
            </div>
            <div className="skeleton-stack">
              {[0, 1, 2, 3].map((i) => (
                <div className="agreement-row" key={i}>
                  <Skeleton width={90} height={12} />
                  <Skeleton width="100%" height={10} radius={999} />
                  <Skeleton width={36} height={12} />
                </div>
              ))}
            </div>
          </section>
        </div>
        <section className="panel rounds-panel">
          <div className="table-heading">
            <div>
              <Skeleton width={130} height={10} />
              <Skeleton width={180} height={20} style={{ marginTop: 6 }} />
            </div>
          </div>
          <div className="skeleton-stack">
            {[0, 1, 2, 3].map((i) => (
              <Skeleton key={i} width="100%" height={36} />
            ))}
          </div>
        </section>
      </SkeletonRegion>
    );
  }

  return (
    <SkeletonRegion label="Loading leaderboard" className="panel leaderboard-panel">
      <div className="table-heading">
        <div>
          <Skeleton width={100} height={10} />
          <Skeleton width={170} height={20} style={{ marginTop: 6 }} />
        </div>
        <Skeleton width={110} height={14} />
      </div>
      <div className="skeleton-stack">
        {[0, 1, 2].map((i) => (
          <div className="skeleton-row-inline" key={i}>
            <Skeleton width={32} height={20} />
            <Skeleton width="28%" height={16} />
            <Skeleton width="24%" height={12} />
            <Skeleton width="14%" height={12} />
            <Skeleton width="14%" height={12} />
            <Skeleton width="10%" height={12} />
          </div>
        ))}
      </div>
      <div className="chart-foot">
        <Skeleton width={150} height={10} style={{ marginBottom: 10 }} />
        {[0, 1, 2].map((i) => (
          <div className="chart-row" key={i}>
            <Skeleton width={110} height={12} />
            <Skeleton width="100%" height={10} radius={999} />
            <Skeleton width={38} height={12} />
          </div>
        ))}
      </div>
    </SkeletonRegion>
  );
}

function HistorySkeleton() {
  return (
    <SkeletonRegion label="Loading round history" className="panel history-panel">
      <div className="skeleton-stack">
        {[0, 1, 2, 3, 4].map((i) => (
          <div className="skeleton-row-inline" key={i}>
            <Skeleton width={80} height={14} />
            <Skeleton width={76} height={20} radius={999} />
            <Skeleton width="38%" height={14} />
            <Skeleton width={88} height={14} />
            <Skeleton width={88} height={14} />
            <Skeleton width={70} height={20} radius={999} />
          </div>
        ))}
      </div>
    </SkeletonRegion>
  );
}

export default App;
