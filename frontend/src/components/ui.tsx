import type { ReactNode } from "react";
import { AlertCircle, Archive, CheckCircle2, CircleDashed, Info } from "lucide-react";

export function PageHeader({
  eyebrow,
  title,
  description,
  actions,
}: {
  eyebrow: string;
  title: string;
  description?: string;
  actions?: ReactNode;
}) {
  return (
    <div className="page-heading">
      <div className="page-heading-copy">
        <p className="eyebrow">{eyebrow}</p>
        <h1 className="page-title">{title}</h1>
        {description ? <p className="page-description">{description}</p> : null}
      </div>
      {actions ? <div className="heading-actions">{actions}</div> : null}
    </div>
  );
}

export function StatusPill({
  children,
  tone = "gray",
}: {
  children: ReactNode;
  tone?: "green" | "amber" | "red" | "blue" | "gray" | "outline";
}) {
  return <span className={`pill ${tone}`}>{children}</span>;
}

export function PreviewNotice({
  title = "Aperçu d’archive — pas de données live",
  children,
  tone = "amber",
}: {
  title?: string;
  children: ReactNode;
  tone?: "amber" | "blue" | "green";
}) {
  const Icon = tone === "blue" ? Info : tone === "green" ? CheckCircle2 : Archive;
  return (
    <div className={`preview-banner ${tone}`} role="note">
      <Icon size={16} />
      <div><strong>{title}</strong><p>{children}</p></div>
    </div>
  );
}

export function UnavailableState({
  title = "Données backend indisponibles",
  children,
}: {
  title?: string;
  children: ReactNode;
}) {
  return (
    <div className="state-card" role="status">
      <CircleDashed size={17} />
      <div><strong>{title}</strong><p>{children}</p></div>
    </div>
  );
}

export function MetricCard({
  label,
  icon: Icon,
  note = "Endpoint backend non disponible",
}: {
  label: string;
  icon: React.ComponentType<{ size?: number; strokeWidth?: number }>;
  note?: string;
}) {
  return (
    <article className="card metric-card">
      <div className="metric-head"><span>{label}</span><span className="metric-icon"><Icon size={15} strokeWidth={1.8} /></span></div>
      <div className="metric-value" aria-label={`${label}: indisponible`}>—</div>
      <div className="metric-foot"><AlertCircle size={11} style={{ display: "inline", verticalAlign: "-2px", marginRight: 4 }} />{note}</div>
    </article>
  );
}

export function SectionCard({
  title,
  subtitle,
  children,
  action,
}: {
  title: string;
  subtitle?: string;
  children: ReactNode;
  action?: ReactNode;
}) {
  return (
    <section className="card card-pad">
      <div className="card-heading">
        <div><h2 className="card-title">{title}</h2>{subtitle ? <p className="card-subtitle">{subtitle}</p> : null}</div>
        {action}
      </div>
      {children}
    </section>
  );
}
