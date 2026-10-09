import { api, esc, number, page, table, title } from "./shared.js";
const labels = {
  evaluations: "Evaluations",
  reviewCorrections: "Review corrections",
  handwritingOfflineBoxes: "Offline handwriting boxes",
  readWithAiBoxes: "Read with AI boxes",
  sheetsDesigned: "Sheets designed",
  sheetsPrinted: "Sheets printed",
  templatesCreated: "Templates created",
  templatesEdited: "Templates edited",
  "export.xlsx": "Excel exports",
  "export.csv": "CSV exports",
  "export.pdf": "PDF exports",
  "export.images": "Image exports"
};
const sections = [
  ["versions", "CRATOR versions", "Reports"],
  ["osVersions", "Operating system versions", "Reports"],
  ["features", "Features used", "Uses"],
  ["errors", "Errors and crashes by code", "Occurrences"]
];
export async function usagePage() {
  const data = await api("usage?days=30");
  const total = (name) => {
    const counts = new Map();
    data.usage.forEach((day) => Object.entries(day[name] ?? {}).forEach(([key, value]) => counts.set(key, (counts.get(key) ?? 0) + value)));
    return [...counts].sort((a, b) => b[1] - a[1]);
  };
  page.innerHTML = title("Usage", "Last 30 days. Schools with statistics switched off do not appear here.") + `
  <div class="grid">
    ${sections.map(([name, label, count]) => `
  <section class="card">
    <h2>${label}</h2>
    ${table([name === "errors" ? "Error code" : "Name", count],
      total(name).map(([key, value]) => [esc(labels[key] ?? key), number(value)]))}
  </section>
`).join("")}</div>
`;
}
