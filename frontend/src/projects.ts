export type Project = {
  id: number;
  name: string;
  scheme: string;
  state: string;
  locality: string;
  price: number | null;
  style: string;
};

// Fictional design fixtures, not collected listings or verified locations.
export const projects: Project[] = [
  {
    id: 1,
    name: "Sample: Taman Seri Embun",
    scheme: "Rumah Selangorku",
    state: "Selangor",
    locality: "Shah Alam",
    price: 250000,
    style: "sage",
  },
  {
    id: 2,
    name: "Sample: Residensi Kota Hijau",
    scheme: "Residensi Wilayah",
    state: "W.P. Kuala Lumpur",
    locality: "Kuala Lumpur",
    price: 300000,
    style: "sand",
  },
  {
    id: 3,
    name: "Sample: Harmoni Putrajaya",
    scheme: "PR1MA",
    state: "W.P. Putrajaya",
    locality: "Putrajaya",
    price: 280000,
    style: "blue",
  },
  {
    id: 4,
    name: "Sample: Residensi Suria",
    scheme: "Residensi Madani",
    state: "W.P. Kuala Lumpur",
    locality: "Kuala Lumpur",
    price: null,
    style: "rose",
  },
  {
    id: 5,
    name: "Sample: Pangsapuri Angsana",
    scheme: "Rumah Selangorku",
    state: "Selangor",
    locality: "Kajang",
    price: 200000,
    style: "sand",
  },
  {
    id: 6,
    name: "Sample: Seri Mutiara",
    scheme: "Komersial Mampu Milik",
    state: "Selangor",
    locality: "Petaling Jaya",
    price: null,
    style: "sage",
  },
];

export function filterProjects(
  query: string,
  scheme: string,
  state: string,
): Project[] {
  const search = query.trim().toLowerCase();
  return projects.filter(
    (project) =>
      (!scheme || project.scheme === scheme) &&
      (!state || project.state === state) &&
      `${project.name} ${project.locality}`.toLowerCase().includes(search),
  );
}

export function formatPrice(price: number | null): string {
  return price === null
    ? "Not provided"
    : `RM ${price.toLocaleString("en-MY")}`;
}
