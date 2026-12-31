import { afterEach, describe, expect, it, vi } from 'vitest';
import { formatRelativeTime, UNKNOWN_TIME_LABEL } from '../time';

const reference = new Date('2026-06-15T12:00:00.000Z');

// Positive seconds are in the past, negative seconds are in the future.
const secondsAgo = (seconds: number): string =>
  new Date(reference.getTime() - seconds * 1000).toISOString();

describe('formatRelativeTime - invalid input', () => {
  it.each(['', '   ', 'not-a-date'])('returns the unknown label for %j', (input) => {
    expect(formatRelativeTime(input, reference)).toBe(UNKNOWN_TIME_LABEL);
  });

  it('returns the unknown label for an invalid referenceDate', () => {
    expect(formatRelativeTime(secondsAgo(60), new Date('invalid'))).toBe(UNKNOWN_TIME_LABEL);
  });
});

describe('formatRelativeTime - sub-minute', () => {
  it.each([0, 1, 59, 59.999, -1, -59, -59.999])(
    'returns "just now" for an offset of %s seconds',
    (offset) => {
      expect(formatRelativeTime(secondsAgo(offset), reference)).toBe('just now');
    },
  );
});

describe('formatRelativeTime - unit boundaries', () => {
  it.each([
    [60, '1m ago'],
    [119, '1m ago'],
    [3599, '59m ago'],
    [3600, '1h ago'],
    [86399, '23h ago'],
    [86400, '1d ago'],
    [172800, '2d ago'],
    [-60, 'in 1m'],
    [-119, 'in 1m'],
    [-3599, 'in 59m'],
    [-3600, 'in 1h'],
    [-86399, 'in 23h'],
    [-86400, 'in 1d'],
    [-172800, 'in 2d'],
  ])('formats an offset of %i seconds as "%s"', (offset, expected) => {
    expect(formatRelativeTime(secondsAgo(offset), reference)).toBe(expected);
  });
});

describe('formatRelativeTime - default referenceDate', () => {
  afterEach(() => {
    vi.useRealTimers();
  });

  it('uses the current time when referenceDate is omitted', () => {
    vi.useFakeTimers();
    vi.setSystemTime(reference);

    expect(formatRelativeTime(secondsAgo(300))).toBe('5m ago');
  });
});