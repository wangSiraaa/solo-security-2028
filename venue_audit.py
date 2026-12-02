#!/usr/bin/env python3
"""Inspector for the local venue-energy ledger.

This tool traces *feasible* energy histories for registered simulation teaching
kits and evaluates room/meeting authorizations.  It uses only the local JSON
ledger: no microphone, hardware, network, or external service is involved.

Energy model (as recorded by the bench):

* each sampling segment costs ``energy.cost_per_sample_segment`` cells;
* the bench-certified capacitor ceiling is ``energy.capacity_cells``;
* capacitor charge persists across segments;
* a wall-plug interval is not, by itself, a no-sampling proof;
* exact readings and witnessed charge/discharge events are state anchors;
* between anchors, every sampling assignment that satisfies all anchors is
  retained.  A stop certificate is emitted only when every feasible history has
  the segment un-sampled.
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime
from pathlib import Path
from typing import Any, Iterable


def load_json(path: str | Path) -> dict[str, Any]:
    with Path(path).open("r", encoding="utf-8") as handle:
        data = json.load(handle)
    if not isinstance(data, dict):
        raise ValueError("ledger must be a JSON object")
    return data


def dump_json(value: Any, path: str | Path) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(
        json.dumps(value, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    temporary.replace(path)


def parse_dt(value: str) -> datetime:
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


def iso_dt(value: datetime) -> str:
    return value.isoformat()


def intervals_overlap(start_a: str | datetime, end_a: str | datetime,
                      start_b: str | datetime, end_b: str | datetime) -> bool:
    """Half-open interval overlap; back-to-back intervals do not overlap."""
    a0 = parse_dt(start_a) if isinstance(start_a, str) else start_a
    a1 = parse_dt(end_a) if isinstance(end_a, str) else end_a
    b0 = parse_dt(start_b) if isinstance(start_b, str) else start_b
    b1 = parse_dt(end_b) if isinstance(end_b, str) else end_b
    return a0 < b1 and b0 < a1


def as_list(value: Any) -> list[Any]:
    if value is None:
        return []
    if isinstance(value, list):
        return value
    return [value]


def record_applies_to_asset(record: dict[str, Any], asset_id: str,
                            unit: dict[str, Any] | None = None) -> bool:
    if record.get("asset_id") == asset_id:
        return True
    if asset_id in as_list(record.get("asset_ids")):
        return True
    kit_id = record.get("kit_id")
    if kit_id and unit and unit.get("kit_id") == kit_id:
        return True
    return False


def record_in_plan(record: dict[str, Any], plan_id: str) -> bool:
    if record.get("plan_id") == plan_id or record.get("plan_id") == "COMMON":
        return True
    return plan_id in as_list(record.get("plan_ids"))


def ledger_collection(ledger: dict[str, Any], name: str) -> list[dict[str, Any]]:
    value = ledger.get(name, [])
    if isinstance(value, dict):
        return list(value.values())
    return list(value or [])


def validate_ledger(ledger: dict[str, Any]) -> dict[str, Any]:
    """Check referential integrity and obvious booking conflicts."""
    errors: list[str] = []
    warnings: list[str] = []
    units = ledger.get("units", {})

    for inspection_id, inspection in ledger.get("inspections", {}).items():
        if inspection.get("inspection_id") != inspection_id:
            errors.append(f"inspection key {inspection_id!r} has mismatched id")
        asset_id = inspection.get("asset_id")
        if asset_id and asset_id not in units:
            errors.append(f"inspection {inspection_id} references unregistered asset {asset_id}")
        for referenced in as_list(inspection.get("observations", {}).get("asset_ids")):
            if referenced not in units:
                errors.append(
                    f"inspection {inspection_id} references unregistered asset {referenced}"
                )

    for event in ledger_collection(ledger, "energy_events"):
        event_id = event.get("event_id", "<missing>")
        if not event.get("at"):
            errors.append(f"energy event {event_id} missing at")
        inspection_id = event.get("inspection_id")
        if inspection_id and inspection_id not in ledger.get("inspections", {}):
            errors.append(f"energy event {event_id} references missing inspection {inspection_id}")
        subject_assets = as_list(event.get("asset_ids"))
        if event.get("asset_id"):
            subject_assets.append(event["asset_id"])
        for asset_id in subject_assets:
            if asset_id not in units:
                errors.append(f"energy event {event_id} references unregistered asset {asset_id}")

    rooms = ledger.get("rooms", {})
    office_to_room = {
        room.get("office_id"): room_id
        for room_id, room in rooms.items()
        if isinstance(room, dict) and room.get("office_id")
    }
    reservations = ledger_collection(ledger, "reservations")
    for reservation in reservations:
        rid = reservation.get("reservation_id", "<missing>")
        room_id = reservation.get("room_id")
        if room_id not in rooms:
            errors.append(f"reservation {rid} references unknown room {room_id}")
        office_id = reservation.get("office_id")
        if office_id and office_to_room.get(office_id) not in (None, room_id):
            errors.append(f"reservation {rid} office {office_id} does not match room {room_id}")
        if not reservation.get("start") or not reservation.get("end"):
            errors.append(f"reservation {rid} missing interval")

    confirmed_by_room: dict[str, list[dict[str, Any]]] = {}
    for reservation in reservations:
        if reservation.get("status") != "confirmed":
            continue
        confirmed_by_room.setdefault(reservation.get("room_id"), []).append(reservation)

    for room_id, rows in confirmed_by_room.items():
        for i, left in enumerate(rows):
            for right in rows[i + 1:]:
                if intervals_overlap(left["start"], left["end"], right["start"], right["end"]):
                    warnings.append(
                        f"room {room_id} has overlapping confirmed reservations "
                        f"{left.get('reservation_id')} and {right.get('reservation_id')}"
                    )

    for slot in ledger_collection(ledger, "meeting_slots"):
        sid = slot.get("slot_id", "<missing>")
        if slot.get("room_id") not in rooms:
            errors.append(f"meeting slot {sid} references unknown room {slot.get('room_id')}")
        for asset_id in as_list(slot.get("device_asset_ids")):
            if asset_id not in units:
                errors.append(f"meeting slot {sid} references unregistered device {asset_id}")
        reservation_id = slot.get("reservation_id")
        if reservation_id and reservation_id not in {
            r.get("reservation_id") for r in reservations
        }:
            errors.append(f"meeting slot {sid} references missing reservation {reservation_id}")

    return {"valid": not errors, "errors": errors, "warnings": warnings}


def trace_asset(ledger: dict[str, Any], asset_id: str, plan_id: str) -> dict[str, Any]:
    """Enumerate all energy histories consistent with one plan and asset."""
    units = ledger.get("units", {})
    if asset_id not in units:
        raise ValueError(f"asset not registered: {asset_id}")
    unit = units[asset_id]
    spec = unit.get("energy", {})
    capacity = int(spec.get("capacity_cells", 2))
    default_cost = int(spec.get("cost_per_sample_segment", 2))

    events = [
        event for event in ledger_collection(ledger, "energy_events")
        if record_in_plan(event, plan_id)
        and record_applies_to_asset(event, asset_id, unit)
    ]
    segments = [
        segment for segment in ledger_collection(ledger, "sampling_segments")
        if record_in_plan(segment, plan_id)
        and record_applies_to_asset(segment, asset_id, unit)
    ]
    power_intervals = [
        interval for interval in ledger_collection(ledger, "power_intervals")
        if record_in_plan(interval, plan_id)
        and record_applies_to_asset(interval, asset_id, unit)
    ]

    events.sort(key=lambda event: parse_dt(event["at"]))
    eligible_segments = [
        segment for segment in segments
        if segment.get("device_present", True) is not False
        and segment.get("eligible", True) is not False
    ]
    excluded_segments = [
        segment for segment in segments if segment not in eligible_segments
    ]

    feasible_histories: list[dict[str, Any]] = []
    incompatible = 0
    for mask in range(1 << len(eligible_segments)):
        assignment: dict[str, int] = {}
        timeline_items: list[tuple[datetime, int, str, dict[str, Any], int | None]] = []
        for index, segment in enumerate(eligible_segments):
            sampled = (mask >> index) & 1
            assignment[segment["segment_id"]] = sampled
            # Consumption is booked at the segment end; observations at the same
            # instant are evaluated after the segment's energy cost.
            timeline_items.append((
                parse_dt(segment["end"]), 0, "segment_end", segment, sampled
            ))
        for event in events:
            timeline_items.append((parse_dt(event["at"]), 1, "energy_event", event, None))
        timeline_items.sort(key=lambda item: (item[0], item[1]))

        state: int | None = None
        trajectory: list[dict[str, Any]] = []
        history_ok = True
        for at, order, kind, record, sampled in timeline_items:
            if kind == "segment_end":
                segment = record
                cost = int(segment.get("cost_cells", default_cost))
                if sampled:
                    if state is None or state < cost:
                        history_ok = False
                        break
                    state -= cost
                trajectory.append({
                    "at": iso_dt(at),
                    "type": "sampling_segment",
                    "segment_id": segment["segment_id"],
                    "meeting_id": segment.get("meeting_id"),
                    "sampled": bool(sampled),
                    "cost_cells": cost if sampled else 0,
                    "state_cells_after": state,
                })
            else:
                event = record
                event_kind = event.get("kind", "reading")
                after = event.get("soc_after", event.get("soc"))
                before = event.get("soc_before")
                if state is None:
                    if after is not None:
                        state = int(after)
                elif event_kind in {"witnessed_discharge", "charge_completed",
                                    "manual_discharge", "manual_charge"}:
                    if before is not None and state != int(before):
                        history_ok = False
                        break
                    if after is not None:
                        state = int(after)
                elif after is not None and state != int(after):
                    history_ok = False
                    break

                if state is not None and not (0 <= state <= capacity):
                    history_ok = False
                    break
                trajectory.append({
                    "at": iso_dt(at),
                    "type": event_kind,
                    "event_id": event.get("event_id"),
                    "inspection_id": event.get("inspection_id"),
                    "state_cells_after": state,
                    "power_connected": event.get("power_connected"),
                    "note": event.get("note"),
                })

        if history_ok:
            feasible_histories.append({
                "assignment": assignment,
                "final_state_cells": state,
                "trajectory": trajectory,
            })
        else:
            incompatible += 1

    if not feasible_histories:
        raise ValueError(
            f"no feasible energy history for {asset_id} in plan {plan_id}; ledger anchors conflict"
        )

    segment_findings: list[dict[str, Any]] = []
    for segment in segments:
        sid = segment["segment_id"]
        base = {
            "asset_id": asset_id,
            "plan_id": plan_id,
            "segment_id": sid,
            "meeting_id": segment.get("meeting_id"),
            "slot_id": segment.get("slot_id"),
            "start": segment["start"],
            "end": segment["end"],
            "room_id": segment.get("room_id"),
            "cost_cells": int(segment.get("cost_cells", default_cost)),
        }
        overlapping_power = [
            interval.get("power_interval_id")
            for interval in power_intervals
            if interval.get("connected", True) is not False
            and intervals_overlap(
                segment["start"], segment["end"],
                interval["start"], interval["end"],
            )
        ]
        if segment in excluded_segments:
            finding = {
                **base,
                "status": "no_device_at_meeting",
                "guaranteed_no_sampling": True,
                "certificate_id": f"STOP-{asset_id}-{plan_id}-{sid}",
                "basis": "effective room has no registered aid and no device-movement record",
                "power_intervals_overlapping": overlapping_power,
                "feasible_sampling_values": [0],
            }
        else:
            values = [history["assignment"][sid] for history in feasible_histories]
            if all(value == 0 for value in values):
                status = "forced_no_sampling"
                guaranteed = True
                basis = (
                    "every energy history consistent with bench capacity, anchors, "
                    "and the two-cell segment cost leaves this segment un-sampled"
                )
                certificate_id = f"STOP-{asset_id}-{plan_id}-{sid}"
            elif all(value == 1 for value in values):
                status = "forced_sampling"
                guaranteed = False
                basis = "every feasible energy history requires this segment to consume two cells"
                certificate_id = None
            else:
                status = "observation_gap_unknown"
                guaranteed = False
                basis = "at least one feasible history samples and at least one does not; the gap remains genuinely unknown"
                certificate_id = None
            finding = {
                **base,
                "status": status,
                "guaranteed_no_sampling": guaranteed,
                "certificate_id": certificate_id,
                "basis": basis,
                "power_intervals_overlapping": overlapping_power,
                "feasible_sampling_values": sorted(set(values)),
                "feasible_history_count": len(feasible_histories),
            }
        segment_findings.append(finding)

    return {
        "asset_id": asset_id,
        "plan_id": plan_id,
        "unit": unit,
        "energy_spec": spec,
        "capacity_cells": capacity,
        "segment_cost_cells": default_cost,
        "anchors": [
            {
                "event_id": event.get("event_id"),
                "at": event["at"],
                "kind": event.get("kind", "reading"),
                "inspection_id": event.get("inspection_id"),
                "soc_after": event.get("soc_after", event.get("soc")),
            }
            for event in events
        ],
        "power_intervals": power_intervals,
        "feasible_history_count": len(feasible_histories),
        "incompatible_assignment_count": incompatible,
        "feasible_histories": feasible_histories,
        "segment_findings": segment_findings,
        "certificates": [
            finding for finding in segment_findings if finding.get("certificate_id")
        ],
        "unknown_intervals": [
            finding for finding in segment_findings
            if finding["status"] == "observation_gap_unknown"
        ],
    }


def room_status(ledger: dict[str, Any], office_id: str, at: str) -> dict[str, Any]:
    rooms = ledger.get("rooms", {})
    room_id = next(
        (rid for rid, room in rooms.items() if isinstance(room, dict)
         and room.get("office_id") == office_id),
        None,
    )
    if room_id is None:
        raise ValueError(f"no room with office number {office_id}")
    at_dt = parse_dt(at)
    reservations = ledger_collection(ledger, "reservations")
    matching = [
        reservation for reservation in reservations
        if reservation.get("room_id") == room_id
        or reservation.get("office_id") == office_id
    ]
    active = []
    for reservation in matching:
        if reservation.get("status") != "confirmed":
            continue
        start = parse_dt(reservation["start"])
        end = parse_dt(reservation["end"])
        if start <= at_dt < end:
            active.append(reservation)
    upcoming = [
        reservation for reservation in matching
        if reservation.get("status") == "confirmed" and parse_dt(reservation["start"]) >= at_dt
    ]
    history = [
        reservation for reservation in matching
        if reservation.get("status") == "confirmed" and parse_dt(reservation["end"]) <= at_dt
    ]
    return {
        "office_id": office_id,
        "room_id": room_id,
        "room_name": rooms[room_id].get("name"),
        "at": iso_dt(at_dt),
        "occupied": bool(active),
        "active_reservation": active[0] if len(active) == 1 else active,
        "active_reservations": active,
        "upcoming_reservations": sorted(upcoming, key=lambda r: r["start"]),
        "completed_reservations": sorted(history, key=lambda r: r["end"]),
    }


def evaluate_meeting_slot(ledger: dict[str, Any], slot: dict[str, Any]) -> dict[str, Any]:
    rooms = ledger.get("rooms", {})
    units = ledger.get("units", {})
    reservations = ledger_collection(ledger, "reservations")
    room_id = slot.get("room_id")
    blocking: list[str] = []
    warnings: list[str] = []

    if slot.get("agenda_status", "confirmed") != "confirmed":
        blocking.append(f"agenda slot status is {slot.get('agenda_status')}")
    if room_id not in rooms:
        blocking.append(f"unknown room {room_id}")
    else:
        slot_start, slot_end = parse_dt(slot["start"]), parse_dt(slot["end"])
        slot_reservation = None
        if slot.get("reservation_id"):
            slot_reservation = next(
                (r for r in reservations if r.get("reservation_id") == slot["reservation_id"]),
                None,
            )
            if slot_reservation is None:
                blocking.append(f"missing reservation {slot['reservation_id']}")
            elif slot_reservation.get("status") != "confirmed":
                blocking.append(
                    f"reservation {slot['reservation_id']} status {slot_reservation.get('status')}"
                )
            elif slot_reservation.get("room_id") != room_id:
                blocking.append("reservation room does not match agenda slot room")
            elif not (parse_dt(slot_reservation["start"]) <= slot_start
                      and parse_dt(slot_reservation["end"]) >= slot_end):
                blocking.append("reservation interval does not cover agenda slot")

        conflicts = []
        for reservation in reservations:
            if reservation.get("status") != "confirmed" or reservation.get("room_id") != room_id:
                continue
            if reservation.get("reservation_id") == slot.get("reservation_id"):
                continue
            if intervals_overlap(slot["start"], slot["end"],
                                  reservation["start"], reservation["end"]):
                conflicts.append(reservation.get("reservation_id"))
        if conflicts:
            blocking.append(f"room double-booked by {', '.join(conflicts)}")

    recording = slot.get("recording", {}) or {}
    recording_required = bool(recording.get("required", False))
    consent_status = recording.get("consent_status", "not_required" if not recording_required else "missing")
    if recording_required and consent_status != "granted":
        blocking.append(f"recording consent is {consent_status!r}; recorded classroom slot is not authorized")
    if not recording_required and consent_status not in {"not_required", "granted", None}:
        warnings.append(f"non-recording slot has unusual consent status {consent_status!r}")

    for asset_id in as_list(slot.get("device_asset_ids")):
        unit = units.get(asset_id)
        if unit is None:
            blocking.append(f"device {asset_id} is not registered")
        elif slot.get("requires_devices") and room_id and unit.get("location_room_id") != room_id:
            movements = ledger_collection(ledger, "device_movements")
            moved = any(
                movement.get("asset_id") == asset_id
                and movement.get("to_room_id") == room_id
                and intervals_overlap(slot["start"], slot["end"],
                                      movement["start"], movement["end"])
                for movement in movements
            )
            if not moved:
                blocking.append(f"device {asset_id} is located in {unit.get('location_room_id')}, not {room_id}")

    authorized = not blocking
    return {
        "slot_id": slot.get("slot_id"),
        "meeting_id": slot.get("meeting_id"),
        "sequence": slot.get("sequence"),
        "title": slot.get("title"),
        "start": slot.get("start"),
        "end": slot.get("end"),
        "room_id": room_id,
        "speaker_id": slot.get("speaker_id"),
        "device_asset_ids": slot.get("device_asset_ids", []),
        "recording_required": recording_required,
        "recording_consent_status": consent_status,
        "reservation_id": slot.get("reservation_id"),
        "speak_authorized": authorized,
        "recording_authorized": (not recording_required) or consent_status == "granted",
        "blocking_reasons": blocking,
        "warnings": warnings,
    }


def meeting_slots_report(ledger: dict[str, Any], meeting_id: str) -> dict[str, Any]:
    slots = [
        slot for slot in ledger_collection(ledger, "meeting_slots")
        if slot.get("meeting_id") == meeting_id
    ]
    if not slots:
        raise ValueError(f"no agenda slots for meeting {meeting_id}")
    decisions = [evaluate_meeting_slot(ledger, slot) for slot in sorted(
        slots, key=lambda s: (s.get("sequence", 0), s["start"])
    )]
    meeting = ledger.get("meetings", {}).get(meeting_id) if isinstance(ledger.get("meetings"), dict) else None
    return {
        "meeting_id": meeting_id,
        "meeting": meeting,
        "authorized_slots": [
            {
                "slot_id": decision["slot_id"],
                "start": decision["start"],
                "end": decision["end"],
                "title": decision["title"],
                "room_id": decision["room_id"],
            }
            for decision in decisions if decision["speak_authorized"]
        ],
        "slots": decisions,
    }


def build_report(ledger: dict[str, Any]) -> dict[str, Any]:
    validation = validate_ledger(ledger)
    plans = [plan["plan_id"] for plan in ledger.get("plans", [])]
    referenced_assets: set[str] = set()
    for collection_name in ("energy_events", "sampling_segments"):
        for record in ledger_collection(ledger, collection_name):
            if record.get("asset_id"):
                referenced_assets.add(record["asset_id"])
            referenced_assets.update(as_list(record.get("asset_ids")))
    referenced_assets = {asset for asset in referenced_assets if asset in ledger.get("units", {})}

    traces = []
    for plan_id in plans:
        for asset_id in sorted(referenced_assets):
            traces.append(trace_asset(ledger, asset_id, plan_id))

    meeting_reports = {}
    meeting_ids = sorted({slot.get("meeting_id") for slot in ledger_collection(ledger, "meeting_slots")})
    for meeting_id in meeting_ids:
        meeting_reports[meeting_id] = meeting_slots_report(ledger, meeting_id)

    room_snapshots = []
    for snapshot in ledger.get("room_status_snapshots", []):
        room_snapshots.append(room_status(
            ledger, snapshot["office_id"], snapshot["at"]
        ))

    certificates = [
        certificate for trace in traces for certificate in trace["certificates"]
    ]
    unknown = [
        finding for trace in traces for finding in trace["unknown_intervals"]
    ]
    return {
        "schema": "venue-energy-audit-report/1",
        "generated_by": "venue_audit.py",
        "validation": validation,
        "plans": ledger.get("plans", []),
        "schedule_decisions": ledger.get("schedule_decisions", []),
        "requested_supplements": {
            "discharge_observation_id": "SIM-CK-HARD-DISCHARGE-01",
            "small_room_reservation_id": "RSV-QUIET-HARD-P1",
            "new_device_batch_id": "BATCH-NEW-20280316",
            "batch_meeting_id": "MTG-NEW-BATCH-20280316",
        },
        "traces": traces,
        "certificates": certificates,
        "unknown_intervals": unknown,
        "meeting_reports": meeting_reports,
        "room_status_snapshots": room_snapshots,
    }


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--ledger", type=Path, default=Path("venue_ledger.json"),
                        help="local JSON ledger (default: venue_ledger.json)")
    sub = parser.add_subparsers(dest="action", required=True)

    sub.add_parser("validate")

    trace_parser = sub.add_parser("trace", help="trace feasible energy histories")
    trace_parser.add_argument("--asset", required=True)
    trace_parser.add_argument("--plan", required=True)
    trace_parser.add_argument("--full-histories", action="store_true")

    sub.add_parser("certify", help="list all stop-collection certificates")

    room_parser = sub.add_parser("room-status")
    room_parser.add_argument("--office-id", required=True)
    room_parser.add_argument("--at", required=True, help="ISO-8601 timestamp")

    meeting_parser = sub.add_parser("meeting-slots")
    meeting_parser.add_argument("--meeting-id", required=True)

    report_parser = sub.add_parser("report")
    report_parser.add_argument("--out", type=Path, default=Path("scenario_report.json"))
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        ledger = load_json(args.ledger)
        if args.action == "validate":
            result = validate_ledger(ledger)
        elif args.action == "trace":
            result = trace_asset(ledger, args.asset, args.plan)
            if not args.full_histories:
                result["feasible_histories"] = [
                    {
                        "assignment": history["assignment"],
                        "final_state_cells": history["final_state_cells"],
                    }
                    for history in result["feasible_histories"]
                ]
        elif args.action == "certify":
            report = build_report(ledger)
            result = {"certificates": report["certificates"],
                      "unknown_intervals": report["unknown_intervals"]}
        elif args.action == "room-status":
            result = room_status(ledger, args.office_id, args.at)
        elif args.action == "meeting-slots":
            result = meeting_slots_report(ledger, args.meeting_id)
        elif args.action == "report":
            result = build_report(ledger)
            dump_json(result, args.out)
            print(json.dumps({"written": str(args.out),
                              "certificates": len(result["certificates"]),
                              "unknown_intervals": len(result["unknown_intervals"]),
                              "valid": result["validation"]["valid"]},
                             ensure_ascii=False, indent=2))
            return 0
        else:  # pragma: no cover
            raise ValueError(f"unknown action {args.action}")
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0 if (args.action != "validate" or result["valid"]) else 1
    except (OSError, ValueError, KeyError) as error:
        print(f"venue_audit: error: {error}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
