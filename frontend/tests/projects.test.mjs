import assert from "node:assert/strict";
import test from "node:test";
import { fetchSnapshot, filterProjects, formatArea, formatCheckedAt, formatPrice, formatSize, formatStatus, formatTenure, formatUnits, getProjectViewState, isNewProject, latestCheckedAt, locatedProjects, mapLinkUrl, mapUrl } from "../src/projects.ts";

const project = {
  project_id: 1, name: "Test housing", scheme: "Rumah Selangorku",
  state: "Selangor", district: "Petaling", locality: "Shah Alam",
  application_status: "open", source_url: "https://official.example/1",
  application_url: null, price_min: 250000, price_max: null,
  application_start: null, application_end: null, latitude: null,
  longitude: null, first_seen: "2026-10-01T01:00:00+00:00", last_seen: "2026-10-12T01:00:00+00:00",
};
const projects = [project, { ...project, project_id: 2, application_status: "unknown" }];

test("new projects use first discovery and expire after 30 days", () => {
  const now = Date.parse("2026-11-17T01:00:00Z");
  const recent = { ...project, first_seen: "2026-10-18T01:00:00Z" };
  assert.equal(isNewProject({ ...recent, first_seen: "2026-11-17T01:00:00Z" }, now), true);
  assert.equal(isNewProject({ ...recent, first_seen: "2026-10-18T01:00:00.001Z" }, now), true);
  assert.equal(isNewProject(recent, now), false);
  assert.equal(isNewProject({ ...recent, last_seen: "2026-11-17T01:00:00Z" }, now), false);
  assert.equal(isNewProject({ ...recent, first_seen: "2026-11-18T01:00:00Z" }, now), false);
});

test("only projects added after October 17 in Malaysia can be new", () => {
  const now = Date.parse("2026-10-18T09:00:00+08:00");
  assert.equal(isNewProject({ ...project, first_seen: "2026-10-17T23:59:59.999+08:00" }, now), false);
  assert.equal(isNewProject({ ...project, first_seen: "2026-10-17T16:00:00Z" }, now), true);
});

test("search combines scheme and area filters and excludes unconfirmed openings", () => {
  assert.deepEqual(filterProjects(projects, "  PETALING ", "Rumah Selangorku", "Selangor").map(p => p.project_id), [1]);
  assert.deepEqual(filterProjects(projects, "Shah Alam", "PR1MA", "Selangor"), []);
  assert.deepEqual(filterProjects(projects, "", "", "W.P. Kuala Lumpur"), []);
  assert.equal(filterProjects(projects, "", "", "").length, 1);
});

test("area filter matches available state, district, and locality values", () => {
  assert.deepEqual(filterProjects([project], "", "", "Petaling").map(p => p.project_id), [1]);
  assert.deepEqual(filterProjects([project], "", "", "Shah Alam").map(p => p.project_id), [1]);
  assert.deepEqual(filterProjects([project], "", "", "Selangor").map(p => p.project_id), [1]);
});

test("state filter includes equivalent names across official sources", () => {
  const states = ["Kuala Lumpur", "W.P. KUALA LUMPUR", "W.P KUALA LUMPUR", "Putrajaya", "W.P. PUTRAJAYA", "Selangor", "SELANGOR", null];
  const listings = states.map((state, index) => ({ ...project, project_id: index, state }));
  assert.deepEqual(filterProjects(listings, "", "", "", "Kuala Lumpur").map(p => p.project_id), [0, 1, 2]);
  assert.deepEqual(filterProjects(listings, "", "", "", "Putrajaya").map(p => p.project_id), [3, 4]);
  assert.deepEqual(filterProjects(listings, "", "", "", "Selangor").map(p => p.project_id), [5, 6]);
});

test("dashboard distinguishes loading, empty, error, stale, and result states", () => {
  assert.equal(getProjectViewState(true, false, false, 0), "loading");
  assert.equal(getProjectViewState(false, false, false, 0), "empty");
  assert.equal(getProjectViewState(false, true, false, 0), "error");
  assert.equal(getProjectViewState(false, true, true, 2), "stale");
  assert.equal(getProjectViewState(false, true, true, 0), "empty");
  assert.equal(getProjectViewState(false, false, true, 2), "results");
});

test("unknown prices and areas are kept unknown and zero prices are preserved", () => {
  assert.equal(formatPrice(null), "Not provided");
  assert.equal(formatPrice(0), "RM 0");
  assert.equal(formatPrice(250000), "RM 250,000");
  assert.equal(formatArea({ ...project, locality: null, district: null, state: null }), "Area not provided");
  assert.equal(formatArea({ ...project, locality: "Petaling" }), "Petaling · Selangor");
});

test("tenure shows the official value and keeps a missing value unknown", () => {
  assert.equal(formatTenure("freehold"), "Freehold");
  assert.equal(formatTenure("leasehold"), "Leasehold");
  assert.equal(formatTenure(null), "Not provided by official portal");
});

test("sizes and unit counts show official values and keep missing values unknown", () => {
  const blank = { ...project, size_min_sqft: null, size_max_sqft: null, units_total: null, units_available: null };
  assert.equal(formatSize(blank), "Not provided by official portal");
  assert.equal(formatSize({ ...blank, size_min_sqft: 800, size_max_sqft: 800 }), "800 sq ft");
  assert.equal(formatSize({ ...blank, size_min_sqft: 859, size_max_sqft: 1107 }), "859 – 1,107 sq ft");
  assert.equal(formatUnits(blank), "Not provided by official portal");
  assert.equal(formatUnits({ ...blank, units_total: 50, units_available: 49 }), "49 of 50 available");
  assert.equal(formatUnits({ ...blank, units_total: 120, units_available: 0 }), "0 of 120 available");
  assert.equal(formatUnits({ ...blank, scheme: "rumawip", units_total: 2068 }), "2,068 offered · availability not published");
  assert.equal(formatUnits({ ...blank, scheme: "pr1ma", units_total: 712 }), "712 in project · availability not published");
});

test("map links use only supplied coordinates from filtered projects", () => {
  assert.equal(mapUrl(project), null);
  assert.equal(mapUrl({ ...project, latitude: 3 }), null);
  const located = { ...project, latitude: 3.1, longitude: 101.5 };
  assert.equal(mapUrl(located), "https://maps.google.com/maps?q=3.1,101.5&z=15&output=embed");
  assert.equal(mapLinkUrl(project), null);
  assert.equal(mapLinkUrl(located), "https://www.google.com/maps/search/?api=1&query=3.1,101.5");
  assert.equal(filterProjects([located], "", "PR1MA", "").length, 0);
});

test("the project map pins only projects with both official coordinates", () => {
  const located = { ...project, project_id: 2, latitude: 3.1, longitude: 101.5 };
  const halfKnown = { ...project, project_id: 3, latitude: 3.1 };
  assert.deepEqual(locatedProjects([project, located, halfKnown]).map(p => p.project_id), [2]);
});

test("check times are displayed in Malaysian time", () => {
  assert.match(formatCheckedAt(project.last_seen), /9:00:00/);
  assert.match(formatCheckedAt(project.last_seen), /MYT$/);
});

test("latest check time is the newest last_seen, or null with no projects", () => {
  const newer = { ...project, last_seen: "2026-10-13T01:00:00+00:00" };
  assert.equal(latestCheckedAt([project, newer, project]), newer.last_seen);
  assert.equal(latestCheckedAt([]), null);
});

test("API client uses the standalone endpoint and reports unavailable responses", async (t) => {
  const snapshot = {
    generated_at: "2026-10-13T01:05:00+00:00",
    projects: [project],
    sources: [{ source: "rumawip", status: "partial", finished_at: "2026-10-13T01:00:00+00:00" }],
  };
  t.mock.method(globalThis, "fetch", async (url, options) => {
    assert.equal(url, "https://functions.example/api/snapshot");
    assert.ok(options.signal instanceof AbortSignal);
    return new Response(JSON.stringify(snapshot));
  });
  assert.deepEqual(await fetchSnapshot("https://functions.example/api/", new AbortController().signal), snapshot);
  t.mock.method(globalThis, "fetch", async () => new Response("unavailable", { status: 503 }));
  await assert.rejects(fetchSnapshot("https://functions.example/api", new AbortController().signal), /temporarily unavailable/);
});

test("snapshot failures never become a successful empty listing result", async (t) => {
  t.mock.method(globalThis, "fetch", async () => { throw new TypeError("Network unavailable"); });
  await assert.rejects(fetchSnapshot("https://functions.example/api", new AbortController().signal), /Network unavailable/);
});

test("collector scheme codes and uppercase states match dashboard filters", () => {
  const official = { ...project, scheme: "rumah_selangorku", state: "SELANGOR" };
  assert.equal(filterProjects([official], "", "Rumah Selangorku", "Selangor").length, 1);
  assert.equal(filterProjects([{ ...official, scheme: "komersial_mampu_milik" }], "", "Komersial Mampu Milik", "Selangor").length, 1);
});

test("Residensi Wilayah collector results match scheme, area and map filters", () => {
  const official = { ...project, scheme: "rumawip", state: "Kuala Lumpur", locality: "Kepong", latitude: 3.229237, longitude: 101.647667 };
  const filtered = filterProjects([official, { ...official, project_id: 2, application_status: "closed" }], "Kepong", "Residensi Wilayah", "Kuala Lumpur");
  assert.deepEqual(filtered.map(p => p.project_id), [1]);
  assert.match(mapUrl(filtered[0]), /maps\?q=3.229237,101.647667/);
});

test("upcoming projects are excluded from list and map results", () => {
  const upcoming = { ...project, project_id: 3, scheme: "rumawip", application_status: "upcoming", state: "Putrajaya", locality: "Putrajaya", latitude: 2.9395, longitude: 101.7106 };
  const filtered = filterProjects([upcoming, { ...upcoming, project_id: 4, application_status: "unknown" }, { ...upcoming, project_id: 5, application_status: "closed" }], "Putrajaya", "Residensi Wilayah", "Putrajaya");
  assert.deepEqual(filtered, []);
  assert.equal(formatStatus(upcoming.application_status), "Upcoming — applications not open");
  assert.equal(formatStatus("open"), "Open for application");
});


test("PR1MA Central results match scheme, territory, list and map filters", () => {
  for (const state of ["Selangor", "W.P. Kuala Lumpur", "W.P. Putrajaya"]) {
    const official = { ...project, scheme: "pr1ma", state, latitude: 3.1, longitude: 101.7 };
    const filtered = filterProjects([official, { ...official, project_id: 2, application_status: "unknown" }], "", "PR1MA", state);
    assert.deepEqual(filtered.map(p => p.project_id), [1]);
    assert.match(mapUrl(filtered[0]), /maps\?q=3.1,101.7/);
  }
});

test("Residensi Madani matches scheme and territory with consistent list and map results", () => {
  const official = { ...project, scheme: "residensi_madani", state: "W.P. Putrajaya", locality: null, latitude: 2.892806, longitude: 101.683194 };
  const filtered = filterProjects([official, { ...official, project_id: 2, application_status: "closed" }], "", "Residensi Madani", "W.P. Putrajaya");
  assert.deepEqual(filtered.map(p => p.project_id), [1]);
  assert.match(mapUrl(filtered[0]), /maps\?q=2.892806,101.683194/);
  assert.equal(filterProjects([official], "", "Residensi Madani", "W.P. Kuala Lumpur").length, 0);
  assert.equal(mapUrl({ ...official, latitude: null, longitude: null }), null);
});
