"""External APIs (all free, no key): Nominatim geocoding, OSRM routing, Open-Meteo weather."""
import math
from datetime import datetime, timedelta, timezone

import requests

from .risk import SCORE, classify

HEADERS = {"User-Agent": "spotter-truck-routing/1.0 (assessment)"}
MILE_M = 1609.344

class UpstreamError(Exception):
    pass

def geocode(place):
    """Accept 'lat,lon' or a place name -> (lat, lon, label)."""
    place = str(place).strip()
    try:
        lat, lon = [float(x) for x in place.split(",")]
        return lat, lon, place
    except ValueError:
        pass
    r = requests.get("https://nominatim.openstreetmap.org/search",
                     params={"q": place, "format": "json", "limit": 1},
                     headers=HEADERS, timeout=15)
    if not r.ok or not r.json():
        raise UpstreamError(f"Could not geocode '{place}'")
    hit = r.json()[0]
    return float(hit["lat"]), float(hit["lon"]), hit.get("display_name", place)

def fetch_routes(origin, destination):
    """OSRM driving routes with alternatives -> up to 3 routes."""
    coords = f"{origin[1]},{origin[0]};{destination[1]},{destination[0]}"
    r = requests.get(f"https://router.project-osrm.org/route/v1/driving/{coords}",
                     params={"overview": "full", "geometries": "geojson", "alternatives": 3},
                     headers=HEADERS, timeout=30)
    data = r.json() if r.ok else {}
    if data.get("code") != "Ok" or not data.get("routes"):
        raise UpstreamError("Routing API returned no routes for these places")
    return data["routes"][:3]

def _haversine_m(a, b):
    lat1, lon1, lat2, lon2 = map(math.radians, [a[0], a[1], b[0], b[1]])
    h = math.sin((lat2-lat1)/2)**2 + math.cos(lat1)*math.cos(lat2)*math.sin((lon2-lon1)/2)**2
    return 6371000 * 2 * math.asin(math.sqrt(h))

def sample_checkpoints(geometry_lonlat, total_m, sample_miles):
    """Points every `sample_miles` along the polyline, plus start/end.
    Returns [{lat, lon, mile}] with mile = distance from origin."""
    pts = [(lat, lon) for lon, lat in geometry_lonlat]
    step_m = sample_miles * MILE_M
    checkpoints, travelled, next_at = [], 0.0, 0.0
    for i in range(len(pts) - 1):
        seg = _haversine_m(pts[i], pts[i+1])
        while next_at <= travelled + seg and next_at <= total_m:
            frac = 0 if seg == 0 else (next_at - travelled) / seg
            checkpoints.append({
                "lat": pts[i][0] + frac * (pts[i+1][0] - pts[i][0]),
                "lon": pts[i][1] + frac * (pts[i+1][1] - pts[i][1]),
                "mile": round(next_at / MILE_M, 1)})
            next_at += step_m
        travelled += seg
    end_mile = round(total_m / MILE_M, 1)
    if not checkpoints or checkpoints[-1]["mile"] < end_mile:
        checkpoints.append({"lat": pts[-1][0], "lon": pts[-1][1], "mile": end_mile})
    return checkpoints

def fetch_weather(checkpoints):
    """Hourly forecast (49h) for all checkpoints in one Open-Meteo call.
    Returns list aligned with checkpoints: [{time, wind_mph, rain_in_hr, snow_in_hr}]."""
    r = requests.get("https://api.open-meteo.com/v1/forecast", params={
        "latitude": ",".join(str(round(c["lat"], 4)) for c in checkpoints),
        "longitude": ",".join(str(round(c["lon"], 4)) for c in checkpoints),
        "hourly": "wind_speed_10m,precipitation,snowfall",
        "wind_speed_unit": "mph", "precipitation_unit": "inch",
        "forecast_days": 4, "timezone": "UTC"}, headers=HEADERS, timeout=30)
    if not r.ok:
        raise UpstreamError("Weather API request failed")
    data = r.json()
    locations = data if isinstance(data, list) else [data]
    out = []
    for loc in locations:
        h = loc["hourly"]
        out.append([{"time": t, "wind_mph": w or 0, "rain_in_hr": p or 0,
                     # Open-Meteo snowfall is cm/hour -> inches/hour
                     "snow_in_hr": round((s or 0) / 2.54, 3)}
                    for t, w, p, s in zip(h["time"], h["wind_speed_10m"],
                                          h["precipitation"], h["snowfall"])])
    return out

def weather_at(hourly, when):
    """Nearest forecast hour to `when` (aware UTC datetime)."""
    best, best_gap = None, None
    for entry in hourly:
        t = datetime.fromisoformat(entry["time"]).replace(tzinfo=timezone.utc)
        gap = abs((t - when).total_seconds())
        if best_gap is None or gap < best_gap:
            best, best_gap = entry, gap
    return best

def build_route(index, osrm_route, departure, load_lb, sample_miles):
    geometry = osrm_route["geometry"]["coordinates"]  # [lon, lat]
    distance_m, duration_s = osrm_route["distance"], osrm_route["duration"]
    checkpoints = sample_checkpoints(geometry, distance_m, sample_miles)
    weather = fetch_weather(checkpoints)
    enriched = []
    for cp, hourly in zip(checkpoints, weather):
        frac = 0 if distance_m == 0 else (cp["mile"] * MILE_M) / distance_m
        eta = departure + timedelta(seconds=duration_s * min(frac, 1))
        # Hourly risk series for the 0-48h slider: risk if departing `h` hours later,
        # i.e. weather at ETA + h. Index 0 = planned departure.
        series = []
        for h in range(49):
            w = weather_at(hourly, eta + timedelta(hours=h))
            series.append({"hour_offset": h, **w,
                           "risk": classify(w["wind_mph"], w["rain_in_hr"], w["snow_in_hr"], load_lb)})
        enriched.append({**cp, "eta": eta.isoformat(), "weather": series[0],
                         "risk": series[0]["risk"], "hourly_risk": series})
    # Miles attributed to each checkpoint segment (for Severe/High mile totals)
    miles = {"Severe": 0.0, "High": 0.0, "No Travel": 0.0}
    for a, b in zip(enriched, enriched[1:]):
        if a["risk"] in miles:
            miles[a["risk"]] += b["mile"] - a["mile"]
    return {
        "id": index, "distance_miles": round(distance_m / MILE_M, 1),
        "duration_min": round(duration_s / 60),
        "eta": (departure + timedelta(seconds=duration_s)).isoformat(),
        "geometry": [[lat, lon] for lon, lat in geometry],
        "checkpoints": enriched,
        "severe_miles": round(miles["Severe"], 1), "high_miles": round(miles["High"], 1),
        "no_travel_miles": round(miles["No Travel"], 1),
        "avg_risk": round(sum(SCORE[c["risk"]] for c in enriched) / max(len(enriched), 1), 2),
        "worst_risk": max((c["risk"] for c in enriched), key=lambda r: SCORE[r], default="Low"),
    }
