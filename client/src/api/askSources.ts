// Muuntaa vain tunnetut lähdepolut sovelluksen sisäiseksi navigoinniksi.
import type { AskCitation } from "./askTypes";

export type CitationTarget =
  | { type: "customer"; customerId: string; agreementId?: string }
  | { type: "device"; deviceId: string }
  | { type: "guide"; guideRef: string; version?: string }
  | { type: "ticket"; ticketId: string }
  | { type: "loan_inventory" };

// Hyväksyy lähdelinkin vain, kun polku vastaa viitteen tyyppiä, tunnusta ja versiota.
export function citationTarget(citation: AskCitation): CitationTarget | null {
  const { source_type: type, source_id: id, link } = citation;
  switch (type) {
    case "laptop":
      return /^LT-\d{1,32}$/.test(id) && link === `/devices/${id}` ? { type: "device", deviceId: id } : null;
    case "customer":
      return /^CUST-\d{1,32}$/.test(id) && link === `/customers/${id}` ? { type: "customer", customerId: id } : null;
    case "agreement": {
      const match = /^\/customers\/(CUST-\d{1,32})\?agreement=(AGR-[A-Z0-9-]{1,120})$/.exec(link);
      return match && match[2] === id ? { type: "customer", customerId: match[1], agreementId: id } : null;
    }
    case "guide": {
      const match = /^\/guides\/(GUIDE-\d{1,32})(?:\?version=([A-Za-z0-9][A-Za-z0-9._-]{0,63}))?$/.exec(link);
      return match && match[1] === id && (match[2] ?? null) === citation.version
        ? { type: "guide", guideRef: id, version: match[2] }
        : null;
    }
    case "ticket":
    case "handover":
      return /^HD-\d{1,32}$/.test(id) && link === `/tickets/${id}` ? { type: "ticket", ticketId: id } : null;
    case "loan_inventory":
      return id === "LOAN-INVENTORY" && link === "/devices" ? { type: "loan_inventory" } : null;
    default:
      return null;
  }
}
