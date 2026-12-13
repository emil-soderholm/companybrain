// Vastaa asiakkaiden hakemisesta ja asiakastietojen näyttämisestä.
import { useCallback, useEffect, useLayoutEffect, useRef, useState, type FormEvent } from "react";
import { ApiError, getCustomerDetails, searchCustomers } from "../api/client";
import type { CustomerDetails, CustomerSummary } from "../api/types";
import CustomerRecords from "../components/CustomerRecords";

type SearchState =
  | { status: "idle" }
  | { status: "loading" }
  | { status: "error"; message: string }
  | { status: "complete"; customers: CustomerSummary[] };

type DetailsState =
  | { status: "loading"; customerId: string }
  | { status: "error"; customerId: string; message: string }
  | { status: "complete"; customerId: string; customer: CustomerDetails };

type CustomersProps = {
  initialCustomerId?: string;
  onViewDevice: (deviceId: string) => void;
};

export default function Customers({ initialCustomerId, onViewDevice }: CustomersProps) {
  const [query, setQuery] = useState("");
  const [search, setSearch] = useState<SearchState>({ status: "idle" });
  const [details, setDetails] = useState<DetailsState | null>(null);
  const activeRequest = useRef<AbortController | null>(null);
  const activeDetailsRequest = useRef<AbortController | null>(null);
  const searchInput = useRef<HTMLInputElement>(null);
  const detailsDialog = useRef<HTMLDialogElement>(null);
  const detailsHeading = useRef<HTMLHeadingElement>(null);
  const detailsTrigger = useRef<HTMLButtonElement | null>(null);
  const pointerStartedOnBackdrop = useRef(false);
  const trimmedQuery = query.trim();
  const detailsOpen = details !== null;
  const selectedCustomerId = details?.customerId;
  const selectedCustomer = details?.status === "complete"
    ? details.customer
    : search.status === "complete"
      ? search.customers.find((customer) => customer.customer_id === selectedCustomerId)
      : undefined;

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

  // Keskeyttää keskeneräiset pyynnöt sivulta poistuttaessa.
  useEffect(() => {
    return () => {
      activeRequest.current?.abort();
      activeRequest.current = null;
      activeDetailsRequest.current?.abort();
      activeDetailsRequest.current = null;
    };
  }, []);

  // Sulkee sivupaneelin ja palauttaa kohdistuksen alkuperäiseen painikkeeseen.
  function closeDetails() {
    activeDetailsRequest.current?.abort();
    activeDetailsRequest.current = null;
    detailsDialog.current?.close();
    (detailsTrigger.current ?? searchInput.current)?.focus({ preventScroll: true });
    detailsTrigger.current = null;
    pointerStartedOnBackdrop.current = false;
    setDetails(null);
  }

  // Hakee valitun asiakkaan tiedot ja ohittaa vanhentuneet vastaukset.
  const viewDetails = useCallback(async (customerId: string) => {
    activeDetailsRequest.current?.abort();
    const controller = new AbortController();
    activeDetailsRequest.current = controller;
    setDetails({ status: "loading", customerId });

    try {
      const customer = await getCustomerDetails(customerId, controller.signal);
      if (activeDetailsRequest.current === controller) {
        setDetails({ status: "complete", customerId, customer });
      }
    } catch (error) {
      if (activeDetailsRequest.current === controller) {
        setDetails({
          status: "error",
          customerId,
          message: error instanceof ApiError ? error.message : "Please try again.",
        });
      }
    } finally {
      if (activeDetailsRequest.current === controller) activeDetailsRequest.current = null;
    }
  }, []);

  // Avaa laitteen omistajan suoraan, kun Devices välittää asiakastunnuksen.
  useEffect(() => {
    if (initialCustomerId) void viewDetails(initialCustomerId);
  }, [initialCustomerId, viewDetails]);

  // Suorittaa asiakashaun ja keskeyttää mahdollisen aikaisemman hakupyynnön.
  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!trimmedQuery) return;

    activeRequest.current?.abort();
    const controller = new AbortController();
    activeRequest.current = controller;
    setQuery(trimmedQuery);
    setSearch({ status: "loading" });

    try {
      const { items } = await searchCustomers(trimmedQuery, controller.signal);
      if (activeRequest.current === controller) {
        setSearch({ status: "complete", customers: items });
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
      <h1 className="text-2xl font-bold text-slate-900">Customers</h1>
      <p className="mt-2 text-sm text-slate-600">
        Look up customers by organisation name or customer ID.
      </p>

      <form className="mt-6" onSubmit={handleSubmit}>
        <label htmlFor="customer-search" className="block text-sm font-medium text-slate-900">
          Search customers
        </label>
        <div className="mt-2 grid gap-2 @xs:grid-cols-[minmax(0,1fr)_auto]">
          <input
            id="customer-search"
            ref={searchInput}
            type="search"
            value={query}
            onChange={(event) => setQuery(event.target.value)}
            placeholder="e.g. CUST-002"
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
        {search.status === "idle" && "Enter a search term to find a customer."}
        {search.status === "loading" && "Searching for customers…"}
        {search.status === "error" && `Could not search for customers. ${search.message}`}
        {search.status === "complete" && (
          search.customers.length === 0
            ? "No matching customers found. Try a different organisation name or customer ID."
            : `${search.customers.length} matching ${search.customers.length === 1 ? "customer" : "customers"} found.`
        )}
      </div>
      {search.status === "complete" && search.customers.length > 0 && (
        <ul aria-label="Matching customers" className="mt-4 grid gap-4 @2xl:grid-cols-2">
          {search.customers.map((customer) => (
            <li
              key={customer.customer_id}
              className="min-w-0 wrap-anywhere rounded-lg border border-stone-200 bg-white p-4"
            >
              <h2 className="font-semibold text-slate-900">{customer.organisation_name}</h2>
              <dl className="mt-4 grid gap-3 text-sm text-slate-900 @sm:grid-cols-2">
                <div>
                  <dt className="text-slate-600">Customer ID</dt>
                  <dd>{customer.customer_id}</dd>
                </div>
                <div>
                  <dt className="text-slate-600">Support email</dt>
                  <dd>{customer.support_email}</dd>
                </div>
                <div>
                  <dt className="text-slate-600">Site</dt>
                  <dd>{customer.site}</dd>
                </div>
              </dl>
              <button
                type="button"
                aria-label={`View details for ${customer.customer_id}`}
                aria-haspopup="dialog"
                aria-expanded={selectedCustomerId === customer.customer_id}
                aria-controls={selectedCustomerId === customer.customer_id ? "customer-details" : undefined}
                onClick={(event) => {
                  detailsTrigger.current = event.currentTarget;
                  void viewDetails(customer.customer_id);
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
          id="customer-details"
          ref={detailsDialog}
          aria-labelledby="customer-details-heading"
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
                id="customer-details-heading"
                ref={detailsHeading}
                tabIndex={-1}
                className="min-w-0 text-lg font-semibold text-slate-900"
              >
                {selectedCustomer?.organisation_name ?? details.customerId}
              </h2>
              <button
                type="button"
                onClick={closeDetails}
                className="rounded-md border border-stone-300 bg-white px-3 py-2 text-sm font-medium text-slate-900 hover:bg-stone-100"
              >
                Close details
              </button>
            </div>
            {selectedCustomer && <dl className="mt-4 grid gap-3 text-sm text-slate-900 @xs:grid-cols-2 @lg:grid-cols-3">
              <div>
                <dt className="text-slate-600">Customer ID</dt>
                <dd>{selectedCustomer.customer_id}</dd>
              </div>
              <div>
                <dt className="text-slate-600">Support email</dt>
                <dd>{selectedCustomer.support_email}</dd>
              </div>
              <div>
                <dt className="text-slate-600">Site</dt>
                <dd>{selectedCustomer.site}</dd>
              </div>
            </dl>}
            {details.status === "loading" && (
              <p role="status" className="mt-6 text-sm text-slate-600">Loading customer details…</p>
            )}
            {details.status === "error" && (
              <div className="mt-6 rounded-md border border-stone-200 bg-white p-3 text-sm">
                <p role="alert">Could not load customer details. {details.message}</p>
                <button
                  type="button"
                  onClick={() => void viewDetails(details.customerId)}
                  className="mt-2 font-medium underline underline-offset-2"
                >
                  Try again
                </button>
              </div>
            )}
            {details.status === "complete" && (
              <CustomerRecords customer={details.customer} onViewDevice={onViewDevice} />
            )}
          </div>
        </dialog>
      )}
    </div>
  );
}
