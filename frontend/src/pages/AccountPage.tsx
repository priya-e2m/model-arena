import { useEffect, useState } from 'react';
import type { FormEvent } from 'react';
import {
  AlertCircle,
  Check,
  ChevronRight,
  X,
} from 'lucide-react';
import { useAuth } from '../context/AuthContext';
import { apiFetch, parseErrorMessage } from '../lib/api';
import type { UserRound, UserStats } from '../lib/api';
import { useDelayedLoading } from '../hooks/useDelayedLoading';
import { Skeleton, SkeletonRegion } from '../components/Skeleton';

const formatDate = (date: string | null) => {
  if (!date) return '—';
  return new Intl.DateTimeFormat('en', {
    month: 'short',
    day: 'numeric',
    year: 'numeric',
  }).format(new Date(date));
};

export function AccountPage() {
  const { user, updateProfile } = useAuth();

  // Profile edit state
  const [displayName, setDisplayName] = useState(user?.displayName ?? '');
  const [profileSaving, setProfileSaving] = useState(false);
  const [profileError, setProfileError] = useState('');
  const [profileSaved, setProfileSaved] = useState(false);

  // Change password state
  const [currentPassword, setCurrentPassword] = useState('');
  const [newPassword, setNewPassword] = useState('');
  const [confirmPassword, setConfirmPassword] = useState('');
  const [passwordSaving, setPasswordSaving] = useState(false);
  const [passwordError, setPasswordError] = useState('');
  const [passwordSaved, setPasswordSaved] = useState(false);

  // Stats & rounds state
  const [stats, setStats] = useState<UserStats | null>(null);
  const [statsLoading, setStatsLoading] = useState(true);
  const showStatsSkeleton = useDelayedLoading(statsLoading);
  const [statsError, setStatsError] = useState('');

  const [rounds, setRounds] = useState<UserRound[]>([]);
  const [roundsLoading, setRoundsLoading] = useState(true);
  const showRoundsSkeleton = useDelayedLoading(roundsLoading);
  const [roundsError, setRoundsError] = useState('');
  const [selectedRound, setSelectedRound] = useState<UserRound | null>(null);

  useEffect(() => {
    setDisplayName(user?.displayName ?? '');
  }, [user?.displayName]);

  useEffect(() => {
    let active = true;

    (async () => {
      setStatsLoading(true);
      setStatsError('');
      try {
        const res = await apiFetch('/api/me/stats');
        if (!res.ok) {
          throw new Error(await parseErrorMessage(res, 'Failed to load stats.'));
        }
        const data = (await res.json()) as UserStats;
        if (active) setStats(data);
      } catch (err) {
        if (active) setStatsError(err instanceof Error ? err.message : 'Failed to load stats.');
      } finally {
        if (active) setStatsLoading(false);
      }
    })();

    (async () => {
      setRoundsLoading(true);
      setRoundsError('');
      try {
        const res = await apiFetch('/api/me/rounds');
        if (!res.ok) {
          throw new Error(await parseErrorMessage(res, 'Failed to load past rounds.'));
        }
        const data = (await res.json()) as { rounds?: UserRound[] } | UserRound[];
        const list = Array.isArray(data) ? data : data.rounds ?? [];
        if (active) setRounds(list);
      } catch (err) {
        if (active) {
          setRoundsError(err instanceof Error ? err.message : 'Failed to load past rounds.');
        }
      } finally {
        if (active) setRoundsLoading(false);
      }
    })();

    return () => {
      active = false;
    };
  }, []);

  const handleProfileSubmit = async (e: FormEvent) => {
    e.preventDefault();
    setProfileError('');
    setProfileSaved(false);
    const trimmed = displayName.trim();
    if (trimmed.length < 2) {
      setProfileError('Display name must be at least 2 characters.');
      return;
    }
    setProfileSaving(true);
    try {
      await updateProfile(trimmed);
      setProfileSaved(true);
    } catch (err) {
      setProfileError(err instanceof Error ? err.message : 'Failed to update profile.');
    } finally {
      setProfileSaving(false);
    }
  };

  const handlePasswordSubmit = async (e: FormEvent) => {
    e.preventDefault();
    setPasswordError('');
    setPasswordSaved(false);

    if (!currentPassword) {
      setPasswordError('Current password is required.');
      return;
    }
    if (newPassword.length < 10) {
      setPasswordError('New password must be at least 10 characters.');
      return;
    }
    if (newPassword !== confirmPassword) {
      setPasswordError('New passwords do not match.');
      return;
    }

    setPasswordSaving(true);
    try {
      const res = await apiFetch('/api/me/password', {
        method: 'POST',
        body: JSON.stringify({ currentPassword, newPassword }),
      });
      if (!res.ok) {
        throw new Error(await parseErrorMessage(res, 'Failed to change password.'));
      }
      setCurrentPassword('');
      setNewPassword('');
      setConfirmPassword('');
      setPasswordSaved(true);
    } catch (err) {
      setPasswordError(err instanceof Error ? err.message : 'Failed to change password.');
    } finally {
      setPasswordSaving(false);
    }
  };

  return (
    <section className="account-page">
      <div className="page-heading">
        <div>
          <div className="eyebrow">MY ACCOUNT</div>
          <h1>{user?.displayName || 'Account'}</h1>
          <p>Manage your profile, security settings, and personal evaluation history.</p>
        </div>
      </div>

      {/* Personal Stats Cards */}
      <div className="account-section">
        <h2 className="section-title">Personal stats</h2>
        {statsError ? (
          <div className="auth-alert" role="alert">
            <AlertCircle size={16} />
            <span>{statsError}</span>
          </div>
        ) : showStatsSkeleton ? (
          <SkeletonRegion label="Loading personal stats" className="stats-grid">
            {[0, 1, 2, 3].map((i) => (
              <div className="stat-card" key={i}>
                <Skeleton width="55%" height={11} />
                <Skeleton width="40%" height={26} style={{ marginTop: 8 }} />
              </div>
            ))}
          </SkeletonRegion>
        ) : statsLoading ? null : (
          <>
            <div className="stats-grid">
              <div className="stat-card">
                <span className="stat-label">Rounds played</span>
                <strong className="stat-value">{stats?.rounds_played ?? 0}</strong>
              </div>
              <div className="stat-card">
                <span className="stat-label">Votes cast</span>
                <strong className="stat-value">{stats?.votes_cast ?? 0}</strong>
              </div>
              <div className="stat-card">
                <span className="stat-label">Judge agreement</span>
                <strong className="stat-value">
                  {stats?.average_judge_agreement != null
                    ? `${Math.round(stats.average_judge_agreement * 100)}%`
                    : '—'}
                </strong>
              </div>
              <div className="stat-card">
                <span className="stat-label">Ties / None</span>
                <strong className="stat-value">
                  {`${stats?.tie_count ?? 0} / ${stats?.none_count ?? 0}`}
                </strong>
              </div>
            </div>
            {stats?.preferred_model_per_category &&
              Object.keys(stats.preferred_model_per_category).length > 0 && (
                <div className="account-card" style={{ marginTop: '1rem' }}>
                  <span className="detail-label">Preferred model by category</span>
                  <div className="detail-meta-grid" style={{ marginTop: '0.5rem' }}>
                    {Object.entries(stats.preferred_model_per_category).map(([cat, model]) => (
                      <div key={cat}>
                        <span className="detail-label">{cat}</span>
                        <strong>{model}</strong>
                      </div>
                    ))}
                  </div>
                </div>
              )}
          </>
        )}
      </div>

      {/* Profile & Password */}
      <div className="account-grid">
        <div className="account-card">
          <h2 className="section-title">Profile</h2>
          {profileError && (
            <div className="auth-alert" role="alert">
              <AlertCircle size={16} />
              <span>{profileError}</span>
            </div>
          )}
          {profileSaved && (
            <div className="auth-success" role="status">
              <Check size={16} />
              <span>Profile updated.</span>
            </div>
          )}
          <form className="auth-form" onSubmit={handleProfileSubmit} noValidate>
            <div className="form-field">
              <label htmlFor="account-email">Email</label>
              <input
                id="account-email"
                type="email"
                value={user?.email ?? ''}
                disabled
                readOnly
              />
            </div>
            <div className="form-field">
              <label htmlFor="account-display-name">Display name</label>
              <input
                id="account-display-name"
                type="text"
                value={displayName}
                onChange={(e) => setDisplayName(e.target.value)}
                disabled={profileSaving}
              />
            </div>
            <button type="submit" className="primary-button" disabled={profileSaving}>
              {profileSaving ? 'Saving...' : 'Save profile'}
            </button>
          </form>
        </div>

        <div className="account-card">
          <h2 className="section-title">Change password</h2>
          {passwordError && (
            <div className="auth-alert" role="alert">
              <AlertCircle size={16} />
              <span>{passwordError}</span>
            </div>
          )}
          {passwordSaved && (
            <div className="auth-success" role="status">
              <Check size={16} />
              <span>Password updated.</span>
            </div>
          )}
          <form className="auth-form" onSubmit={handlePasswordSubmit} noValidate>
            <div className="form-field">
              <label htmlFor="current-password">Current password</label>
              <input
                id="current-password"
                type="password"
                autoComplete="current-password"
                value={currentPassword}
                onChange={(e) => setCurrentPassword(e.target.value)}
                disabled={passwordSaving}
              />
            </div>
            <div className="form-field">
              <label htmlFor="new-password">New password</label>
              <input
                id="new-password"
                type="password"
                autoComplete="new-password"
                value={newPassword}
                onChange={(e) => setNewPassword(e.target.value)}
                placeholder="Minimum 10 characters"
                disabled={passwordSaving}
              />
            </div>
            <div className="form-field">
              <label htmlFor="confirm-password">Confirm new password</label>
              <input
                id="confirm-password"
                type="password"
                autoComplete="new-password"
                value={confirmPassword}
                onChange={(e) => setConfirmPassword(e.target.value)}
                disabled={passwordSaving}
              />
            </div>
            <button type="submit" className="primary-button" disabled={passwordSaving}>
              {passwordSaving ? 'Updating...' : 'Update password'}
            </button>
          </form>
        </div>
      </div>

      {/* Past Rounds */}
      <div className="account-section">
        <h2 className="section-title">Past rounds</h2>
        {roundsError ? (
          <div className="auth-alert" role="alert">
            <AlertCircle size={16} />
            <span>{roundsError}</span>
          </div>
        ) : showRoundsSkeleton ? (
          <SkeletonRegion label="Loading past rounds" className="rounds-list">
            {[0, 1, 2].map((i) => (
              <div className="round-item" key={i}>
                <div className="round-item-header">
                  <Skeleton width={80} height={20} radius={999} />
                  <Skeleton width={90} height={12} />
                </div>
                <Skeleton width="88%" height={14} style={{ marginTop: 10 }} />
                <Skeleton width="52%" height={12} style={{ marginTop: 8 }} />
              </div>
            ))}
          </SkeletonRegion>
        ) : roundsLoading ? null : rounds.length === 0 ? (
          <div className="account-empty">No evaluation rounds recorded yet.</div>
        ) : (
          <div className="rounds-list">
            {rounds.map((round) => (
              <button
                key={round.round_id}
                type="button"
                className="round-row"
                onClick={() => setSelectedRound(round)}
              >
                <div className="round-row-main">
                  <span className="round-category">{round.category}</span>
                  <span className="round-prompt">{round.prompt_text}</span>
                </div>
                <div className="round-row-meta">
                  <span>Pick: {round.my_choice ?? '—'}</span>
                  <span>Model: {round.my_winning_model ?? '—'}</span>
                  <span>{formatDate(round.created_at)}</span>
                  <ChevronRight size={16} />
                </div>
              </button>
            ))}
          </div>
        )}
      </div>

      {/* Round Details Drawer */}
      {selectedRound && (
        <div className="drawer-backdrop" onClick={() => setSelectedRound(null)}>
          <div
            className="drawer-panel"
            role="dialog"
            aria-modal="true"
            aria-label="Round details"
            onClick={(e) => e.stopPropagation()}
          >
            <div className="drawer-header">
              <div>
                <div className="eyebrow">{selectedRound.category}</div>
                <h3>Round details</h3>
              </div>
              <button
                type="button"
                className="icon-button"
                aria-label="Close details"
                onClick={() => setSelectedRound(null)}
              >
                <X size={18} />
              </button>
            </div>
            <div className="drawer-body">
              <div className="detail-block">
                <span className="detail-label">Prompt</span>
                <p>{selectedRound.prompt_text}</p>
              </div>
              <div className="detail-meta-grid">
                <div>
                  <span className="detail-label">Status</span>
                  <strong>{selectedRound.status}</strong>
                </div>
                <div>
                  <span className="detail-label">Your pick</span>
                  <strong>{selectedRound.my_choice ?? '—'}</strong>
                </div>
                <div>
                  <span className="detail-label">Winning model</span>
                  <strong>{selectedRound.my_winning_model ?? '—'}</strong>
                </div>
                <div>
                  <span className="detail-label">Judge choice</span>
                  <strong>{selectedRound.judge_choice ?? '—'}</strong>
                </div>
                <div>
                  <span className="detail-label">Agreement</span>
                  <strong>{selectedRound.agreement ?? '—'}</strong>
                </div>
                <div>
                  <span className="detail-label">Date</span>
                  <strong>{formatDate(selectedRound.created_at)}</strong>
                </div>
              </div>
            </div>
          </div>
        </div>
      )}
    </section>
  );
}
