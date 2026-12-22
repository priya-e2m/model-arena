/**
 * Single source of truth for the authentication feature flag.
 * Defaults to false so that when VITE_AUTH_ENABLED is not 'true',
 * all auth UI is hidden and the app behaves identically to main.
 */
export const AUTH_ENABLED: boolean = import.meta.env.VITE_AUTH_ENABLED === 'true';
