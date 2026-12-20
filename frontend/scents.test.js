import test from "node:test";
import assert from "node:assert/strict";
import { existsSync, readFileSync } from "node:fs";
import { notePhoto } from "./src/scents.js";

test("care product galleries have complete, nonrepeating illustrations", () => {
  const products = ["care", "additions"].flatMap((source) =>
    JSON.parse(readFileSync(new URL(`../catalog/${source}.json`, import.meta.url))),
  );
  for (const { id, notes } of products) {
    const photos = notes.map(notePhoto);
    assert.equal(new Set(photos).size, photos.length, id);
    for (const photo of photos) {
      assert.ok(photo && existsSync(new URL("./public" + photo, import.meta.url)), id);
    }
  }
});

test("lookup normalizes case and whitespace and allows a fallback", () => {
  assert.ok(notePhoto("Champagne"));
  assert.equal(notePhoto("Champagne"), notePhoto(" champagne "));
  assert.equal(notePhoto("unknown"), undefined);
});
