import L from "leaflet";
import { useEffect, useMemo, useRef, useState } from "react";
import { createRoot } from "react-dom/client";
import {
  fetchProjects,
  fetchSourceHealth,
  filterProjects,
  getProjectViewState,
  formatArea,
  formatCheckedAt,
  formatPrice,
  formatScheme,
  formatStatus,
  latestCheckedAt,
  mapUrl,
  projectsWithCoordinates,
} from "./projects";
import type { Project, SourceHealth } from "./projects";
import "leaflet/dist/leaflet.css";
import "./style.css";

const schemes = [
  "Rumah Selangorku",
  "Komersial Mampu Milik",
  "Residensi Wilayah",
  "PR1MA",
  "Residensi Madani",
];
const defaultMapBounds: L.LatLngBoundsExpression = [[2.6, 100.9], [3.85, 101.95]];
const mapBounds: Record<string, L.LatLngBoundsExpression> = {
  Selangor: [[2.6, 100.9], [3.85, 101.95]],
  "W.P. Kuala Lumpur": [[3.03, 101.60], [3.25, 101.79]],
  "W.P. Putrajaya": [[2.86, 101.62], [3.01, 101.75]],
};

function createProjectPopup(
  project: Project,
  onSelect: (project: Project) => void,
): HTMLElement {
  const popup = document.createElement("div");
  popup.className = "project-map-popup";

  const scheme = document.createElement("span");
  scheme.textContent = formatScheme(project.scheme);
  const name = document.createElement("strong");
  name.textContent = project.name;
  const area = document.createElement("span");
  area.textContent = formatArea(project);
  const actions = document.createElement("div");
  const details = document.createElement("button");
  details.type = "button";
  details.textContent = "View details";
  details.addEventListener("click", () => onSelect(project));
  const officialLink = document.createElement("a");
  officialLink.href = project.application_url ?? project.source_url;
  officialLink.target = "_blank";
  officialLink.rel = "noreferrer";
  officialLink.textContent = "Official portal ↗";

  actions.append(details, officialLink);
  popup.append(scheme, name, area, actions);
  return popup;
}

function ProjectMap({
  projects,
  area,
  onSelect,
}: {
  projects: Project[];
  area: string;
  onSelect: (project: Project) => void;
}) {
  const container = useRef<HTMLDivElement>(null);
  const locatedProjects = useMemo(
    () => projectsWithCoordinates(projects),
    [projects],
  );

  useEffect(() => {
    if (!container.current) return;

    const map = L.map(container.current, { scrollWheelZoom: false });
    L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", {
      attribution: '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap contributors</a>',
      maxZoom: 19,
    }).addTo(map);

    const markers = locatedProjects.map((project) =>
      L.marker([project.latitude!, project.longitude!], {
        alt: project.name,
        keyboard: true,
        title: project.name,
        icon: L.divIcon({
          className: "project-map-marker",
          html: `<span data-project-id="${project.project_id}" aria-hidden="true"></span>`,
          iconAnchor: [14, 28],
          iconSize: [28, 28],
          popupAnchor: [0, -24],
        }),
      })
        .bindPopup(createProjectPopup(project, onSelect), { minWidth: 220 })
        .addTo(map),
    );

    if (markers.length > 0) {
      map.fitBounds(L.featureGroup(markers).getBounds(), { maxZoom: 14, padding: [30, 30] });
    } else {
      map.fitBounds(mapBounds[area] ?? defaultMapBounds);
    }

    return () => {
      map.remove();
    };
  }, [area, locatedProjects, onSelect]);

  const unavailableCount = projects.length - locatedProjects.length;
  return (
    <section className="project-map" aria-label="Project map">
      <div ref={container} className="project-map-canvas" />
      <p>
        <strong>{locatedProjects.length}</strong> of {projects.length} matching {projects.length === 1 ? "home" : "homes"} shown on the map.
        {unavailableCount > 0 && ` ${unavailableCount} ${unavailableCount === 1 ? "home has" : "homes have"} no verified map location and ${unavailableCount === 1 ? "remains" : "remain"} in the list below.`}
      </p>
    </section>
  );
}

function Building({ style }: { style: string }) {
  return (
    <div className={`building-art ${style}`} aria-hidden="true">
      <div className="sun" />
      <div className="cloud" />
      <div className="tower tower-one" />
      <div className="tower tower-two" />
      <div className="tower tower-three" />
      <div className="tree tree-one" />
      <div className="tree tree-two" />
      <div className="ground" />
    </div>
  );
}

function ProjectCard({
  project,
  onSelect,
}: {
  project: Project;
  onSelect: (project: Project) => void;
}) {
  const locationUrl = mapUrl(project);
  return (
    <article className="project-card">
      <div className="art-wrap">
        {project.image_url ? (
          <img className="card-image" src={project.image_url} alt="" loading="lazy" />
        ) : (
          <Building style="sage" />
        )}
        <span className="open-label">
          <span />
          {formatStatus(project.application_status)}
        </span>
      </div>
      <div className="card-body">
        <span className="scheme-label">{formatScheme(project.scheme)}</span>
        <h3>{project.name}</h3>
        <p className="location">
          ⌖ {formatArea(project)}
        </p>
        <p className="checked-at">Checked {formatCheckedAt(project.last_seen)}</p>
        <div className="card-price">
          <div>
            <strong>
              {project.price_min !== null ? "From " : ""}
              {formatPrice(project.price_min)}
            </strong>
          </div>

        </div>
        <div className="card-footer">
          <span>{locationUrl ? "" : "Location unavailable"}</span>
          <button
            onClick={() => onSelect(project)}
            aria-label={`View details for ${project.name}`}
          >
            View details <span aria-hidden="true">↗</span>
          </button>
        </div>
      </div>
    </article>
  );
}

function ProjectDetails({
  project,
  onClose,
}: {
  project: Project;
  onClose: () => void;
}) {
  const dialog = useRef<HTMLDialogElement>(null);
  const locationUrl = mapUrl(project);
  useEffect(() => {
    dialog.current?.showModal();
  }, []);
  return (
    <dialog
      ref={dialog}
      className="detail-panel"
      aria-labelledby="detail-title"
      onCancel={onClose}
    >
      <button className="close-button" onClick={onClose} autoFocus>
        Close ✕
      </button>
      <Building style="sage" />
      <div className="detail-content">
        <span className="scheme-label">{formatScheme(project.scheme)}</span>
        <h2 id="detail-title">{project.name}</h2>
        <p>
          {formatArea(project)}
        </p>
        <dl>
          <div>
            <dt>Official price</dt>
            <dd>
              {project.price_min !== null ? "From " : ""}{formatPrice(project.price_min)}
              {project.price_max !== null ? ` · Maximum ${formatPrice(project.price_max)}` : ""}
            </dd>
          </div>
          <div>
            <dt>Application status</dt>
            <dd>{formatStatus(project.application_status)}</dd>
          </div>
          <div>
            <dt>Last successful check</dt>
            <dd>{formatCheckedAt(project.last_seen)}</dd>
          </div>
          <div>
            <dt>Application dates</dt>
            <dd>
              Start: {project.application_start ?? "Not provided"}<br />
              End: {project.application_end ?? "Not provided"}
            </dd>
          </div>
          <div>
            <dt>Map location</dt>
            <dd>
              {locationUrl ? (
                <a href={locationUrl} target="_blank" rel="noreferrer">View official coordinates on map ↗</a>
              ) : "Unavailable"}
            </dd>
          </div>
        </dl>
        <p className="notice">
          Availability reflects the last successful check. Confirm current details
          and application requirements with the official portal.
        </p>
        <a className="primary-button" href={project.application_url ?? project.source_url} target="_blank" rel="noreferrer">
          Visit official portal ↗
        </a>
        {project.application_url !== null && project.application_url !== project.source_url && (
          <p>
            <a href={project.source_url} target="_blank" rel="noreferrer">Official project source ↗</a>
          </p>
        )}
      </div>
    </dialog>
  );
}

function App() {
  const [page, setPage] = useState("homes");
  const [query, setQuery] = useState("");
  const [scheme, setScheme] = useState("");
  const [area, setArea] = useState("");
  const [view, setView] = useState("list");
  const [selected, setSelected] = useState<Project | null>(null);
  const [projects, setProjects] = useState<Project[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [sourceHealth, setSourceHealth] = useState<SourceHealth[]>([]);
  const [sourceHealthError, setSourceHealthError] = useState(false);
  const [attempt, setAttempt] = useState(0);
  useEffect(() => {
    const controller = new AbortController();
    setLoading(true);
    setError("");
    setSourceHealthError(false);
    const apiUrl = import.meta.env.VITE_API_URL ?? "http://localhost:7071/api";
    fetchProjects(apiUrl, controller.signal)
      .then(setProjects)
      .catch(() => {
        if (!controller.signal.aborted) setError("Listings are temporarily unavailable. Please try again.");
      })
      .finally(() => {
        if (!controller.signal.aborted) setLoading(false);
      });
    fetchSourceHealth(apiUrl, controller.signal)
      .then(setSourceHealth)
      .catch(() => {
        if (!controller.signal.aborted) setSourceHealthError(true);
      });
    return () => controller.abort();
  }, [attempt]);
  const results = useMemo(
    () => filterProjects(projects, query, scheme, area),
    [projects, query, scheme, area],
  );
  const availableSchemes = [...new Set(projects.map((project) => formatScheme(project.scheme)))].sort();
  const availableAreas = [...new Map(projects.flatMap((project) =>
    [project.state, project.district, project.locality].filter((value): value is string => Boolean(value)),
  ).map((value) => [value.toLowerCase(), value])).values()]
    .sort((left, right) => left.localeCompare(right));
  const incompleteSources = sourceHealth.filter((source) => source.status !== "success");
  const lastUpdated = latestCheckedAt(projects);
  const projectViewState = getProjectViewState(loading, Boolean(error), projects.length > 0, results.length);

  return (
    <>
      <div className="preview-banner">
        Official portal listings · Confirm availability before applying
      </div>
      <header className="header">
        <a
          className="brand"
          href="#"
          aria-label="Rumah Watch home"
          onClick={() => setPage("homes")}
        >
          <span className="brand-icon" aria-hidden="true">⌂</span>Rumah Watch
        </a>
        <nav aria-label="Main navigation">
          <button
            className={page === "homes" ? "active" : ""}
            onClick={() => setPage("homes")}
          >
            Find homes
          </button>
          <button
            className={page === "guide" ? "active" : ""}
            onClick={() => setPage("guide")}
          >
            Housing guide
          </button>
        </nav>

      </header>
      <main>
        {page === "homes" ? (
          <>
            <section className="browse-section" aria-labelledby="browse-title">
              <div className="section-title">
                <h1 id="browse-title">Find an affordable home</h1>
                <p>Browse affordable housing projects in Klang Valley.</p>
              </div>
              <div className="filters">
                <label className="search-label">
                  <span className="field-title">Search projects</span>
                  <div className="search-input">
                    <span aria-hidden="true">⌕</span>
                    <input
                      value={query}
                      onChange={(event) => setQuery(event.target.value)}
                      placeholder="Project name or area"
                    />
                  </div>
                </label>
                <label>
                  <span className="field-title">Housing scheme</span>
                  <select
                    value={scheme}
                    onChange={(event) => setScheme(event.target.value)}
                  >
                    <option value="">All schemes</option>
                    {availableSchemes.map((item) => (
                      <option key={item}>{item}</option>
                    ))}
                  </select>
                </label>
                <label>
                  <span className="field-title">State, district, or locality</span>
                  <select
                    value={area}
                    onChange={(event) => setArea(event.target.value)}
                  >
                    <option value="">All areas</option>
                    {availableAreas.map((item) => (
                      <option key={item}>{item}</option>
                    ))}
                  </select>
                </label>
              </div>
              <div className="results-toolbar">
                <p aria-live="polite">
                  {projectViewState === "loading" ? "Checking stored listings…" : projectViewState === "error" ? "Listings unavailable" : (
                    <>
                      <strong>{results.length}</strong> matching {results.length === 1 ? "home" : "homes"}
                      {lastUpdated && (
                        <span> · Last updated: {formatCheckedAt(lastUpdated)}</span>
                      )}
                    </>
                  )}

                </p>
                <div className="view-switch" aria-label="Results view">
                  <button
                    aria-pressed={view === "list"}
                    onClick={() => setView("list")}
                  >
                    ▦ List
                  </button>
                  <button
                    aria-pressed={view === "map"}
                    onClick={() => setView("map")}
                  >
                    ⌖ Map
                  </button>
                </div>
              </div>
              {projectViewState === "stale" && (
                <p className="source-warning" role="status">
                  Showing previously loaded listings because the latest refresh failed. Their check times show when each was last confirmed.
                  <button className="inline-retry" onClick={() => setAttempt(attempt + 1)}>Try again</button>
                </p>
              )}
              {sourceHealthError && !loading && !error && (
                <p className="source-warning" role="status">
                  Listing check status is unavailable. Listings still show their last successful check time.
                </p>
              )}
              {incompleteSources.length > 0 && !loading && (
                <p className="source-warning" role="status">
                  The latest check did not complete for {incompleteSources.map((source) => source.source.replaceAll("_", " ")).join(", ")}.
                  Listings show the last successfully observed details where available.
                </p>
              )}
              {(query || scheme || area) && (
                <button
                  className="clear-button"
                  onClick={() => {
                    setQuery("");
                    setScheme("");
                    setArea("");
                  }}
                >
                  Clear filters ✕
                </button>
              )}
              {view === "map" && (projectViewState === "results" || projectViewState === "stale") && (
                <ProjectMap projects={results} area={area} onSelect={setSelected} />
              )}
              {projectViewState === "loading" ? (
                <div className="empty-state" role="status">Loading housing projects…</div>
              ) : projectViewState === "error" ? (
                <div className="empty-state" role="alert">
                  <h3>Unable to load homes</h3>
                  <p>{error}</p>
                  <button className="primary-button" onClick={() => setAttempt(attempt + 1)}>Try again</button>
                </div>
              ) : projectViewState === "results" ? (
                <div className="project-grid">
                  {results.map((project) => (
                    <ProjectCard
                      key={project.project_id}
                      project={project}
                      onSelect={setSelected}
                    />
                  ))}
                </div>
              ) : (
                <div className="empty-state">
                  <span>⌕</span>
                  <h3>No confirmed open homes match your search</h3>
                  <p>Try different filters or check back after the next collection.</p>
                  <button
                    className="primary-button"
                    onClick={() => {
                      setQuery("");
                      setScheme("");
                      setArea("");
                    }}
                  >
                    Clear filters
                  </button>
                </div>
              )}
            </section>
          </>
        ) : (
          <section className="guide-page">
            <h1>Housing guide</h1>
            <p className="guide-intro">
              Eligibility and application details are awaiting official verification.
            </p>
            <div className="guide-grid">
              {schemes.map((item, index) => (
                <article className="guide-card" key={item}>
                  <span className="guide-number">0{index + 1}</span>
                  <h2>{item}</h2>
                  <p>
                    {item === "PR1MA"
                      ? "Tracker coverage: Central Region — Selangor, Kuala Lumpur, and Putrajaya."
                      : item === "Residensi Wilayah"
                        ? "Also referred to as RUMAWIP in this tracker."
                        : "One of the housing categories included in this tracker."}
                  </p>
                  <div className="guide-placeholder">
                    Eligibility · Application process · Official sources
                    <small>Content awaiting official verification</small>
                  </div>
                </article>
              ))}
            </div>
            <p className="notice">
              The tracker will link to official applications. It does not submit
              applications or determine official eligibility. Guidance last
              verified: not yet verified.
            </p>
          </section>
        )}
        <section className="telegram-section" aria-labelledby="telegram-title">
          <div>
            <h2 id="telegram-title">Stay updated on Telegram</h2>
            <p>Join the Rumah Watch group for housing news and updates.</p>
          </div>
          <span className="telegram-status">Group link coming soon</span>
        </section>
      </main>
      <footer>
        <div className="brand">
          Rumah Watch
        </div>

        <span>
          {projectViewState === "loading" ? "Loading listings…" : projectViewState === "error" ? "Listings unavailable" : `${projects.length} confirmed open homes`}
        </span>
      </footer>
      {selected && (
        <ProjectDetails project={selected} onClose={() => setSelected(null)} />
      )}
    </>
  );
}

createRoot(document.getElementById("root")!).render(<App />);
