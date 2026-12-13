// Määrittelee backendin palauttamien tietojen TypeScript-tyypit.
// Samoja tietotyyppejä käytetään selain- ja työpöytäsovelluksessa.

export interface HealthResponse {
  status: string;
  service: string;
  database: string;
}

export interface CustomerSummary {
  customer_id: string;
  organisation_name: string;
  support_email: string;
  site: string;
}

export interface CustomerSearchResponse {
  items: CustomerSummary[];
  count: number;
}

export interface CustomerLaptopSummary {
  device_id: string;
  manufacturer: string;
  model: string;
  serial_number: string;
  operating_system: string;
  site: string;
  status: string;
}

export interface LaptopSummary extends CustomerLaptopSummary {
  customer_id: string;
  organisation_name: string;
}

export interface CustomerAgreementSummary {
  agreement_id: string;
  title: string;
  support_plan: string;
  valid_from: string;
  valid_until: string;
  status: "Current" | "Upcoming" | "Expired";
  pdf_filename: string;
  pdf_url: string;
}

export interface LaptopSearchResponse {
  items: LaptopSummary[];
  count: number;
}

export interface LinkedTicketSummary {
  ticket_id: string;
  opened_at: string;
  title: string;
  status: string;
  resolution: string | null;
}

export interface LaptopDetails extends LaptopSummary {
  tickets: LinkedTicketSummary[];
}

export interface CustomerTicketSummary extends LinkedTicketSummary {
  device_id: string | null;
  description: string;
}

export interface CustomerDetails extends CustomerSummary {
  agreements: CustomerAgreementSummary[];
  laptops: CustomerLaptopSummary[];
  tickets: CustomerTicketSummary[];
}

export interface GuideVersionInfo {
  guide_id: string;
  version: string;
  status: string;
  effective_from: string | null;
  effective_until: string | null;
  updated_at: string | null;
  filename_slug: string;
}

export interface GuideSummary extends GuideVersionInfo {
  title: string;
  snippet: string | null;
  rank: number | null;
}

export interface GuideSearchResponse {
  items: GuideSummary[];
  count: number;
}

export interface GuideDetails extends GuideVersionInfo {
  title: string;
  body_markdown: string;
  versions: GuideVersionInfo[];
}
