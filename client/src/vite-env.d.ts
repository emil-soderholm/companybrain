/// <reference types="vite/client" />

// Määrittelee API-ympäristömuuttujien ja Electronin preload-sillan tyypit.
// Mahdollistaa niiden käytön TypeScript-koodissa.

interface ImportMetaEnv {
  readonly VITE_API_BASE_URL?: string;
}

type CompanyBrainResult<T> =
  | { kind: "success"; status: number; data: T }
  | { kind: "http-error"; status: number; data: unknown }
  | {
      kind: "transport-error";
      status?: number;
      error: {
        kind: "network" | "cancelled" | "timeout" | "invalid-response";
        message: string;
      };
    };

interface CompanyBrainAPI {
  getHealth(requestId: string): Promise<CompanyBrainResult<import("./api/types").HealthResponse>>;
  searchCustomers(
    requestId: string,
    query: string,
  ): Promise<CompanyBrainResult<import("./api/types").CustomerSearchResponse>>;
  getCustomerDetails(
    requestId: string,
    customerId: string,
  ): Promise<CompanyBrainResult<import("./api/types").CustomerDetails>>;
  openAgreementPdf(agreementId: string): Promise<boolean>;
  searchLaptops(
    requestId: string,
    query: string,
  ): Promise<CompanyBrainResult<import("./api/types").LaptopSearchResponse>>;
  getLaptopDetails(
    requestId: string,
    deviceId: string,
  ): Promise<CompanyBrainResult<import("./api/types").LaptopDetails>>;
  searchGuides(requestId: string, query: string): Promise<CompanyBrainResult<import("./api/types").GuideSearchResponse>>;
  getGuideDetails(requestId: string, guideRef: string, version: string | null): Promise<CompanyBrainResult<import("./api/types").GuideDetails>>;
  askCompanyBrain(requestId: string, payload: import("./api/askTypes").AskRequest): Promise<CompanyBrainResult<import("./api/askTypes").AskResponse>>;
  getTicketDetails(requestId: string, ticketId: string): Promise<CompanyBrainResult<import("./api/askTypes").TicketDetails>>;
  getLoanInventory(requestId: string): Promise<CompanyBrainResult<import("./api/askTypes").LoanInventoryResponse>>;
  openGuideLink(href: string): Promise<boolean>;
  cancelRequest(requestId: string): void;
}

interface Window {
  readonly companyBrainAPI?: CompanyBrainAPI;
}
