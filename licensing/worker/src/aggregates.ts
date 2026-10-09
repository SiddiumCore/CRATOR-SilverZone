import type { Env } from "./types";

// Only daily aggregate JSON leaves D1. Never decode stored reports in the Worker.
export async function usageJson(
  env: Env, days: number, now: number, limit = days, offset = 0
): Promise<string[]> {
  const since = new Date((now - (days - 1) * 86400) * 1000).toISOString().slice(0, 10);
  const today = new Date(now * 1000).toISOString().slice(0, 10);
  const result = await env.DB.prepare(`
    WITH selected_days AS (
      SELECT day FROM telemetry_daily
      WHERE day BETWEEN ?1 AND ?2
      GROUP BY day ORDER BY day LIMIT ?3 OFFSET ?4
    ), reports AS MATERIALIZED (
      SELECT t.install,t.day,t.report_json
      FROM telemetry_daily t JOIN selected_days d ON d.day=t.day
    ), daily AS (
      SELECT day,COUNT(DISTINCT install) AS installs,
        SUM(COALESCE(json_extract(report_json,'$.use.sheetsRead'),0)) AS sheets
      FROM reports GROUP BY day
    ), versions AS (
      SELECT day,json_extract(report_json,'$.app.version') AS name,COUNT(*) AS count
      FROM reports WHERE COALESCE(json_extract(report_json,'$.app.version'),'')<>''
      GROUP BY day,name
    ), operating_systems AS (
      SELECT day,trim(COALESCE(json_extract(report_json,'$.computer.os'),'unknown') || ' ' ||
        COALESCE(json_extract(report_json,'$.computer.osVersion'),''),
        char(9)||char(10)||char(11)||char(12)||char(13)||' ') AS name,COUNT(*) AS count
      FROM reports GROUP BY day,name
    ), feature_values AS (
      SELECT r.day,f.key AS name,COALESCE(f.value,0) AS count
      FROM reports r,json_each(json_object(
        'evaluations',json_extract(r.report_json,'$.use.evaluations'),
        'reviewCorrections',json_extract(r.report_json,'$.use.reviewCorrections'),
        'handwritingOfflineBoxes',json_extract(r.report_json,'$.use.handwritingOfflineBoxes'),
        'readWithAiBoxes',json_extract(r.report_json,'$.use.readWithAiBoxes'),
        'sheetsDesigned',json_extract(r.report_json,'$.use.sheetsDesigned'),
        'sheetsPrinted',json_extract(r.report_json,'$.use.sheetsPrinted'),
        'templatesCreated',json_extract(r.report_json,'$.use.templates.created'),
        'templatesEdited',json_extract(r.report_json,'$.use.templates.edited')
      )) f
      UNION ALL
      SELECT r.day,'export.' || f.key,COALESCE(f.value,0)
      FROM reports r,json_each(r.report_json,'$.use.exports') f
    ), features AS (
      SELECT day,name,SUM(count) AS count FROM feature_values GROUP BY day,name
    ), fault_values AS (
      SELECT r.day,json_extract(f.value,'$.code') AS name,
        COALESCE(json_extract(f.value,'$.count'),0) AS count
      FROM reports r,json_each(r.report_json,'$.health.errors') f
      UNION ALL
      SELECT r.day,json_extract(f.value,'$.code'),COALESCE(json_extract(f.value,'$.count'),0)
      FROM reports r,json_each(r.report_json,'$.health.crashes') f
    ), faults AS (
      SELECT day,name,SUM(count) AS count FROM fault_values GROUP BY day,name
    )
    SELECT json_object(
      'day',d.day,'sheetsRead',d.sheets,'activeInstalls',d.installs,
      'versions',json((SELECT json_group_object(name,count) FROM versions WHERE day=d.day)),
      'osVersions',json((SELECT json_group_object(name,count) FROM operating_systems WHERE day=d.day)),
      'features',json((SELECT json_group_object(name,count) FROM features WHERE day=d.day)),
      'errors',json((SELECT json_group_object(name,count) FROM faults WHERE day=d.day))
    ) AS row_json
    FROM daily d ORDER BY d.day
  `).bind(since, today, limit, offset).all<{ row_json: string }>();
  return result.results.map(row => row.row_json);
}

export async function scanTotals(env: Env, now: number): Promise<Record<string, number>> {
  // Merge ticket reservations/receipts and reports per key/day before summing.
  // Ticket cutoffs retain their exact second; report cutoffs retain their UTC day.
  const result = await env.DB.prepare(`
    WITH windows(name,since) AS (VALUES ('today',?1),('days7',?2),('days30',?3)),
    sources AS (
      SELECT w.name,t.key_id,t.day,
        SUM(COALESCE(json_extract(t.report_json,'$.use.sheetsRead'),0)) AS reports,0 AS tickets
      FROM windows w JOIN telemetry_daily t ON t.day>=date(w.since,'unixepoch')
      GROUP BY w.name,t.key_id,t.day
      UNION ALL
      SELECT w.name,t.key_id,date(t.created_at,'unixepoch'),0,
        SUM(CASE WHEN t.sealed=1 THEN COALESCE(t.used,0) ELSE t.granted END)
      FROM windows w JOIN tickets t ON t.created_at>=w.since
      GROUP BY w.name,t.key_id,date(t.created_at,'unixepoch')
    ), merged AS (
      SELECT name,key_id,day,MAX(SUM(reports),SUM(tickets)) AS scans
      FROM sources GROUP BY name,key_id,day
    )
    SELECT name,SUM(scans) AS count FROM merged GROUP BY name
  `).bind(Math.floor(now / 86400) * 86400, now - 7 * 86400, now - 30 * 86400)
    .all<{ name: string; count: number }>();
  return { today: 0, days7: 0, days30: 0, ...Object.fromEntries(result.results.map(row => [row.name, row.count])) };
}
