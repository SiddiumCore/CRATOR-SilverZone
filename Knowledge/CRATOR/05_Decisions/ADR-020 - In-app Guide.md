---
type: decision
status: accepted
platforms: [shared]
last_verified: 2026-10-04
tags: [crator, decision/adr, guide, documentation, ui]
---

# ADR-020 — In-app Guide

- Status: accepted
- Date: 2026-10-04 (owner review round 3, `c6863d7`; UI build `4504a90`)
- Platforms: shared (web UI; Mac checks in [[mac_updates]] CHG-20261004-02)

## Context

The generic platform has many screens, editors and options (Process, Results,
Evaluate, Templates, drawer, designer, printing, Tools, Settings). Its users are
teachers, exam coordinators and office staff, not developers. The owner asked
for a guide inside the app that explains every screen, button and option with
pictures, can be searched, works offline on the local agent, and never makes a
user lose unsaved editor or grading work to read it.

## Decision

- **Content is Markdown in the repository**: one file per chapter in
  `web/src/guide/content/NN-<chapter-id>.md` (14 chapters, `00-using-the-guide`
  to `13-reference`), with front matter (`id`, `title`, `icon`, `summary`,
  `keywords`) and `##`/`###` sections carrying explicit `{#id}` anchors. The
  format contract and authoring steps live in
  [[Knowledge/CRATOR/04_Runbooks/In-app Guide Authoring|In-app Guide Authoring]].
- **In-house parser and renderer, no Markdown library**: `web/src/guide/parse.ts`
  parses the subset (paragraphs, emphasis, code, links, lists, pipe tables, key
  caps `[[Ctrl+S]]`, callouts `> [!TIP]`, screenshots `![caption](shot:id)`,
  keywords comments) into a tree with pure functions that never throw; anything
  unrecognised stays plain text. `web/src/guide/markdown.tsx` renders the tree
  as React elements (no `innerHTML`), so chapter text cannot inject HTML. Links
  are `guide:<id>`, `app:<route>` or `https:`.
- **Search** (`web/src/guide/search.ts`): one entry per chapter introduction,
  `##` section and `###` sub-section, indexed on the first search; title and
  keyword words weigh most, then the parent section, then the text; prefix
  matching, light stemming and one typo for words of 5+ letters (two for 9+).
  `/` or Ctrl/Cmd+K focuses the search box; the words go into the address as
  `#/guide?q=…` without new history entries.
- **Lazy chunk**: `App.tsx` loads `GuidePage` with `React.lazy`; `content.ts`
  bundles the chapter text (`import.meta.glob(..., "?raw", eager)`) and the
  screenshot URLs into that chunk only, so nothing loads at start-up (round-3
  build: `GuidePage-DNbNb_2u.js` ≈ 640 KB beside the ≈ 1 MB main bundle). Only
  `GuideLink.tsx` is in the main bundle and must stay tiny (no content, no
  parser).
- **Screenshots**: 65 WebP files in `web/src/guide/shots/`, named
  `<chapter-id>-<name>.webp`, captured from the real app at twice their
  displayed size and shown with `srcSet="<url> 2x"` so they keep their real size
  on every display; lazy-loaded except while printing. They show synthetic demo
  data only; the drawer chapter uses the repository's blurred EBSR test fixture
  (`tests/fixtures/ebsr/ebsr_filled.jpg`; school, student and contact details
  blurred). Generator and capture scripts: `tools/guide/`.
- **F1**: `App.tsx` listens to `keydown` in the capture phase, so F1 works even
  where a screen stops key events from bubbling, and calls `preventDefault()`
  so the browser's own help never opens. F1 with Ctrl, Cmd or Alt is ignored.
  It opens the current screen's chapter (`guideChapterFor`); inside the Guide it
  focuses the search box.
- **Unsaved work stays**: `guideOpensInNewTab` (`GuideLink.tsx`) is true in the
  template drawer (`templates/draw`, `templates/edit`), the designer
  (`templates/design`), printing (`templates/print`) and an open Evaluate batch
  (`evaluate?dir=…`). There F1 uses `window.open(…, "_blank", "noopener")` and
  "?" `GuideLink`s get `target="_blank"`; elsewhere the Guide opens in place.
  Deep links: `#/guide?s=<section-id>`; an unknown id that starts with a chapter
  id opens that chapter.
- **Print**: "Print this chapter" / "Print the whole guide", and Ctrl/Cmd+P
  inside the Guide, go through one path (`GuidePage.tsx`): screenshots switch to
  eager loading, the page waits for them (up to 4 s), then calls
  `window.print()` and restores the screen on `afterprint`. Print styles in
  `web/src/styles/guide.css` apply only while the Guide is open (`html.gd-open`).
- **Dev-only content checks**: `checks.ts` runs from `content.ts` behind
  `import.meta.env.DEV` (left out of production builds) and prints one console
  warning listing duplicate ids, links to unknown ids or screens, headings
  without `{#id}`, ids without the chapter prefix, unknown icons, screenshots
  without captions, raw HTML and emoji, plus a note of screenshots not captured
  yet, each with file and line.
- **Documentation rule**: the Guide is a documentation source. A change to a
  screen, button, option, shortcut or message updates its chapter (and
  screenshot, synthetic data only) in the same change
  ([[Knowledge/CRATOR/00_Governance/Documentation Contract|Documentation Contract]]).

## Alternatives considered

- A separate documentation website (for example on GitHub Pages): rejected for
  user help; it needs a network connection, can drift from the installed
  version, and cannot open the chapter for the screen in use.
- A general Markdown library with an HTML sanitizer: not used; the subset parser
  adds no dependency, never emits HTML and gives the dev check exact file/line
  problems.
- Opening the Guide in place from the editors: would trigger the leave guard or
  lose unsaved work; a new tab keeps both.

## Consequences and risks

- Chapters and screenshots go stale when screens change; the documentation rule
  above and the dev check are the controls. Screenshots must be re-captured
  with the `tools/guide` scripts, never from real batches.
- The guide chunk grows with the text; screenshots are separate assets and load
  only when scrolled into view.
- On a Mac keyboard F1 may need Fn; the sidebar Guide entry and "?" links always
  work (CHG-20261004-02).

## Invariants

- No chapter content or parser code in the main bundle.
- No raw HTML or emoji in chapters; every `##`/`###` has a `{#id}` that starts
  with its chapter id; screenshot ids start with the chapter id.
- Screenshots never show real student data.

## Validation

- Round 3: `tsc` clean, `npm run build`, `web/dist` = `docs` (active assets
  `index-D_mIATVV.js`, `index-CwIJ_hCm.css`, `GuidePage-DNbNb_2u.js`,
  `GuidePage-CsR06tiD.css`, 65 WebP screenshots).
- The dev content check run outside the browser on the committed chapters
  (`node tools/guide/check_content.mjs`, 4 October 2026): 14 chapters, 597 ids,
  65 screenshots, 0 problems, no screenshot missing.

## Related code and notes

`web/src/guide/*` (`GuidePage.tsx`, `GuideLink.tsx`, `content.ts`, `parse.ts`,
`markdown.tsx`, `search.ts`, `checks.ts`, `content/*.md`, `shots/*.webp`),
`web/src/styles/guide.css`, `web/src/App.tsx` (lazy route, F1),
`tools/guide/`, [[Knowledge/CRATOR/03_Architecture/Generic Platform|Generic Platform]],
[[Knowledge/CRATOR/03_Architecture/UI and Local Agent|UI and Local Agent]].
