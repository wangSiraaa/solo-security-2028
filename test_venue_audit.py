#!/usr/bin/env python3
"""Tests for the local energy-history and venue authorization inspector."""

import json
import unittest
from pathlib import Path

import venue_audit as va

ROOT = Path(__file__).resolve().parent
LEDGER_PATH = ROOT / "venue_ledger.json"


def ambiguity_ledger() -> dict:
    """Two segments share only two cells and end at zero.

    Either segment may have sampled, but both cannot have sampled.  This is the
    exact observation-gap case the inspector must not flatten into a claim.
    """
    return {
        "units": {
            "SIM-AMB-1": {
                "asset_id": "SIM-AMB-1",
                "energy": {"capacity_cells": 2, "cost_per_sample_segment": 2},
            }
        },
        "inspections": {
            "CK-AMB-START": {"inspection_id": "CK-AMB-START", "asset_id": "SIM-AMB-1"},
            "CK-AMB-END": {"inspection_id": "CK-AMB-END", "asset_id": "SIM-AMB-1"},
        },
        "energy_events": [
            {
                "event_id": "EE-AMB-START",
                "plan_id": "AMBIGUITY",
                "asset_id": "SIM-AMB-1",
                "at": "2028-01-01T08:00:00+08:00",
                "kind": "reading",
                "soc_after": 2,
                "inspection_id": "CK-AMB-START",
            },
            {
                "event_id": "EE-AMB-END",
                "plan_id": "AMBIGUITY",
                "asset_id": "SIM-AMB-1",
                "at": "2028-01-01T10:00:00+08:00",
                "kind": "reading",
                "soc_after": 0,
                "inspection_id": "CK-AMB-END",
            },
        ],
        "sampling_segments": [
            {
                "segment_id": "SEG-AMB-1",
                "plan_id": "AMBIGUITY",
                "asset_id": "SIM-AMB-1",
                "start": "2028-01-01T08:00:00+08:00",
                "end": "2028-01-01T09:00:00+08:00",
                "cost_cells": 2,
            },
            {
                "segment_id": "SEG-AMB-2",
                "plan_id": "AMBIGUITY",
                "asset_id": "SIM-AMB-1",
                "start": "2028-01-01T09:00:00+08:00",
                "end": "2028-01-01T10:00:00+08:00",
                "cost_cells": 2,
            },
        ],
    }


class EnergyTraceTests(unittest.TestCase):
    def test_ambiguous_gap_retains_both_possibilities_but_forbids_both(self):
        result = va.trace_asset(ambiguity_ledger(), "SIM-AMB-1", "AMBIGUITY")
        self.assertEqual(result["feasible_history_count"], 2)
        assignments = {tuple(h["assignment"][s] for s in ("SEG-AMB-1", "SEG-AMB-2"))
                       for h in result["feasible_histories"]}
        self.assertEqual(assignments, {(1, 0), (0, 1)})
        findings = {f["segment_id"]: f for f in result["segment_findings"]}
        self.assertEqual(findings["SEG-AMB-1"]["status"], "observation_gap_unknown")
        self.assertEqual(findings["SEG-AMB-2"]["status"], "observation_gap_unknown")
        self.assertEqual(findings["SEG-AMB-1"]["certificate_id"], None)

    def test_canonical_ledger_certifies_required_intervals(self):
        ledger = va.load_json(LEDGER_PATH)
        base = va.trace_asset(ledger, "SIM-A12", "BASE")
        closed = next(f for f in base["segment_findings"] if f["segment_id"] == "SEG-BASE-CLOSED")
        self.assertTrue(closed["guaranteed_no_sampling"])
        self.assertEqual(closed["feasible_sampling_values"], [0])
        self.assertEqual(closed["certificate_id"], "STOP-SIM-A12-BASE-SEG-BASE-CLOSED")

        discharge = va.trace_asset(ledger, "SIM-A12", "HARD-DISCHARGE")
        by_segment = {f["segment_id"]: f for f in discharge["segment_findings"]}
        self.assertTrue(by_segment["SEG-HA-P1"]["guaranteed_no_sampling"])
        self.assertTrue(by_segment["SEG-HA-P2"]["guaranteed_no_sampling"])
        self.assertEqual(by_segment["SEG-HA-PUB"]["status"], "forced_sampling")
        self.assertEqual(discharge["feasible_history_count"], 1)

        quiet = va.trace_asset(ledger, "SIM-A12", "HARD-QUIET-ROOM")
        by_segment = {f["segment_id"]: f for f in quiet["segment_findings"]}
        self.assertEqual(by_segment["SEG-HB-P1"]["status"], "no_device_at_meeting")
        self.assertTrue(by_segment["SEG-HB-P1"]["guaranteed_no_sampling"])
        self.assertTrue(by_segment["SEG-HB-P2"]["guaranteed_no_sampling"])
        self.assertEqual(by_segment["SEG-HB-PUB"]["status"], "forced_sampling")


class RoomAndMeetingTests(unittest.TestCase):
    def test_office_query_tracks_occupancy_without_rewriting_history(self):
        ledger = va.load_json(LEDGER_PATH)
        busy = va.room_status(ledger, "OFFICE-BIRCH-QUIET-01", "2028-03-15T09:15:00+08:00")
        self.assertTrue(busy["occupied"])
        self.assertEqual(busy["active_reservations"][0]["reservation_id"], "RSV-QUIET-HARD-P1")

        free = va.room_status(ledger, "OFFICE-BIRCH-QUIET-01", "2028-03-15T11:00:00+08:00")
        self.assertFalse(free["occupied"])
        self.assertEqual(free["completed_reservations"][-1]["reservation_id"], "RSV-QUIET-HARD-P1")

    def test_batch_meeting_returns_only_actually_authorized_slots(self):
        ledger = va.load_json(LEDGER_PATH)
        report = va.meeting_slots_report(ledger, "MTG-NEW-BATCH-20280316")
        authorized = [slot["slot_id"] for slot in report["authorized_slots"]]
        self.assertEqual(authorized, ["BATCH-S1", "BATCH-S2", "BATCH-S5"])
        decisions = {d["slot_id"]: d for d in report["slots"]}
        self.assertFalse(decisions["BATCH-S3"]["speak_authorized"])
        self.assertIn("consent", " ".join(decisions["BATCH-S3"]["blocking_reasons"]))
        self.assertFalse(decisions["BATCH-S4"]["speak_authorized"])
        self.assertIn("RSV-QUIET-BATCH-S4-OTHER", decisions["BATCH-S4"]["blocking_reasons"][0])

    def test_validation_reports_intentional_batch_double_booking(self):
        ledger = va.load_json(LEDGER_PATH)
        result = va.validate_ledger(ledger)
        self.assertTrue(result["valid"])
        self.assertTrue(any("RSV-QUIET-BATCH-S4" in warning for warning in result["warnings"]))


class SupplementRecordTests(unittest.TestCase):
    def test_requested_supplements_are_present_and_minimal(self):
        ledger = va.load_json(LEDGER_PATH)
        observation = json.loads((ROOT / "records" / "requested-discharge-observation.json").read_text(encoding="utf-8"))
        reservation = json.loads((ROOT / "records" / "requested-quiet-room-reservation.json").read_text(encoding="utf-8"))

        self.assertEqual(ledger["inspections"][observation["inspection_id"]], observation)
        self.assertEqual(observation["result"], "discharge_completed")
        self.assertTrue(observation["observations"]["completed"])
        self.assertEqual(observation["observations"]["from_cells"], 2)
        self.assertEqual(observation["observations"]["to_cells"], 0)

        ledger_reservation = next(
            row for row in ledger["reservations"]
            if row["reservation_id"] == reservation["reservation_id"]
        )
        self.assertEqual(ledger_reservation, reservation)
        self.assertEqual(reservation["room_id"], "ROOM-QUIET")
        self.assertEqual(reservation["change"]["changed_fields"],
                         ["room_id", "small_room_ownership"])
        self.assertEqual(reservation["meeting_id"], "MTG-HARD-PRIVATE-1")
        self.assertEqual(reservation["start"], "2028-03-15T09:00:00+08:00")
        self.assertEqual(reservation["end"], "2028-03-15T09:30:00+08:00")


if __name__ == "__main__":
    unittest.main(verbosity=2)
