import { useEffect, useState } from "react";
import { BASE, getJson, url } from "../api/http";

type Component = { id: string; name: string; version: string; licence: string; files: string[] };

export function OpenSourceLicences() {
  const [components, setComponents] = useState<Component[]>([]);
  const [search, setSearch] = useState("");
  const [selected, setSelected] = useState<{ component: string; file: string } | null>(null);
  const [text, setText] = useState("");
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);
  useEffect(() => {
    let active = true;
    void getJson<{ components: Component[] }>("/api/notices").then((index) => {
      if (active) setComponents(index.components);
    }).catch(() => {
      if (active) setError("The licences could not be opened. Please reinstall CRATOR.");
    });
    return () => { active = false; };
  }, []);
  useEffect(() => {
    if (!selected) return;
    const controller = new AbortController();
    setText("");
    setError("");
    setLoading(true);
    const query = new URLSearchParams(selected);
    void fetch(`${BASE}/api/notices/text?${query}`, { signal: controller.signal }).then(async (response) => {
      if (!response.ok) throw new Error("missing notice");
      const bytes = await response.arrayBuffer();
      let decoded: string;
      try {
        decoded = new TextDecoder("utf-8", { fatal: true }).decode(bytes);
      } catch {
        decoded = new TextDecoder("windows-1252").decode(bytes);
      }
      if (!controller.signal.aborted) setText(decoded);
    }).catch(() => {
      if (!controller.signal.aborted) setError("That licence could not be opened. Please try again.");
    }).finally(() => {
      if (!controller.signal.aborted) setLoading(false);
    });
    return () => controller.abort();
  }, [selected]);
  const filtered = components.filter((component) =>
    `${component.name} ${component.version} ${component.licence}`.toLowerCase().includes(search.toLowerCase()));
  return <div className="col gap-4">
    <p>These licences apply to the named components. CRATOR's own code has separate terms.</p>
    <label>Search components
      <input type="search" value={search} onChange={(event) => setSearch(event.target.value)} />
    </label>
    {error && <p role="alert">{error}</p>}
    {components.length > 0 && filtered.length === 0 && <p>No matching components.</p>}
    <ul>
      {filtered.map((component) => <li key={component.id}>
        <details>
          <summary tabIndex={0}>{component.name} {component.version} · {component.licence}</summary>
          <ul>{component.files.map((file) => <li key={file}>
            {/\.(docx|rtf)$/i.test(file)
              ? <a href={url("/api/notices/text", { component: component.id, file })} download>Download {file}</a>
              : <button className="legal-link" onClick={() => setSelected({ component: component.id, file })}>{file}</button>}
          </li>)}</ul>
        </details>
      </li>)}
    </ul>
    {selected && <section aria-label="Licence text">
      <h3>{selected.component} / {selected.file}</h3>
      {loading ? <p role="status">Opening licence…</p> : <pre className="notice-text" tabIndex={0}>{text}</pre>}
    </section>}
  </div>;
}
