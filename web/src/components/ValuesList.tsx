import { useEffect, useMemo, useRef } from "react";
import type { Issue } from "../api/platform";

export function ValuesList({
	columns,
	values,
	issues,
	edited = [],
	selectedColumn,
	onSelect,
}: {
	columns: string[];
	values: Record<string, string>;
	issues: Issue[];
	edited?: string[];
	selectedColumn: string | null;
	onSelect: (column: string) => void;
}) {
	const issueMap = useMemo(() => {
		const map = new Map<string, Issue[]>();
		for (const item of issues) {
			if (!item.col) continue;
			map.set(item.col, [...(map.get(item.col) ?? []), item]);
		}
		return map;
	}, [issues]);
	const editedSet = useMemo(() => new Set(edited), [edited]);
	const listRef = useRef<HTMLDivElement>(null);

	useEffect(() => {
		if (!selectedColumn || !listRef.current) return;
		const node = listRef.current.querySelector<HTMLElement>(`[data-column="${CSS.escape(selectedColumn)}"]`);
		node?.scrollIntoView({ block: "nearest" });
	}, [selectedColumn]);

	const sheetIssues = issues.filter((item) => !item.col);

	return (
		<div className="values-list" ref={listRef}>
			{sheetIssues.map((item, index) => (
				<div key={index} className="values-sheet-issue">
					{item.msg}
				</div>
			))}
			{columns.map((column) => {
				const columnIssues = issueMap.get(column);
				const value = values[column] ?? "";
				return (
					<button
						key={column}
						type="button"
						data-column={column}
						className={`values-row ${selectedColumn === column ? "selected" : ""} ${columnIssues ? "has-issue" : ""} ${editedSet.has(column) ? "edited" : ""}`}
						onClick={() => onSelect(column)}
					>
						<span className="values-col truncate" title={column}>
							{column}
						</span>
						<span className={`values-val mono ${value ? "" : "blank"}`}>{value || "blank"}</span>
						{columnIssues && <span className="values-issue">{columnIssues.map((item) => item.msg).join("; ")}</span>}
					</button>
				);
			})}
		</div>
	);
}
