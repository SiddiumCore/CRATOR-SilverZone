import "../styles/guide.css";
import { Component, ErrorInfo, Fragment, KeyboardEvent as ReactKeyboardEvent, MouseEvent as ReactMouseEvent, ReactNode, useCallback, useEffect, useLayoutEffect, useMemo, useRef, useState } from "react";
import { ArrowElbowDownLeft, ArrowLeft, ArrowRight, ArrowUp, BookOpen, CaretRight, FileText, Files, House, ListBullets, MagnifyingGlass, Printer, X } from "@phosphor-icons/react";
import { ImageLightbox } from "../components/ImageLightbox";
import { href, type Route } from "../lib/router";
import { useApp } from "../lib/store";
import { Button, IconButton, Menu, Notice } from "../ui";
import { chapterFigures, GUIDE, resolveTarget, shotUrl } from "./content";
import { guideHref, guideReturn } from "./GuideLink";
import { guideOpened } from "../api/usage";
import { ChapterBody, ChapterIcon, Keys, type RenderContext } from "./markdown";
import type { Chapter, Topic } from "./parse";
import { highlighter, markParts, search, snippet, suggestions, type Hit, type Part, type SearchResult } from "./search";

/*
 * The guide screen (#/guide). URL:
 *   #/guide            the guide home (chapter cards)
 *   #/guide?s=<id>     a chapter, or a section of it (scrolls to it and highlights it briefly)
 *   #/guide?q=<words>  search results (the box writes ?q= as you type, replacing the history entry)
 * Opening a search result is a new history entry, so Back returns to the results.
 */

const SEARCH_DELAY = 90;
const FLASH_MS = 1700;
const HIT_MS = 3400;
/** Space kept above a heading scrolled to the top. */
const HEADING_GAP = 20;
/** How long a jump to a section keeps the heading in place while screenshots above it load. */
const SETTLE_MS = 3000;

type LinkProps = { href: string; onClick: (event: ReactMouseEvent) => void };

function reducedMotion(): boolean {
	return window.matchMedia?.("(prefers-reduced-motion: reduce)").matches ?? false;
}

/** Resolve once every screenshot in `root` has loaded (or failed), or after `timeout`. */
function waitForImages(root: HTMLElement | null, timeout = 4000): Promise<void> {
	return new Promise((resolve) => {
		// One frame later React has switched the screenshots to eager loading.
		window.requestAnimationFrame(() => {
			const pending = Array.from(root?.querySelectorAll("img") ?? []).filter((image) => !image.complete);
			if (!pending.length) {
				resolve();
				return;
			}
			let left = pending.length;
			const timer = window.setTimeout(resolve, timeout);
			const settle = () => {
				left -= 1;
				if (left > 0) return;
				window.clearTimeout(timer);
				resolve();
			};
			for (const image of pending) {
				image.addEventListener("load", settle, { once: true });
				image.addEventListener("error", settle, { once: true });
			}
		});
	});
}

export function GuidePage({ route }: { route: Route }) {
	const { toast, licence } = useApp();
	const initialQuery = route.query.get("q") ?? "";
	const [input, setInput] = useState(initialQuery);
	const [query, setQuery] = useState(initialQuery);
	const [active, setActive] = useState(0);
	const [target, setTarget] = useState<{ id: string | null; n: number }>(() => ({ id: route.query.get("s"), n: 0 }));
	const [current, setCurrent] = useState<string | null>(null);
	const [flash, setFlash] = useState<string | null>(null);
	const [hit, setHit] = useState<{ topic: string; pattern: RegExp } | null>(null);
	const [lightbox, setLightbox] = useState<number | null>(null);
	const [navOpen, setNavOpen] = useState(false);
	const [folded, setFolded] = useState<Record<string, boolean>>({});
	const [printing, setPrinting] = useState<"chapter" | "all" | null>(null);
	// Ctrl+P prints the chapter through the same path as the Print menu, so lazy screenshots load first.
	useEffect(() => {
		const onKey = (event: KeyboardEvent) => {
			if ((event.ctrlKey || event.metaKey) && !event.shiftKey && !event.altKey && event.key.toLowerCase() === "p") {
				event.preventDefault();
				setPrinting((current) => current ?? "chapter");
			}
		};
		window.addEventListener("keydown", onKey, true);
		return () => window.removeEventListener("keydown", onKey, true);
	}, []);

	const place = useMemo(() => resolveTarget(target.id), [target.id]);
	const chapter = place?.chapter ?? null;
    useEffect(() => {
        if (chapter && licence?.enforced) void guideOpened(chapter.id).catch(() => void 0);
    }, [chapter?.id, licence?.enforced]);
	const showResults = query.trim() !== "";

	const scrollRef = useRef<HTMLDivElement>(null);
	const navRef = useRef<HTMLElement>(null);
	const inputRef = useRef<HTMLInputElement>(null);
	const printRef = useRef<HTMLDivElement>(null);
	const typingTimer = useRef<number | undefined>(undefined);
	const pendingTerms = useRef<string[] | null>(null);
	const spyLock = useRef(0);
	const lastChapter = useRef<string | null>(null);
	const seenRoute = useRef(route);
	const targetRef = useRef(target);
	targetRef.current = target;
	const overlayOpen = useRef(false);
	overlayOpen.current = lightbox !== null;
	const navOpenRef = useRef(navOpen);
	navOpenRef.current = navOpen;
	const printingRef = useRef(printing);
	printingRef.current = printing;

	// Print styles apply only while the guide is on screen.
	useEffect(() => {
		document.documentElement.classList.add("gd-open");
		return () => document.documentElement.classList.remove("gd-open");
	}, []);

	useEffect(() => () => window.clearTimeout(typingTimer.current), []);

	const applyQuery = useCallback((value: string) => {
		setQuery(value);
		setActive(0);
	}, []);

	/** Write the search into the address bar without a new history entry (and without a route change). */
	const replaceUrl = useCallback((value: string) => {
		const words = value.trim();
		const next = words ? href("guide", { q: words }) : guideHref(targetRef.current.id);
		if (window.location.hash !== next) window.history.replaceState(window.history.state, "", next);
	}, []);

	// Back/Forward, links and F1 change the route: follow it.
	useEffect(() => {
		if (seenRoute.current === route) return;
		seenRoute.current = route;
		window.clearTimeout(typingTimer.current);
		const words = route.query.get("q") ?? "";
		const id = route.query.get("s");
		setInput(words);
		applyQuery(words);
		if (id || !words) setTarget((previous) => ({ id, n: previous.n + 1 }));
	}, [route, applyQuery]);

	const go = useCallback(
		(id: string | null) => {
			setNavOpen(false);
			const next = guideHref(id);
			if (window.location.hash !== next) {
				window.location.hash = next;
				return;
			}
			// Same address (e.g. the section link clicked again): no route change, so apply it here.
			window.clearTimeout(typingTimer.current);
			setInput("");
			applyQuery("");
			setTarget((previous) => ({ id, n: previous.n + 1 }));
		},
		[applyQuery],
	);

	const linkTo = useCallback(
		(id: string | null): LinkProps => ({
			href: guideHref(id),
			onClick: (event: ReactMouseEvent) => {
				// Ctrl/Shift/middle click keep the browser's own behaviour (new tab or window).
				if (event.button !== 0 || event.ctrlKey || event.metaKey || event.shiftKey || event.altKey) return;
				event.preventDefault();
				go(id);
			},
		}),
		[go],
	);

	const onInput = useCallback(
		(value: string) => {
			setInput(value);
			window.clearTimeout(typingTimer.current);
			if (!value.trim()) {
				applyQuery("");
				replaceUrl("");
				return;
			}
			typingTimer.current = window.setTimeout(() => {
				applyQuery(value);
				replaceUrl(value);
			}, SEARCH_DELAY);
		},
		[applyQuery, replaceUrl],
	);

	const focusSearch = useCallback(() => {
		const box = inputRef.current;
		if (!box) return;
		box.focus();
		box.select();
	}, []);

	const suggest = useCallback(
		(word: string) => {
			window.clearTimeout(typingTimer.current);
			setInput(word);
			applyQuery(word);
			replaceUrl(word);
			inputRef.current?.focus();
		},
		[applyQuery, replaceUrl],
	);

	const results = useMemo(() => (showResults ? search(query) : null), [query, showResults]);

	const openResult = useCallback(
		(result: Hit) => {
			window.clearTimeout(typingTimer.current);
			pendingTerms.current = result.terms;
			// Keep the search in the current history entry: Back returns to these results.
			replaceUrl(inputRef.current?.value ?? query);
			go(result.entry.id);
		},
		[go, query, replaceUrl],
	);

	const onSearchKey = (event: ReactKeyboardEvent<HTMLInputElement>) => {
		if (event.key === "Escape") {
			event.preventDefault();
			if (input) onInput("");
			else event.currentTarget.blur();
			return;
		}
		if (event.nativeEvent.isComposing) return;
		if (event.key !== "ArrowDown" && event.key !== "ArrowUp" && event.key !== "Enter") return;
		// Typing faster than the short search delay: use what is in the box now.
		let list = results?.hits ?? [];
		let at = active;
		if (input.trim() !== query.trim()) {
			window.clearTimeout(typingTimer.current);
			applyQuery(input);
			replaceUrl(input);
			list = input.trim() ? search(input).hits : [];
			at = 0;
		}
		if (!list.length) return;
		event.preventDefault();
		if (event.key === "Enter") openResult(list[Math.min(at, list.length - 1)]);
		else setActive(event.key === "ArrowDown" ? Math.min(list.length - 1, at + 1) : Math.max(0, at - 1));
	};

	useEffect(() => {
		if (showResults) document.getElementById(`gd-result-${active}`)?.scrollIntoView({ block: "nearest" });
	}, [active, showResults]);

	/**
	 * Close the guide: back to the screen it was opened from in this tab (one step back in
	 * history when the reader stayed on the first guide page, which also restores that page);
	 * a guide opened in its own tab (from an editor or the answer key) closes that tab.
	 */
	const closeGuide = useCallback(() => {
		const opener = guideReturn();
		if (opener) {
			if (opener.steps === 1 && window.history.length > 1) window.history.back();
			else window.location.hash = opener.hash;
			return;
		}
		window.close();
		// Browsers only let a page close a tab it opened; otherwise go to the start screen.
		window.setTimeout(() => {
			if (!window.closed) window.location.hash = href("process");
		}, 200);
	}, []);

	// "/" or Ctrl+K: search. Esc closes the chapter list on narrow windows, else the guide.
	// (The search box, an open menu, the large screenshot view and dialogs take Esc first.)
	useEffect(() => {
		const onKey = (event: KeyboardEvent) => {
			if (event.defaultPrevented || overlayOpen.current) return;
			const element = event.target as HTMLElement | null;
			const typing = Boolean(element?.closest?.("input, textarea, select, [contenteditable='true']"));
			const mod = event.ctrlKey || event.metaKey;
			if (mod && !event.altKey && !event.shiftKey && event.key.toLowerCase() === "k") {
				event.preventDefault();
				focusSearch();
			} else if (event.key === "/" && !mod && !event.altKey && !typing) {
				event.preventDefault();
				focusSearch();
			} else if (event.key === "Escape" && !mod && !event.altKey && !event.shiftKey) {
				if (navOpenRef.current) setNavOpen(false);
				else if (!typing && !document.querySelector(".menu") && !printingRef.current) {
					event.preventDefault();
					closeGuide();
				}
			}
		};
		window.addEventListener("keydown", onKey);
		return () => window.removeEventListener("keydown", onKey);
	}, [focusSearch, closeGuide]);

	// Scroll to the chapter or section asked for; flash its heading and mark the searched words.
	useLayoutEffect(() => {
		const scroller = scrollRef.current;
		const chapterId = place?.chapter.id ?? null;
		const anchor = place?.sub?.id ?? place?.section?.id ?? null;
		const sameChapter = target.n > 0 && lastChapter.current === chapterId;
		lastChapter.current = chapterId;
		const terms = pendingTerms.current;
		pendingTerms.current = null;
		if (!scroller) return;
		const behavior: ScrollBehavior = sameChapter && !reducedMotion() ? "smooth" : "auto";
		let frame = 0;
		let release = () => {};
		if (!anchor) {
			spyLock.current = 0;
			scroller.scrollTo({ top: 0, behavior });
			setCurrent(null);
		} else {
			const heading = scroller.querySelector<HTMLElement>(`[data-anchor="${CSS.escape(anchor)}"]`);
			if (heading) {
				// Keep the spy on this heading while a smooth scroll is still moving.
				spyLock.current = performance.now() + (behavior === "smooth" ? 900 : 150);
				// Only the reading column scrolls (scrollIntoView could also shift the app frame).
				const headingTop = () => Math.max(0, heading.getBoundingClientRect().top - scroller.getBoundingClientRect().top + scroller.scrollTop - HEADING_GAP);
				scroller.scrollTo({ top: headingTop(), behavior });
				setCurrent(anchor);
				setFlash(null);
				frame = window.requestAnimationFrame(() => setFlash(anchor));
				// Screenshots load lazily and have no size until they do: one loading above the heading
				// pushes it down. Keep the heading in place while they load, until the reader scrolls.
				const onLoad = (event: Event) => {
					if (event.target instanceof HTMLImageElement) {
						spyLock.current = performance.now() + 150;
						scroller.scrollTo({ top: headingTop(), behavior: "auto" });
					}
				};
				const stop = () => release();
				const timer = window.setTimeout(stop, SETTLE_MS);
				scroller.addEventListener("load", onLoad, true);
				for (const kind of ["wheel", "pointerdown", "keydown", "touchstart"]) scroller.addEventListener(kind, stop, { passive: true });
				release = () => {
					window.clearTimeout(timer);
					scroller.removeEventListener("load", onLoad, true);
					for (const kind of ["wheel", "pointerdown", "keydown", "touchstart"]) scroller.removeEventListener(kind, stop);
				};
			}
		}
		if (terms && chapterId) {
			const pattern = highlighter(terms);
			setHit(pattern ? { topic: anchor ?? chapterId, pattern } : null);
			// Opened from the search box: reading keys (arrows, Page Down) now scroll the chapter.
			scroller.focus({ preventScroll: true });
		}
		return () => {
			window.cancelAnimationFrame(frame);
			release();
		};
	}, [target]); // eslint-disable-line react-hooks/exhaustive-deps

	useEffect(() => {
		if (!flash) return;
		const timer = window.setTimeout(() => setFlash(null), FLASH_MS);
		return () => window.clearTimeout(timer);
	}, [flash]);

	useEffect(() => {
		if (!hit) return;
		const timer = window.setTimeout(() => setHit(null), HIT_MS);
		return () => window.clearTimeout(timer);
	}, [hit]);

	// "On this page" follows the reading position.
	useEffect(() => {
		const scroller = scrollRef.current;
		if (!scroller || !chapter) return;
		const headings = Array.from(scroller.querySelectorAll<HTMLElement>("[data-anchor]"));
		let frame = 0;
		const update = () => {
			frame = 0;
			if (performance.now() < spyLock.current) return;
			const line = scroller.getBoundingClientRect().top + 120;
			let found: string | null = null;
			for (const heading of headings) {
				if (heading.getBoundingClientRect().top <= line) found = heading.dataset.anchor ?? null;
				else break;
			}
			// At the very end the last short sections can never reach the top.
			if (headings.length && scroller.scrollTop > 0 && scroller.scrollTop + scroller.clientHeight >= scroller.scrollHeight - 2) found = headings[headings.length - 1].dataset.anchor ?? found;
			setCurrent(found);
		};
		const onScroll = () => {
			if (!frame) frame = window.requestAnimationFrame(update);
		};
		scroller.addEventListener("scroll", onScroll, { passive: true });
		return () => {
			scroller.removeEventListener("scroll", onScroll);
			window.cancelAnimationFrame(frame);
		};
	}, [chapter]);

	// The open chapter's sections show in the list (unless folded by hand) and stay in view.
	useEffect(() => {
		if (!chapter) return;
		setFolded((previous) => {
			if (!(chapter.id in previous)) return previous;
			const next = { ...previous };
			delete next[chapter.id];
			return next;
		});
		const list = navRef.current;
		const row = list?.querySelector<HTMLElement>(".gd-nav-chapter.current");
		if (list && row) {
			const top = row.getBoundingClientRect().top - list.getBoundingClientRect().top;
			if (top < 0 || top > list.clientHeight - 40) list.scrollTop += top - 60;
		}
	}, [chapter]);

	const currentSection = useMemo(() => {
		if (!chapter || !current) return null;
		return chapter.sections.find((section) => section.id === current || section.subs.some((sub) => sub.id === current))?.id ?? null;
	}, [chapter, current]);

	// Long lists (chapter list, "On this page") keep the current entry in view.
	useEffect(() => {
		const reveal = (list: HTMLElement | null | undefined) => {
			const item = list?.querySelector<HTMLElement>("[aria-current]");
			if (!list || !item || list.scrollHeight <= list.clientHeight) return;
			const top = item.getBoundingClientRect().top - list.getBoundingClientRect().top;
			if (top < 0 || top + item.offsetHeight > list.clientHeight) list.scrollTop += top - list.clientHeight / 3;
		};
		reveal(navRef.current);
		reveal(scrollRef.current?.querySelector<HTMLElement>(".gd-toc-list"));
	}, [current, currentSection]);

	// Screenshots of the open chapter, for the lightbox (only the ones that exist).
	const figures = useMemo(() => (chapter ? chapterFigures(chapter).filter((figure) => shotUrl(figure.id)) : []), [chapter]);
	const figuresRef = useRef(figures);
	figuresRef.current = figures;
	const lightboxItems = useMemo(() => figures.map((figure, index) => ({ id: `${figure.id}#${index}`, src: shotUrl(figure.id) as string, title: figure.alt || figure.id })), [figures]);
	const openShot = useCallback((id: string) => {
		const index = figuresRef.current.findIndex((figure) => figure.id === id);
		if (index >= 0) setLightbox(index);
	}, []);

	const copyLink = useCallback(
		(topic: Topic) => {
			const url = `${window.location.href.split("#")[0]}${guideHref(topic.id)}`;
			const copied = () => toast("success", "Link copied", topic.title);
			const fallback = () => {
				const area = document.createElement("textarea");
				area.value = url;
				area.setAttribute("readonly", "");
				area.style.position = "fixed";
				area.style.opacity = "0";
				document.body.appendChild(area);
				area.select();
				let ok = false;
				try {
					ok = document.execCommand("copy");
				} catch {
					ok = false;
				}
				area.remove();
				if (ok) copied();
				else toast("error", "Could not copy the link", url);
			};
			if (navigator.clipboard?.writeText) navigator.clipboard.writeText(url).then(copied, fallback);
			else fallback();
		},
		[toast],
	);

	const base = useMemo<RenderContext>(() => ({ hl: null, go: (id: string) => go(id), shotUrl, openShot, eager: printing !== null }), [go, openShot, printing]);

	// Print: load every screenshot first, print, then put the screen back.
	useEffect(() => {
		if (!printing) return;
		const root = document.documentElement;
		const mode = printing === "all" ? "gd-printing-all" : "gd-printing-chapter";
		root.classList.add(mode);
		let cancelled = false;
		let finished = false;
		const finish = () => {
			if (finished) return;
			finished = true;
			root.classList.remove(mode);
			setPrinting(null);
		};
		window.addEventListener("afterprint", finish);
		void waitForImages(printing === "all" ? printRef.current : scrollRef.current).then(() => {
			if (cancelled) return;
			window.print();
			finish();
		});
		return () => {
			cancelled = true;
			window.removeEventListener("afterprint", finish);
			root.classList.remove(mode);
		};
	}, [printing]);

	const toggleChapter = (item: Chapter, open: boolean) => setFolded((previous) => ({ ...previous, [item.id]: open }));

	const activeOption = showResults && results?.hits.length ? `gd-result-${Math.min(active, results.hits.length - 1)}` : undefined;

	return (
		<div className="page full gd-page">
			<header className="topbar gd-topbar">
				<div className="topbar-title">
					<IconButton className="gd-nav-toggle" label={navOpen ? "Hide chapters" : "Show chapters"} aria-expanded={navOpen} aria-controls="gd-nav" tipSide="bottom" onClick={() => setNavOpen((open) => !open)}>
						<ListBullets size={17} />
					</IconButton>
					<h1>Guide</h1>
					{chapter && (
						<span className="crumb gd-top-crumb truncate" title={chapter.title}>
							{chapter.title}
						</span>
					)}
				</div>
				<div className="gd-search" role="search">
					<MagnifyingGlass size={16} aria-hidden />
					<input
						ref={inputRef}
						className="input gd-search-input"
						value={input}
						onChange={(event) => onInput(event.target.value)}
						onKeyDown={onSearchKey}
						placeholder="Search the guide"
						aria-label="Search the guide"
						role="combobox"
						aria-expanded={showResults}
						aria-controls="gd-results"
						aria-activedescendant={activeOption}
						aria-autocomplete="list"
						autoComplete="off"
						spellCheck={false}
						enterKeyHint="search"
					/>
					{input ? (
						<IconButton
							label="Clear search"
							data-tip-key="Esc"
							size="sm"
							onClick={() => {
								onInput("");
								inputRef.current?.focus();
							}}
						>
							<X size={14} />
						</IconButton>
					) : (
						<kbd className="gd-search-key" aria-hidden>
							/
						</kbd>
					)}
				</div>
				<div className="topbar-actions">
					<Menu
						trigger={(props) => (
							<Button size="sm" icon={<Printer size={15} />} {...props}>
								<span className="gd-print-label">Print</span>
							</Button>
						)}
					>
						{(close) => (
							<>
								<button type="button" disabled={!chapter} onClick={() => (close(), setPrinting("chapter"))}>
									<FileText size={15} /> Print this chapter
								</button>
								<button type="button" disabled={!GUIDE.chapters.length} onClick={() => (close(), setPrinting("all"))}>
									<Files size={15} /> Print the whole guide
								</button>
							</>
						)}
					</Menu>
				</div>
			</header>

			<div className={`gd-body ${navOpen ? "nav-open" : ""}`}>
				<nav id="gd-nav" ref={navRef} className="gd-nav" aria-label="Guide chapters">
					<a className="gd-nav-home" aria-current={!chapter ? "page" : undefined} {...linkTo(null)}>
						<span className="gd-nav-icon">
							<House size={16} />
						</span>
						Overview
					</a>
					<div className="gd-nav-heading">Chapters</div>
					{GUIDE.chapters.map((item) => {
						const isCurrent = item.id === chapter?.id;
						const open = folded[item.id] ?? isCurrent;
						return (
							<div key={item.file} className={`gd-nav-chapter ${isCurrent ? "current" : ""}`}>
								<div className="gd-nav-row">
									<a className="gd-nav-link" aria-current={isCurrent && !currentSection ? "page" : undefined} {...linkTo(item.id)}>
										<span className="gd-nav-icon">
											<ChapterIcon name={item.icon} size={16} />
										</span>
										<span className="gd-nav-label">{item.title}</span>
									</a>
									{item.sections.length > 0 && (
										<button type="button" className="gd-nav-caret" aria-expanded={open} aria-label={open ? `Hide the sections of ${item.title}` : `Show the sections of ${item.title}`} onClick={() => toggleChapter(item, !open)}>
											<CaretRight size={12} weight="bold" />
										</button>
									)}
								</div>
								{open && item.sections.length > 0 && (
									<ul className="gd-nav-sections">
										{item.sections.map((section, index) => (
											<li key={index}>
												<a className="gd-nav-section" aria-current={isCurrent && section.id === currentSection ? "location" : undefined} {...linkTo(section.id)}>
													{section.title}
												</a>
											</li>
										))}
									</ul>
								)}
							</div>
						);
					})}
				</nav>
				<div className="gd-nav-backdrop" onClick={() => setNavOpen(false)} aria-hidden />

				<div className="gd-main">
					<div ref={scrollRef} className={`gd-scroll ${showResults ? "covered" : ""}`} tabIndex={-1}>
						{chapter ? (
							<div className="gd-columns">
								<Article chapter={chapter} base={base} hit={hit} flash={flash} linkTo={linkTo} onCopy={copyLink} current={current} />
								<OnThisPage chapter={chapter} current={current} linkTo={linkTo} onTop={() => scrollRef.current?.scrollTo({ top: 0, behavior: reducedMotion() ? "auto" : "smooth" })} />
							</div>
						) : (
							<Home linkTo={linkTo} onSuggest={suggest} />
						)}
					</div>
					{showResults && results && (
						<div className="gd-results-pane" id="gd-results">
							<Results result={results} query={query} active={active} onActive={setActive} onOpen={openResult} onSuggest={suggest} />
						</div>
					)}
				</div>
			</div>

			{printing === "all" && (
				<div ref={printRef} className="gd-print-all" aria-hidden>
					<section className="gd-print-cover">
						<h1>CRATOR guide</h1>
						<ol>
							{GUIDE.chapters.map((item) => (
								<li key={item.file}>
									<strong>{item.title}</strong>
									{item.summary && <span>{item.summary}</span>}
								</li>
							))}
						</ol>
					</section>
					{GUIDE.chapters.map((item) => (
						<article key={item.file} className="gd-article gd-print-chapter">
							<header className="gd-head">
								<h1>{item.title}</h1>
							</header>
							{item.summary && <p className="gd-lede">{item.summary}</p>}
							<ChapterBody chapter={item} base={base} hl={null} hlTopic={null} flash={null} withIds={false} onCopy={copyLink} />
						</article>
					))}
				</div>
			)}

			{lightbox !== null && lightboxItems.length > 0 && (
				<ImageLightbox items={lightboxItems} index={Math.min(lightbox, lightboxItems.length - 1)} onIndexChange={setLightbox} onClose={() => setLightbox(null)} details={() => <span className="xsmall muted">{chapter?.title}</span>} />
			)}
		</div>
	);
}

// ------------------------------------------------------------------ chapter

function Article({ chapter, base, hit, flash, linkTo, onCopy, current }: { chapter: Chapter; base: RenderContext; hit: { topic: string; pattern: RegExp } | null; flash: string | null; linkTo: (id: string | null) => LinkProps; onCopy: (topic: Topic) => void; current: string | null }) {
	const index = GUIDE.chapters.indexOf(chapter);
	const previous = index > 0 ? GUIDE.chapters[index - 1] : null;
	const next = index >= 0 && index < GUIDE.chapters.length - 1 ? GUIDE.chapters[index + 1] : null;
	return (
		<article className="gd-article" aria-labelledby="gd-chapter-title">
			<nav className="gd-crumbs" aria-label="Breadcrumb">
				<a {...linkTo(null)}>Guide</a>
				<CaretRight size={11} weight="bold" aria-hidden />
				<span aria-current="page">{chapter.title}</span>
			</nav>
			<header className="gd-head">
				<span className="gd-head-icon" aria-hidden>
					<ChapterIcon name={chapter.icon} size={22} />
				</span>
				<h1 id="gd-chapter-title">{chapter.title}</h1>
			</header>
			{chapter.summary && <p className="gd-lede">{chapter.summary}</p>}
			{chapter.sections.length > 1 && (
				<details className="gd-toc-inline">
					<summary>
						<CaretRight size={12} weight="bold" aria-hidden />
						On this page
						<span className="gd-toc-count num">{chapter.sections.length}</span>
					</summary>
					<ul>
						{chapter.sections.map((section, index) => (
							<li key={index}>
								<a className="gd-toc-link" aria-current={current === section.id || section.subs.some((sub) => sub.id === current) ? "location" : undefined} {...linkTo(section.id)}>
									{section.title}
								</a>
							</li>
						))}
					</ul>
				</details>
			)}
			<ArticleBoundary key={chapter.id}>
				<div className="gd-content">
					<ChapterBody chapter={chapter} base={base} hl={hit?.pattern ?? null} hlTopic={hit?.topic ?? null} flash={flash} withIds onCopy={onCopy} />
				</div>
			</ArticleBoundary>
			{(previous || next) && (
				<nav className="gd-pager" aria-label="Other chapters">
					{previous && (
						<a className="gd-pager-link previous" {...linkTo(previous.id)}>
							<span className="gd-pager-dir">
								<ArrowLeft size={13} weight="bold" aria-hidden /> Previous
							</span>
							<span className="gd-pager-title">{previous.title}</span>
						</a>
					)}
					{next && (
						<a className="gd-pager-link next" {...linkTo(next.id)}>
							<span className="gd-pager-dir">
								Next <ArrowRight size={13} weight="bold" aria-hidden />
							</span>
							<span className="gd-pager-title">{next.title}</span>
						</a>
					)}
				</nav>
			)}
		</article>
	);
}

function OnThisPage({ chapter, current, linkTo, onTop }: { chapter: Chapter; current: string | null; linkTo: (id: string | null) => LinkProps; onTop: () => void }) {
	if (!chapter.sections.length) return <aside className="gd-toc" />;
	return (
		<aside className="gd-toc" aria-label="On this page">
			<div className="gd-toc-title">On this page</div>
			<ul className="gd-toc-list">
				{chapter.sections.map((section, index) => (
					<li key={index}>
						<a className="gd-toc-link" aria-current={current === section.id ? "location" : undefined} {...linkTo(section.id)}>
							{section.title}
						</a>
						{section.subs.length > 0 && (
							<ul>
								{section.subs.map((sub, subIndex) => (
									<li key={subIndex}>
										<a className="gd-toc-link sub" aria-current={current === sub.id ? "location" : undefined} {...linkTo(sub.id)}>
											{sub.title}
										</a>
									</li>
								))}
							</ul>
						)}
					</li>
				))}
			</ul>
			<button type="button" className="gd-toc-top" onClick={onTop}>
				<ArrowUp size={13} weight="bold" aria-hidden /> Back to top
			</button>
		</aside>
	);
}

/** One broken chapter must not take the guide down: the list and search keep working. */
class ArticleBoundary extends Component<{ children: ReactNode }, { error: Error | null }> {
	state: { error: Error | null } = { error: null };

	static getDerivedStateFromError(error: Error) {
		return { error };
	}

	componentDidCatch(error: Error, info: ErrorInfo) {
		console.error("Guide chapter could not be shown", error, info.componentStack);
	}

	render() {
		if (!this.state.error) return this.props.children;
		return (
			<Notice tone="error" title="This chapter could not be shown">
				Pick another chapter, or search the guide.
			</Notice>
		);
	}
}

// --------------------------------------------------------------------- home

function Home({ linkTo, onSuggest }: { linkTo: (id: string | null) => LinkProps; onSuggest: (word: string) => void }) {
	const words = useMemo(() => suggestions(), []);
	return (
		<div className="gd-home">
			<div className="gd-home-head">
				<span className="gd-eyebrow">
					<BookOpen size={14} weight="bold" aria-hidden /> CRATOR guide
				</span>
				<h1>Every screen, button and option, explained</h1>
				<p className="gd-lede">Search above for a button, an option or a task, or open a chapter below. Each chapter walks through one screen with examples.</p>
				{words.length > 0 && (
					<div className="gd-suggest">
						<span>Try</span>
						{words.map((word) => (
							<button key={word} type="button" className="chip" onClick={() => onSuggest(word)}>
								{word}
							</button>
						))}
					</div>
				)}
			</div>
			{GUIDE.chapters.length ? (
				<div className="gd-cards">
					{GUIDE.chapters.map((item) => (
						<a key={item.file} className="gd-card" {...linkTo(item.id)}>
							<span className="gd-card-icon" aria-hidden>
								<ChapterIcon name={item.icon} size={20} />
							</span>
							<span className="gd-card-body">
								<span className="gd-card-title">{item.title}</span>
								{item.summary && <span className="gd-card-summary">{item.summary}</span>}
								<span className="gd-card-meta">
									{item.sections.length} {item.sections.length === 1 ? "topic" : "topics"}
								</span>
							</span>
						</a>
					))}
				</div>
			) : (
				<p className="gd-lede">The guide has no chapters yet.</p>
			)}
			<div className="gd-tips">
				<span>
					<Keys keys={["F1"]} /> opens the chapter for the screen you are on
				</span>
				<span>
					<Keys keys={["/"]} /> or <Keys keys={["Ctrl", "K"]} /> searches the guide
				</span>
				<span>
					<Printer size={15} aria-hidden /> <strong>Print</strong> makes a paper or PDF copy
				</span>
			</div>
		</div>
	);
}

// ------------------------------------------------------------------ results

function PartsText({ parts }: { parts: Part[] }) {
	return (
		<>
			{parts.map((part, index) =>
				part.hit ? (
					<mark key={index} className="gd-match">
						{part.text}
					</mark>
				) : (
					<Fragment key={index}>{part.text}</Fragment>
				),
			)}
		</>
	);
}

function Results({ result, query, active, onActive, onOpen, onSuggest }: { result: SearchResult; query: string; active: number; onActive: (index: number) => void; onOpen: (hit: Hit) => void; onSuggest: (word: string) => void }) {
	const words = useMemo(() => suggestions(), []);
	const rows = useMemo(
		() =>
			result.hits.map((item) => {
				const pattern = highlighter(item.terms);
				return { item, title: markParts(item.entry.title, pattern), extract: snippet(item.entry.text, item.terms) };
			}),
		[result],
	);
	if (!result.hits.length) {
		return (
			<div className="gd-results-empty" role="status">
				<div className="empty-icon" aria-hidden>
					<MagnifyingGlass size={22} />
				</div>
				<h2>No results for “{query.trim()}”</h2>
				<p>Check the spelling, use fewer words, or try a word you see on the screen.</p>
				{words.length > 0 && (
					<div className="gd-suggest center">
						<span>Try</span>
						{words.map((word) => (
							<button key={word} type="button" className="chip" onClick={() => onSuggest(word)}>
								{word}
							</button>
						))}
					</div>
				)}
			</div>
		);
	}
	return (
		<div className="gd-results">
			<div className="gd-results-head">
				<span role="status">
					<span className="gd-results-count">
						{result.total} {result.total === 1 ? "result" : "results"}
					</span>{" "}
					for “{query.trim()}”{result.total > result.hits.length ? ` (best ${result.hits.length} shown)` : ""}
				</span>
				<span className="gd-results-keys">
					<Keys keys={["↑"]} />
					<Keys keys={["↓"]} /> move <Keys keys={["Enter"]} /> open <Keys keys={["Esc"]} /> clear
				</span>
			</div>
			{result.partial && <p className="gd-results-note">No topic has all of these words. These have most of them.</p>}
			<div className="gd-result-list" role="listbox" aria-label="Search results">
				{rows.map(({ item, title, extract }, index) => (
					<div
						key={item.entry.order}
						id={`gd-result-${index}`}
						role="option"
						aria-selected={index === active}
						className="gd-result"
						onMouseMove={() => index !== active && onActive(index)}
						onClick={() => onOpen(item)}
					>
						<span className="gd-result-icon" aria-hidden>
							<ChapterIcon name={item.entry.chapter.icon} size={16} />
						</span>
						<span className="gd-result-main">
							<span className="gd-result-crumbs">{item.entry.crumbs.length ? item.entry.crumbs.join(" › ") : "Chapter"}</span>
							<span className="gd-result-title">
								<PartsText parts={title} />
							</span>
							{extract.length > 0 && (
								<span className="gd-result-snippet">
									<PartsText parts={extract} />
								</span>
							)}
						</span>
						<span className="gd-result-go" aria-hidden>
							<ArrowElbowDownLeft size={15} />
						</span>
					</div>
				))}
			</div>
		</div>
	);
}
