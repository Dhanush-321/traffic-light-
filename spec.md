# Technical Specification

## Stack
React (Vite), React-Leaflet, FastAPI, Pydantic, Supabase (PostgreSQL, PostGIS, Storage), Gemini API.

## Folders
```
frontend/
backend/app/{main.py, reports/, triage/, clustering/, tickets/, db/}
simulator/
```

## Data model
- **feeders**: id, name, section
- **poles**: id, feeder_id, location `geography(Point,4326)`
- **tickets**: id, feeder_id (nullable), hazard_type, priority, status, location, created_at, updated_at
- **reports**: id, ticket_id, image_url, description, location, ai_result (json), source (`citizen` | `simulator`), created_at
  - Note: Because the `reports` Storage bucket is private, `image_url` stores the object path inside the bucket (e.g. `reports/2026/12/<uuid>.jpg`), not a public URL. Short-lived signed URLs will be generated when serving images to staff.
- **clusters**: id, feeder_id, created_at, active
- **cluster_tickets**: cluster_id, ticket_id

## Values
- hazard_type: `fallen_pole`, `snapped_wire`, `tree_on_line`, `leaning_pole`, `lamp_out`, `unknown`
- status: `needs_review`, `reported`, `verified`, `assigned`, `restored`, `rejected`

## API
| Method | Path | Purpose |
|---|---|---|
| GET | /health | Service check |
| POST | /reports | Multipart: image, latitude, longitude, description |
| GET | /tickets | List, filter by status and priority |
| PATCH | /tickets/{id} | Change status or priority (staff) |
| GET | /clusters | Active outage alerts |
| POST | /telemetry | Simulator events (staff) |

Staff endpoints require an `X-Staff-Key` header. GET endpoints for tickets and clusters also require it.

## Processing a report
1. Validate the input. Accept JPEG or PNG up to 5 MB.
2. Store the image and save the report.
3. Call Gemini for JSON: `{is_valid, hazard_type, confidence}`.
4. Set priority in backend code from hazard_type (see prd.md).
5. If the call fails, confidence is below 0.6 or the photo looks invalid, set `needs_review`. Staff decide; nothing is deleted.
6. Assign the feeder of the nearest pole within 50 m, else leave it empty.
7. Merge with an active ticket (status not in restored/rejected) within 50 m and 24 hours; attach the new report and escalate priority if the new report is higher severity (P1 > P2 > P3 > null; never downgrade).
8. If 3 or more open `lamp_out` tickets on one feeder were created within 30 minutes, create a P2 cluster.

The distances, times and thresholds are demo values. Keep them in one config file.

## Environment variables
`SUPABASE_URL`, `SUPABASE_SERVICE_KEY`, `DATABASE_URL`, `GEMINI_API_KEY`, `GEMINI_MODEL=gemini-3.8-flash`, `STAFF_KEY`, `MOCK_AI=false`, `VITE_API_URL`

- `DATABASE_URL` should use the Supabase Session pooler connection string.
- `SUPABASE_SERVICE_KEY` (`sb_secret_...`) is sent in the `apikey` header for Supabase Storage REST requests (not as a JWT Bearer token).
