import assert from "node:assert/strict";
import { test } from "node:test";
import { monthName, newest } from "../site/months.js";

test("the home page shows the newest month with USDA labels", () => {
  const list = [{ month: "2026-12", usda: 0 }, { month: "2026-11", usda: 0 }, { month: "2026-10", usda: 236 }, { month: "2026-09", usda: 274 }];
  assert.equal(newest(list).month, "2026-10");
  assert.equal(newest(list.slice(0, 2)).month, "2026-12");
  assert.equal(monthName("2026-10"), "October 2026");
});
