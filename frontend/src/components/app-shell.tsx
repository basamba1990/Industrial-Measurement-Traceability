"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import {
  Activity, AlertTriangle, Archive, ChartLine, ClipboardCheck, FileUp, Gauge,
  Menu, Network, ShieldCheck, X,
} from "lucide-react";
import { apiConfigured, loadStoredSession } from "@/lib/imt-api";

const navigation = [
  { href: "/", label: "Présentation", icon: Network },
  { href: "/dashboard", label: "Vue d’ensemble", icon: Activity },
  { href: "/imports", label: "Imports CSV", icon: FileUp },
  { href: "/measurements", label: "Mesures", icon: Gauge },
  { href: "/traces", label: "Traçabilité", icon: Network },
  { href: "/integrity", label: "Intégrité", icon: ShieldCheck },
  { href: "/executions", label: "Exécutions", icon: ClipboardCheck },
  { href: "/monitoring", label: "Monitoring & Evaluation", icon: ChartLine },
  { href: "/demos/metropt-3", label: "Démo MetroPT-3", icon: Archive },
];

export function AppShell({ children }: Readonly<{ children: React.ReactNode }>) {
  const pathname = usePathname();
  const [menuOpen, setMenuOpen] = useState(false);
  const [authenticated, setAuthenticated] = useState(false);
  useEffect(() => { let active = true; void Promise.resolve().then(() => { if (active) setAuthenticated(Boolean(loadStoredSession())); }); return () => { active = false; }; }, [pathname]);
  const organizationNavigation = authenticated ? [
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
          <div className="workspace-chip"><span className="workspace-dot" /> Mode démonstration</div>
          <span className="workspace-caption">
            {apiConfigured ? "URL API configurée · état non vérifié" : "Aucune URL API configurée"}
          </span>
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
            <span className="topbar-status" role="status">
              <AlertTriangle size={13} />
              {apiConfigured ? "API configurée · non vérifiée" : "API non configurée"}
            </span>
          </div>
        </header>
        <main className="content">{children}</main>
      </div>
    </div>
  );
}
