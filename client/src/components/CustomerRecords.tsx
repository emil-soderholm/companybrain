// Näyttää asiakkaan tukisopimukset, rekisteröidyt laitteet ja tukipyynnöt.
import { useLayoutEffect, useRef, useState, type ReactNode } from "react";
import { getAgreementPdfUrl, openAgreementPdf } from "../api/client";
import type { CustomerAgreementSummary, CustomerDetails } from "../api/types";

const agreementStatusClasses = {
  Current: "bg-emerald-100 text-emerald-900",
  Upcoming: "bg-amber-100 text-amber-900",
  Expired: "bg-slate-200 text-slate-800",
};

const buttonClass = "rounded-md border border-stone-300 bg-white px-3 py-2 text-sm font-medium hover:bg-stone-100 disabled:opacity-50";
const rowClass = "rounded-lg border border-stone-200 bg-white p-3";
const dateFormatter = new Intl.DateTimeFormat("en-GB", { dateStyle: "medium", timeZone: "UTC" });

function formatDate(value: string) {
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? value : dateFormatter.format(date);
}

function RecordSection({ title, emptyMessage, children }: {
  title: string;
  emptyMessage: string;
  children: ReactNode[];
}) {
  return (
    <section className="mt-6 border-t border-stone-200 pt-4">
      <h3 className="font-semibold">{title} ({children.length})</h3>
      {children.length ? (
        <ul className="mt-3 space-y-3">{children}</ul>
      ) : (
        <p className="mt-2 text-sm text-slate-600">{emptyMessage}</p>
      )}
    </section>
  );
}

function AgreementPdf({ agreement }: { agreement: CustomerAgreementSummary }) {
  const [opening, setOpening] = useState(false);
  const [failed, setFailed] = useState(false);
  const label = `Open PDF for ${agreement.agreement_id} (opens in browser)`;

  // Näyttää virheen, jos työpöytäsovellus ei saa PDF:ää avattua.
  async function openPdf() {
    setOpening(true);
    setFailed(false);
    try {
      await openAgreementPdf(agreement.agreement_id);
    } catch {
      setFailed(true);
    } finally {
      setOpening(false);
    }
  }

  if (!window.companyBrainAPI) {
    const url = getAgreementPdfUrl(agreement.agreement_id);
    return url ? (
      <a href={url} target="_blank" rel="noopener noreferrer" aria-label={label} className={`inline-block ${buttonClass}`}>
        Open PDF
      </a>
    ) : <p className="text-sm text-slate-600">PDF unavailable.</p>;
  }

  return (
    <>
      <button type="button" disabled={opening} onClick={() => void openPdf()} aria-label={label} className={buttonClass}>
        {opening ? "Opening PDF…" : "Open PDF"}
      </button>
      {failed && <p role="alert" className="mt-2 text-sm text-slate-600">Could not open the agreement PDF.</p>}
    </>
  );
}

export default function CustomerRecords({ customer, onViewDevice, agreementId }: {
  customer: CustomerDetails;
  onViewDevice: (deviceId: string) => void;
  agreementId?: string;
}) {
  const citedAgreement = useRef<HTMLHeadingElement>(null);

  // Kohdistaa Ask-viitteen osoittamaan sopimukseen sivupaneelissa.
  useLayoutEffect(() => {
    citedAgreement.current?.focus();
    citedAgreement.current?.scrollIntoView({ block: "nearest" });
  }, [agreementId]);

  return (
    <>
      <RecordSection title="Support agreements" emptyMessage="No support agreements found.">
        {customer.agreements.map((agreement) => (
          <li key={agreement.agreement_id} className={rowClass}>
            <div className="flex flex-wrap items-start justify-between gap-2">
              <div>
                <h4
                  ref={agreement.agreement_id === agreementId ? citedAgreement : undefined}
                  tabIndex={agreement.agreement_id === agreementId ? -1 : undefined}
                  className="font-medium"
                >
                  {agreement.title}
                </h4>
                <p className="text-sm text-slate-600">{agreement.agreement_id} · {agreement.support_plan}</p>
              </div>
              <span className={`rounded-full px-2 py-1 text-xs font-medium ${agreementStatusClasses[agreement.status]}`}>
                {agreement.status}
              </span>
            </div>
            <p className="mt-2 text-sm text-slate-600">
              <time dateTime={agreement.valid_from}>{formatDate(agreement.valid_from)}</time>
              {" – "}
              <time dateTime={agreement.valid_until}>{formatDate(agreement.valid_until)}</time>
            </p>
            <div className="mt-3"><AgreementPdf agreement={agreement} /></div>
          </li>
        ))}
      </RecordSection>

      <RecordSection title="Registered laptops" emptyMessage="No registered laptops found.">
        {customer.laptops.map((laptop) => (
          <li key={laptop.device_id} className={rowClass}>
            <div className="flex flex-wrap items-start justify-between gap-2">
              <div>
                <h4 className="font-medium">{laptop.manufacturer} {laptop.model}</h4>
                <p className="text-sm text-slate-600">{laptop.device_id} · {laptop.site}</p>
              </div>
              <button
                type="button"
                onClick={() => onViewDevice(laptop.device_id)}
                aria-label={`View device ${laptop.device_id}`}
                className={buttonClass}
              >
                View device
              </button>
            </div>
            <p className="mt-2 text-sm text-slate-600">
              {laptop.serial_number} · {laptop.operating_system} · {laptop.status.replaceAll("_", " ")}
            </p>
          </li>
        ))}
      </RecordSection>

      <RecordSection title="Support tickets" emptyMessage="No support tickets found.">
        {customer.tickets.map(({ device_id: deviceId, ...ticket }) => (
          <li key={ticket.ticket_id} className={rowClass}>
            <p className="text-sm text-slate-600">{ticket.ticket_id} · {ticket.status.replaceAll("_", " ")}</p>
            <h4 className="font-medium">{ticket.title}</h4>
            <dl className="mt-3 grid gap-3 text-sm @xs:grid-cols-2">
              <div>
                <dt className="text-slate-600">Opened</dt>
                <dd><time dateTime={ticket.opened_at}>{formatDate(ticket.opened_at)}</time></dd>
              </div>
              <div>
                <dt className="text-slate-600">Device</dt>
                <dd>{deviceId ? (
                  <button
                    type="button"
                    onClick={() => onViewDevice(deviceId)}
                    aria-label={`View device ${deviceId} for ${ticket.ticket_id}`}
                    className="font-medium underline underline-offset-2 hover:text-slate-600"
                  >
                    {deviceId}
                  </button>
                ) : "No linked device"}</dd>
              </div>
              <div className="@xs:col-span-2">
                <dt className="text-slate-600">Description</dt>
                <dd className="whitespace-pre-line">{ticket.description}</dd>
              </div>
              <div className="@xs:col-span-2">
                <dt className="text-slate-600">Resolution</dt>
                <dd className="whitespace-pre-line">{ticket.resolution ?? "No resolution recorded."}</dd>
              </div>
            </dl>
          </li>
        ))}
      </RecordSection>
    </>
  );
}
