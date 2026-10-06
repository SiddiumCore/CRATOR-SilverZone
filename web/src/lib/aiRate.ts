/**
 * "AI requests at once" and requests per minute, as in src/utils/ai_rate.py (keep the numbers equal).
 *
 * An AI answer takes about AI_SECONDS_PER_REQUEST seconds, so N requests at once send about
 * N × 60 / AI_SECONDS_PER_REQUEST requests a minute. The setting goes up to the number that sends
 * about AI_MAX_PER_MINUTE a minute, and a reading never sends more than that however fast answers come.
 */
export const AI_MAX_PER_MINUTE = 7000;
export const AI_SECONDS_PER_REQUEST = 2.3;
export const AI_MAX_AT_ONCE = Math.floor((AI_MAX_PER_MINUTE * AI_SECONDS_PER_REQUEST) / 60); // 268
export const AI_DEFAULT_AT_ONCE = 8;

/** A valid "AI requests at once" value (1 to AI_MAX_AT_ONCE); 0 or not a number: the default. */
export function clampAtOnce(value: number): number {
	return Math.max(1, Math.min(AI_MAX_AT_ONCE, Math.trunc(value) || AI_DEFAULT_AT_ONCE));
}

/** About how many requests a minute `atOnce` requests at the same time send. */
export function perMinute(atOnce: number): number {
	return Math.min(AI_MAX_PER_MINUTE, Math.round((clampAtOnce(atOnce) * 60) / AI_SECONDS_PER_REQUEST));
}
