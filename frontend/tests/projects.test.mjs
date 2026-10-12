import assert from "node:assert/strict";
import test from "node:test";
import { filterProjects, formatPrice, projects } from "../src/projects.ts";

test("search combines with scheme and area filters", () => {
  assert.deepEqual(
    filterProjects("  SHAH ALAM ", "Rumah Selangorku", "Selangor").map(
      (project) => project.id,
    ),
    [1],
  );
  assert.deepEqual(filterProjects("Kajang", "PR1MA", "Selangor"), []);
});

test("cleared filters include all sample projects and missing prices stay unknown", () => {
  assert.equal(filterProjects("", "", "").length, projects.length);
  assert.equal(formatPrice(null), "Not provided");
  assert.equal(formatPrice(250000), "RM 250,000");
});
