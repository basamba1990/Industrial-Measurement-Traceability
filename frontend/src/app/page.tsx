import Link from "next/link";
import { Activity, ArrowRight, ClipboardCheck, FileUp, Network, ShieldCheck } from "lucide-react";
import { PageHeader, PreviewNotice, SectionCard, StatusPill } from "@/components/ui";

const features = [
  { icon: FileUp, title: "Import CSV", text: "Prévisualisation, mapping explicite et transmission multipart au backend FastAPI après authentification." },
  { icon: Network, title: "Traçabilité", text: "Identifiants et reçus associés aux imports retournés par l’API, dans le périmètre réellement exposé." },
  { icon: ShieldCheck, title: "Contrôles d’intégrité", text: "Consultation des empreintes et possibilité de demander la vérification d’un import; pas de prétention de certification." },
  { icon: ClipboardCheck, title: "Démonstration historique", text: "Archive MetroPT-3 isolée des données live, avec provenance et limites explicites." },
];

export default function HomePage() {
  return <>
    <PageHeader eyebrow="Measurement Traceability — Evidence Workspace" title="Des mesures industrielles accompagnées de leur contexte de preuve." description="Une interface de démonstration pour explorer l’import, la traçabilité et l’intégrité des données de mesure. Les fonctions live disponibles sont identifiées séparément des archives." actions={<Link className="button primary" href="/imports">Accéder aux imports <ArrowRight size={14} /></Link>} />
    <PreviewNotice title="Périmètre actuel — démonstration contrôlée">Le flux P1 connecté concerne l’authentification Supabase et les imports via l’API. Les vues Mesures, Exécutions et certaines vues Trace restent des archives ou des états sans endpoint; elles ne sont pas présentées comme registres live.</PreviewNotice>

    <section className="hero-card" style={{ marginTop: 18 }} aria-labelledby="public-hero-title">
      <div className="hero-copy">
        <span className="hero-kicker"><Activity size={13} /> Espace de preuves pour la mesure industrielle</span>
        <h2 id="public-hero-title" className="hero-title">Suivre l’origine. Examiner les transformations. Préserver les limites.</h2>
        <p>IMT accompagne la présentation de données de mesure industrielles par des identifiants, des rapports et des empreintes vérifiables dans les limites des mécanismes implémentés.</p>
        <div className="hero-links"><Link className="hero-link" href="/demos/metropt-3">Explorer la démonstration <ArrowRight size={13} /></Link><Link className="hero-link" href="/dashboard">Voir l’état du workspace <ArrowRight size={13} /></Link></div>
      </div>
      <div className="hero-visual" aria-hidden="true"><div style={{ display: "grid", placeItems: "center", width: "100%", height: "100%", color: "#e6f0eb", padding: 30, textAlign: "center" }}><div><Network size={54} strokeWidth={1.15} /><p style={{ marginTop: 14, fontSize: 12, letterSpacing: ".12em", textTransform: "uppercase" }}>Mesure · contexte · trace</p></div></div><span className="hero-caption">Schéma conceptuel · pas une visualisation de mesures live</span></div>
    </section>

    <section className="section-block" aria-labelledby="problem-title">
      <div className="section-head"><h2 id="problem-title" className="section-title">Pour les environnements où le contexte compte</h2><span className="pill outline">Laboratoires · essais · industrie</span></div>
      <div className="grid-two">
        <SectionCard title="Le problème" subtitle="Une valeur seule est rarement suffisante.">
          <p className="section-note">Un résultat exploitable doit conserver les repères de source, le fichier d’origine, le mapping déclaré, le moment de réception et les éléments de vérification disponibles.</p>
        </SectionCard>
        <SectionCard title="L’approche IMT" subtitle="Rendre visibles les preuves et leurs limites.">
          <p className="section-note">Le workspace relie un import à ses informations retournées par le backend et distingue ces données des contenus d’archive. Les contrôles présentés n’impliquent ni conformité à une norme ni certification métrologique.</p>
        </SectionCard>
      </div>
    </section>

    <section className="section-block" aria-labelledby="features-title">
      <div className="section-head"><h2 id="features-title" className="section-title">Fonctionnalités</h2><span className="pill green">Périmètre visible</span></div>
      <div className="grid-equal">{features.map(({ icon: Icon, title, text }) => <article className="card card-pad" key={title}><div className="metric-icon"><Icon size={16} /></div><h3 className="card-title" style={{ marginTop: 12 }}>{title}</h3><p className="card-subtitle" style={{ marginTop: 7, lineHeight: 1.65 }}>{text}</p></article>)}</div>
    </section>

    <div className="grid-two section-block">
      <SectionCard title="Fonctionnement" subtitle="Un parcours P1 conservant le contrôle utilisateur.">
        <ol style={{ paddingLeft: 20, color: "var(--ink-soft)", fontSize: 11, lineHeight: 1.9 }}><li>Se connecter avec Supabase Auth.</li><li>Choisir un CSV et vérifier l’aperçu.</li><li>Déclarer le mapping et les unités selon le contrat des données.</li><li>Confirmer l’envoi au backend authentifié.</li><li>Consulter l’état, le rapport et les éléments de vérification retournés.</li></ol>
        <Link className="inline-link" href="/imports">Ouvrir Imports <ArrowRight size={13} /></Link>
      </SectionCard>
      <SectionCard title="Cas d’usage à évaluer" subtitle="Cadrage de démonstration, à confirmer avec chaque laboratoire.">
        <ul style={{ paddingLeft: 18, color: "var(--ink-soft)", fontSize: 11, lineHeight: 1.9 }}><li>Examen de fichiers d’acquisition et de leurs mappings déclarés.</li><li>Consultation des reçus associés aux imports.</li><li>Revue du résultat d’un contrôle d’intégrité logiciel disponible.</li></ul>
        <p className="section-note">Le périmètre métier, la validation des méthodes, la qualification des équipements et les exigences d’accréditation ne sont pas remplacés par l’application.</p>
      </SectionCard>
    </div>

    <SectionCard title="Limites et transparence" subtitle="Fonctions connectées et contenus d’archive sont distingués dans l’interface.">
      <div className="data-table-wrap"><table className="data-table" style={{ minWidth: 550 }}><thead><tr><th>Zone</th><th>État affiché</th><th>Note</th></tr></thead><tbody>
        <tr><td>Imports CSV</td><td><StatusPill tone="green">API P1</StatusPill></td><td>Lecture et envoi après authentification; test de production nécessite un compte autorisé.</td></tr>
        <tr><td>API et base</td><td><StatusPill tone="blue">Sondes publiques</StatusPill></td><td>Health/readiness ne valident pas les permissions métier.</td></tr>
        <tr><td>MetroPT-3</td><td><StatusPill tone="amber">Archive historique</StatusPill></td><td>Pas de rejeu live ni de nouvelle analyse réalisée par cette page.</td></tr>
        <tr><td>Mesures, événements agrégés, exécutions</td><td><StatusPill tone="gray">Non disponibles</StatusPill></td><td>Aucun endpoint backend de liste correspondant n’a été testé pour ces vues.</td></tr>
      </tbody></table></div>
      <p className="section-note" style={{ marginTop: 12 }}>Les empreintes SHA-256 sont des condensats permettant des comparaisons de contenu; elles ne valent ni signature électronique ni certification.</p>
    </SectionCard>
    <footer className="footer-note"><span>Measurement Traceability — Evidence Workspace</span><span>Contact professionnel : non renseigné dans cette version.</span></footer>
  </>;
}
