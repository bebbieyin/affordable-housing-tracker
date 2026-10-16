export type SchemeGuide = {
  name: string;
  summary: string;
  facts: Array<{ label: string; value: string }>;
  eligibility: string[];
  steps: string[];
  openOfferIncomeLimits?: Array<{ type: string; applicant: string; household: string }>;
  note?: string;
  applyLabel: string;
  applyUrl: string;
  sources: Array<{ label: string; url: string }>;
};

export const guideVerifiedAt = "16 October 2026";

export const schemeGuides: SchemeGuide[] = [
  {
    name: "Rumah Selangorku",
    summary: "Affordable homes administered by LPHS for applicants in Selangor. This tracker also includes Komersial Mampu Milik projects from the same portal.",
    facts: [
      { label: "Area", value: "Selangor" },
      { label: "Minimum age", value: "18" },
      { label: "Income", value: "Varies by home type and offer route" },
      { label: "Who it serves", value: "Lower- to middle-income applicants" },
      { label: "Price", value: "Check the specific project and home type" },
      { label: "Commercial category", value: "Serviced apartments and SOHO / SOVO / SOFO" },
    ],
    eligibility: [
      "The applicant and spouse must be Malaysian citizens.",
      "Single and married applicants aged 18 or older may apply.",
      "Income and existing-home rules vary by unit type and whether the project is an open, direct, or free offer. Check the current LPHS project list for the exact route.",
      "For direct offers (Terus), Types C, D, E and E Khas have ceilings of RM14,500 for the applicant and RM20,000 for the household. These are different from the open-offer limits below.",
      "Komersial Mampu Milik: the published LPHS criteria set a household income ceiling of RM15,000, with priority for applicants at RM10,000 or below.",
      "Komersial Mampu Milik applicants must not already own an LPHS affordable commercial residence of the same category; an existing Rumah Selangorku owner may still apply for this category.",
    ],
    steps: [
      "Create an account on the LPHS eHartanah portal.",
      "Review the project’s category and offer route before applying.",
      "For open, direct or free offers, prepare MyKad copies, income evidence, EPF records, a CCRIS credit report and relevant marital-status documents. Follow the LPHS checklist for your circumstances.",
      "For open, direct or free offers, contact the developer and provide the requested supporting documents while units remain available.",
    ],
    openOfferIncomeLimits: [
      { type: "A", applicant: "RM3,500", household: "RM5,000" },
      { type: "B", applicant: "RM7,000", household: "RM10,000" },
      { type: "C", applicant: "RM10,000", household: "RM14,500" },
      { type: "D / E / E Khas", applicant: "RM14,500", household: "RM20,000" },
    ],
    note: "RSKU 2.0 uses Type A–E categories. The 3.0 policy introduces Solo, Duo, Trio and Quad layouts. These are policy versions within Rumah Selangorku. Confirm the version, offer route and price on your chosen listing; older type prices and income tables do not apply to every project.",
    applyLabel: "Open LPHS application portal",
    applyUrl: "https://ehartanah.lphs.gov.my/",
    sources: [
      {
        label: "Official eligibility and application portal",
        url: "https://ehartanah.lphs.gov.my/",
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
      { label: "Who it serves", value: "Low- and middle-income applicants" },
      { label: "Scheme price ceiling", value: "RM300,000 per unit" },
      { label: "Home type", value: "Strata homes · 3 bedrooms, 2 bathrooms" },
    ],
    eligibility: [
      "You must be a Malaysian citizen aged 21 or older.",
      "You must be born, live, or work in a Federal Territory.",
      "Gross monthly income must be RM10,000 or below for a single applicant, or RM15,000 or below for a married household.",
      "You generally must not own a residence in a Federal Territory. The official FAQ lists limited exceptions and current conditions.",
      "Only one application is allowed per household.",
      "If you have applied for Residensi Wilayah, the portal says you cannot also apply for Residensi MADANI.",
    ],
    steps: [
      "Register an account and complete your personal profile.",
      "Choose one project and follow its supporting-document checklist. Upload through the portal within 30 days of account registration; the FAQ says the application is automatically cancelled if you miss this deadline.",
      "Check your account and email for the decision. Your application remains valid for 12 months from the date all supporting documents are uploaded.",
      "If marked Layak Ditawar (eligible for an offer), select BERMINAT (interested) or TIDAK BERMINAT (not interested) within 30 days of the offer. If interested, contact the developer for the next steps.",
    ],
    note: "A 10-year resale restriction applies. Check the official conditions and permitted exceptions before planning a future sale or transfer.",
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
      {
        label: "Official registration conditions and resale restriction",
        url: "https://residensiwilayah.jwp.gov.my/register",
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
      { label: "Who it serves", value: "Middle-income applicants" },
      { label: "Home ownership", value: "First or second home" },
      { label: "Use", value: "Owner-occupied · no subletting" },
    ],
    eligibility: [
      "You must be a Malaysian citizen aged 21 or older; single and married applicants may apply.",
      "Individual or combined gross household income must be between RM2,500 and RM15,000 per month.",
      "A PR1MA home may be your first or second home.",
      "Additional state rules may apply. You must live in the PR1MA home yourself; subletting is not allowed.",
    ],
    steps: [
      "Create a PR1MA account and receive your reference number.",
      "Apply to the development you want; registration alone does not enter you into a ballot.",
      "New launches may use balloting. For limited-unit developments, apply online and contact the appointed sales partner to confirm availability.",
      "After selection, choose an available unit, apply for financing with your preferred financial institution and complete the sale and purchase agreement.",
    ],
    note: "PR1MA says registered applicants will be notified of new launches in their preferred locations. You still need to apply to each development to enter its ballot. This tracker covers Central Region only.",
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
      { label: "Scheme price ceiling", value: "RM200,000 per unit" },
      { label: "Minimum size", value: "750 sq ft" },
      { label: "Home type", value: "Strata homes · 3 bedrooms, 2 bathrooms" },
    ],
    eligibility: [
      "You must be a Malaysian citizen aged 18 or older. If married, your spouse must also be Malaysian.",
      "Gross household income must be RM8,000 or below per month.",
      "You must be born, work, or be a registered voter in a Federal Territory.",
      "This must be your first home.",
      "Single applicants may apply. Only one application is allowed per household (husband and wife).",
      "The portal states that someone who has applied for Residensi Wilayah cannot also apply for a Residensi MADANI project.",
    ],
    steps: [
      "Register an account and complete your personal profile.",
      "Choose a project. Prepare your MyKad, statutory declaration, three months of payslips (or bank statements if you have no payslips), CCRIS credit report, employment or business evidence and voter record. Follow the official checklist for spouse and family documents where relevant.",
      "Upload supporting documents through the portal within 30 days of account registration; the FAQ says missing this deadline automatically cancels the application.",
      "Check your account and email for the decision. Your application remains valid for 12 months from the date all supporting documents are uploaded.",
      "If marked Layak Ditawar (eligible for an offer), respond BERMINAT (interested) or TIDAK BERMINAT (not interested) within 30 days of the offer. If interested, continue with the developer.",
    ],
    note: "A 10-year resale restriction applies from the first sale and purchase agreement. Financing is your responsibility; the FAQ says to obtain JWP approval before applying for housing financing.",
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
