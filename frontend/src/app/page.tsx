import Link from "next/link";
import { Activity, ArrowRight, ClipboardCheck, FileUp, Network, ShieldCheck } from "lucide-react";
import { PageHeader, PreviewNotice, SectionCard, StatusPill } from "@/components/ui";

const features = [
  { icon: FileUp, title: "Sources et imports", text: "Prévisualisation, mapping explicite et transmission authentifiée des données sources; le CSV est le seul format live vérifié dans cette version." },
  { icon: Network, title: "Traçabilité", text: "Identifiants, événements, reçus et empreintes relient les données à leur contexte dans le périmètre réellement exposé." },
  { icon: ShieldCheck, title: "Qualité et intégrité", text: "Les contrôles techniques, anomalies et vérifications sont séparés de la qualité statistique et de la validité scientifique." },
  { icon: ClipboardCheck, title: "Recherche et suivi-évaluation", text: "Une démonstration synthétique montre le parcours projet, observations, indicateurs et rapport sans données réelles ISRA." },
];

export default function HomePage() {
  return <>
    <PageHeader eyebrow="Industrial Measurement Traceability — Evidence Workspace" title="Des données scientifiques et de mesure accompagnées de leur contexte de preuve." description="IMT conserve son noyau de traçabilité et l’étend vers la qualité, la vérification et le suivi-évaluation. Les fonctions live, les archives et les démonstrations synthétiques sont identifiées séparément." actions={<Link className="button primary" href="/imports">Accéder aux imports <ArrowRight size={14} /></Link>} />
    <PreviewNotice title="Périmètre actuel — démonstration contrôlée">Le flux P1 connecté concerne l’authentification Supabase et les imports via l’API. La démonstration ISRA est fictive et indépendante; elle ne constitue pas un système officiel de l’ISRA. Les vues Mesures, Exécutions et certaines vues Trace restent des archives ou des états sans endpoint.</PreviewNotice>

    <section className="hero-card" style={{ marginTop: 18 }} aria-labelledby="public-hero-title">
      <div className="hero-copy">
        <span className="hero-kicker"><Activity size={13} /> Espace de preuves pour la recherche et la mesure</span>
        <h2 id="public-hero-title" className="hero-title">Suivre l’origine. Examiner les transformations. Préserver les limites.</h2>
        <p>IMT accompagne des données expérimentales et de mesure par des identifiants, des rapports et des empreintes vérifiables dans les limites des mécanismes implémentés, sans se substituer à la responsabilité scientifique.</p>
        <div className="hero-links"><Link className="hero-link" href="/demos/isra-research-evaluation">Démonstration recherche & évaluation <ArrowRight size={13} /></Link><Link className="hero-link" href="/demos/metropt-3">Archive MetroPT-3 <ArrowRight size={13} /></Link><Link className="hero-link" href="/dashboard">Voir l’état du workspace <ArrowRight size={13} /></Link></div>
      </div>
      <div className="hero-visual" aria-hidden="true"><div style={{ display: "grid", placeItems: "center", width: "100%", height: "100%", color: "#e6f0eb", padding: 30, textAlign: "center" }}><div><Network size={54} strokeWidth={1.15} /><p style={{ marginTop: 14, fontSize: 12, letterSpacing: ".12em", textTransform: "uppercase" }}>Mesure · contexte · trace</p></div></div><span className="hero-caption">Schéma conceptuel · pas une visualisation de mesures live</span></div>
    </section>

    <section className="section-block" aria-labelledby="problem-title">
      <div className="section-head"><h2 id="problem-title" className="section-title">Pour les environnements où le contexte compte</h2><span className="pill outline">Recherche · essais · industrie</span></div>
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
