from __future__ import annotations

import unittest

from contracts.v1.b5_temperature import (
    CONTRACT_VERSION,
    Provenance,
    TemperatureValidationError,
    idempotency_fingerprint,
    validate_temperature_measurement,
)


class B5TemperatureTests(unittest.TestCase):
    def provenance(self, kind="synthetic"):
        return Provenance(
            kind=kind,
            reference="synthetic fixture for B5 unit test" if kind == "synthetic" else "external experiment record EXP-001",
            instrument={"status": "unavailable", "reference": "no physical instrument used"},
            certificate={"status": "unavailable", "reference": "not supplied in synthetic fixture"},
            uncertainty={"status": "unavailable", "reference": "not supplied in synthetic fixture"},
            conditions={"environment": "test-only"},
            method="controlled fixture",
        )

    def measurement(self, **changes):
        value = {
            "measurement_id": "measurement-b5-001",
            "source_id": "source-b5-synthetic",
            "value": 25.0,
            "unit": "degC",
            "observed_at": "2026-12-20T00:00:00+02:00",
            "received_at": "2026-12-19T22:00:01Z",
            "metadata": {"fixture": "synthetic", "no_lame_data": True},
        }
        value.update(changes)
        return value

    def test_normalizes_units_and_timestamps_to_utc(self):
        result = validate_temperature_measurement(self.measurement(), self.provenance())
        self.assertEqual(result["contract_version"], CONTRACT_VERSION)
        self.assertEqual(result["measurement"]["observed_at"], "2026-12-19T22:00:00Z")
        self.assertEqual(result["normalized"], {"value": 298.15, "unit": "K"})
        self.assertEqual(result["provenance"]["kind"], "synthetic")

    def test_rejects_bad_units_nonfinite_and_naive_utc(self):
        for change in ({"unit": "F"}, {"value": float("nan")}, {"observed_at": "2026-12-20T00:00:00"}):
            with self.subTest(change=change), self.assertRaises(TemperatureValidationError):
                validate_temperature_measurement(self.measurement(**change), self.provenance())

    def test_rejects_invalid_temporal_order_and_absolute_zero(self):
        with self.assertRaises(TemperatureValidationError):
            validate_temperature_measurement(self.measurement(received_at="2026-12-19T21:59:59Z"), self.provenance())
        with self.assertRaises(TemperatureValidationError):
            validate_temperature_measurement(self.measurement(value=-274.0), self.provenance())

    def test_synthetic_and_experimental_are_explicit(self):
        result = validate_temperature_measurement(self.measurement(), self.provenance("synthetic"))
        self.assertNotEqual(result["provenance"]["kind"], "experimental")
        experimental = validate_temperature_measurement(
            self.measurement(source_id="source-experimental-01"), self.provenance("experimental")
        )
        self.assertEqual(experimental["provenance"]["kind"], "experimental")
        with self.assertRaises(TemperatureValidationError):
            validate_temperature_measurement(self.measurement(), Provenance(
                kind="experimental", reference="synthetic fixture mislabeled", instrument=self.provenance().instrument,
                certificate=self.provenance().certificate, uncertainty=self.provenance().uncertainty,
                conditions={}, method="test"))

    def test_idempotency_fingerprint_is_stable_and_provenance_sensitive(self):
        first = validate_temperature_measurement(self.measurement(), self.provenance())
        second = validate_temperature_measurement(self.measurement(), self.provenance())
        self.assertEqual(idempotency_fingerprint(first), idempotency_fingerprint(second))
        changed = validate_temperature_measurement(self.measurement(), Provenance(
            kind="synthetic", reference="another synthetic fixture", instrument=self.provenance().instrument,
            certificate=self.provenance().certificate, uncertainty=self.provenance().uncertainty,
            conditions=self.provenance().conditions, method=self.provenance().method))
        self.assertNotEqual(idempotency_fingerprint(first), idempotency_fingerprint(changed))


if __name__ == "__main__":
    unittest.main()
