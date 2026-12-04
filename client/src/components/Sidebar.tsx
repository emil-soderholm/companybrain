export type NavSection = "devices" | "customers" | "guides" | "ask";

const NAV_ITEMS: { id: NavSection; label: string }[] = [
  { id: "devices", label: "Devices" },
  { id: "customers", label: "Customers" },
  { id: "guides", label: "Support guides" },
  { id: "ask", label: "Ask" },
];

type SidebarProps = {
  activeSection: NavSection;
  onSelectSection: (section: NavSection) => void;
};

export default function Sidebar({ activeSection, onSelectSection }: SidebarProps) {
  return (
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
              onClick={() => onSelectSection(item.id)}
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
  );
}
