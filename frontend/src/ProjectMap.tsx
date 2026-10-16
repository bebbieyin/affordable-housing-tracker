import { useEffect, useRef } from "react";
import { LngLatBounds, MapLibreMap, Marker, NavigationControl, setWorkerUrl } from "maplibre-gl";
import "maplibre-gl/dist/maplibre-gl.css";
import workerUrl from "maplibre-gl/dist/maplibre-gl-worker.mjs?worker&url";
import type { LocatedProject, Project } from "./projects";

// MapLibre finds its worker next to its own file, which bundling moves; use
// Vite's bundled copy of the worker instead.
setWorkerUrl(workerUrl);

// OpenFreeMap: free map tiles with no API key or view limit (openfreemap.org).
const MAP_STYLE = "https://tiles.openfreemap.org/styles/liberty";
// Klang Valley, shown until there are located projects to fit.
const DEFAULT_CENTER: [number, number] = [101.625, 3.125];

export default function ProjectMap({
  projects,
  onSelect,
}: {
  projects: LocatedProject[];
  onSelect: (project: Project) => void;
}) {
  const container = useRef<HTMLDivElement>(null);
  const map = useRef<MapLibreMap | null>(null);
  useEffect(() => {
    if (container.current === null) return;
    const instance = new MapLibreMap({
      container: container.current,
      style: MAP_STYLE,
      center: DEFAULT_CENTER,
      zoom: 9,
    });
    instance.addControl(new NavigationControl({ showCompass: false }));
    map.current = instance;
    return () => {
      map.current = null;
      instance.remove();
    };
  }, []);
  useEffect(() => {
    const instance = map.current;
    if (instance === null) return;
    // One pin per project with official coordinates; selecting it opens the details.
    const markers = projects.map((project) => {
      const marker = new Marker({ color: "#146653" })
        .setLngLat([project.longitude, project.latitude])
        .addTo(instance);
      const element = marker.getElement();
      element.title = project.name;
      element.setAttribute("aria-label", project.name);
      element.addEventListener("click", () => onSelect(project));
      return marker;
    });
    if (projects.length > 0) {
      const bounds = new LngLatBounds();
      projects.forEach((project) => bounds.extend([project.longitude, project.latitude]));
      instance.fitBounds(bounds, { padding: 48, maxZoom: 14, duration: 0 });
    }
    return () => markers.forEach((marker) => marker.remove());
  }, [projects, onSelect]);
  return <div ref={container} className="project-map" />;
}
