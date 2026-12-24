"""Standalone telemetry simulator for the Smart Streetlight & Pole Breakage demo.

Uses only the Python standard library so it runs anywhere with zero extra packages.
All events sent to POST /telemetry are labelled as simulated on the dashboard.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parents[1]


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _read_staff_key_from_dotenv() -> str | None:
    env_path = PROJECT_ROOT / ".env"
    if not env_path.is_file():
        return None
    for line in env_path.read_text(encoding="utf-8").splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        if stripped.startswith("STAFF_KEY="):
            value = stripped.split("=", 1)[1].strip().strip('"').strip("'")
            return value or None
    return None


def _resolve_staff_key(cli_key: str | None) -> str | None:
    if cli_key:
        return cli_key
    env_key = os.environ.get("STAFF_KEY")
    if env_key:
        return env_key
    return _read_staff_key_from_dotenv()


# Coordinates aligned with backend/db/seed.sql (Kannur sample poles).
# Scenarios are spaced > 50 m apart so `--scenario all` avoids accidental merges.
SCENARIOS: dict[str, list[dict[str, Any]]] = {
    "normal": [
        {
            "event_type": "normal",
            "pole_id": "POLE-KNR-01",
            "feeder_id": "FDR-KNR-01",
            "latitude": 11.87450,
            "longitude": 75.37040,
            "voltage": 230.4,
            "tilt_degrees": 0.5,
            "description": "Normal heartbeat from POLE-KNR-01",
        },
        {
            "event_type": "normal",
            "pole_id": "POLE-KNR-02",
            "feeder_id": "FDR-KNR-01",
            "latitude": 11.87468,
            "longitude": 75.37050,
            "voltage": 229.8,
            "tilt_degrees": 0.4,
            "description": "Normal heartbeat from POLE-KNR-02",
        },
    ],
    "leaning": [
        {
            "event_type": "tilt",
            "pole_id": "SIM-POLE-SOUTH",
            "latitude": 11.87320,
            "longitude": 75.37040,
            "voltage": 228.5,
            "tilt_degrees": 24.5,
            "description": "Simulated tilt alarm: pole leaning after heavy wind",
        },
    ],
    "tree_fall": [
        {
            "event_type": "tree_on_line",
            "pole_id": "POLE-KNR-08",
            "feeder_id": "FDR-KNR-02",
            "latitude": 11.87560,
            "longitude": 75.37250,
            "voltage": 0.0,
            "tilt_degrees": 38.0,
            "description": "Simulated tree fall on overhead line near POLE-KNR-08",
        },
    ],
    "duplicate_storm": [
        {
            "event_type": "lamp_out",
            "pole_id": "POLE-KNR-06",
            "feeder_id": "FDR-KNR-02",
            "latitude": 11.87510,
            "longitude": 75.37180,
            "voltage": 0.0,
            "description": "Simulated storm report 1: lamp dropped out at POLE-KNR-06",
        },
        {
            "event_type": "fallen_pole",
            "pole_id": "POLE-KNR-06",
            "feeder_id": "FDR-KNR-02",
            "latitude": 11.87522,
            "longitude": 75.37190,
            "voltage": 0.0,
            "tilt_degrees": 85.0,
            "description": "Simulated storm report 2: pole snapped ~17 m away (escalates P3 -> P1)",
        },
    ],
    "feeder_outage": [
        {
            "event_type": "lamp_out",
            "pole_id": "POLE-KNR-03",
            "feeder_id": "FDR-KNR-01",
            "latitude": 11.87435,
            "longitude": 75.37060,
            "voltage": 0.0,
            "description": "Simulated lamp outage #1 on FDR-KNR-01 (POLE-KNR-03)",
        },
        {
            "event_type": "lamp_out",
            "pole_id": "POLE-KNR-04",
            "feeder_id": "FDR-KNR-01",
            "latitude": 11.87475,
            "longitude": 75.37020,
            "voltage": 0.0,
            "description": "Simulated lamp outage #2 on FDR-KNR-01 (POLE-KNR-04)",
        },
        {
            "event_type": "lamp_out",
            "pole_id": "POLE-KNR-05",
            "feeder_id": "FDR-KNR-01",
            "latitude": 11.87520,
            "longitude": 75.37065,
            "voltage": 0.0,
            "description": "Simulated lamp outage #3 on FDR-KNR-01 (POLE-KNR-05) — triggers P2 cluster",
        },
    ],
}


def _send_json(
    *,
    method: str,
    url: str,
    staff_key: str,
    payload: dict[str, Any] | None = None,
) -> tuple[int, Any]:
    data = json.dumps(payload).encode("utf-8") if payload is not None else None
    headers = {"X-Staff-Key": staff_key}
    if data is not None:
        headers["Content-Type"] = "application/json"
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            return resp.status, json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", errors="replace")
        try:
            parsed = json.loads(body)
        except ValueError:
            parsed = {"detail": body}
        return exc.code, parsed


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Send simulated pole & streetlight telemetry to the FastAPI backend.",
    )
    parser.add_argument(
        "--scenario",
        choices=[*SCENARIOS.keys(), "all"],
        default="all",
        help="Demo scenario to run (default: all).",
    )
    parser.add_argument(
        "--api-url",
        default=os.environ.get("VITE_API_URL") or "http://127.0.0.1:8000",
        help="Backend base URL (default: http://127.0.0.1:8000).",
    )
    parser.add_argument(
        "--staff-key",
        default=None,
        help="X-Staff-Key value (falls back to $env:STAFF_KEY or root .env).",
    )
    parser.add_argument(
        "--delay",
        type=float,
        default=0.5,
        help="Delay in seconds between simulated events (default: 0.5).",
    )
    args = parser.parse_args(argv)

    staff_key = _resolve_staff_key(args.staff_key)
    if not staff_key:
        print(
            "ERROR: Missing staff key. Pass --staff-key, set $env:STAFF_KEY, "
            "or add STAFF_KEY to the project root .env file.",
            file=sys.stderr,
        )
        return 1

    base_url = args.api_url.rstrip("/")
    names = list(SCENARIOS.keys()) if args.scenario == "all" else [args.scenario]

    print(f"Target API: {base_url}")
    print(f"Running scenarios: {', '.join(names)}\n")

    for name in names:
        print(f"--- Scenario: {name} ---")
        for event in SCENARIOS[name]:
            body = {**event, "timestamp": _now_iso()}
            try:
                status_code, result = _send_json(
                    method="POST",
                    url=f"{base_url}/telemetry",
                    staff_key=staff_key,
                    payload=body,
                )
            except urllib.error.URLError as exc:
                print(f"ERROR: Could not reach {base_url}: {exc.reason}", file=sys.stderr)
                return 1

            if status_code >= 400:
                print(f"  [HTTP {status_code}] FAILED: {result}", file=sys.stderr)
                return 1

            if not result.get("ticket_created"):
                print(f"  [HTTP {status_code}] {event['event_type']} ({event.get('pole_id')}) -> no ticket (healthy)")
            else:
                merged_note = (
                    f"MERGED (report_count={result.get('report_count')})"
                    if result.get("is_duplicate")
                    else "NEW TICKET"
                )
                print(
                    f"  [HTTP {status_code}] {event['event_type']} ({event.get('pole_id')}) -> "
                    f"{merged_note} id={result.get('ticket_id')} "
                    f"hazard={result.get('hazard_type')} "
                    f"priority={result.get('priority')} "
                    f"feeder={result.get('feeder_id')}"
                )
            if args.delay > 0:
                time.sleep(args.delay)

    if args.scenario in ("feeder_outage", "all"):
        print("\n--- Checking active outage clusters (GET /clusters) ---")
        status_code, clusters = _send_json(
            method="GET",
            url=f"{base_url}/clusters",
            staff_key=staff_key,
        )
        if status_code == 200 and isinstance(clusters, list):
            if not clusters:
                print("  No active outage clusters.")
            for cluster in clusters:
                print(
                    f"  ALERT [{cluster.get('priority')}] {cluster.get('feeder_name')} "
                    f"({cluster.get('feeder_id')}): {cluster.get('ticket_count')} active lamp_out tickets"
                )
        else:
            print(f"  Could not fetch clusters: HTTP {status_code} {clusters}")

    print("\nSimulation complete.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
