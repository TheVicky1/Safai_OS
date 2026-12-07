const SECONDS_PER_MINUTE = 60;
const SECONDS_PER_HOUR = 3600;
const SECONDS_PER_DAY = 86400;

export const UNKNOWN_TIME_LABEL = 'Unknown time';

/**
 * Formats an ISO-8601 timestamp into a concise human-readable relative string
 * (e.g. "just now", "5m ago", "2h ago", "3d ago", or "in 5m" for future dates).
 */
export function formatRelativeTime(
  isoTimestamp: string,
  referenceDate: Date = new Date(),
): string {
  if (!isoTimestamp || typeof isoTimestamp !== 'string' || !isoTimestamp.trim()) {
    return UNKNOWN_TIME_LABEL;
  }

  const targetMs = Date.parse(isoTimestamp);
  const referenceMs =
    referenceDate instanceof Date ? referenceDate.getTime() : Number.NaN;

  if (Number.isNaN(targetMs) || Number.isNaN(referenceMs)) {
    return UNKNOWN_TIME_LABEL;
  }

  const diffMs = referenceMs - targetMs;
  const isFuture = diffMs < 0;
  const absSeconds = Math.floor(Math.abs(diffMs) / 1000);

  if (absSeconds < SECONDS_PER_MINUTE) {
    return 'just now';
  }

  let unitValue: number;
  let unitSuffix: string;

  if (absSeconds < SECONDS_PER_HOUR) {
    unitValue = Math.floor(absSeconds / SECONDS_PER_MINUTE);
    unitSuffix = 'm';
  } else if (absSeconds < SECONDS_PER_DAY) {
    unitValue = Math.floor(absSeconds / SECONDS_PER_HOUR);
    unitSuffix = 'h';
  } else {
    unitValue = Math.floor(absSeconds / SECONDS_PER_DAY);
    unitSuffix = 'd';
  }

  return isFuture
    ? `in ${unitValue}${unitSuffix}`
    : `${unitValue}${unitSuffix} ago`;
}
