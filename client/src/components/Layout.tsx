import type { ReactNode } from "react";

type LayoutProps = {
  sidebar: ReactNode;
  children: ReactNode;
};

export default function Layout({ sidebar, children }: LayoutProps) {
  return (
    <div className="flex min-h-screen bg-stone-50 text-slate-900">
      {sidebar}

      <main className="flex-1 p-8">
        <div className="mx-auto max-w-4xl rounded-xl border border-stone-200 bg-white p-6 shadow-sm">
          {children}
        </div>
      </main>
    </div>
  );
}
