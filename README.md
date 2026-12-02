# Device enrollment ledger

The support depot registers sample assets and records inspection notes from its
fixture stations. Asset identifiers and inspection identifiers are independent.
Station notes record what a fixture reported. A note does not authorize a device
for service. The command works with a local JSON ledger and performs no hardware
or network calls.

Run with Python 3.

```sh
python3 ledger.py --ledger demo.json register examples/scan-unit.json
python3 ledger.py --ledger demo.json inspect examples/check-a12.json
python3 ledger.py --ledger demo.json show SIM-A12
```

An exact retry of registration or inspection can be read back under the original
identifier. Submitting different content with the same identifier is rejected.
Additional stations can provide their own synthetic JSON observations. The
project has no external dependencies.

## Venue energy and room audit

The scenario ledger for the Birch classroom is `venue_ledger.json`. It extends
the simple unit/inspection ledger with bench-certified energy specs, power
intervals, witnessed charge/discharge events, candidate sampling segments,
rooms, consent records, reservations, and meeting slots.

The inspector (`venue_audit.py`, Python standard library only) enumerates every
energy history consistent with the recorded anchors. A stop-collection
certificate is emitted only when all feasible histories leave a segment
un-sampled; unresolved gaps remain `observation_gap_unknown`.

```sh
python3 venue_audit.py --ledger venue_ledger.json validate
python3 venue_audit.py --ledger venue_ledger.json trace --asset SIM-A12 --plan BASE
python3 venue_audit.py --ledger venue_ledger.json certify
python3 venue_audit.py --ledger venue_ledger.json room-status \
  --office-id OFFICE-BIRCH-QUIET-01 --at 2028-03-15T11:00:00+08:00
python3 venue_audit.py --ledger venue_ledger.json meeting-slots \
  --meeting-id MTG-NEW-BATCH-20280316
python3 venue_audit.py --ledger venue_ledger.json report --out scenario_report.json
python3 -m unittest -v test_venue_audit.py
```

The generated `scenario_report.json` contains the feasible histories,
certificate IDs, room occupancy snapshots, and the authorized batch-meeting
slots. `ANSWER.md` gives the Chinese business conclusion and exact intervals.
No microphone, device driver, network call, or external hardware is used.
