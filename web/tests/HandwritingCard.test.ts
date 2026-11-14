import { test } from "node:test";
import assert from "node:assert/strict";
import { DEFAULT_PREFS, migratePreferences } from "../src/lib/store";
import { CARD_OPTIONS, storedCardChoice } from "../src/lib/handwritingCard";

// Settings > Processing defaults > Read handwriting on the graphics card (ADR-059): Automatic unless turned Off.

test("the graphics card is used automatically unless Settings say Off", () => {
	assert.equal(DEFAULT_PREFS.handwritingCard, "auto");
	assert.equal(migratePreferences({}).prefs.handwritingCard, "auto");
	assert.equal(migratePreferences({ handwritingCard: "off" }).prefs.handwritingCard, "off");
	assert.equal(migratePreferences({ handwritingCard: "gpu" }).prefs.handwritingCard, "auto");
	assert.deepEqual(CARD_OPTIONS.map((option) => option.label), ["Automatic", "Off"]);
});

test("a reading started from Results follows the stored setting", () => {
	const stored = new Map<string, string>();
	(globalThis as unknown as { window: unknown }).window = { localStorage: { getItem: (key: string) => stored.get(key) ?? null } };
	assert.equal(storedCardChoice(), "auto");
	stored.set("crator-prefs-v2", JSON.stringify({ handwritingCard: "off" }));
	assert.equal(storedCardChoice(), "off");
	stored.set("crator-prefs-v2", "{not json");
	assert.equal(storedCardChoice(), "auto");
});
