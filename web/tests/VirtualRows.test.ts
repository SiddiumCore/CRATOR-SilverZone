import { test } from "node:test";
import assert from "node:assert/strict";
import { longestValues, OVERSCAN, revealTop, rowWindow, VIRTUAL_FROM } from "../src/lib/virtualRows";
import { CHECKED_KINDS, guessTextKind, hasForm, kindPatch, TEXT_KINDS } from "../src/lib/textKinds";

// The Results list draws only the rows in view (owner, 8 November 2026: "how does Windows do it
// without hanging?"); the rows drawn plus the spacers always add up to the whole list.

const HEIGHT = 31;

test("a long list draws the rows in view and a few either side", () => {
	const shown = rowWindow(2727, 0, 620, HEIGHT);
	assert.equal(shown.first, 0);
	assert.equal(shown.last, Math.ceil(620 / HEIGHT) + OVERSCAN);
	assert.equal(shown.before, 0);
	assert.equal(shown.before + (shown.last - shown.first) * HEIGHT + shown.after, 2727 * HEIGHT);
});

test("scrolled to the middle, the spacers stand in for the rows not drawn", () => {
	const top = 1500 * HEIGHT;
	const shown = rowWindow(2727, top, 620, HEIGHT);
	assert.equal(shown.first, 1500 - OVERSCAN);
	assert.ok(shown.last >= 1500 + Math.ceil(620 / HEIGHT));
	assert.ok(shown.last - shown.first < 80, "only about a screenful is drawn");
	assert.equal(shown.before, shown.first * HEIGHT);
	assert.equal(shown.before + (shown.last - shown.first) * HEIGHT + shown.after, 2727 * HEIGHT);
});

test("at the bottom the last row is drawn and nothing is left below", () => {
	const shown = rowWindow(2727, 2727 * HEIGHT, 620, HEIGHT);
	assert.equal(shown.last, 2727);
	assert.equal(shown.after, 0);
	assert.ok(shown.first < shown.last);
});

test("an empty or tiny list, a zero height and a scroll past the end are safe", () => {
	assert.deepEqual(rowWindow(0, 500, 600, HEIGHT), { first: 0, last: 0, before: 0, after: 0 });
	assert.deepEqual(rowWindow(3, 0, 600, HEIGHT), { first: 0, last: 3, before: 0, after: 0 });
	const past = rowWindow(10, 1e9, 600, 0);
	assert.ok(past.first >= 0 && past.first < past.last && past.last <= 10);
	assert.equal(VIRTUAL_FROM, 300);
});

test("J and K scroll a row into view below the sticky header, as little as possible", () => {
	const head = 30;
	const view = 600;
	// Already in view: no scroll.
	assert.equal(revealTop(3, 0, view, head, HEIGHT), null);
	// Below the view: its bottom meets the view's bottom.
	assert.equal(revealTop(100, 0, view, head, HEIGHT), head + 101 * HEIGHT - view);
	// Above (hidden under the header): its top meets the header's bottom.
	assert.equal(revealTop(10, 50 * HEIGHT, view, head, HEIGHT), 10 * HEIGHT);
	// The first row from far down: scroll to the top.
	assert.equal(revealTop(0, 5000, view, head, HEIGHT), 0);
});

test("the sizer row holds each column's longest value", () => {
	const rows = [{ values: { Email: "a@b.in", Q1: "A" } }, { values: { Email: "kriti98@gmail.com", Q1: "AB" } }, { values: { Email: "", Q1: "" } }];
	assert.deepEqual(longestValues(rows, ["Email", "Q1", "Missing"]), { Email: "kriti98@gmail.com", Q1: "AB", Missing: "" });
});

// Kind of text in the drawer and the designer (owner, 8 November 2026: the check comes with the kind).

test("choosing an e-mail address or a mobile number brings its check; other kinds have none", () => {
	assert.deepEqual(kindPatch("email"), { charset: "email", check: true });
	assert.deepEqual(kindPatch("mobile"), { charset: "mobile", check: true });
	assert.deepEqual(kindPatch("name"), { charset: "name", check: undefined });
	assert.deepEqual(Object.keys(CHECKED_KINDS).sort(), ["email", "mobile"]);
	assert.ok(hasForm("email") && !hasForm("digits") && !hasForm(undefined));
	// The kinds are the reader's (src/generic/fields.py LOCAL_TEXT_CHARSETS).
	assert.deepEqual(TEXT_KINDS.map((kind) => kind.value).sort(), ["alnum", "digits", "email", "mobile", "name", "text"]);
});

test("a kind is guessed from the field name", () => {
	assert.equal(guessTextKind("Email_ID"), "email");
	assert.equal(guessTextKind("Mobile_Number"), "mobile");
	assert.equal(guessTextKind("Phone"), "mobile");
	assert.equal(guessTextKind("Roll_No"), "digits");
	assert.equal(guessTextKind("Whatsapp Username"), "alnum");
	assert.equal(guessTextKind("Parent's_Name"), "name");
	assert.equal(guessTextKind("Remarks"), "text");
});
