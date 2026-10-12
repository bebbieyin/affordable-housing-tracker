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
  price_min: number | null;
  price_max: number | null;
  application_start: string | null;
  application_end: string | null;
  latitude: number | null;
  longitude: number | null;
  last_seen: string;
};

export async function fetchProjects(apiUrl: string, signal: AbortSignal): Promise<Project[]> {
  const response = await fetch(`${apiUrl.replace(/\/$/, "")}/projects`, { signal });
  if (!response.ok) throw new Error("Listings are temporarily unavailable. Please try again.");
  return response.json();
}

export function filterProjects(
  projects: Project[],
  query: string,
  scheme: string,
  state: string,
): Project[] {
  const search = query.trim().toLowerCase();
  return projects.filter(
    (project) =>
      project.application_status === "open" &&
      (!scheme || formatScheme(project.scheme) === scheme) &&
      (!state || project.state?.toLowerCase() === state.toLowerCase()) &&
      [project.name, project.locality, project.district, project.state]
        .filter(Boolean).join(" ").toLowerCase().includes(search),
  );
}

export function formatScheme(scheme: string): string {
  const labels: Record<string, string> = {
    rumah_selangorku: "Rumah Selangorku",
    komersial_mampu_milik: "Komersial Mampu Milik",
  };
  return labels[scheme] ?? scheme;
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

export function mapUrl(project: Project): string | null {
  return project.latitude === null || project.longitude === null
    ? null
    : `https://www.openstreetmap.org/?mlat=${project.latitude}&mlon=${project.longitude}#map=16/${project.latitude}/${project.longitude}`;
}
