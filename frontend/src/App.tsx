import { NavLink, Route, Routes } from 'react-router-dom'
import ArenaPage from './pages/ArenaPage'
import LeaderboardPage from './pages/LeaderboardPage'

function NavItem({ to, label }: { to: string; label: string }) {
  return (
    <NavLink
      to={to}
      className={({ isActive }) =>
        `px-3 py-2 rounded-md text-sm font-medium transition ${isActive ? 'bg-ink text-white' : 'text-ink/80 hover:bg-ink/10'}`
      }
    >
      {label}
    </NavLink>
  )
}

export default function App() {
  return (
    <div className="min-h-screen">
      <header className="border-b border-ink/10 bg-white/70 backdrop-blur">
        <div className="mx-auto max-w-7xl px-4 py-4 flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
          <div>
            <div className="text-xs uppercase tracking-[0.2em] text-mint font-semibold">Internal Tool MVP</div>
            <h1 className="text-2xl font-bold text-ink">Model Arena for the Team</h1>
            <p className="text-sm text-ink/70">Blind test 3 models on real tasks. Vote first. See data after.</p>
          </div>
          <nav className="flex gap-2">
            <NavItem to="/" label="Arena" />
            <NavItem to="/leaderboard" label="Leaderboard" />
          </nav>
        </div>
      </header>
      <main className="mx-auto max-w-7xl px-4 py-6">
        <Routes>
          <Route path="/" element={<ArenaPage />} />
          <Route path="/leaderboard" element={<LeaderboardPage />} />
        </Routes>
      </main>
    </div>
  )
}
