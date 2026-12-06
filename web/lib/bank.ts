/** Words for the Project Bank (Major Project Policy §6, §6.9, §6.10), as people say them. Keys match the server's. */

import type { BankStatus } from "./api/types";

export const SOURCES: Record<string, string> = {
  faculty: "Faculty research or idea",
  tbi: "Suggested by TBI",
  crpc: "Suggested by CRPC (industry)",
  student: "Student proposed",
  societal_sdg: "Societal or SDG problem",
  interdisciplinary: "Interdisciplinary",
  alumni: "Alumni or industry",
  consultancy: "Consultancy",
};

/** §6: ideas from outside KIET are technically reviewed by the department first. */
export const OUTSIDE_SOURCES = ["tbi", "crpc", "alumni", "consultancy"];

export const CATEGORIES: Record<string, string> = {
  research: "Research",
  consultancy: "Consultancy",
  industry_alumni: "Industry or alumni",
  industry_sponsored: "Industry sponsored",
  innovation_technology: "Innovation and technology",
  entrepreneurship: "Entrepreneurship",
  product_prototype: "Product or prototype",
  interdisciplinary: "Interdisciplinary",
  hackathon: "Hackathon",
};

export const OUTCOME_GROUPS: { title: string; items: Record<string, string> }[] = [
  {
    title: "Research",
    items: {
      "research.publication": "Publication",
      "research.novel_findings": "Novel findings",
      "research.method_model": "A new method or model",
      "research.further_research": "Grounds for further research",
    },
  },
  {
    title: "Intellectual property",
    items: { "ip.patent": "Patent", "ip.copyright": "Copyright", "ip.design": "Design registration", "ip.other": "Other IP" },
  },
  {
    title: "Product",
    items: {
      "product.prototype": "Prototype",
      "product.product": "Working product",
      "product.demonstrator": "Demonstrator",
      "product.industry_ready": "Industry-ready solution",
      "product.technology_transfer": "Technology transfer",
    },
  },
  {
    title: "Entrepreneurship",
    items: {
      "entrepreneurship.proof_of_concept": "Proof of concept",
      "entrepreneurship.startup_prototype": "Start-up prototype",
      "entrepreneurship.commercialisation": "Commercialisation",
      "entrepreneurship.venture": "A new venture",
    },
  },
];

export const OUTCOMES: Record<string, string> = Object.assign({}, ...OUTCOME_GROUPS.map((group) => group.items));

export const TAGS: Record<string, string> = {
  faculty_research: "Faculty research",
  consultancy: "Consultancy",
  industry_alumni: "Industry or alumni",
  tbi_suggested: "TBI suggested",
  crpc_industry_suggested: "CRPC suggested",
  student_proposed: "Student proposed",
  interdisciplinary: "Interdisciplinary",
  sdg_based: "SDG based",
};

/** The UN Sustainable Development Goals, short names. */
export const SDGS: string[] = [
  "No poverty",
  "Zero hunger",
  "Good health and well-being",
  "Quality education",
  "Gender equality",
  "Clean water and sanitation",
  "Affordable and clean energy",
  "Decent work and economic growth",
  "Industry, innovation and infrastructure",
  "Reduced inequalities",
  "Sustainable cities and communities",
  "Responsible consumption and production",
  "Climate action",
  "Life below water",
  "Life on land",
  "Peace, justice and strong institutions",
  "Partnerships for the goals",
];

export const STATUS: Record<BankStatus, { label: string; tone: "slate" | "green" | "red" | "orange" | "sky" | "navy" }> = {
  draft: { label: "Draft", tone: "slate" },
  submitted: { label: "Waiting for review", tone: "sky" },
  in_review: { label: "In review", tone: "sky" },
  returned: { label: "Returned", tone: "orange" },
  approved: { label: "Approved", tone: "green" },
  rejected: { label: "Rejected", tone: "red" },
  retired: { label: "Retired", tone: "slate" },
};

export const PROGRAMMES = { major: "Major Project", mini: "Mini Project" } as const;

/** "86% alike". */
export function alike(score: number): string {
  return `${Math.round(score * 100)}% alike`;
}
