import { useEffect, useState } from "react";

/** Hash routes keep the static UI working from the local agent and GitHub Pages. */
export type Route = { path: string[]; query: URLSearchParams; raw: string };

function parse(hash: string): Route {
	const cleaned = hash.replace(/^#\/?/, "");
	const [pathPart, queryPart = ""] = cleaned.split("?");
	const path = pathPart.split("/").filter(Boolean).map((segment) => decodeURIComponent(segment));
	return { path: path.length ? path : ["process"], query: new URLSearchParams(queryPart), raw: cleaned };
}

export function useRoute(): Route {
	const [route, setRoute] = useState<Route>(() => parse(window.location.hash));
	useEffect(() => {
		const onChange = () => setRoute(parse(window.location.hash));
		window.addEventListener("hashchange", onChange);
		return () => window.removeEventListener("hashchange", onChange);
	}, []);
	return route;
}

export function href(path: string, query?: Record<string, string | number | undefined | null>): string {
	const params = query
		? new URLSearchParams(
				Object.entries(query)
					.filter(([, value]) => value !== undefined && value !== null && value !== "")
					.map(([key, value]) => [key, String(value)]),
			).toString()
		: "";
	return `#/${path.replace(/^\//, "")}${params ? `?${params}` : ""}`;
}

export function navigate(path: string, query?: Record<string, string | number | undefined | null>, replace = false): void {
	const target = href(path, query);
	if (replace) {
		window.history.replaceState(null, "", target);
		window.dispatchEvent(new HashChangeEvent("hashchange"));
	} else {
		window.location.hash = target;
	}
}
