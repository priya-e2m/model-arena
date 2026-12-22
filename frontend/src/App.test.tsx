import { describe, expect, it, vi } from 'vitest';
import { renderToStaticMarkup } from 'react-dom/server';
import { ArenaLoginGate } from './App';

describe('ArenaLoginGate', () => {
  it('renders login gate heading, explanation, and Log in / Create account buttons', () => {
    const html = renderToStaticMarkup(<ArenaLoginGate onNavigate={vi.fn()} />);

    expect(html).toContain('Sign in to use Model Arena');
    expect(html).toContain('Votes are tied to your account so you can track your evaluations.');
    expect(html).toContain('Log in');
    expect(html).toContain('Create account');
  });
});
