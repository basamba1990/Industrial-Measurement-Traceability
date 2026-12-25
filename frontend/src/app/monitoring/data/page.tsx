"use client";

import { useCallback, useState } from "react";
import { MonitoringShell } from "@/components/monitoring-shell";
import { StatusPill } from "@/components/ui";
import {
  createMonitoringDataSource,
  createMonitoringObservation,
  listMonitoringDataSources,
  listMonitoringIndicators,
  listMonitoringObservations,
  loadStoredSession,
  type MonitoringDataSource,
  type MonitoringIndicatorSummary,
  type MonitoringObservation,
} from "@/lib/imt-api";

interface DataPagePayload {
  observations: MonitoringObservation[];
  indicators: MonitoringIndicatorSummary[];
  sources: MonitoringDataSource[];
}

export default function MonitoringDataPage() {
  const [indicatorId, setIndicatorId] = useState("");
  const [period, setPeriod] = useState("");
  const [region, setRegion] = useState("");
  const [value, setValue] = useState("");
  const [sourceId, setSourceId] = useState("");
  const [notes, setNotes] = useState("");
  const [sourceName, setSourceName] = useState("");
  const [sourceMethod, setSourceMethod] = useState("");
  const [sourceDescription, setSourceDescription] = useState("");
  const [message, setMessage] = useState<string | null>(null);
  const [savingObservation, setSavingObservation] = useState(false);
  const [savingSource, setSavingSource] = useState(false);

  const saveObservation = useCallback(async (event: React.FormEvent) => {
    event.preventDefault();
    const session = loadStoredSession();
    if (!session || !indicatorId) return;
    setSavingObservation(true);
    setMessage(null);
    try {
      await createMonitoringObservation(session.accessToken, {
        indicator_id: indicatorId,
        period: period.trim() || undefined,
        region: region.trim() || undefined,
        value: value.trim() === "" ? null : Number(value),
        source_id: sourceId || undefined,
        notes: notes.trim() || undefined,
      });
      setMessage("Observation enregistrée. Les valeurs manquantes ou atypiques sont conservées et signalées par le contrôle qualité.");
      window.location.reload();
    } catch {
      setMessage("Enregistrement impossible : vérifiez l’indicateur et la valeur numérique.");
    } finally {
      setSavingObservation(false);
    }
  }, [indicatorId, period, region, value, sourceId, notes]);

  const saveSource = useCallback(async (event: React.FormEvent) => {
    event.preventDefault();
    const session = loadStoredSession();
    if (!session || !sourceName.trim()) return;
    setSavingSource(true);
    setMessage(null);
    try {
      await createMonitoringDataSource(session.accessToken, {
        name: sourceName.trim(),
        method: sourceMethod.trim() || undefined,
        description: sourceDescription.trim() || undefined,
      });
      setMessage("Source de données enregistrée.");
      window.location.reload();
    } catch {
      setMessage("Création de source impossible : un nom est requis.");
    } finally {
      setSavingSource(false);
    }
  }, [sourceName, sourceMethod, sourceDescription]);

  const loadDataPage = useCallback(async (token: string): Promise<DataPagePayload> => {
    const [observations, indicators, sources] = await Promise.all([
      listMonitoringObservations(token), listMonitoringIndicators(token), listMonitoringDataSources(token),
    ]);
    return { observations, indicators, sources };
  }, []);

  return (
    <MonitoringShell<DataPagePayload>
      title="Données de suivi"
      description="Enregistrez les observations périodiques et documentez les sources de vérification, indépendamment des mesures métrologiques d’IMT."
      loader={loadDataPage}
    >
      {({ observations, indicators, sources }) => (
        <>
          <section className="card card-pad">
            <div className="card-heading"><div><h2 className="card-title">Saisir une observation</h2><p className="card-subtitle">Les valeurs manquantes, négatives ou inhabituelles ne sont pas corrigées automatiquement; elles restent visibles dans le rapport qualité.</p></div></div>
            {indicators.length === 0 ? <p className="section-note">Créez d’abord un indicateur depuis <a className="inline-link" href="/monitoring/indicators">Indicateurs</a>.</p> : (
              <form onSubmit={saveObservation} style={{ display: "grid", gap: 12, gridTemplateColumns: "repeat(auto-fit,minmax(190px,1fr))", alignItems: "end" }}>
                <label><span className="field-label">Indicateur</span><select className="select-input" required value={indicatorId} onChange={(e) => setIndicatorId(e.target.value)}><option value="">Choisir un indicateur</option>{indicators.map((i) => <option key={i.indicator_id} value={i.indicator_id ?? ""}>{i.name}</option>)}</select></label>
                <label><span className="field-label">Période</span><input className="search-input" value={period} onChange={(e) => setPeriod(e.target.value)} placeholder="2026-S1" /></label>
                <label><span className="field-label">Région</span><input className="search-input" value={region} onChange={(e) => setRegion(e.target.value)} /></label>
                <label><span className="field-label">Valeur observée</span><input className="search-input" type="number" step="any" value={value} onChange={(e) => setValue(e.target.value)} placeholder="Laisser vide si manquante" /></label>
                <label><span className="field-label">Source</span><select className="select-input" value={sourceId} onChange={(e) => setSourceId(e.target.value)}><option value="">Aucune / non documentée</option>{sources.map((source) => <option key={source.id} value={source.id}>{source.name}</option>)}</select></label>
                <label style={{ gridColumn: "1 / -1" }}><span className="field-label">Notes</span><textarea className="search-input" rows={2} value={notes} onChange={(e) => setNotes(e.target.value)} /></label>
                <button type="submit" className="button primary" disabled={savingObservation}>{savingObservation ? "Enregistrement…" : "Enregistrer l’observation"}</button>
              </form>
            )}
            {message ? <p className="section-note" role="status" style={{ marginTop: 10 }}>{message}</p> : null}
          </section>

          <section className="card card-pad section-block">
            <div className="card-heading"><div><h2 className="card-title">Ajouter une source de données</h2><p className="card-subtitle">Documentez le nom, la méthode de collecte et la description de la source.</p></div></div>
            <form onSubmit={saveSource} style={{ display: "grid", gap: 12, gridTemplateColumns: "repeat(auto-fit,minmax(200px,1fr))", alignItems: "end" }}>
              <label><span className="field-label">Nom de la source</span><input className="search-input" required value={sourceName} onChange={(e) => setSourceName(e.target.value)} /></label>
              <label><span className="field-label">Méthode de collecte</span><input className="search-input" value={sourceMethod} onChange={(e) => setSourceMethod(e.target.value)} /></label>
              <label><span className="field-label">Description</span><input className="search-input" value={sourceDescription} onChange={(e) => setSourceDescription(e.target.value)} /></label>
              <button type="submit" className="button secondary" disabled={savingSource}>{savingSource ? "Enregistrement…" : "Créer la source"}</button>
            </form>
          </section>

          <section className="card card-pad section-block">
            <div className="card-heading"><div><h2 className="card-title">Observations enregistrées</h2><p className="card-subtitle">{observations.length} observation(s) persistée(s) dans votre organisation.</p></div></div>
            {observations.length === 0 ? <p className="section-note">Aucune observation enregistrée pour l’instant.</p> : (
              <div className="data-table-wrap"><table className="data-table"><thead><tr><th>Indicateur</th><th>Période</th><th>Région</th><th>Valeur</th><th>Source</th><th>Notes</th><th>Type</th></tr></thead>
                <tbody>{observations.map((row) => {
                  const indicator = indicators.find((item) => item.indicator_id === row.indicator_id);
                  const source = sources.find((item) => item.id === row.source_id);
                  return <tr key={row.id}><td>{indicator?.name ?? row.indicator_id}</td><td>{row.period ?? "—"}</td><td>{row.region ?? "—"}</td><td>{row.value ?? "Manquante"}</td><td>{source?.name ?? (row.source_id ? "Source inconnue" : "Non renseignée")}</td><td>{row.notes ?? "—"}</td><td>{row.is_demo ? <StatusPill tone="amber">Démo fictive</StatusPill> : <StatusPill tone="outline">Organisation</StatusPill>}</td></tr>;
                })}</tbody>
              </table></div>
            )}
          </section>

          <section className="card card-pad section-block">
            <div className="card-heading"><div><h2 className="card-title">Sources de données</h2><p className="card-subtitle">{sources.length} source(s) accessible(s) à votre organisation.</p></div></div>
            {sources.length === 0 ? <p className="section-note">Aucune source documentée pour l’instant.</p> : <div className="data-table-wrap"><table className="data-table"><thead><tr><th>Nom</th><th>Méthode</th><th>Description</th><th>Type</th></tr></thead><tbody>{sources.map((source) => <tr key={source.id}><td>{source.name}</td><td>{source.method ?? "—"}</td><td>{source.description ?? "—"}</td><td>{source.is_demo ? <StatusPill tone="amber">Démo fictive</StatusPill> : <StatusPill tone="outline">Organisation</StatusPill>}</td></tr>)}</tbody></table></div>}
          </section>
        </>
      )}
    </MonitoringShell>
  );
}
