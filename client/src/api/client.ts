// Hoitaa käyttöliittymän ja backendin välisen API-liikenteen.
// Valitsee selaimen tai Electronin käyttämän yhteystavan.
// Käsittelee virheet, vastausten validoinnin ja aikakatkaisut.

import type {
  CustomerDetails,
  CustomerSearchResponse,
  GuideDetails,
  GuideSearchResponse,
  HealthResponse,
  LaptopDetails,
  LaptopSearchResponse,
} from "./types";
import type { AskRequest, AskResponse, LoanInventoryResponse, TicketDetails } from "./askTypes";

// Selaimen oletusosoite käyttää Viten tai Nginxin saman alkuperän välitystä.
const apiBaseUrl = (import.meta.env.VITE_API_BASE_URL?.trim() || "/api").replace(/\/+$/, "");

const requestTimeoutMs = 10_000;
// Kielimallin 45 sekunnin oletusraja tarvitsee lisäksi aikaa haulle ja vastaukselle.
const askTimeoutMs = 60_000;

type JsonRequestOptions = { init: RequestInit; timeoutMs: number };

export class ApiError extends Error {
  constructor(
    message: string,
    public readonly status?: number,
    public readonly kind: "response" | "network" | "cancelled" | "timeout" = "response",
  ) {
    super(message);
    this.name = "ApiError";
  }
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

function hasStringFields(value: unknown, fields: string[]): boolean {
  return isRecord(value) && fields.every((field) => typeof value[field] === "string");
}

// Tarkistaa listan jokaisen rivin ja sen, että lukumäärä vastaa listan pituutta.
function isSearchResponse(value: unknown, isItem: (item: unknown) => boolean): boolean {
  return isRecord(value)
    && Array.isArray(value.items)
    && value.count === value.items.length
    && value.items.every(isItem);
}

function isCustomerSummary(value: unknown): boolean {
  return hasStringFields(value, ["customer_id", "organisation_name", "support_email", "site"]);
}

function isCustomerLaptop(value: unknown): boolean {
  return hasStringFields(value, [
    "device_id", "manufacturer", "model",
    "serial_number", "operating_system", "site", "status",
  ]);
}

function isLaptopSummary(value: unknown): boolean {
  return isCustomerLaptop(value) && hasStringFields(value, ["customer_id", "organisation_name"]);
}

function isLinkedTicket(value: unknown): boolean {
  return isRecord(value)
    && hasStringFields(value, ["ticket_id", "opened_at", "title", "status"])
    && (value.resolution === null || typeof value.resolution === "string");
}

function isCustomerAgreement(value: unknown): boolean {
  return isRecord(value)
    && hasStringFields(value, [
      "agreement_id", "title", "support_plan", "valid_from", "valid_until", "pdf_filename", "pdf_url",
    ])
    && (value.status === "Current" || value.status === "Upcoming" || value.status === "Expired");
}

function isCustomerTicket(value: unknown): boolean {
  return isRecord(value) && isLinkedTicket(value)
    && typeof value.description === "string"
    && (value.device_id === null || typeof value.device_id === "string");
}

// Tarkistaa myös asiakastietoihin kuuluvien listojen sisällön.
function isCustomerDetails(value: unknown): boolean {
  return isRecord(value) && isCustomerSummary(value)
    && Array.isArray(value.agreements) && value.agreements.every(isCustomerAgreement)
    && Array.isArray(value.laptops) && value.laptops.every(isCustomerLaptop)
    && Array.isArray(value.tickets) && value.tickets.every(isCustomerTicket);
}

// Päivämääräkenttä voi olla vastauksessa merkkijono tai null.
function isGuideVersion(value: unknown): value is Record<string, unknown> {
  return isRecord(value)
    && hasStringFields(value, ["guide_id", "version", "status", "filename_slug"])
    && ["effective_from", "effective_until", "updated_at"].every(
      (field) => value[field] === null || typeof value[field] === "string",
    );
}

function isGuideSummary(value: unknown): boolean {
  return isGuideVersion(value)
    && value.status === "published" && typeof value.title === "string"
    && (value.snippet === null || typeof value.snippet === "string")
    && (value.rank === null || Number.isFinite(value.rank));
}

function isGuideDetails(value: unknown): boolean {
  return isGuideVersion(value) && hasStringFields(value, ["title", "body_markdown"])
    && Array.isArray(value.versions) && value.versions.every(isGuideVersion);
}

// Tarkistaa vastauksen rakenteen ja estää kahden eri lähteen saamasta samaa viitenumeroa.
function isAskResponse(value: unknown): boolean {
  if (!isRecord(value) || !hasStringFields(value, ["answer", "provider", "model"])
    || typeof value.used_fallback !== "boolean" || !Array.isArray(value.citations)) return false;

  const indices = new Set<number>();
  return value.citations.every((item: unknown) => {
    if (!isRecord(item) || typeof item.index !== "number" || !Number.isSafeInteger(item.index) || item.index < 1
      || indices.has(item.index) || !hasStringFields(item, ["source_type", "source_id", "title", "link", "excerpt"])
      || !["section", "version", "status"].every((key) => item[key] === null || typeof item[key] === "string")) {
      return false;
    }
    indices.add(item.index);
    return true;
  });
}

function getErrorMessage(status: number, body: unknown): string {
  if (isRecord(body)) {
    if (typeof body.detail === "string" && body.detail.trim()) {
      return body.detail;
    }

    if (Array.isArray(body.detail)) {
      const message = body.detail
        .flatMap((entry) =>
          isRecord(entry) && typeof entry.msg === "string" && entry.msg.trim()
            ? [entry.msg]
            : [],
        )
        .join("; ");
      if (message) return message;
    }

    if (status === 503 && body.status === "degraded"
      && body.service === "companybrain-api" && body.database === "unavailable") {
      return "The API is running, but the database is unavailable.";
    }
  }

  switch (status) {
    case 404:
      return "The requested resource was not found.";
    case 422:
      return "The request could not be validated.";
    case 503:
      return "The API is temporarily unavailable.";
    default:
      return `The API request failed (HTTP ${status}).`;
  }
}

// Tarkistaa HTTP-tilan ja datan ennen kuin näkymä saa tyypitetyn vastauksen.
function readResponse<T>(
  status: number,
  ok: boolean,
  body: unknown,
  validate?: (body: unknown) => boolean,
): T {
  if (!ok) {
    throw new ApiError(getErrorMessage(status, body), status);
  }
  if (validate && !validate(body)) {
    throw new ApiError("The API returned an unexpected response.", status);
  }
  return body as T;
}

export async function get<T>(
  path: string,
  validate?: (body: unknown) => boolean,
  signal?: AbortSignal,
): Promise<T> {
  return requestJson<T>(path, validate, signal);
}

// Selaimessa sama ohjain katkaisee pyynnön ja JSONin lukemisen.
async function requestJson<T>(
  path: string,
  validate?: (body: unknown) => boolean,
  signal?: AbortSignal,
  options?: JsonRequestOptions,
): Promise<T> {
  const url = `${apiBaseUrl}/${path.replace(/^\/+/, "")}`;
  const controller = new AbortController();
  let response: Response | undefined;

  const cancel = () => controller.abort(
    new ApiError("The API request was cancelled.", response?.status, "cancelled"),
  );

  if (signal?.aborted) {
    cancel();
    controller.signal.throwIfAborted();
  }

  signal?.addEventListener("abort", cancel, { once: true });
  const timer = setTimeout(() => controller.abort(
    new ApiError("The API request timed out.", response?.status, "timeout"),
  ), options?.timeoutMs ?? requestTimeoutMs);

  try {
    try {
      response = await fetch(url, { ...options?.init, signal: controller.signal });
    } catch {
      controller.signal.throwIfAborted();
      throw new ApiError("Could not reach the API. Check your connection.", undefined, "network");
    }

    let body: unknown;
    try {
      body = await response.json();
    } catch (error) {
      controller.signal.throwIfAborted();
      if (!(error instanceof SyntaxError)) {
        throw new ApiError("Could not read the API response.", response.status, "network");
      }
      const message = response.ok
        ? "The API returned invalid JSON."
        : getErrorMessage(response.status, undefined);
      throw new ApiError(message, response.status);
    }
    controller.signal.throwIfAborted();

    return readResponse<T>(response.status, response.ok, body, validate);
  } finally {
    clearTimeout(timer);
    signal?.removeEventListener("abort", cancel);
  }
}

// Käyttää Electronin siltaa, kun se on saatavilla. Molemmat reitit validoivat saman vastauksen.
async function request<T>(
  getPath: () => string,
  invoke: (api: CompanyBrainAPI, requestId: string) => Promise<CompanyBrainResult<T>>,
  validate: (body: unknown) => boolean,
  signal?: AbortSignal,
  options?: JsonRequestOptions,
): Promise<T> {
  const api = typeof window === "undefined" ? undefined : window.companyBrainAPI;
  if (!api) return requestJson<T>(getPath(), validate, signal, options);

  const cancelledError = (status?: number) =>
    new ApiError("The API request was cancelled.", status, "cancelled");
  if (signal?.aborted) throw cancelledError();

  const requestId = crypto.randomUUID();
  const cancel = () => {
    try {
      api.cancelRequest(requestId);
    } catch {
      // IPC-vastaus tai pääprosessin aikakatkaisu päättää pyynnön silti.
    }
  };

  let reply: CompanyBrainResult<T>;
  try {
    const pending = invoke(api, requestId);
    signal?.addEventListener("abort", cancel, { once: true });
    // Lähettää peruutuksen myös, jos signaali ehti laueta IPC-kutsun aikana.
    if (signal?.aborted) cancel();
    reply = await pending;
  } catch {
    if (signal?.aborted) throw cancelledError();
    throw new ApiError("Could not complete the Electron API request.", undefined, "network");
  } finally {
    signal?.removeEventListener("abort", cancel);
  }

  if (signal?.aborted) throw cancelledError(reply?.status);
  if (reply?.kind === "transport-error" && reply.error) {
    const { kind, message } = reply.error;
    throw new ApiError(message, reply.status, kind === "invalid-response" ? "response" : kind);
  }
  if (reply?.kind === "success" || reply?.kind === "http-error") {
    return readResponse<T>(reply.status, reply.kind === "success", reply.data, validate);
  }
  throw new ApiError("The Electron API returned an unexpected reply.");
}

export function getHealth(signal?: AbortSignal): Promise<HealthResponse> {
  return request(
    () => "health",
    (api, requestId) => api.getHealth(requestId),
    (body) => isRecord(body) && body.status === "ok"
      && body.service === "companybrain-api" && body.database === "connected",
    signal,
  );
}

function validateSearchQuery(query: string): void {
  if (query.length > 200 || [...query].length > 100) {
    throw new ApiError("Search query must be at most 100 characters.");
  }
}

export async function searchCustomers(query: string, signal?: AbortSignal): Promise<CustomerSearchResponse> {
  validateSearchQuery(query);
  return request(
    () => `customers?${new URLSearchParams({ q: query })}`,
    (api, requestId) => api.searchCustomers(requestId, query),
    (body) => isSearchResponse(body, isCustomerSummary),
    signal,
  );
}

// Hakee asiakastiedot samalla peruutettavalla pyynnöllä selaimessa ja Electronissa.
export async function getCustomerDetails(customerId: string, signal?: AbortSignal): Promise<CustomerDetails> {
  const id = customerId.trim();
  if (!id || id.length > 128 || id === "." || id === ".." || /[/\\%\x00-\x1f\x7f\uD800-\uDFFF]/u.test(id)) {
    throw new ApiError("Invalid customer ID.");
  }
  return request(
    () => `customers/${encodeURIComponent(id)}`,
    (api, requestId) => api.getCustomerDetails(requestId, id),
    isCustomerDetails,
    signal,
  );
}

// Muodostaa PDF-osoitteen API:n perusosoitteesta ja tarkistetusta tunnisteesta.
export function getAgreementPdfUrl(agreementId: string): string | null {
  if (!/^[A-Za-z0-9_-]{1,128}$/.test(agreementId)) return null;

  const url = URL.parse(`${apiBaseUrl}/agreements/${agreementId}/pdf`, window.location.href);
  if (!url || !["http:", "https:"].includes(url.protocol) || url.username || url.password) return null;
  return url.href;
}

// Pyytää Electronin pääprosessia avaamaan sopimuksen oletusselaimessa.
export async function openAgreementPdf(agreementId: string): Promise<void> {
  const opened = await window.companyBrainAPI?.openAgreementPdf(agreementId);
  if (!opened) throw new ApiError("Could not open the agreement PDF.");
}

export async function searchLaptops(query: string, signal?: AbortSignal): Promise<LaptopSearchResponse> {
  validateSearchQuery(query);
  return request(
    () => `laptops?${new URLSearchParams({ q: query })}`,
    (api, requestId) => api.searchLaptops(requestId, query),
    (body) => isSearchResponse(body, isLaptopSummary),
    signal,
  );
}

export async function getLaptopDetails(deviceId: string, signal?: AbortSignal): Promise<LaptopDetails> {
  if (/[\uD800-\uDFFF]/u.test(deviceId)) {
    throw new ApiError("Device ID contains malformed Unicode.");
  }
  return request(
    () => `laptops/${encodeURIComponent(deviceId)}`,
    (api, requestId) => api.getLaptopDetails(requestId, deviceId),
    (body) => isRecord(body) && isLaptopSummary(body)
      && Array.isArray(body.tickets) && body.tickets.every(isLinkedTicket),
    signal,
  );
}

// Tyhjä haku listaa julkaistut ohjeet ilman q-parametria.
export async function searchGuides(query: string, signal?: AbortSignal): Promise<GuideSearchResponse> {
  const term = query.trim();
  validateSearchQuery(term);
  const params = new URLSearchParams({ status: "published" });
  if (term) params.set("q", term);
  return request(
    () => `guides?${params}`,
    (api, requestId) => api.searchGuides(requestId, term),
    (body) => isSearchResponse(body, isGuideSummary),
    signal,
  );
}

// Ilman versiota hyväksyy julkaistun oppaan. Ask-viite voi pyytää tarkan version.
export async function getGuideDetails(guideRef: string, signal?: AbortSignal, version?: string): Promise<GuideDetails> {
  if (!/^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$/.test(guideRef)
    || (version !== undefined && !/^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$/.test(version))) {
    throw new ApiError("Invalid guide reference.");
  }

  const guide = await request<GuideDetails>(
    () => `guides/${encodeURIComponent(guideRef)}${version ? `?${new URLSearchParams({ version })}` : ""}`,
    (api, requestId) => api.getGuideDetails(requestId, guideRef, version ?? null),
    isGuideDetails,
    signal,
  );
  if (version ? guide.version !== version : guide.status !== "published") {
    throw new ApiError(version ? "The cited guide revision is unavailable." : "This guide revision is not published.");
  }
  return guide;
}

// Lähettää kysymyksen palvelimelle ilman mallipalvelun tunnuksia.
export async function askCompanyBrain(input: AskRequest, signal?: AbortSignal): Promise<AskResponse> {
  const question = input.question.trim();
  if (!question || [...question].length > 1000) throw new ApiError("Enter a question of 1–1,000 characters.");
  const payload = { question, as_of: input.as_of };
  return request(
    () => "ask",
    (api, requestId) => api.askCompanyBrain(requestId, payload),
    isAskResponse,
    signal,
    {
      init: {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
        redirect: "error",
      },
      timeoutMs: askTimeoutMs,
    },
  );
}

export async function getTicketDetails(ticketId: string, signal?: AbortSignal): Promise<TicketDetails> {
  if (!/^HD-\d{1,32}$/.test(ticketId)) throw new ApiError("Invalid ticket ID.");
  return request(
    () => `tickets/${ticketId}`,
    (api, requestId) => api.getTicketDetails(requestId, ticketId),
    (body) => isRecord(body) && isLinkedTicket(body)
      && hasStringFields(body, ["customer_id", "organisation_name", "description"])
      && ["device_id", "device_model", "device_status"].every((key) => body[key] === null || typeof body[key] === "string")
      && Array.isArray(body.handovers)
      && body.handovers.every((item) => hasStringFields(item, ["source_filename", "recorded_at", "note_text"])),
    signal,
  );
}

export function getLoanInventory(signal?: AbortSignal): Promise<LoanInventoryResponse> {
  return request(
    () => "loan-inventory",
    (api, requestId) => api.getLoanInventory(requestId),
    (body) => isRecord(body) && typeof body.snapshot_warning === "string"
      && (body.last_checked_at === null || typeof body.last_checked_at === "string")
      && isSearchResponse(body, (item) => hasStringFields(item, [
        "loan_device_id", "model", "pickup_site", "status", "last_checked_at",
      ])),
    signal,
  );
}
