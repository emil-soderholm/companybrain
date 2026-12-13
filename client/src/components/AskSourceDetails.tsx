// Näyttää viitatun tietueen sivupaneelissa Ask-näkymän päällä.
import { useEffect, useLayoutEffect, useRef, useState } from "react";
import { ApiError, getCustomerDetails, getGuideDetails, getLaptopDetails, getLoanInventory, getTicketDetails } from "../api/client";
import type { CitationTarget } from "../api/askSources";
import type { LoanInventoryResponse, TicketDetails } from "../api/askTypes";
import type { CustomerDetails, GuideDetails, LaptopDetails } from "../api/types";
import CustomerRecords from "./CustomerRecords";
import DeviceRecords from "./DeviceRecords";
import GuideMarkdown from "./GuideMarkdown";

type SourceResult =
  | { status: "error"; message: string }
  | { status: "customer"; customer: CustomerDetails; agreementId?: string }
  | { status: "device"; device: LaptopDetails }
  | { status: "guide"; guide: GuideDetails }
  | { status: "ticket"; ticket: TicketDetails }
  | { status: "inventory"; inventory: LoanInventoryResponse };

// Valitsee tietuetyypille jaetun API-kutsun, jotta lähteet haetaan samoilla tarkistuksilla.
async function loadSource(source: CitationTarget, signal: AbortSignal): Promise<SourceResult> {
  switch (source.type) {
    case "customer":
      return { status: "customer", customer: await getCustomerDetails(source.customerId, signal), agreementId: source.agreementId };
    case "device":
      return { status: "device", device: await getLaptopDetails(source.deviceId, signal) };
    case "guide":
      return { status: "guide", guide: await getGuideDetails(source.guideRef, signal, source.version) };
    case "ticket":
      return { status: "ticket", ticket: await getTicketDetails(source.ticketId, signal) };
    case "loan_inventory":
      return { status: "inventory", inventory: await getLoanInventory(signal) };
  }
}

function sourceHeading(source: CitationTarget): string {
  switch (source.type) {
    case "customer": return `Customer ${source.customerId}`;
    case "device": return `Device ${source.deviceId}`;
    case "guide": return "Guide details";
    case "ticket": return `Ticket ${source.ticketId}`;
    case "loan_inventory": return "Loan inventory snapshot";
  }
}

const dateFormatter = new Intl.DateTimeFormat("en-GB", { dateStyle: "medium", timeStyle: "short", timeZone: "Europe/Helsinki" });
function formatTime(value: string) {
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? value : dateFormatter.format(date);
}

export default function AskSourceDetails({ source, trigger, onViewSource, onClose }: {
  source: CitationTarget;
  trigger: HTMLButtonElement;
  onViewSource: (source: CitationTarget) => void;
  onClose: () => void;
}) {
  const [loaded, setLoaded] = useState<{ source: CitationTarget; detail: SourceResult } | null>(null);
  const [attempt, setAttempt] = useState(0);
  const dialogRef = useRef<HTMLDialogElement>(null);
  const headingRef = useRef<HTMLHeadingElement>(null);
  const detail = loaded?.source === source ? loaded.detail : null;

  // Säilyttää Ask-vastauksen vierityskohdan ja palauttaa kohdistuksen avauspainikkeeseen.
  useLayoutEffect(() => {
    const dialog = dialogRef.current;
    if (!dialog) return;
    const scrollPosition = { left: window.scrollX, top: window.scrollY, behavior: "instant" } as const;
    const root = document.documentElement;
    const previousOverflow = root.style.overflow;
    root.style.overflow = "hidden";
    dialog.showModal();
    return () => {
      dialog.close();
      root.style.overflow = previousOverflow;
      if (trigger.isConnected) {
        trigger.focus({ preventScroll: true });
        window.scrollTo(scrollPosition);
      }
    };
  }, [trigger]);

  useLayoutEffect(() => {
    if (dialogRef.current) dialogRef.current.scrollTop = 0;
    headingRef.current?.focus({ preventScroll: true });
  }, [source]);

  // Keskeyttää lähdepyynnön, kun paneeli suljetaan tai haku uusitaan.
  useEffect(() => {
    const controller = new AbortController();
    void loadSource(source, controller.signal).then((detail) => {
      if (!controller.signal.aborted) setLoaded({ source, detail });
    }).catch((error: unknown) => {
      if (!controller.signal.aborted) {
        setLoaded({ source, detail: { status: "error", message: error instanceof ApiError ? error.message : "Please try again." } });
      }
    });
    return () => controller.abort();
  }, [source, attempt]);

  return (
    <dialog
      ref={dialogRef}
      aria-labelledby="ask-source-heading"
      onCancel={(event) => { event.preventDefault(); onClose(); }}
      className={`@container fixed inset-y-0 right-0 left-auto m-0 h-dvh max-h-none w-full overflow-y-auto overscroll-contain wrap-anywhere border-l border-stone-200 bg-stone-50 p-4 text-slate-900 shadow-xl backdrop:bg-slate-900/25 sm:p-6 ${source.type === "guide" ? "max-w-[760px]" : "max-w-[600px]"}`}
    >
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h2 id="ask-source-heading" ref={headingRef} tabIndex={-1} className="text-lg font-semibold">
          {sourceHeading(source)}
        </h2>
        <button type="button" onClick={onClose} className="rounded-md border border-stone-300 bg-white px-3 py-2 text-sm font-medium hover:bg-stone-100">
          Close details
        </button>
      </div>
      {!detail && <p role="status" className="mt-4 text-sm text-slate-600">Loading source…</p>}
      {detail?.status === "error" && (
        <div className="mt-4 text-sm">
          <p role="alert">Could not load source. {detail.message}</p>
          <button type="button" className="mt-2 font-medium underline" onClick={() => {
            headingRef.current?.focus();
            setLoaded(null);
            setAttempt(attempt + 1);
          }}>
            Try again
          </button>
        </div>
      )}
      {detail?.status === "device" && (
        <DeviceRecords device={detail.device} onViewCustomer={(customerId) => onViewSource({ type: "customer", customerId })} />
      )}
      {detail?.status === "customer" && (
        <>
          <div className="mt-4 text-sm">
            <h3 className="font-semibold">{detail.customer.organisation_name}</h3>
            <p className="mt-1 text-slate-600">{detail.customer.support_email} · {detail.customer.site}</p>
          </div>
          <CustomerRecords
            customer={detail.customer}
            agreementId={detail.agreementId}
            onViewDevice={(deviceId) => onViewSource({ type: "device", deviceId })}
          />
        </>
      )}
      {detail?.status === "guide" && (
        <article className="mt-4">
          <p className="mb-4 border-b border-stone-200 pb-3 text-sm text-slate-600">
            {detail.guide.guide_id} · <span className="capitalize">{detail.guide.status}</span> · v{detail.guide.version}
          </p>
          <GuideMarkdown body={detail.guide.body_markdown} onViewGuide={(guideRef) => onViewSource({ type: "guide", guideRef })} />
        </article>
      )}
      {detail?.status === "ticket" && (
        <div className="mt-4 space-y-4 text-sm">
          <section>
            <h3 className="font-semibold">{detail.ticket.title}</h3>
            <p className="mt-1 text-slate-600">{detail.ticket.organisation_name} · {detail.ticket.device_id ?? "No linked device"}</p>
            <p className="mt-1 text-slate-600">{detail.ticket.status} · {formatTime(detail.ticket.opened_at)}</p>
            <p className="mt-3 whitespace-pre-line">{detail.ticket.description}</p>
            <h4 className="mt-3 font-medium">Resolution</h4>
            <p className="whitespace-pre-line">{detail.ticket.resolution ?? "No resolution recorded."}</p>
          </section>
          <section className="border-t border-stone-200 pt-4">
            <h3 className="font-semibold">Shift handovers</h3>
            {detail.ticket.handovers.length === 0 && <p className="mt-2 text-slate-600">No handover notes recorded.</p>}
            {detail.ticket.handovers.map((note) => (
              <div key={`${note.source_filename}-${note.recorded_at}`} className="mt-3 rounded-lg border border-stone-200 bg-white p-3">
                <p className="text-slate-600">{formatTime(note.recorded_at)} · {note.source_filename}</p>
                <p className="mt-2 whitespace-pre-line">{note.note_text}</p>
              </div>
            ))}
          </section>
        </div>
      )}
      {detail?.status === "inventory" && (
        <div className="mt-4 space-y-3 text-sm">
          <p className="rounded-md border border-amber-200 bg-amber-50 p-3">{detail.inventory.snapshot_warning}</p>
          {detail.inventory.last_checked_at && <p className="text-slate-600">Last checked {formatTime(detail.inventory.last_checked_at)} (Helsinki time)</p>}
          {detail.inventory.items.length === 0 ? <p>No loan devices in the snapshot.</p> : (
            <ul className="space-y-2">
              {detail.inventory.items.map((device) => (
                <li key={device.loan_device_id} className="rounded-lg border border-stone-200 bg-white p-3">
                  <p className="font-medium">{device.loan_device_id} · {device.model}</p>
                  <p className="text-slate-600">{device.pickup_site} · {device.status.replaceAll("_", " ")}</p>
                </li>
              ))}
            </ul>
          )}
        </div>
      )}
    </dialog>
  );
}
