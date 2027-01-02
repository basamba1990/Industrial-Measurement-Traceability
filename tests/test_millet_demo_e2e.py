"""Tests bout-en-bout du démonstrateur scientifique mil (données synthétiques).

Parcours réel : organisation de test → seed projet/protocole/schéma/
expérimentation → inspection Excel → import .xlsx lié → vérification
d'intégrité → contrôle qualité → analyse statistique → indicateurs S&E →
rapport PDF. Aucune valeur attendue n'est codée en dur côté production :
les assertions portent sur la cohérence calculée (comptes, reproductibilité,
provenance) plutôt que sur des résultats scientifiques.
"""
from __future__ import annotations

import hashlib
import json
import unittest

from fastapi.testclient import TestClient

from industrial_measurement_traceability.millet_demo.definitions import (
    SYNTHETIC_NOTICE, demo_import_spec,
)
from industrial_measurement_traceability.millet_demo.generate_dataset import generate_dataset
from industrial_measurement_traceability.millet_demo.statistics import analyze
from industrial_measurement_traceability.storage.memory_repository import MemoryIMTRepository
from industrial_measurement_traceability.supabase_api import (
    StaticTokenVerifier, SupabaseImportService, create_supabase_app,
)

XLSX_MIME = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


class MilletDemoE2ETests(unittest.TestCase):
    def setUp(self):
        self.repo = MemoryIMTRepository()
        self.org = self.repo.create_organization("Org Démo Mil")["id"]
        self.org_b = self.repo.create_organization("Org B")["id"]
        self.owner = "11111111-1111-1111-1111-111111111111"
        self.viewer = "33333333-3333-3333-3333-333333333333"
        self.owner_b = "22222222-2222-2222-2222-222222222222"
        self.repo.add_profile(self.owner, self.org, "owner")
        self.repo.add_profile(self.viewer, self.org, "viewer")
        self.repo.add_profile(self.owner_b, self.org_b, "owner")
        verifier = StaticTokenVerifier({
            "token-owner": self.owner, "token-viewer": self.viewer, "token-b": self.owner_b,
        })
        service = SupabaseImportService(self.repo, verifier)
        self.client = TestClient(create_supabase_app(service), raise_server_exceptions=False)

    def headers(self, token="token-owner", org=None):
        return {"Authorization": f"Bearer {token}", "X-Organization-Id": org or self.org}

    def seed(self):
        response = self.client.post("/api/v1/millet-demo/seed", headers=self.headers())
        self.assertEqual(response.status_code, 201, response.text)
        return response.json()

    def import_workbook(self, seed, *, sheet="EXPERIMENTAL_DATA", xlsx=None, key="demo-mil-1", token="token-owner"):
        xlsx = xlsx if xlsx is not None else generate_dataset()["xlsx_bytes"]
        return self.client.post(
            "/api/v1/imports",
            headers={**self.headers(token), "Idempotency-Key": key},
            data={
                "spec": json.dumps(demo_import_spec()),
                "project_id": seed["project_id"],
                "scientific_schema_id": seed["scientific_schema_id"],
                "experiment_id": seed["experiment_id"],
                "protocol_id": seed["protocol_id"],
                "excel_sheet": sheet,
            },
            files={"file": ("mil.xlsx", xlsx, XLSX_MIME)},
        )

    def test_full_demo_path_excel_quality_stats_indicators_pdf(self):
        seed = self.seed()
        self.assertEqual(seed["project_code"], "ISRA-DEMO-MIL-001")
        self.assertIn("SYNTHÉTIQUES", seed["synthetic_notice"])
        # Seed idempotent : deuxième appel, mêmes identifiants.
        again = self.seed()
        self.assertEqual(again["project_id"], seed["project_id"])
        self.assertEqual(again["protocol_id"], seed["protocol_id"])

        dataset = generate_dataset()
        xlsx = dataset["xlsx_bytes"]

        inspect = self.client.post(
            "/api/v1/imports/inspect", headers=self.headers(),
            files={"file": ("mil.xlsx", xlsx, XLSX_MIME)},
        )
        self.assertEqual(inspect.status_code, 200, inspect.text)
        sheet_names = [s["name"] for s in inspect.json()["sheets"]]
        self.assertEqual(sheet_names, ["METADATA", "EXPERIMENTAL_DATA", "VARIABLE_DICTIONARY",
                                       "OBSERVATION_LOG", "PROTOCOL_REFERENCE"])

        imported = self.import_workbook(seed, xlsx=xlsx)
        self.assertEqual(imported.status_code, 201, imported.text)
        body = imported.json()
        self.assertEqual(body["accepted_count"], 80)
        self.assertEqual(body["row_count"], 80)
        self.assertEqual(body["excel_source"]["excel_sheet"], "EXPERIMENTAL_DATA")
        self.assertEqual(body["excel_source"]["source_file_sha256"],
                         hashlib.sha256(xlsx).hexdigest())
        import_id = body["import_id"]

        # Rejeu idempotent : même clé + même contenu → même import.
        replay = self.import_workbook(seed, xlsx=xlsx)
        self.assertEqual(replay.json()["import_id"], import_id)

        verified = self.client.post(f"/api/v1/imports/{import_id}/verify", headers=self.headers())
        self.assertEqual(verified.json()["status"], "VERIFIED")
        self.assertTrue(verified.json()["receipt_hash_valid"])

        quality = self.client.get(f"/api/v1/imports/{import_id}/quality", headers=self.headers())
        self.assertEqual(quality.status_code, 200, quality.text)
        q = quality.json()
        self.assertEqual(q["counts"]["rows"], 80)
        self.assertEqual(q["counts"]["distinct_plots"], 20)
        self.assertEqual(q["corrections_applied"], [])
        self.assertEqual(q["records_removed"], 0)
        self.assertIn(q["status"], {"PASS", "WARNING", "FAIL"})

        analysis = self.client.post(f"/api/v1/imports/{import_id}/analysis", headers=self.headers())
        self.assertEqual(analysis.status_code, 200, analysis.text)
        a = analysis.json()
        self.assertEqual(a["yield_final"]["n_plots_with_yield"], 20)
        self.assertEqual(a["provenance"]["import_id"], import_id)
        self.assertEqual(a["provenance"]["source_sha256"], hashlib.sha256(xlsx).hexdigest())
        self.assertIn(a["anova"]["status"], {"OK", "INCONCLUSIVE"})
        if a["anova"]["status"] == "OK":
            self.assertIn("p_treatment", a["anova"])
            self.assertIn("assumptions", a["anova"])

        indicators = self.client.get(
            f"/api/v1/millet-demo/projects/{seed['project_id']}/indicators", headers=self.headers())
        self.assertEqual(indicators.status_code, 200, indicators.text)
        actuals = {i["code"]: i["actual"] for i in indicators.json()["indicators"]}
        self.assertEqual(actuals["MIL-PARC-INST"], 20)
        self.assertEqual(actuals["MIL-PARC-OBS"], 20)
        self.assertEqual(actuals["MIL-COMPL-FIN"], 1.0)
        self.assertEqual(actuals["MIL-TRAC"], 1.0)
        self.assertGreaterEqual(actuals["MIL-ANALYSES"], 1)

        pdf = self.client.post(f"/api/v1/imports/{import_id}/report-pdf", headers=self.headers())
        self.assertEqual(pdf.status_code, 200, pdf.text[:300])
        self.assertTrue(pdf.content.startswith(b"%PDF-"))
        self.assertEqual(pdf.headers["x-report-sha256"], hashlib.sha256(pdf.content).hexdigest())

    def test_excel_errors_and_permissions(self):
        seed = self.seed()
        # Feuille absente → 422 explicite.
        missing = self.import_workbook(seed, sheet="NOPE", key="k-missing")
        self.assertEqual(missing.status_code, 422)
        self.assertEqual(missing.json()["detail"]["error"], "excel_sheet_not_found")
        # Fichier malformé inspecté → 422.
        bad = self.client.post(
            "/api/v1/imports/inspect", headers=self.headers(),
            files={"file": ("bad.xlsx", b"not a workbook", XLSX_MIME)})
        self.assertEqual(bad.status_code, 422)
        # Viewer : lecture OK, écritures interdites.
        imported = self.import_workbook(seed, key="k-viewer")
        self.assertEqual(imported.status_code, 201, imported.text)
        import_id = imported.json()["import_id"]
        self.assertEqual(self.client.get(
            f"/api/v1/imports/{import_id}/quality", headers=self.headers("token-viewer")).status_code, 200)
        self.assertEqual(self.client.post(
            f"/api/v1/imports/{import_id}/analysis", headers=self.headers("token-viewer")).status_code, 403)
        # Isolation inter-tenant : l'autre organisation ne voit pas l'import.
        self.assertEqual(self.client.get(
            f"/api/v1/imports/{import_id}", headers=self.headers("token-b", self.org_b)).status_code, 404)

    def test_protocol_immutable_and_analysis_reproducible(self):
        seed = self.seed()
        # Doublon de version du protocole → 409 (immutabilité).
        from industrial_measurement_traceability.millet_demo.definitions import PROTOCOL_JSON
        duplicate = self.client.post(
            "/api/v1/protocols",
            headers=self.headers(),
            json={"project_id": seed["project_id"], "code": "prot-mil-fert-001", "version": "1.0.0",
                  "title": "Doublon", "protocol": PROTOCOL_JSON,
                  "contract_version": "imt-protocol.v1", "status": "active"})
        self.assertEqual(duplicate.status_code, 409, duplicate.text)

        # Reproductibilité : deux analyses sur les mêmes records = mêmes chiffres.
        imported = self.import_workbook(seed, key="k-repro")
        import_id = imported.json()["import_id"]
        records = self.client.get(f"/api/v1/imports/{import_id}/records", headers=self.headers()).json()["records"]
        first = analyze(records, import_id=import_id, executed_at="2027-01-02T00:00:00Z")
        second = analyze(records, import_id=import_id, executed_at="2027-01-02T00:00:00Z")
        self.assertEqual(first["yield_final"], second["yield_final"])
        self.assertEqual(first["anova"], second["anova"])

    def test_insufficient_data_is_inconclusive_not_fabricated(self):
        empty = analyze([], import_id="none")
        self.assertEqual(empty["anova"]["status"], "INCONCLUSIVE")
        self.assertIsNone(empty["pairwise"])
        self.assertIn("SYNTHÉTIQUES", empty["synthetic_notice"])
        self.assertIn(SYNTHETIC_NOTICE[:20], empty["synthetic_notice"])


if __name__ == "__main__":
    unittest.main()
