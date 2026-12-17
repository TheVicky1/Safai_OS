import React from 'react';

export interface StatCardProps {
  label: string;
  value: string | number;
  subtitle?: string;
  accent?: 'default' | 'gold' | 'emerald' | 'warning';
  icon?: React.ReactNode;
  loading?: boolean;
  delta?: {
    value: string;
    tone?: 'positive' | 'negative' | 'neutral';
  };
}

const DELTA_TONE_LABELS: Record<'positive' | 'negative' | 'neutral', string> = {
  positive: 'Positive trend',
  negative: 'Negative trend',
  neutral: 'Neutral trend',
};

export function StatCard({
  label,
  value,
  subtitle,
  accent = 'default',
  icon,
  loading = false,
  delta,
}: StatCardProps) {
  const colorMap: Record<NonNullable<StatCardProps['accent']>, string> = {
    default: 'var(--text-primary)',
    gold: 'var(--accent-gold)',
    emerald: 'var(--accent-emerald-bright)',
    warning: 'var(--tone-warning)',
  };

  if (loading) {
    return (
      <div className="safai-stat-card safai-stat-card-loading" aria-busy="true">
        <div className="safai-stat-top">
          <span>{label}</span>
          {icon}
        </div>
        <span className="safai-sr-only">Loading</span>
        <div className="safai-stat-skeleton" aria-hidden="true">
          <div className="safai-stat-skeleton-value" />
          <div className="safai-stat-skeleton-sub" />
        </div>
      </div>
    );
  }

  const deltaTone = delta?.tone ?? 'neutral';
  const hasDelta = Boolean(delta && delta.value.trim().length > 0);

  return (
    <div className="safai-stat-card">
      <div className="safai-stat-top">
        <span>{label}</span>
        {icon}
      </div>
      <div className="safai-stat-value-row">
        <div className="safai-stat-value" style={{ color: colorMap[accent] }}>
          {value}
        </div>
        {hasDelta && delta && (
          <span className={`safai-stat-delta safai-stat-delta-${deltaTone}`}>
            <span className="safai-sr-only">{DELTA_TONE_LABELS[deltaTone]}: </span>
            <span>{delta.value}</span>
          </span>
        )}
      </div>
      {subtitle && <div className="safai-stat-sub">{subtitle}</div>}
    </div>
  );
}

