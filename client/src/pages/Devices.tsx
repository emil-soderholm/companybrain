// Vastaa laitteiden hakemisesta sekä laitetietojen ja tukipyyntöjen näyttämisestä.
import { useCallback, useEffect, useLayoutEffect, useRef, useState, type FormEvent } from "react";
import { ApiError, getLaptopDetails, searchLaptops } from "../api/client";
import type { LaptopDetails, LaptopSummary } from "../api/types";

type SearchState =
  | { status: "idle" }
  | { status: "loading" }
  | { status: "error"; message: string }
  | { status: "complete"; devices: LaptopSummary[] };

type DetailsState =
  | { status: "loading"; deviceId: string }
  | { status: "error"; deviceId: string; message: string }
  | { status: "complete"; deviceId: string; device: LaptopDetails };

const ticketDateFormatter = new Intl.DateTimeFormat("en-GB", {
  dateStyle: "medium",
  timeZone: "UTC",
});

function formatStatus(status: string) {
  return status.replaceAll("_", " ").replace(/^./, (letter) => letter.toUpperCase());
}

type DevicesProps = {
  initialDeviceId?: string;
  onViewCustomer: (customerId: string) => void;
};

export default function Devices({ initialDeviceId, onViewCustomer }: DevicesProps) {
  const [query, setQuery] = useState("");
  const [search, setSearch] = useState<SearchState>({ status: "idle" });
  const [details, setDetails] = useState<DetailsState | null>(null);
  const activeRequest = useRef<AbortController | null>(null);
  const activeDetailsRequest = useRef<AbortController | null>(null);
  const detailsDialog = useRef<HTMLDialogElement>(null);
  const detailsHeading = useRef<HTMLHeadingElement>(null);
  const detailsTrigger = useRef<HTMLButtonElement | null>(null);
  const searchInput = useRef<HTMLInputElement>(null);
  const pointerStartedOnBackdrop = useRef(false);
  const trimmedQuery = query.trim();
  const selectedDeviceId = details?.deviceId;
  const detailsOpen = details !== null;

  // Avaa sivupaneelin, lukitsee taustan vierityksen ja hallitsee kohdistusta.
  useLayoutEffect(() => {
    const dialog = detailsDialog.current;
    if (!detailsOpen || !dialog) return;

    const root = document.documentElement;
    const previousOverflow = root.style.overflow;
    root.style.overflow = "hidden";
    dialog.showModal();
    detailsHeading.current?.focus({ preventScroll: true });

    return () => {
      dialog.close();
      root.style.overflow = previousOverflow;
    };
  }, [detailsOpen]);

  // Keskeyttää keskeneräiset API-pyynnöt sivulta poistuttaessa.
  useEffect(() => {
    return () => {
      activeRequest.current?.abort();
      activeRequest.current = null;
      activeDetailsRequest.current?.abort();
      activeDetailsRequest.current = null;
    };
  }, []);

  // Sulkee sivupaneelin ja palauttaa kohdistuksen alkuperäiseen painikkeeseen.
  const closeDetails = useCallback(() => {
    activeDetailsRequest.current?.abort();
    activeDetailsRequest.current = null;
    if (detailsDialog.current?.open) {
      detailsDialog.current.close();
      (detailsTrigger.current ?? searchInput.current)?.focus({ preventScroll: true });
    }
    detailsTrigger.current = null;
    setDetails(null);
  }, []);

  // Hakee valitun laitteen tarkemmat tiedot ja tukipyynnöt.
  const viewDetails = useCallback(async (deviceId: string) => {
    activeDetailsRequest.current?.abort();
    const controller = new AbortController();
    activeDetailsRequest.current = controller;
    setDetails({ status: "loading", deviceId });

    try {
      const device = await getLaptopDetails(deviceId, controller.signal);
      if (activeDetailsRequest.current === controller) {
        setDetails({ status: "complete", deviceId, device });
      }
    } catch (error) {
      if (activeDetailsRequest.current !== controller) return;

      if (error instanceof ApiError && error.kind === "cancelled") {
        closeDetails();
      } else {
        setDetails({
          status: "error",
          deviceId,
          message: error instanceof ApiError ? error.message : "Please try again.",
        });
      }
    } finally {
      if (activeDetailsRequest.current === controller) {
        activeDetailsRequest.current = null;
      }
    }
  }, [closeDetails]);

  // Avaa Customers-näkymästä valitun laitteen suoraan.
  useEffect(() => {
    if (initialDeviceId) void viewDetails(initialDeviceId);
  }, [initialDeviceId, viewDetails]);

  // Suorittaa laitehaun ja keskeyttää mahdollisen aikaisemman hakupyynnön.
  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!trimmedQuery) return;

    closeDetails();
    activeRequest.current?.abort();
    const controller = new AbortController();
    activeRequest.current = controller;
    setQuery(trimmedQuery);
    setSearch({ status: "loading" });

    try {
      const { items } = await searchLaptops(trimmedQuery, controller.signal);
      if (activeRequest.current === controller) {
        setSearch({ status: "complete", devices: items });
      }
    } catch (error) {
      if (activeRequest.current !== controller) return;

      if (error instanceof ApiError && error.kind === "cancelled") {
        setSearch({ status: "idle" });
      } else {
        setSearch({
          status: "error",
          message: error instanceof ApiError ? error.message : "Please try again.",
        });
      }
    } finally {
      if (activeRequest.current === controller) {
        activeRequest.current = null;
      }
    }
  }

  return (
    <div className="@container">
      <h1 className="text-2xl font-bold text-slate-900">Devices</h1>
      <p className="mt-2 text-sm text-slate-600">
        Look up registered laptops by device ID, serial number, or model.
      </p>

      <form className="mt-6" onSubmit={handleSubmit}>
        <label htmlFor="device-search" className="block text-sm font-medium text-slate-900">
          Search devices
        </label>
        <div className="mt-2 grid gap-2 @xs:grid-cols-[minmax(0,1fr)_auto]">
          <input
            id="device-search"
            ref={searchInput}
            type="search"
            value={query}
            onChange={(event) => setQuery(event.target.value)}
            placeholder="e.g. LT-1042"
            className="w-full min-w-0 rounded-md border border-stone-300 bg-white px-3 py-2 text-sm text-slate-900"
          />
          <button
            type="submit"
            disabled={!trimmedQuery}
            className="rounded-md bg-slate-900 px-4 py-2 text-sm font-medium text-white transition enabled:hover:bg-slate-800 disabled:opacity-50"
          >
            Search
          </button>
        </div>
      </form>

      <div
        role="status"
        className="mt-6 wrap-anywhere rounded-md border border-stone-200 bg-stone-50 p-4 text-sm text-slate-600"
      >
        {search.status === "idle" && "Enter a search term to find a device."}
        {search.status === "loading" && "Searching for devices…"}
        {search.status === "error" && `Could not search for devices. ${search.message}`}
        {search.status === "complete" && (
          search.devices.length === 0
            ? "No matching devices found. Try a different device ID, serial number, or model."
            : `${search.devices.length} matching ${search.devices.length === 1 ? "device" : "devices"} found.`
        )}
      </div>

      {search.status === "complete" && search.devices.length > 0 && (
        <ul aria-label="Matching devices" className="mt-4 grid gap-4 @2xl:grid-cols-2">
          {search.devices.map((device) => (
            <li
              key={device.device_id}
              className={`min-w-0 wrap-anywhere rounded-lg border bg-white p-4 ${
                selectedDeviceId === device.device_id ? "border-slate-500" : "border-stone-200"
              }`}
            >
              <h2 className="font-semibold text-slate-900">{device.device_id}</h2>
              <p className="mt-1 text-sm text-slate-600">
                {device.manufacturer} {device.model}
              </p>

              <dl className="mt-4 grid gap-3 text-sm text-slate-900 @sm:grid-cols-2">
                <div>
                  <dt className="text-slate-600">Serial number</dt>
                  <dd>{device.serial_number}</dd>
                </div>
                <div>
                  <dt className="text-slate-600">Organisation</dt>
                  <dd>{device.organisation_name}</dd>
                </div>
                <div>
                  <dt className="text-slate-600">Customer ID</dt>
                  <dd>{device.customer_id}</dd>
                </div>
                <div>
                  <dt className="text-slate-600">Site</dt>
                  <dd>{device.site}</dd>
                </div>
                <div>
                  <dt className="text-slate-600">Status</dt>
                  <dd>{formatStatus(device.status)}</dd>
                </div>
              </dl>
              <button
                type="button"
                aria-label={`View details for ${device.device_id}`}
                aria-haspopup="dialog"
                aria-expanded={selectedDeviceId === device.device_id}
                aria-controls={selectedDeviceId === device.device_id ? "device-details" : undefined}
                onClick={(event) => {
                  detailsTrigger.current = event.currentTarget;
                  void viewDetails(device.device_id);
                }}
                className="mt-4 rounded-md border border-stone-300 px-3 py-2 text-sm font-medium text-slate-900 hover:bg-stone-50"
              >
                View details
              </button>
            </li>
          ))}
        </ul>
      )}

      {details && (
        <dialog
          id="device-details"
          ref={detailsDialog}
          aria-labelledby="device-details-heading"
          onCancel={(event) => {
            event.preventDefault();
            closeDetails();
          }}
          onPointerDown={(event) => {
            pointerStartedOnBackdrop.current =
              event.target === event.currentTarget &&
              event.clientX < event.currentTarget.getBoundingClientRect().left;
          }}
          onClick={(event) => {
            if (pointerStartedOnBackdrop.current && event.target === event.currentTarget) {
              closeDetails();
            }
            pointerStartedOnBackdrop.current = false;
          }}
          className="fixed inset-y-0 right-0 left-auto m-0 h-dvh max-h-none w-full max-w-[600px] overflow-y-auto overscroll-contain wrap-anywhere border-l border-stone-200 bg-stone-50 p-0 text-slate-900 shadow-xl backdrop:bg-slate-900/25"
        >
          <div className="@container min-h-full p-4 sm:p-6">
            <div className="flex flex-wrap items-center justify-between gap-3">
              <h2
                id="device-details-heading"
                ref={detailsHeading}
                tabIndex={-1}
                className="min-w-0 text-lg font-semibold text-slate-900"
              >
                Device details for {details.deviceId}
              </h2>
              <button
                type="button"
                onClick={closeDetails}
                className="rounded-md border border-stone-300 bg-white px-3 py-2 text-sm font-medium text-slate-900 hover:bg-stone-100"
              >
                Close details
              </button>
            </div>

            {details.status === "loading" && (
              <p role="status" className="mt-4 text-sm text-slate-600">Loading device details…</p>
            )}
            {details.status === "error" && (
              <p role="alert" className="mt-4 text-sm text-slate-600">
                Could not load device details. {details.message}
              </p>
            )}
            {details.status === "complete" && (
              <dl className="mt-4 grid gap-3 text-sm text-slate-900 @xs:grid-cols-2 @lg:grid-cols-3">
                {([
                  ["Device ID", details.device.device_id],
                  ["Manufacturer", details.device.manufacturer],
                  ["Model", details.device.model],
                  ["Serial number", details.device.serial_number],
                  ["Operating system", details.device.operating_system],
                  ["Status", formatStatus(details.device.status)],
                  ["Organisation", details.device.organisation_name],
                  ["Customer ID", (
                    <button
                      type="button"
                      onClick={() => onViewCustomer(details.device.customer_id)}
                      aria-label={`View customer ${details.device.customer_id}`}
                      className="font-medium text-slate-900 underline underline-offset-2 hover:text-slate-600"
                    >
                      {details.device.customer_id}
                    </button>
                  )],
                  ["Site", details.device.site],
                ] as const).map(([label, value]) => (
                  <div key={label}>
                    <dt className="text-slate-600">{label}</dt>
                    <dd>{value}</dd>
                  </div>
                ))}
              </dl>
            )}

            {details.status === "complete" && (
              <section aria-labelledby="support-tickets-heading" className="mt-6 border-t border-stone-200 pt-4">
                <h3 id="support-tickets-heading" className="font-semibold text-slate-900">
                  Support tickets ({details.device.tickets.length})
                </h3>
                {details.device.tickets.length === 0 ? (
                  <p className="mt-2 text-sm text-slate-600">No support tickets found.</p>
                ) : (
                  <ul className="mt-3 space-y-3">
                    {details.device.tickets.map((ticket) => {
                      const openedAt = new Date(ticket.opened_at);
                      const openingDate = Number.isNaN(openedAt.getTime())
                        ? "Date unavailable"
                        : ticketDateFormatter.format(openedAt);

                      return (
                        <li key={ticket.ticket_id} className="rounded-lg border border-stone-200 bg-white p-3">
                          <p className="text-sm text-slate-600">{ticket.ticket_id}</p>
                          <h4 className="font-medium text-slate-900">{ticket.title}</h4>
                          <dl className="mt-3 grid gap-3 text-sm text-slate-900 @xs:grid-cols-2">
                            <div>
                              <dt className="text-slate-600">Opened</dt>
                              <dd>{openingDate}</dd>
                            </div>
                            <div>
                              <dt className="text-slate-600">Status</dt>
                              <dd>{formatStatus(ticket.status)}</dd>
                            </div>
                            <div className="@xs:col-span-2">
                              <dt className="text-slate-600">Resolution</dt>
                              <dd className="whitespace-pre-line">{ticket.resolution ?? "No resolution recorded."}</dd>
                            </div>
                          </dl>
                        </li>
                      );
                    })}
                  </ul>
                )}
              </section>
            )}
          </div>
        </dialog>
      )}
    </div>
  );
}
