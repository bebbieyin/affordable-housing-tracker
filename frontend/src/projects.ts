export type Project = {
  project_id: number;
  name: string;
  scheme: string;
  state: string | null;
  district: string | null;
  locality: string | null;
  application_status: "open" | "closed" | "upcoming" | "unknown";
  source_url: string;
  application_url: string | null;
  image_url: string | null;
  developer_name: string | null;
  tenure: "freehold" | "leasehold" | null;
  price_min: number | null;
  price_max: number | null;
  size_min_sqft: number | null;
  size_max_sqft: number | null;
  units_total: number | null;
  units_available: number | null;
  application_start: string | null;
  application_end: string | null;
  expected_completion: string | null;
  latitude: number | null;
  longitude: number | null;
  first_seen: string;
  last_seen: string;
};

export type LocatedProject = Project & { latitude: number; longitude: number };

export type SourceHealth = {
  source: string;
  status: "success" | "partial" | "failed";
  finished_at: string | null;
};

export type DashboardSnapshot = {
  generated_at: string;
  projects: Project[];
  sources: SourceHealth[];
};

export type ProjectViewState = "loading" | "error" | "stale" | "empty" | "results";

export function isNewProject(project: Project, now = Date.now()): boolean {
  const firstSeen = new Date(project.first_seen).getTime();
  const age = now - firstSeen;
  return firstSeen >= Date.parse("2026-10-18T00:00:00+08:00")
    && age >= 0 && age < 30 * 24 * 60 * 60 * 1000;
}

export function getProjectViewState(
  loading: boolean,
  error: boolean,
  hasPreviouslyLoadedProjects: boolean,
  matchingProjects: number,
): ProjectViewState {
  if (loading) return "loading";
  if (error && !hasPreviouslyLoadedProjects) return "error";
  if (error && matchingProjects > 0) return "stale";
  return matchingProjects > 0 ? "results" : "empty";
}

export async function fetchSnapshot(apiUrl: string, signal: AbortSignal): Promise<DashboardSnapshot> {
  const response = await fetch(`${apiUrl.replace(/\/$/, "")}/snapshot`, { signal });
  if (!response.ok) throw new Error("Listings are temporarily unavailable. Please try again.");
  return response.json();
}

export function filterProjects(
  projects: Project[],
  query: string,
  scheme: string,
  area: string,
  state = "",
): Project[] {
  const search = query.trim().toLowerCase();
  return projects.filter(
    (project) =>
      project.application_status === "open" &&
      (!scheme || formatScheme(project.scheme) === scheme) &&
      (!state || (project.state !== null && formatAreaLabel(project.state) === formatAreaLabel(state))) &&
      (!area || [project.state, project.district, project.locality]
        .some((value) => value?.toLowerCase() === area.toLowerCase())) &&
      [project.name, project.locality, project.district, project.state]
        .filter(Boolean).join(" ").toLowerCase().includes(search),
  );
}

export function formatScheme(scheme: string): string {
  const labels: Record<string, string> = {
    rumah_selangorku: "Rumah Selangorku",
    komersial_mampu_milik: "Komersial Mampu Milik",
    rumawip: "Residensi Wilayah",
    pr1ma: "PR1MA",
    residensi_madani: "Residensi Madani",
  };
  return labels[scheme] ?? scheme;
}

export function formatStatus(status: Project["application_status"]): string {
  const labels = {
    open: "Open for application",
    upcoming: "Upcoming — applications not open",
    closed: "Applications closed",
    unknown: "Application status unverified",
  };
  return labels[status];
}

export function formatTenure(tenure: Project["tenure"]): string {
  const labels = { freehold: "Freehold", leasehold: "Leasehold" };
  return tenure === null ? "Not provided by official portal" : labels[tenure];
}

export function formatSize(project: Project): string {
  const { size_min_sqft: min, size_max_sqft: max } = project;
  if (min === null || max === null) return "Not provided by official portal";
  return min === max
    ? `${min.toLocaleString("en-MY")} sq ft`
    : `${min.toLocaleString("en-MY")} – ${max.toLocaleString("en-MY")} sq ft`;
}

export function formatUnits(project: Project): string {
  const { units_available: available, units_total: total } = project;
  if (total === null) return "Not provided by official portal";
  if (available !== null) {
    return `${available.toLocaleString("en-MY")} of ${total.toLocaleString("en-MY")} available`;
  }
  // PR1MA states the whole project's units; other portals state units offered.
  const scope = project.scheme === "pr1ma" ? "in project" : "offered";
  return `${total.toLocaleString("en-MY")} ${scope} · availability not published`;
}

export function formatPrice(price: number | null): string {
  return price === null
    ? "Not provided"
    : `RM ${price.toLocaleString("en-MY")}`;
}

export function formatArea(project: Project): string {
  return [...new Set([project.locality, project.district, project.state].filter(Boolean))]
    .join(" · ") || "Area not provided";
}

export function formatAreaLabel(area: string): string {
  const normalizedArea = area.toLowerCase().replace(/^w\.p\.?\s+/, "");
  if (normalizedArea === "kuala lumpur") return "Kuala Lumpur";
  if (normalizedArea === "putrajaya") return "Putrajaya";
  return area.toLowerCase().replace(/(^|[\s-])\p{L}/gu, (letter) => letter.toUpperCase());
}

export function formatCheckedAt(value: string): string {
  return new Date(value).toLocaleString("en-MY", { timeZone: "Asia/Kuala_Lumpur" }) + " MYT";
}

export function latestCheckedAt(projects: Project[]): string | null {
  return projects.reduce<string | null>(
    (latest, project) =>
      latest === null || new Date(project.last_seen) > new Date(latest) ? project.last_seen : latest,
    null,
  );
}

export function locatedProjects(projects: Project[]): LocatedProject[] {
  return projects.filter(
    (project): project is LocatedProject => project.latitude !== null && project.longitude !== null,
  );
}

export function mapUrl(project: Project): string | null {
  return project.latitude === null || project.longitude === null
    ? null
    : `https://maps.google.com/maps?q=${project.latitude},${project.longitude}&z=15&output=embed`;
}

// Google's documented Maps URL pins the coordinates; the embed's own
// "Open in Maps" button opens a blank, unnamed place for bare coordinates.
export function mapLinkUrl(project: Project): string | null {
  return project.latitude === null || project.longitude === null
    ? null
    : `https://www.google.com/maps/search/?api=1&query=${project.latitude},${project.longitude}`;
}
