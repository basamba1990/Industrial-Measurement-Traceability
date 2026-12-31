from __future__ import annotations

import json
import unittest
from pathlib import Path

from industrial_measurement_traceability.scientific_data import (
    CONTRACT_VERSION,
    ScientificDatasetSchema,
    VariableDefinition,
)


ROOT = Path(__file__).resolve().parents[1]
PROFILE_DIR = ROOT / "examples" / "scientific_profiles"


class ScientificDatasetConfigurationTests(unittest.TestCase):
    def load_profile(self, filename: str) -> ScientificDatasetSchema:
        data = json.loads((PROFILE_DIR / filename).read_text(encoding="utf-8"))
        return ScientificDatasetSchema.from_dict(data)

    def test_profiles_load_for_distinct_open_ended_disciplines(self):
        millet = self.load_profile("millet-observations.v1.json")
        survey = self.load_profile("household-survey.v1.json")

        self.assertEqual(millet.contract_version, CONTRACT_VERSION)
        self.assertEqual(millet.discipline_id, "agronomy.crop_research")
        self.assertEqual(survey.discipline_id, "rural_socioeconomics")
        self.assertNotEqual(
            {variable.key for variable in millet.variables},
            {variable.key for variable in survey.variables},
        )

    def test_unknown_discipline_can_be_defined_without_code_change(self):
        schema = ScientificDatasetSchema.from_dict({
            "schema_id": "custom_lab_data",
            "version": "3.2.1",
            "discipline_id": "laboratory.custom_domain",
            "title": "Custom laboratory fields",
            "variables": [{"key": "sample_code", "label": "Sample", "value_type": "string"}],
        })
        self.assertEqual(schema.discipline_id, "laboratory.custom_domain")
        self.assertEqual(schema.validate_observation({"sample_code": "S-001"}).valid, True)

    def test_schema_round_trip_is_stable(self):
        original = self.load_profile("household-survey.v1.json")
        restored = ScientificDatasetSchema.from_dict(original.to_dict())
        self.assertEqual(restored, original)

    def test_valid_observation_is_typed_but_unit_is_not_converted(self):
        schema = self.load_profile("millet-observations.v1.json")
        outcome = schema.validate_observation({
            "plot_id": "P-01",
            "treatment": "treatment_a",
            "harvest_date": "2026-12-01",
            "yield_kg_ha": "1250.5",
        })
        self.assertTrue(outcome.valid)
        self.assertEqual(outcome.scope, "TECHNICAL_SCHEMA_ONLY")
        self.assertEqual(outcome.values["yield_kg_ha"], 1250.5)
        self.assertEqual(schema.variables[-1].unit, "kg/ha")
        self.assertNotIn("yield_kg_ha__normalized", outcome.values)

    def test_missing_required_value_is_rejected(self):
        schema = self.load_profile("millet-observations.v1.json")
        outcome = schema.validate_observation({"plot_id": "P-01", "harvest_date": "2026-12-01"})
        self.assertFalse(outcome.valid)
        self.assertIn("REQUIRED_VALUE_MISSING", {issue.code for issue in outcome.issues})

    def test_category_and_numeric_rules_are_enforced(self):
        schema = self.load_profile("millet-observations.v1.json")
        outcome = schema.validate_observation({
            "plot_id": "P-01",
            "treatment": "unknown_treatment",
            "harvest_date": "2026-12-01",
            "yield_kg_ha": -1,
        })
        self.assertFalse(outcome.valid)
        self.assertEqual(
            {issue.code for issue in outcome.issues},
            {"TYPE_INVALID", "VALUE_BELOW_MINIMUM"},
        )

    def test_socioeconomic_integer_and_timezone_rules_are_enforced(self):
        schema = self.load_profile("household-survey.v1.json")
        outcome = schema.validate_observation({
            "respondent_id": "R-008",
            "interviewed_at": "2026-12-31T10:30:00Z",
            "household_size": "4",
            "primary_livelihood": "trade",
        })
        self.assertTrue(outcome.valid)
        self.assertEqual(outcome.values["household_size"], 4)
        self.assertEqual(outcome.values["interviewed_at"].utcoffset().total_seconds(), 0)

        naive = schema.validate_observation({
            "respondent_id": "R-009",
            "interviewed_at": "2026-12-31T10:30:00",
            "household_size": "4",
        })
        self.assertFalse(naive.valid)
        self.assertIn("TYPE_INVALID", {issue.code for issue in naive.issues})

    def test_unknown_fields_are_rejected_by_default(self):
        schema = self.load_profile("household-survey.v1.json")
        outcome = schema.validate_observation({
            "respondent_id": "R-010",
            "interviewed_at": "2026-12-31T10:30:00Z",
            "household_size": 3,
            "unconfigured": "value",
        })
        self.assertFalse(outcome.valid)
        self.assertIn("UNKNOWN_FIELD", {issue.code for issue in outcome.issues})

    def test_allowed_extra_fields_are_preserved_separately(self):
        schema = ScientificDatasetSchema.from_dict({
            "schema_id": "lab_schema",
            "version": "1.0.0",
            "discipline_id": "laboratory",
            "title": "Lab observations",
            "allow_extra_fields": True,
            "variables": [{"key": "sample_code", "label": "Sample", "value_type": "string", "required": True}],
        })
        outcome = schema.validate_observation({"sample_code": "S-1", "legacy_note": "retain me"})
        self.assertTrue(outcome.valid)
        self.assertEqual(outcome.unmapped_fields, {"legacy_note": "retain me"})

    def test_optional_empty_value_is_absent(self):
        schema = self.load_profile("millet-observations.v1.json")
        outcome = schema.validate_observation({
            "plot_id": "P-02",
            "treatment": "control",
            "harvest_date": "2026-12-02",
            "yield_kg_ha": "",
        })
        self.assertTrue(outcome.valid)
        self.assertNotIn("yield_kg_ha", outcome.values)

    def test_schema_rejects_duplicate_variables_and_unknown_contracts(self):
        variable = VariableDefinition("sample_code", "Sample", "string")
        with self.assertRaisesRegex(ValueError, "unique"):
            ScientificDatasetSchema(
                "lab_schema", "1.0.0", "laboratory", "Lab data", (variable, variable)
            )
        invalid = json.loads((PROFILE_DIR / "millet-observations.v1.json").read_text(encoding="utf-8"))
        invalid["contract_version"] = "imt-scientific-dataset.v0"
        with self.assertRaisesRegex(ValueError, "unsupported contract_version"):
            ScientificDatasetSchema.from_dict(invalid)

    def test_invalid_variable_definition_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "minimum must not exceed maximum"):
            VariableDefinition("temperature", "Temperature", "number", minimum=10, maximum=0)
        with self.assertRaisesRegex(ValueError, "category variables must declare"):
            VariableDefinition("sample_type", "Sample type", "category")
        with self.assertRaisesRegex(ValueError, "method_id and method_version"):
            VariableDefinition("reading", "Reading", "number", method_id="lab-method")


if __name__ == "__main__":
    unittest.main()
