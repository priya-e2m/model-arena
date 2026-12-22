/**
 * Single source of truth for the Cost Simulator feature flag.
 * Defaults to false so that when VITE_COST_SIMULATOR_ENABLED is not 'true',
 * the Cost tab in Leaderboard is hidden.
 */
export const COST_SIMULATOR_ENABLED: boolean =
  import.meta.env.VITE_COST_SIMULATOR_ENABLED === 'true';
