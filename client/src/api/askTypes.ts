// Ask-rajapinnan ja lähdetietueiden vastausmallit.
export interface AskRequest {
  question: string;
  as_of?: string | null;
}

// Viitenumero yhdistää vastaustekstin, lähdekortin ja avattavan tietueen.
export interface AskCitation {
  index: number;
  source_type: string;
  source_id: string;
  title: string;
  section: string | null;
  version: string | null;
  status: string | null;
  link: string;
  excerpt: string;
}

export interface AskResponse {
  answer: string;
  citations: AskCitation[];
  provider: string;
  model: string;
  used_fallback: boolean;
}

export interface TicketDetails {
  ticket_id: string;
  customer_id: string;
  organisation_name: string;
  device_id: string | null;
  device_model: string | null;
  device_status: string | null;
  opened_at: string;
  title: string;
  description: string;
  status: string;
  resolution: string | null;
  handovers: { source_filename: string; recorded_at: string; note_text: string }[];
}

export interface LoanInventoryResponse {
  items: { loan_device_id: string; model: string; pickup_site: string; status: string; last_checked_at: string }[];
  count: number;
  last_checked_at: string | null;
  snapshot_warning: string;
}
