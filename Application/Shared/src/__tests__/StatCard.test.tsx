// @vitest-environment jsdom

import React from 'react';
import { cleanup, render, screen } from '@testing-library/react';
import { afterEach, describe, expect, it } from 'vitest';
import { StatCard } from '../components/StatCard';

afterEach(cleanup);

describe('StatCard', () => {
  it('renders normal metric content when loading and delta are omitted', () => {
    const { container } = render(
      <StatCard label="Total Incidents" value={42} subtitle="All municipal wards" />
    );

    const card = container.querySelector('.safai-stat-card');
    expect(card).toBeTruthy();
    expect(card?.getAttribute('aria-busy')).toBeNull();
    expect(screen.getByText('Total Incidents')).toBeTruthy();
    expect(screen.getByText('42')).toBeTruthy();
    expect(screen.getByText('All municipal wards')).toBeTruthy();
    expect(container.querySelector('.safai-stat-skeleton')).toBeNull();
    expect(container.querySelector('.safai-stat-delta')).toBeNull();
  });

  it('renders a loading skeleton with aria-busy="true" and hides metric value and delta', () => {
    const { container } = render(
      <StatCard
        label="Pending Triage"
        value={18}
        subtitle="Awaiting driver assignment"
        icon={<span data-testid="loading-icon">!</span>}
        delta={{ value: '+12%', tone: 'positive' }}
        loading
      />
    );

    const card = container.querySelector('.safai-stat-card');
    expect(card?.getAttribute('aria-busy')).toBe('true');
    expect(card?.classList.contains('safai-stat-card-loading')).toBe(true);

    const skeleton = container.querySelector('.safai-stat-skeleton');
    expect(skeleton).toBeTruthy();
    expect(skeleton?.getAttribute('aria-hidden')).toBe('true');
    expect(container.querySelector('.safai-stat-skeleton-value')).toBeTruthy();
    expect(container.querySelector('.safai-stat-skeleton-sub')).toBeTruthy();

    expect(screen.getByText('Pending Triage')).toBeTruthy();
    expect(screen.getByTestId('loading-icon')).toBeTruthy();
    expect(screen.getByText('Loading')).toBeTruthy();
    expect(screen.queryByText('18')).toBeNull();
    expect(screen.queryByText('+12%')).toBeNull();
    expect(screen.queryByText('Awaiting driver assignment')).toBeNull();
  });

  it('renders a positive delta badge with semantic class and accessible text', () => {
    const { container } = render(
      <StatCard
        label="Closed & Audited"
        value={96}
        delta={{ value: '+14%', tone: 'positive' }}
      />
    );

    const badge = container.querySelector('.safai-stat-delta');
    const valueEl = screen.getByText('+14%');
    expect(badge).toBeTruthy();
    expect(badge?.classList.contains('safai-stat-delta-positive')).toBe(true);
    expect(badge?.closest('[aria-hidden="true"]')).toBeNull();
    expect(valueEl.getAttribute('aria-hidden')).toBeNull();
    expect(screen.getByText('Positive trend:')).toBeTruthy();
    expect(badge?.textContent).toBe('Positive trend: +14%');
  });

  it('renders a negative delta badge with semantic class and accessible text', () => {
    const { container } = render(
      <StatCard
        label="Overdue Cleanups"
        value={7}
        delta={{ value: '-8%', tone: 'negative' }}
      />
    );

    const badge = container.querySelector('.safai-stat-delta');
    const valueEl = screen.getByText('-8%');
    expect(badge).toBeTruthy();
    expect(badge?.classList.contains('safai-stat-delta-negative')).toBe(true);
    expect(badge?.closest('[aria-hidden="true"]')).toBeNull();
    expect(valueEl.getAttribute('aria-hidden')).toBeNull();
    expect(screen.getByText('Negative trend:')).toBeTruthy();
    expect(badge?.textContent).toBe('Negative trend: -8%');
  });

  it('renders a neutral delta badge when tone is neutral or omitted', () => {
    const { container, rerender } = render(
      <StatCard
        label="Active Drivers"
        value={12}
        delta={{ value: '0%', tone: 'neutral' }}
      />
    );

    let badge = container.querySelector('.safai-stat-delta');
    let valueEl = screen.getByText('0%');
    expect(badge?.classList.contains('safai-stat-delta-neutral')).toBe(true);
    expect(badge?.closest('[aria-hidden="true"]')).toBeNull();
    expect(valueEl.getAttribute('aria-hidden')).toBeNull();
    expect(screen.getByText('Neutral trend:')).toBeTruthy();
    expect(badge?.textContent).toBe('Neutral trend: 0%');

    rerender(<StatCard label="Active Drivers" value={12} delta={{ value: 'No change' }} />);
    badge = container.querySelector('.safai-stat-delta');
    valueEl = screen.getByText('No change');
    expect(badge?.classList.contains('safai-stat-delta-neutral')).toBe(true);
    expect(badge?.closest('[aria-hidden="true"]')).toBeNull();
    expect(valueEl.getAttribute('aria-hidden')).toBeNull();
    expect(screen.getByText('Neutral trend:')).toBeTruthy();
    expect(badge?.textContent).toBe('Neutral trend: No change');
  });

  it('does not render an empty badge when delta is omitted or blank', () => {
    const { container, rerender } = render(
      <StatCard label="Total Reports" value={5} />
    );
    expect(container.querySelector('.safai-stat-delta')).toBeNull();

    rerender(<StatCard label="Total Reports" value={5} delta={{ value: '   ', tone: 'positive' }} />);
    expect(container.querySelector('.safai-stat-delta')).toBeNull();
  });

  it('preserves existing props including accent, subtitle, and icon', () => {
    const { container } = render(
      <StatCard
        label="Safai Coins Balance"
        value="1,250"
        subtitle="Read-only server ledger"
        accent="gold"
        icon={<span data-testid="stat-icon">★</span>}
      />
    );

    expect(screen.getByText('Safai Coins Balance')).toBeTruthy();
    expect(screen.getByText('1,250')).toBeTruthy();
    expect(screen.getByText('Read-only server ledger')).toBeTruthy();
    expect(screen.getByTestId('stat-icon')).toBeTruthy();

    const valueEl = container.querySelector('.safai-stat-value') as HTMLElement | null;
    expect(valueEl?.style.color).toBe('var(--accent-gold)');
  });
});
