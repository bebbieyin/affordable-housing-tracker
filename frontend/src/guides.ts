export type SchemeGuide = {
  name: string;
  summary: string;
  facts: Array<{ label: string; value: string }>;
  eligibility: string[];
  steps: string[];
  note?: string;
  applyLabel: string;
  applyUrl: string;
  sources: Array<{ label: string; url: string }>;
};

export const guideVerifiedAt = "13 October 2026";

export const schemeGuides: SchemeGuide[] = [
  {
    name: "Rumah Selangorku",
    summary: "Affordable homes administered by LPHS for applicants in Selangor. This tracker also includes Komersial Mampu Milik projects from the same portal.",
    facts: [
      { label: "Area", value: "Selangor" },
      { label: "Minimum age", value: "18" },
      { label: "Income", value: "Varies by home type and offer route" },
    ],
    eligibility: [
      "The applicant and spouse must be Malaysian citizens.",
      "Single and married applicants aged 18 or older may apply.",
      "Income and existing-home rules vary by unit type and whether the project is an open, direct, or free offer. Check the current LPHS project list for the exact route.",
      "Komersial Mampu Milik: the published LPHS criteria set a household income ceiling of RM15,000, with priority for applicants at RM10,000 or below.",
      "Komersial Mampu Milik applicants must not already own an LPHS affordable commercial residence of the same category; an existing Rumah Selangorku owner may still apply for this category.",
    ],
    steps: [
      "Create an account on the LPHS eHartanah portal.",
      "Review the project’s category and offer route before applying.",
      "For open or direct offers, contact the developer and provide the requested supporting documents while units remain available.",
    ],
    note: "LPHS publishes different income tables for different Rumah Selangorku types and offer routes. Confirm the table attached to the project you want before submitting documents.",
    applyLabel: "Open LPHS application portal",
    applyUrl: "https://ehartanah.lphs.gov.my/",
    sources: [
      {
        label: "LPHS current project list and Rumah Selangorku criteria",
        url: "https://lphs.selangor.gov.my/storage/portal/senaraiProjek/Senarai_Projek_15_JAN_2026.pdf",
      },
      {
        label: "LPHS Komersial Mampu Milik criteria",
        url: "https://lphs.selangor.gov.my/storage/files/ac562881-96fc-4ce6-94ca-fd15cbb6d8dd/SENARAI%20PROJEK%20TERKINI%20HARTANAH%20HARGA%20KAWALAN%20NEGERI%20SELANGOR/rsku2ogos.pdf",
      },
    ],
  },
  {
    name: "Residensi Wilayah",
    summary: "The Federal Territories affordable housing programme formerly known as RUMAWIP.",
    facts: [
      { label: "Area", value: "Kuala Lumpur, Putrajaya, and Labuan" },
      { label: "Minimum age", value: "21" },
      { label: "Income", value: "Up to RM10,000 single · RM15,000 married" },
    ],
    eligibility: [
      "You must be a Malaysian citizen aged 21 or older.",
      "You must be born, live, or work in a Federal Territory.",
      "Gross monthly income must be RM10,000 or below for a single applicant, or RM15,000 or below for a married household.",
      "You generally must not own a residence in a Federal Territory. The official FAQ lists limited exceptions and current conditions.",
      "Only one application is allowed per household.",
    ],
    steps: [
      "Register an account and complete your personal profile.",
      "Choose one project and upload the required supporting documents through the portal.",
      "Check your account and email for the application decision. A complete application remains valid for 12 months.",
    ],
    applyLabel: "Register with Residensi Wilayah",
    applyUrl: "https://residensiwilayah.jwp.gov.my/register",
    sources: [
      {
        label: "Official eligibility and application guide",
        url: "https://residensiwilayah.jwp.gov.my/application",
      },
      {
        label: "Official Residensi Wilayah FAQ",
        url: "https://residensiwilayah.jwp.gov.my/faq",
      },
    ],
  },
  {
    name: "PR1MA",
    summary: "National affordable homes for middle-income Malaysians. This tracker covers only Central Region projects in Selangor, Kuala Lumpur, and Putrajaya.",
    facts: [
      { label: "Tracker area", value: "Selangor, Kuala Lumpur, and Putrajaya" },
      { label: "Minimum age", value: "21" },
      { label: "Income", value: "RM2,500–RM15,000 gross monthly" },
    ],
    eligibility: [
      "You must be a Malaysian citizen aged 21 or older; single and married applicants may apply.",
      "Individual or combined gross household income must be between RM2,500 and RM15,000 per month.",
      "A PR1MA home may be your first or second home.",
      "Additional state rules may apply, and PR1MA homes must be owner-occupied.",
    ],
    steps: [
      "Create a PR1MA account and receive your reference number.",
      "Apply to the development you want; registration alone does not enter you into a ballot.",
      "New launches may use balloting. For limited-unit developments, apply online and contact the appointed sales partner to confirm availability.",
    ],
    applyLabel: "Register with PR1MA",
    applyUrl: "https://prs.pr1ma.my/",
    sources: [
      {
        label: "Official PR1MA eligibility and application steps",
        url: "https://www.pr1ma.my/eligibility-home",
      },
      {
        label: "Official PR1MA FAQ",
        url: "https://www.pr1ma.my/faq",
      },
    ],
  },
  {
    name: "Residensi MADANI",
    summary: "Federal Territories affordable homes aimed at lower-income households buying their first home.",
    facts: [
      { label: "Area", value: "Kuala Lumpur, Putrajaya, and Labuan" },
      { label: "Minimum age", value: "18" },
      { label: "Income", value: "Up to RM8,000 gross household monthly" },
    ],
    eligibility: [
      "You must be a Malaysian citizen aged 18 or older. If married, your spouse must also be Malaysian.",
      "Gross household income must be RM8,000 or below per month.",
      "You must be born, work, or be a registered voter in a Federal Territory.",
      "This must be your first home.",
      "The portal states that someone who has applied for Residensi Wilayah cannot also apply for a Residensi MADANI project.",
    ],
    steps: [
      "Register an account and complete your personal profile.",
      "Choose a project and upload the required supporting documents through the portal.",
      "Check your account and email for the application decision. A complete application remains valid for 12 months.",
    ],
    applyLabel: "Register with Residensi MADANI",
    applyUrl: "https://residensimadani.jwp.gov.my/register",
    sources: [
      {
        label: "Official eligibility and application guide",
        url: "https://residensimadani.jwp.gov.my/application",
      },
      {
        label: "Official Residensi MADANI FAQ",
        url: "https://residensimadani.jwp.gov.my/faq",
      },
    ],
  },
];
