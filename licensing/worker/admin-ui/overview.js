import { api, esc, number, page, table, title } from "./shared.js";
import { icon } from "./icons.js";
let chartObserver;
export function chart(data) {
  const end = new Date(data.serverTime * 1e3);
  const map = new Map(data.usage.map((row) => [row.day, row.sheetsRead]));
  const days = Array.from({ length: 30 }, (_, i) => {
    const day = new Date(end);
    day.setUTCDate(day.getUTCDate() - 29 + i);
    const label = day.toISOString().slice(0, 10);
    return { label, count: map.get(label) ?? 0 };
  });
  const max = Math.max(0, ...days.map((day) => day.count));
  const scaleMax = Math.max(1, max);
  const width = Math.max(300, Math.min(900, page.clientWidth - 80)), step = width / 30;
  const labelAt = (i) => width < 500 ? [0, 14, 29].includes(i) : i % 7 === 0 && i < 28 || i === 29;
  return `
  <svg class="chart" viewBox="0 0 ${width} 245" role="img" aria-label="Daily scans reported in the last 30 days">
    <text x="0" y="15">${number(max)} scans</text>
    ${days.map((day, i) => `
  <rect x="${i * step + step * 0.13}" y="${210 - day.count / scaleMax * 175}"
    width="${step * 0.7}" height="${Math.max(1, day.count / scaleMax * 175)}">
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
  chartObserver?.disconnect();
  const [data, usage] = await Promise.all([api("overview"), api("usage?days=30")]);
  // Right now: the three figures the owner checks first. Then one table for the last 7 and 30 days.
  const metrics = [
    ["Active full-licence PCs", data.activePaidPcs, "monitor", "Now", "blue"],
    ["Active demos", data.activeDemos, "demo", "Now", "amber"],
    ["Scans today", data.scans.today, "scans", "Today", "teal"]
  ];
  const periods = [
    ["Scans", data.scans.days7, data.scans.days30, "teal"],
    ["Activations", data.activations.days7, data.activations.days30, "violet"],
    ["Free demos started from the app", data.demosStarted.days7, data.demosStarted.days30, "amber"]
  ];
  const day = data.demosStarted.day, cap = data.demoStartsPerDay;
  const demoNotice = day >= cap
    ? `<p class="warning" role="alert"><strong>Free demo limit reached: new free demos are paused until today's starts pass 24 hours. Running demos and licences are not affected.</strong></p>`
    : day >= cap * 0.8
      ? `<p class="warning" role="status">Free demos today: ${number(day)} of ${number(cap)}. New free demos pause when the limit is reached; running demos and licences are not affected. Raise DEMO_STARTS_PER_DAY in the server settings if this is genuine demand.</p>`
      : "";
  page.innerHTML = title("Overview", "Your schools and their CRATOR activity at a glance.", `
    <div class="quick-actions">
      <a class="button primary" href="#create">${icon("plus")}Create a key</a>
      <a class="button" href="#keys">${icon("search")}Find a school</a>
    </div>
  `) + `
  ${demoNotice}
  <div class="metrics">${metrics.map(([label, value, symbol, period, tone]) => `
  <div class="metric tone-${tone}">
    <div class="metric-top"><span class="metric-icon">${icon(symbol)}</span><span class="metric-period">${period}</span></div>
    <strong>${number(value)}</strong>
    <span class="metric-label">${label}</span>
  </div>
`).join("")}</div>
  <section class="card">
    <h2>Last 7 and 30 days</h2>
    <div class="table-wrap"><table class="period-table">
      <thead><tr><th scope="col">Activity</th><th scope="col" class="num">7 days</th><th scope="col" class="num">30 days</th></tr></thead>
      <tbody>${periods.map(([label, week, month, tone]) => `
        <tr><th scope="row" class="tone-${tone}"><span class="period-name"><span class="period-dot"></span>${label}</span></th>
          <td class="num">${number(week)}</td><td class="num">${number(month)}</td></tr>`).join("")}
      </tbody>
    </table></div>
  </section>
  <section class="card">
    <h2>Scans per day · last 30 days</h2>
    <p class="muted">
      Daily usage reports, in UTC. Full-licence schools can switch reporting off.
      Demo totals above also include scans reserved for unfinished batches.
    </p>
    <div id="scan-chart">${chart(usage)}</div>
    <details>
      <summary>View daily scan numbers</summary>
      ${table(["Day (UTC)", "Scans"], usage.usage.map((row) => [esc(row.day), number(row.sheetsRead)]))}
    </details>
  </section>
`;
  const host = page.querySelector("#scan-chart");
  if (host) {
    let width = page.clientWidth;
    const observer = new ResizeObserver(() => {
      if (!host.isConnected) observer.disconnect();
      else if (page.clientWidth !== width) {
        width = page.clientWidth;
        host.innerHTML = chart(usage);
      }
    });
    chartObserver = observer;
    observer.observe(page);
  }
}
