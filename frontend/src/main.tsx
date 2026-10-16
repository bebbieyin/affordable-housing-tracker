import { lazy, Suspense, useEffect, useMemo, useRef, useState } from "react";
import { createRoot } from "react-dom/client";
import { guideVerifiedAt, schemeGuides } from "./guides";
import {
  fetchProjects,
  fetchSourceHealth,
  filterProjects,
  formatAreaLabel,
  getProjectViewState,
  formatArea,
  formatCheckedAt,
  formatPrice,
  formatScheme,
  formatSize,
  formatStatus,
  formatTenure,
  formatUnits,
  latestCheckedAt,
  locatedProjects,
  mapLinkUrl,
  mapUrl,
} from "./projects";
import type { Project, SourceHealth } from "./projects";
import "./style.css";

// The map library is large, so it loads only when the map view opens.
const ProjectMap = lazy(() => import("./ProjectMap"));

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
        <div className="card-price">
          <div>
            <strong>
              {project.price_min !== null ? "From " : ""}
              {formatPrice(project.price_min)}
            </strong>
          </div>

        </div>
        <div className="card-footer">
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
      {project.image_url ? (
        <img className="detail-image" src={project.image_url} alt="" />
      ) : (
        <Building style="sage" />
      )}
      <div className="detail-content">
        <span className="scheme-label">{formatScheme(project.scheme)}</span>
        <h2 id="detail-title">{project.name}</h2>
        <p>
          {formatArea(project)}
        </p>
        <dl>
          <div>
            <dt>Developer</dt>
            <dd>{project.developer_name ?? "Not provided by official portal"}</dd>
          </div>
          <div>
            <dt>Tenure</dt>
            <dd>{formatTenure(project.tenure)}</dd>
          </div>
          <div>
            <dt>Official price</dt>
            <dd>
              {project.price_min !== null ? "From " : ""}{formatPrice(project.price_min)}
              {project.price_max !== null ? ` · Maximum ${formatPrice(project.price_max)}` : ""}
            </dd>
          </div>
          <div>
            <dt>Size</dt>
            <dd>{formatSize(project)}</dd>
          </div>
          <div>
            <dt>Units</dt>
            <dd>{formatUnits(project)}</dd>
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
            <dt>Expected completion</dt>
            <dd>{project.expected_completion ?? "Not provided by official portal"}</dd>
          </div>
          {locationUrl === null && (
            <div>
              <dt>Map location</dt>
              <dd>Unavailable</dd>
            </div>
          )}
        </dl>
        {locationUrl !== null && (
          <div className="detail-map">
            <iframe
              title={`Map of ${project.name}`}
              src={locationUrl}
              loading="lazy"
              tabIndex={-1}
            />
            <a href={mapLinkUrl(project) ?? undefined} target="_blank" rel="noreferrer">
              Open in Google Maps ↗
            </a>
          </div>
        )}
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
  const [state, setState] = useState("");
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
  // Memoised so the map only refits its pins when the matching projects change.
  const results = useMemo(
    () => filterProjects(projects, query, scheme, area, state),
    [projects, query, scheme, area, state],
  );
  const mappedResults = useMemo(() => locatedProjects(results), [results]);
  const availableSchemes = [...new Set(projects.map((project) => formatScheme(project.scheme)))].sort();
  const availableStates = [...new Set(projects.map((project) => project.state).filter((value): value is string => Boolean(value)).map(formatAreaLabel))].sort();
  const availableAreas = [...new Map(projects.flatMap((project) =>
    [project.district, project.locality].filter((value): value is string => Boolean(value)),
  ).map((value) => [value.toLowerCase(), value])).values()]
    .filter((value) => !availableStates.includes(formatAreaLabel(value)))
    .sort((left, right) => left.localeCompare(right));
  const lastUpdated = latestCheckedAt(projects);
  const projectViewState = getProjectViewState(loading, Boolean(error), projects.length > 0, results.length);

  return (
    <>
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
                  <span className="field-title">State</span>
                  <select value={state} onChange={(event) => setState(event.target.value)}>
                    <option value="">All states</option>
                    {availableStates.map((item) => (
                      <option key={item} value={item}>{formatAreaLabel(item)}</option>
                    ))}
                  </select>
                </label>
                <label>
                  <span className="field-title">Area</span>
                  <select
                    value={area}
                    onChange={(event) => setArea(event.target.value)}
                  >
                    <option value="">All areas</option>
                    {availableAreas.map((item) => (
                      <option key={item} value={item}>{formatAreaLabel(item)}</option>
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
              {(query || scheme || area || state) && (
                <button
                  className="clear-button"
                  onClick={() => {
                    setQuery("");
                    setScheme("");
                    setArea("");
                    setState("");
                  }}
                >
                  Clear filters ✕
                </button>
              )}
              {view === "map" && !loading && !error && (
                <section className="map-preview" aria-label="Project map">
                  <Suspense fallback={<div className="project-map" role="status">Loading map…</div>}>
                    <ProjectMap projects={mappedResults} onSelect={setSelected} />
                  </Suspense>
                  <p>
                    {results.length} matching {results.length === 1 ? "home" : "homes"} below · {mappedResults.length} with an official location on the map · Select a pin for details.
                  </p>
                </section>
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
            <div className="guide-heading">
              <span className="guide-kicker">Compare official requirements</span>
              <h1>Which housing scheme fits you?</h1>
            </div>
            <p className="guide-intro">
              “Rumah mampu milik” means affordable housing. The four programmes
              below have separate rules and application portals; RUMAWIP is the
              former name of Residensi Wilayah.
            </p>
            <p className="guide-intro">
              Compare your income, home ownership and connection to the area, then
              confirm your eligibility and the project’s application status on the
              official portal. Requirements can change and meeting these basics does
              not guarantee approval or financing.
            </p>
            <div className="guide-grid">
              {schemeGuides.map((guide, index) => (
                <article className="guide-card" key={guide.name}>
                  <div className="guide-card-heading">
                    <span className="guide-number">0{index + 1}</span>
                    <div>
                      <h2>{guide.name}</h2>
                      <p>{guide.summary}</p>
                    </div>
                  </div>
                  <dl className="guide-facts">
                    {guide.facts.map((fact) => (
                      <div key={fact.label}>
                        <dt>{fact.label}</dt>
                        <dd>{fact.value}</dd>
                      </div>
                    ))}
                  </dl>
                  <div className="guide-details">
                    <section aria-labelledby={`eligibility-${index}`}>
                      <h3 id={`eligibility-${index}`}>Basic eligibility</h3>
                      <ul>
                        {guide.eligibility.map((item) => <li key={item}>{item}</li>)}
                      </ul>
                    </section>
                    <section aria-labelledby={`application-${index}`}>
                      <h3 id={`application-${index}`}>How to apply</h3>
                      <ol>
                        {guide.steps.map((item) => <li key={item}>{item}</li>)}
                      </ol>
                    </section>
                  </div>
                  {guide.openOfferIncomeLimits && (
                    <div className="guide-income-table">
                      <table>
                        <caption>
                          Open offers (Terbuka): monthly income ceilings by home type.
                          Other offer routes have different rules; check the linked LPHS criteria.
                        </caption>
                        <thead>
                          <tr>
                            <th scope="col">Type</th>
                            <th scope="col">Applicant</th>
                            <th scope="col">Household</th>
                          </tr>
                        </thead>
                        <tbody>
                          {guide.openOfferIncomeLimits.map((limit) => (
                            <tr key={limit.type}>
                              <th scope="row">{limit.type}</th>
                              <td>{limit.applicant}</td>
                              <td>{limit.household}</td>
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </div>
                  )}
                  {guide.note && <p className="guide-note">{guide.note}</p>}
                  <div className="guide-actions">
                    <a className="primary-button" href={guide.applyUrl} target="_blank" rel="noreferrer">
                      {guide.applyLabel} ↗
                    </a>
                    <div className="guide-sources">
                      <span>Official sources</span>
                      {guide.sources.map((source) => (
                        <a key={source.url} href={source.url} target="_blank" rel="noreferrer">
                          {source.label} ↗
                        </a>
                      ))}
                    </div>
                  </div>
                </article>
              ))}
            </div>
            <p className="notice">
              Rumah Watch does not submit applications or determine official
              eligibility. Guidance last verified against the linked official
              sources: <strong>{guideVerifiedAt}</strong>.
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
