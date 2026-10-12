// Deterministic, invented results. These are illustrative, never student records.
export const HERO_TOTAL = 5000;
export const heroCountAt = (elapsedMs, minuteRate, total = HERO_TOTAL) =>
  Math.max(0, Math.min(total, Math.floor(elapsedMs / 1000 * minuteRate / 60)));
export function heroRows(first) {
  let seed = 731;
  const random = () => (seed = seed * 16807 % 2147483647) / 2147483647;
  return [first, ...Array.from({length: HERO_TOTAL - 1}, (_, index) => {
    // A small top group, then a bounded distribution: repeated perfect marks across
    // thousands of independently rounded rows would make the leaderboard look stuck.
    const leaders = [first.max, first.max, first.max - 1, first.max - 1, first.max - 1, first.max - 2];
    const total = index < leaders.length ? leaders[index]
      : Math.min(first.max - 3, Math.round(first.max * (0.2 + 0.8 * (random() + random() + random()) / 3)));
    const percent = total * 100 / first.max;
    const grade = [[91,'A1'],[81,'A2'],[71,'B1'],[61,'B2'],[51,'C1'],[41,'C2'],[33,'D'],[0,'E']]
      .find(([minimum]) => percent >= minimum)[1];
    return {roll: String(26000001 + index), total, max: first.max,
      grade};
  })].map((row, seq) => ({...row, seq}));
}
