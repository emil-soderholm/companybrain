// Näyttää laitteen tiedot ja tiketit sekä normaalissa näkymässä että lähdepaneelissa.
import type { LaptopDetails } from "../api/types";

const ticketDateFormatter = new Intl.DateTimeFormat("en-GB", {
  dateStyle: "medium",
  timeZone: "UTC",
});

export function formatStatus(status: string) {
  return status.replaceAll("_", " ").replace(/^./, (letter) => letter.toUpperCase());
}

export default function DeviceRecords({ device, onViewCustomer }: {
  device: LaptopDetails;
  onViewCustomer: (customerId: string) => void;
}) {
  return (
    <>
      <dl className="mt-4 grid gap-3 text-sm text-slate-900 @xs:grid-cols-2 @lg:grid-cols-3">
        {([
          ["Device ID", device.device_id],
          ["Manufacturer", device.manufacturer],
          ["Model", device.model],
          ["Serial number", device.serial_number],
          ["Operating system", device.operating_system],
          ["Status", formatStatus(device.status)],
          ["Organisation", device.organisation_name],
          ["Customer ID", (
            <button
              type="button"
              onClick={() => onViewCustomer(device.customer_id)}
              aria-label={`View customer ${device.customer_id}`}
              className="font-medium text-slate-900 underline underline-offset-2 hover:text-slate-600"
            >
              {device.customer_id}
            </button>
          )],
          ["Site", device.site],
        ] as const).map(([label, value]) => (
          <div key={label}>
            <dt className="text-slate-600">{label}</dt>
            <dd>{value}</dd>
          </div>
        ))}
      </dl>

      <section aria-labelledby="support-tickets-heading" className="mt-6 border-t border-stone-200 pt-4">
        <h3 id="support-tickets-heading" className="font-semibold text-slate-900">
          Support tickets ({device.tickets.length})
        </h3>
        {device.tickets.length === 0 ? (
          <p className="mt-2 text-sm text-slate-600">No support tickets found.</p>
        ) : (
          <ul className="mt-3 space-y-3">
            {device.tickets.map((ticket) => {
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
    </>
  );
}
