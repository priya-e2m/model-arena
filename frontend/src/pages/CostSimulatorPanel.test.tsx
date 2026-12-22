import { describe, expect, it, vi } from 'vitest';
import { renderToStaticMarkup } from 'react-dom/server';
import {
  CostSimulatorPanel,
  findBestValueModel,
  type CostSimulatorModel,
} from './CostSimulatorPanel';

describe('CostSimulatorPanel', () => {
  it('renders volume presets (1,000, 5,000, 20,000, 100,000) and loading skeleton initially', () => {
    const html = renderToStaticMarkup(<CostSimulatorPanel fetchSimulation={vi.fn()} />);

    expect(html).toContain('1,000');
    expect(html).toContain('5,000');
    expect(html).toContain('20,000');
    expect(html).toContain('100,000');
    expect(html).toContain('Loading cost simulation');
  });

  it('findBestValueModel selects cheapest model within 10pp of top win rate when sample sizes allow', () => {
    const models: CostSimulatorModel[] = [
      {
        model: 'Cheap-LowSample',
        avg_input_tokens: 500,
        avg_output_tokens: 200,
        cost_per_request: 0.0005,
        monthly_cost_typical: 2.5,
        monthly_cost_high: 3.5,
        monthly_input_cost: 1.0,
        monthly_output_cost: 1.5,
        win_rate: 90,
        sample_size: 3,
      },
      {
        model: 'BestValue-Model',
        avg_input_tokens: 500,
        avg_output_tokens: 200,
        cost_per_request: 0.002,
        monthly_cost_typical: 10.0,
        monthly_cost_high: 14.0,
        monthly_input_cost: 4.0,
        monthly_output_cost: 6.0,
        win_rate: 65,
        sample_size: 20,
      },
      {
        model: 'Top-Expensive',
        avg_input_tokens: 500,
        avg_output_tokens: 200,
        cost_per_request: 0.008,
        monthly_cost_typical: 40.0,
        monthly_cost_high: 55.0,
        monthly_input_cost: 15.0,
        monthly_output_cost: 25.0,
        win_rate: 72,
        sample_size: 25,
      },
    ];

    expect(findBestValueModel(models)).toBe('BestValue-Model');
  });

  it('findBestValueModel returns null when no models have sufficient sample size', () => {
    const models: CostSimulatorModel[] = [
      {
        model: 'Model-A',
        avg_input_tokens: 500,
        avg_output_tokens: 200,
        cost_per_request: 0.001,
        monthly_cost_typical: 5.0,
        monthly_cost_high: 7.0,
        monthly_input_cost: 2.0,
        monthly_output_cost: 3.0,
        win_rate: 80,
        sample_size: 3,
      },
    ];

    expect(findBestValueModel(models)).toBeNull();
  });
});
