# PRD: AI-Assisted Smart Streetlight & Electric Pole Breakage Alert System

## Problem
Streetlight and pole faults go unnoticed or get buried in unstructured complaints, especially during the monsoon.

## Goal
A software-only demo where citizens report faults with a photo and location, AI triages them, and KSEB section staff track them on a map.

Platform: responsive web app only (mobile and desktop browsers). No native Android or iOS app.

## Users
- **Citizen:** reports a fault from a phone browser, without logging in.
- **KSEB section staff:** reviews, prioritises and updates tickets.

## Features (in scope)
1. Report form: photo, GPS (with map pin fallback), optional description.
2. AI triage: hazard type, validity, priority.
3. Duplicate merging and feeder outage clustering.
4. Dashboard: colour-coded map, ticket list, status updates, priority override.
5. Simulator: normal telemetry, tree fall, feeder outage.

## Priorities
| Priority | Meaning | Colour |
|---|---|---|
| P1 | Broken or fallen pole, snapped wire, tree on line | Red |
| P2 | Leaning pole or clustered feeder outage | Orange |
| P3 | Isolated streetlight failure | Yellow |

## Success criteria
- A report appears on the dashboard within about 15 seconds when services are awake.
- A repeat report of the same fault does not create a second ticket.
- 3 lamp faults on one feeder raise an outage alert.
- No report is lost if the AI call fails.

## Out of scope for the demo (future work)
IoT hardware, staff accounts, weather integration, automated escalation timers, SMS or push alerts.

## Safety
Decision support only. It does not replace protection relays, isolation procedures or on-site inspection. The report form must tell citizens to stay away from fallen lines and call KSEB.
