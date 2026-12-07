import { describe, expect, it } from 'vitest';
import {
  canCitizenVerify,
  formatWasteClass,
  getStatusMeta,
} from '../contracts';
import {
  DEMO_CITIZEN_ID,
  DEMO_DRIVER_ID,
  INITIAL_DEMO_INCIDENTS,
} from '../demoData';
import { formatRelativeTime } from '../index';

describe('Shared SafaiOS contracts', () => {
  it('formats all five fixed YOLO11s waste classes', () => {
    expect(formatWasteClass('plastic_bottle')).toBe('Plastic Bottle');
    expect(formatWasteClass('plastic_wrapper_bag')).toBe('Plastic Wrapper / Bag');
    expect(formatWasteClass('paper_cardboard')).toBe('Paper / Cardboard');
    expect(formatWasteClass('glass_bottle_container')).toBe('Glass Bottle / Container');
    expect(formatWasteClass('metal_can')).toBe('Metal Can');
  });

  it('enforces self-verification denial for cleanup performers', () => {
    const incident = INITIAL_DEMO_INCIDENTS[0];
    expect(canCitizenVerify(incident, DEMO_CITIZEN_ID)).toBe(true);
    expect(canCitizenVerify(incident, DEMO_DRIVER_ID)).toBe(false);

    const selfCleaned = {
      ...incident,
      cleanup_evidence: {
        ...incident.cleanup_evidence!,
        performer_id: DEMO_CITIZEN_ID,
      },
    };
    expect(canCitizenVerify(selfCleaned, DEMO_CITIZEN_ID)).toBe(false);
  });

  it('returns status metadata for RESOLUTION_REQUIRED', () => {
    expect(getStatusMeta('RESOLUTION_REQUIRED')).toEqual({
      label: 'Resolution Required',
      tone: 'danger',
    });
  });
});

describe('formatRelativeTime', () => {
  const now = new Date('2026-04-07T12:00:00.000Z');

  it('formats timestamps under one minute as just now', () => {
    expect(formatRelativeTime('2026-04-07T12:00:00.000Z', now)).toBe('just now');
    expect(formatRelativeTime('2026-04-07T11:59:01.000Z', now)).toBe('just now');
  });

  it('formats exact minute, hour, and day boundaries', () => {
    expect(formatRelativeTime('2026-04-07T11:59:00.000Z', now)).toBe('1m ago');
    expect(formatRelativeTime('2026-04-07T11:55:00.000Z', now)).toBe('5m ago');
    expect(formatRelativeTime('2026-04-07T11:00:01.000Z', now)).toBe('59m ago');
    expect(formatRelativeTime('2026-04-07T11:00:00.000Z', now)).toBe('1h ago');
    expect(formatRelativeTime('2026-04-07T10:00:00.000Z', now)).toBe('2h ago');
    expect(formatRelativeTime('2026-04-06T12:00:01.000Z', now)).toBe('23h ago');
    expect(formatRelativeTime('2026-04-06T12:00:00.000Z', now)).toBe('1d ago');
    expect(formatRelativeTime('2026-04-04T12:00:00.000Z', now)).toBe('3d ago');
  });

  it('handles future timestamps without NaN', () => {
    expect(formatRelativeTime('2026-04-07T12:00:30.000Z', now)).toBe('just now');
    expect(formatRelativeTime('2026-04-07T12:05:00.000Z', now)).toBe('in 5m');
    expect(formatRelativeTime('2026-04-07T14:00:00.000Z', now)).toBe('in 2h');
    expect(formatRelativeTime('2026-04-10T12:00:00.000Z', now)).toBe('in 3d');
  });

  it('falls back safely on empty or invalid timestamps', () => {
    expect(formatRelativeTime('', now)).toBe('Unknown time');
    expect(formatRelativeTime('   ', now)).toBe('Unknown time');
    expect(formatRelativeTime('not-a-date', now)).toBe('Unknown time');
    expect(formatRelativeTime('2026-04-07T12:00:00.000Z', new Date('invalid'))).toBe('Unknown time');
  });
});
