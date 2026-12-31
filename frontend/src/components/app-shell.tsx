"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import {
  Activity, AlertTriangle, Archive, ChartLine, ClipboardCheck, FileUp, Gauge,
  Menu, Network, ShieldCheck, Sprout, X,
} from "lucide-react";
import { apiConfigured, checkBackendHealth, loadStoredSession, type BackendHealth } from "@/lib/imt-api";
import { describeBackendStatus } from "@/lib/backend-status";

const navigation = [
  { href: "/", label: "Présentation", icon: Network },
  { href: "/dashboard", label: "Vue d’ensemble", icon: Activity },
  { href: "/imports", label: "Imports CSV", icon: FileUp },
  { href: "/measurements", label: "Mesures", icon: Gauge },
  { href: "/traces", label: "Traçabilité", icon: Network },
  { href: "/integrity", label: "Intégrité", icon: ShieldCheck },
  { href: "/executions", label: "Exécutions", icon: ClipboardCheck },
  { href: "/monitoring", label: "Monitoring & Evaluation", icon: ChartLine },
  { href: "/demos/isra-research-evaluation", label: "Démo agricole · mil", icon: Sprout },
  { href: "/demos/metropt-3", label: "Démo MetroPT-3", icon: Archive },
];

export function AppShell({ children }: Readonly<{ children: React.ReactNode }>) {
  const pathname = usePathname();
  const [menuOpen, setMenuOpen] = useState(false);
  const [hasStoredSession, setHasStoredSession] = useState(false);
  const [backendHealth, setBackendHealth] = useState<BackendHealth | null>(() => apiConfigured ? null : {
    api: "not_configured",
    database: "not_configured",
  });
  useEffect(() => {
    let active = true;
    void checkBackendHealth().then((health) => { if (active) setBackendHealth(health); });
    return () => { active = false; };
  }, []);
  useEffect(() => {
    let active = true;
    void Promise.resolve().then(() => { if (active) setHasStoredSession(Boolean(loadStoredSession())); });
    return () => { active = false; };
  }, [pathname]);
  const backendStatus = describeBackendStatus(backendHealth, hasStoredSession);
  const StatusIcon = backendStatus.state === "ready"
    ? ShieldCheck
    : backendStatus.state === "checking" ? Activity : AlertTriangle;
  const backendLabel = backendStatus.state === "ready"
    ? "Backend accessible"
    : backendStatus.state === "api_unavailable"
      ? "Backend indisponible"
      : backendStatus.state === "checking" ? "Non vérifié" : "Backend non vérifié";
  const databaseLabel = backendHealth?.database === "ready"
    ? "Base connectée"
    : backendHealth?.database === "unavailable" ? "Base indisponible" : "Non vérifié";
  const authenticationLabel = hasStoredSession ? "Session présente · JWT non vérifié" : "Non vérifié";
  const organizationNavigation = hasStoredSession ? [
    { href: "/organizations", label: "Organisations", icon: Network },
    { href: "/organizations/request", label: "Demander une organisation", icon: Network },
    { href: "/organizations/join", label: "Rejoindre une organisation", icon: Network },
    { href: "/organizations/invitations", label: "Invitations", icon: Network },
    { href: "/settings/members", label: "Membres", icon: ShieldCheck },
    { href: "/settings/audit", label: "Journal d’audit", icon: ClipboardCheck },
    { href: "/admin/organization-requests", label: "Demandes à examiner", icon: ShieldCheck },
  ] : [];
  const visibleNavigation = [...navigation, ...organizationNavigation];
  const active = visibleNavigation.find((item) =>
    pathname === item.href || (item.href !== "/dashboard" && pathname.startsWith(`${item.href}/`)),
  );

  return (
    <div className="app-shell">
      <button
        className={`mobile-nav-backdrop${menuOpen ? " open" : ""}`}
        aria-label="Fermer le menu"
        onClick={() => setMenuOpen(false)}
        tabIndex={menuOpen ? 0 : -1}
      />
      <aside className={`sidebar${menuOpen ? " open" : ""}`} aria-label="Navigation principale">
        <div className="brand">
          <div className="brand-mark"><Network size={19} strokeWidth={1.8} /></div>
          <div>
            <div className="brand-title">Measurement<br />Traceability</div>
            <span className="brand-subtitle">Evidence workspace</span>
          </div>
          <button className="icon-button mobile-menu-button" aria-label="Fermer le menu" onClick={() => setMenuOpen(false)}>
            <X size={17} />
          </button>
        </div>
        <div className="nav-label">Espace de travail</div>
        <nav className="nav-list">
          {visibleNavigation.map(({ href, label, icon: Icon }) => {
            const isActive = active?.href === href;
            return (
              <Link
                key={href}
                href={href}
                className={`nav-link${isActive ? " active" : ""}`}
                aria-current={isActive ? "page" : undefined}
                onClick={() => setMenuOpen(false)}
              >
                <Icon size={16} strokeWidth={1.8} />
                <span>{label}</span>
              </Link>
            );
          })}
        </nav>
        <div className="sidebar-bottom">
          <div className="workspace-chip"><span className="workspace-dot" /> Espace IMT</div>
          <span className="workspace-caption" title={backendStatus.detail}>{backendStatus.detail}</span>
          <div className="workspace-health" aria-label="État des services et contrôles">
            <div><span>Frontend</span><strong>Accessible</strong></div>
            <div><span>Backend</span><strong>{backendLabel}</strong></div>
            <div><span>Base de données</span><strong>{databaseLabel}</strong></div>
            <div><span>Authentification</span><strong>{authenticationLabel}</strong></div>
            <div><span>Autorisations métier</span><strong>Non vérifié</strong></div>
            <div><span>Onboarding</span><strong>Non vérifié</strong></div>
          </div>
        </div>
      </aside>

      <div className="main-pane">
        <header className="topbar">
          <div className="topbar-left">
            <button className="mobile-menu-button" aria-label="Ouvrir le menu" onClick={() => setMenuOpen(true)}>
              <Menu size={17} />
            </button>
            <span className="topbar-crumb">IMT</span>
            <span className="topbar-divider">/</span>
            <span className="topbar-product">{active?.label ?? "Vue d’ensemble"}</span>
          </div>
          <div className="topbar-right">
            <span className="topbar-status" data-status={backendStatus.state} role="status" title={backendStatus.detail}>
              <StatusIcon size={13} />
              {backendStatus.label}
            </span>
          </div>
        </header>
        <main className="content">{children}</main>
      </div>
    </div>
  );
}
