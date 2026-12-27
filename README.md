# Weather-Aware Truck Routing

**Spotter Full Stack Developer assessment — by Shreya Singh**

A React + Django web app that helps a truck driver choose the safest route based on
**weather, load weight and travel time**.

## What it does
- Enter **origin, destination, departure date/time and load weight (lb)**
- Generates **3 route options** (OSRM routing API with alternatives)
- Samples weather every **10 / 25 / 50 miles** (your choice), using each checkpoint's
  **estimated arrival time** (Open-Meteo hourly forecast)
- Classifies risk with the brief's exact thresholds and load rules (below)
- Recommends the best route: fewest **No-Travel** miles → fewest **Severe** miles →
  fewest **High** miles → lowest average risk → shortest travel time
- Shows all routes, checkpoints, risk levels, ETAs and summaries on a **Leaflet map**
- **Weather heatmap** along the selected corridor with a **0–48 hour forecast slider**
  (slider = "what if I depart N hours later?": checkpoint weather/risk/heatmap update
  to ETA + N hours, no extra API calls — the backend returns a 49-point hourly risk
  series per checkpoint)

## Risk rules (from the brief)
| Condition | Low | Moderate | High | Severe | No Travel |
|---|---|---|---|---|---|
| Wind | <25 mph | 25–34 | 35–44 | 45–54 | ≥55 mph |
| Rain | <0.10 in/hr | 0.10–0.25 | 0.25–0.50 | 0.50–1.00 | >1.00 |
| Snow | <0.5 in/hr | 0.5–1.0 | 1.0–2.0 | 2.0–3.0 | >3.0 |

Load rules: ≥55 mph → No Travel (any load); 45–54 mph + >30,000 lb → No Travel;
35–44 mph + >40,000 lb → Severe. Implemented in `backend/api/risk.py`, unit-tested.

## Architecture
```
frontend/  React 18 + Vite + Leaflet (+ leaflet.heat)
  src/App.jsx        form, map, heatmap, slider, route cards, checkpoint table
backend/   Django 4.2 + Django REST Framework (no DB models needed)
  api/risk.py        risk classification + route recommendation (pure, tested)
  api/services.py    Nominatim geocoding, OSRM routing, checkpoint sampling,
                     Open-Meteo weather, ETA + hourly risk series
  api/views.py       POST /api/routes/ , GET /api/health/
  api/tests/         unit tests for risk bands, load rules, recommendation, sampling
```

### APIs used (all free, no API key)
- **OSRM** `router.project-osrm.org` — driving routes + alternatives, GeoJSON geometry
- **Nominatim** (OpenStreetMap) — place name → coordinates (or type `lat,lon` directly)
- **Open-Meteo** — hourly wind (mph), precipitation (inch), snowfall (cm → converted
  to in/hr), all checkpoints fetched in **one batched call** per route

### API
`POST /api/routes/`
```json
{ "origin": "Chicago, IL", "destination": "St. Louis, MO",
  "departure": "2026-12-28T08:00:00Z", "load_lb": 35000, "sample_miles": 25 }
```
Returns origin/destination, up to 3 routes (geometry, distance, duration, ETA,
checkpoints with weather + risk + 49h hourly risk series, severe/high/no-travel
miles, average risk, worst risk), and `recommended_route_id`.

## Run locally
Backend (terminal 1):
```bash
cd backend
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
python manage.py runserver          # http://127.0.0.1:8000
python manage.py test api           # unit tests
```
Frontend (terminal 2):
```bash
cd frontend
npm install
npm run dev                         # http://localhost:5173 (proxies /api to Django)
npm run build                       # production build
```

## Assumptions & limitations
- OSRM's public server returns up to 3 routes (some origin/destination pairs only have 2 sensible alternatives, e.g. Chicago→St. Louis returned 2 in testing) and uses car profiles (no truck
  restrictions/height/weight routing); a production version would use a truck-aware
  provider (e.g. OpenRouteService HGV profile, HERE, Trimble).
- Checkpoint ETA assumes constant average speed along the route.
- Weather is the nearest forecast hour to the checkpoint ETA; precipitation is
  total precipitation (rain + melted snow), snowfall converted from cm/hr.
- Segment miles for Severe/High totals are attributed to the segment's starting
  checkpoint.
- Recommendation adds "fewest No-Travel miles" ahead of the brief's ordering as a
  safety extension; the brief's order is then followed exactly.
- No persistence/accounts — stateless API, SQLite only to satisfy Django defaults.

## Deployment (next steps)
- Frontend: Vercel/Netlify (`npm run build`, set `VITE_API_BASE` to the backend URL)
- Backend: Render/Railway (`gunicorn config.wsgi`, set `DJANGO_DEBUG=0`,
  `DJANGO_SECRET_KEY`, `DJANGO_ALLOWED_HOSTS`)
