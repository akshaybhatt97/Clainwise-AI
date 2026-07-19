import type { PropsWithChildren, ReactNode } from "react";

type SectionCardProps = PropsWithChildren<{
  title: string;
  eyebrow?: string;
  action?: ReactNode;
}>;

export function SectionCard({
  title,
  eyebrow,
  action,
  children,
}: SectionCardProps) {
  return (
    <section className="rounded-2xl border border-sky-100 bg-white/96 p-6 shadow-[0_10px_28px_rgba(18,52,79,0.08)]">
      <div className="mb-5 flex items-start justify-between gap-4">
        <div>
          {eyebrow ? (
            <p className="text-xs font-semibold uppercase tracking-[0.16em] text-teal-700">
              {eyebrow}
            </p>
          ) : null}
          <h2 className="mt-2 text-xl font-semibold text-slate-900">{title}</h2>
        </div>
        {action}
      </div>
      {children}
    </section>
  );
}
