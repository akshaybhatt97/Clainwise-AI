import type { PropsWithChildren, ReactNode } from "react";

type DashboardLayoutProps = PropsWithChildren<{
  sidebar: ReactNode;
}>;

export function DashboardLayout({
  sidebar,
  children,
}: DashboardLayoutProps) {
  return (
    <div className="min-h-screen bg-transparent text-slate-900">
      <div className="mx-auto grid min-h-screen max-w-7xl gap-6 px-4 py-6 lg:grid-cols-[280px_minmax(0,1fr)] lg:px-6">
        <aside className="rounded-2xl border border-sky-100 bg-white/92 p-6 shadow-[0_10px_28px_rgba(18,52,79,0.08)] backdrop-blur">
          {sidebar}
        </aside>
        <main className="space-y-6">{children}</main>
      </div>
    </div>
  );
}
