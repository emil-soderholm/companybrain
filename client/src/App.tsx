import { useState } from "react";

type NavSection = "devices" | "customers" | "guides" | "ask";

const NAV_ITEMS: { id: NavSection; label: string; todo: string }[] = [
  {
    id: "devices",
    label: "Devices",
    todo: "TODO(CB-08, CB-14): Lookup laptops by device ID (e.g. LT-1042), view owning customer, and inspect linked tickets.",
  },
  {
    id: "customers",
    label: "Customers",
    todo: "TODO(CB-08, CB-13): Search customers by name or ID, view support agreements (Current/Expired + Open PDF), registered devices, and tickets.",
  },
  {
    id: "guides",
    label: "Support guides",
    todo: "TODO(CB-14, CB-19): Keyword search published Markdown guides, render formatted headings/lists/links, and resolve internal .md links.",
  },
  {
    id: "ask",
    label: "Ask",
    todo: "TODO(CB-18): Send technician questions to POST /api/ask and render grounded answers with clickable [1]..[n] citations.",
  },
];

export default function App() {
  const [activeSection, setActiveSection] = useState<NavSection>("customers");
  const current = NAV_ITEMS.find((item) => item.id === activeSection)!;

  return (
    <div className="flex min-h-screen bg-stone-50 text-slate-900">
      <aside className="flex w-64 flex-col bg-slate-900 text-slate-100">
        <div className="border-b border-slate-800 px-5 py-5">
          <p className="text-lg font-semibold tracking-tight text-white">Company Brain</p>
          <p className="text-xs text-slate-400">Ember Island IT Services</p>
        </div>

        <nav className="flex-1 space-y-1 p-3">
          {NAV_ITEMS.map((item) => {
            const isActive = item.id === activeSection;
            return (
              <button
                key={item.id}
                type="button"
                onClick={() => setActiveSection(item.id)}
                className={`flex w-full items-center rounded-md px-3 py-2 text-left text-sm font-medium transition ${
                  isActive
                    ? "border-l-4 border-orange-500 bg-slate-800 text-white"
                    : "text-slate-300 hover:bg-slate-800/60 hover:text-white"
                }`}
              >
                {item.label}
              </button>
            );
          })}
        </nav>

        <div className="border-t border-slate-800 px-5 py-3 text-xs text-slate-400">
          Starter Shell · Track C (Jussi)
        </div>
      </aside>

      <main className="flex-1 p-8">
        <div className="mx-auto max-w-4xl rounded-xl border border-stone-200 bg-white p-6 shadow-sm">
          <h1 className="text-2xl font-bold text-slate-900">{current.label}</h1>
          <p className="mt-2 text-sm text-slate-600">{current.todo}</p>
        </div>
      </main>
    </div>
  );
}
