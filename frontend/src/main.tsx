import { useEffect, useRef, useState } from "react";
import { createRoot } from "react-dom/client";
import {
  fetchProjects,
  filterProjects,
  formatArea,
  formatCheckedAt,
  formatPrice,
  formatScheme,
  latestCheckedAt,
  mapUrl,
} from "./projects";
import type { Project } from "./projects";
import "./style.css";

const schemes = [
  "Rumah Selangorku",
  "Komersial Mampu Milik",
  "Residensi Wilayah",
  "PR1MA",
  "Residensi Madani",
];
const states = ["Selangor", "W.P. Kuala Lumpur", "W.P. Putrajaya"];
// Viewports for browsing areas, not project locations.
const mapBounds: Record<string, string> = {
  "": "101.3,2.85,101.95,3.4",
  Selangor: "100.9,2.6,101.95,3.85",
  "W.P. Kuala Lumpur": "101.60,3.03,101.79,3.25",
  "W.P. Putrajaya": "101.62,2.86,101.75,3.01",
};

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
        <Building style="sage" />
        <span className="open-label">
          <span />
          Open for application
        </span>
      </div>
      <div className="card-body">
        <span className="scheme-label">{formatScheme(project.scheme)}</span>
        <h3>{project.name}</h3>
        <p className="location">
          ⌖ {formatArea(project)}
        </p>
        <div className="card-price">
          <div>
            <span>Official price</span>
            <strong>
              {project.price_min !== null ? "From " : ""}
              {formatPrice(project.price_min)}
            </strong>
          </div>

        </div>
        <p>Last checked: {formatCheckedAt(project.last_seen)}</p>
        <p>
          <a href={project.source_url} target="_blank" rel="noreferrer">Official source ↗</a>
        </p>
        <div className="card-footer">
          <span>
            {locationUrl ? (
              <a href={locationUrl} target="_blank" rel="noreferrer">Map location ↗</a>
            ) : "Location unavailable"}
          </span>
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
            <dd>{project.application_status}</dd>
          </div>
          <div>
            <dt>Application dates</dt>
            <dd>
              Start: {project.application_start ?? "Not provided"}<br />
              End: {project.application_end ?? "Not provided"}
            </dd>
          </div>
          <div>
            <dt>Last successful check</dt>
            <dd>{formatCheckedAt(project.last_seen)}</dd>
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
        <p>
          <a href={project.source_url} target="_blank" rel="noreferrer">Official project source ↗</a>
        </p>
      </div>
    </dialog>
  );
}

function App() {
  const [page, setPage] = useState("homes");
  const [query, setQuery] = useState("");
  const [scheme, setScheme] = useState("");
  const [state, setState] = useState("");
  const [view, setView] = useState("list");
  const [selected, setSelected] = useState<Project | null>(null);
  const [projects, setProjects] = useState<Project[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [attempt, setAttempt] = useState(0);
  useEffect(() => {
    const controller = new AbortController();
    setLoading(true);
    setError("");
    fetchProjects(import.meta.env.VITE_API_URL ?? "http://localhost:7071/api", controller.signal)
      .then(setProjects)
      .catch(() => {
        if (!controller.signal.aborted) setError("Listings are temporarily unavailable. Please try again.");
      })
      .finally(() => {
        if (!controller.signal.aborted) setLoading(false);
      });
    return () => controller.abort();
  }, [attempt]);
  const results = filterProjects(projects, query, scheme, state);
  const lastUpdated = latestCheckedAt(projects);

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
                      placeholder="Project name or locality"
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
                    {schemes.map((item) => (
                      <option key={item}>{item}</option>
                    ))}
                  </select>
                </label>
                <label>
                  <span className="field-title">State / territory</span>
                  <select
                    value={state}
                    onChange={(event) => setState(event.target.value)}
                  >
                    <option value="">All areas</option>
                    {states.map((item) => (
                      <option key={item}>{item}</option>
                    ))}
                  </select>
                </label>
              </div>
              <div className="results-toolbar">
                <p aria-live="polite">
                  {loading ? "Checking stored listings…" : error ? "Listings unavailable" : (
                    <><strong>{results.length}</strong> matching {results.length === 1 ? "home" : "homes"}</>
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
              {(query || scheme || state) && (
                <button
                  className="clear-button"
                  onClick={() => {
                    setQuery("");
                    setScheme("");
                    setState("");
                  }}
                >
                  Clear filters ✕
                </button>
              )}
              {view === "map" && !loading && !error && (
                <section className="map-preview" aria-label="Area map">
                  <iframe
                    title={`Map of ${state || "the Klang Valley"}`}
                    src={`https://www.openstreetmap.org/export/embed.html?bbox=${mapBounds[state]}&layer=mapnik`}
                    loading="lazy"
                  />
                  <p>
                    {results.length} matching {results.length === 1 ? "home" : "homes"} below · Area map · Use each project’s map link for its known location.
                  </p>
                </section>
              )}
              {loading ? (
                <div className="empty-state" role="status">Loading housing projects…</div>
              ) : error ? (
                <div className="empty-state" role="alert">
                  <h3>Unable to load homes</h3>
                  <p>{error}</p>
                  <button className="primary-button" onClick={() => setAttempt(attempt + 1)}>Try again</button>
                </div>
              ) : results.length ? (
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
                      setState("");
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
          {loading ? "Loading listings…" : error ? "Listings unavailable" : `${projects.length} confirmed open homes${lastUpdated ? ` · Last updated: ${formatCheckedAt(lastUpdated)}` : ""}`}
        </span>
      </footer>
      {selected && (
        <ProjectDetails project={selected} onClose={() => setSelected(null)} />
      )}
    </>
  );
}

createRoot(document.getElementById("root")!).render(<App />);
