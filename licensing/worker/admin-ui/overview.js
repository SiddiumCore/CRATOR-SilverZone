import { api, esc, number, page, table, title } from "./shared.js";
export function chart(data) {
  const end = new Date(data.serverTime * 1e3);
  const map = new Map(data.usage.map((row) => [row.day, row.sheetsRead]));
  const days = Array.from({ length: 30 }, (_, i) => {
    const day = new Date(end);
    day.setUTCDate(day.getUTCDate() - 29 + i);
    const label = day.toISOString().slice(0, 10);
    return { label, count: map.get(label) ?? 0 };
  });
  const max = Math.max(1, ...days.map((day) => day.count));
  const width = Math.max(300, Math.min(900, page.clientWidth - 80)), step = width / 30;
  const labelAt = (i) => width < 500 ? [0, 14, 29].includes(i) : i % 7 === 0 && i < 28 || i === 29;
  return `
  <svg class="chart" viewBox="0 0 ${width} 245" role="img" aria-label="Daily scans reported in the last 30 days">
    <text x="0" y="15">${number(max)} scans</text>
    ${days.map((day, i) => `
  <rect x="${i * step + step * 0.13}" y="${210 - day.count / max * 175}"
    width="${step * 0.7}" height="${Math.max(1, day.count / max * 175)}">
    <title>${day.label}: ${number(day.count)} scans</title>
  </rect>
  ${labelAt(i) ? `
  <text x="${i * step}" y="236" text-anchor="${i === 29 ? "end" : "start"}">${day.label.slice(5)}</text>
` : ""}
`).join("")}
  </svg>
`;
}
export async function overviewPage() {
  const [data, usage] = await Promise.all([api("overview"), api("usage?days=30")]);
  const metrics = [
    ["Active full-licence PCs", data.activePaidPcs],
    ["Active demos", data.activeDemos],
    ["Free demos started from the app: 7 days", data.demosStarted.days7],
    ["Free demos started from the app: 30 days", data.demosStarted.days30],
    ["Scans today", data.scans.today],
    ["Scans \u00b7 7 days", data.scans.days7],
    ["Scans \u00b7 30 days", data.scans.days30],
    ["Activations \u00b7 7 days", data.activations.days7],
    ["Activations \u00b7 30 days", data.activations.days30]
  ];
  const day = data.demosStarted.day, cap = data.demoStartsPerDay;
  const demoNotice = day >= cap
    ? `<p class="warning" role="alert"><strong>Free demo limit reached: new free demos are paused until today's starts pass 24 hours. Running demos and licences are not affected.</strong></p>`
    : day >= cap * 0.8
      ? `<p class="warning" role="status">Free demos today: ${number(day)} of ${number(cap)}. New free demos pause when the limit is reached; running demos and licences are not affected. Raise DEMO_STARTS_PER_DAY in the server settings if this is genuine demand.</p>`
      : "";
  page.innerHTML = title("Overview", "Your schools and their CRATOR activity at a glance.") + `
  ${demoNotice}
  <div class="metrics">${metrics.map(([label, value]) => `
  <div class="metric">
    <span class="muted">${label}</span>
    <strong>${number(value)}</strong>
  </div>
`).join("")}</div>
  <section class="card">
    <h2>Scans per day · last 30 days</h2>
    <p class="muted">
      Daily usage reports, in UTC. Full-licence schools can switch reporting off.
      Demo totals above also include scans reserved for unfinished batches.
    </p>
    ${chart(usage)}
    <details>
      <summary>View daily scan numbers</summary>
      ${table(["Day (UTC)", "Scans"], usage.usage.map((row) => [esc(row.day), number(row.sheetsRead)]))}
    </details>
  </section>
`;
}
