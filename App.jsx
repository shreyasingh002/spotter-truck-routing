import { useEffect, useMemo, useRef, useState } from "react";
import L from "leaflet";
import "leaflet.heat";

const API = import.meta.env.VITE_API_BASE || "";
const RISK_COLORS = { Low:"#2e9e5b", Moderate:"#e6c229", High:"#e67e22", Severe:"#d63a2f", "No Travel":"#6c1d9e" };
const RISK_SCORE = { Low:0, Moderate:1, High:2, Severe:3, "No Travel":4 };
const ROUTE_COLORS = ["#2563eb", "#9333ea", "#0f766e"];

export default function App() {
  const [form, setForm] = useState({ origin:"Chicago, IL", destination:"St. Louis, MO",
    departure:new Date(Date.now()+3600e3).toISOString().slice(0,16), load_lb:35000, sample_miles:25 });
  const [result, setResult] = useState(null);
  const [selected, setSelected] = useState(0);
  const [hour, setHour] = useState(0);           // 0-48h forecast slider
  const [showHeat, setShowHeat] = useState(true);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const mapRef = useRef(null), layersRef = useRef(null);

  useEffect(() => {
    if (!mapRef.current) {
      mapRef.current = L.map("map").setView([39.5, -98.35], 4);
      L.tileLayer("https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png",
        { attribution:"© OpenStreetMap contributors" }).addTo(mapRef.current);
      layersRef.current = L.layerGroup().addTo(mapRef.current);
    }
  }, []);

  const route = result?.routes[selected];
  // Checkpoint risk at the slider hour (weather at ETA + hour)
  const checkpoints = useMemo(() => (route?.checkpoints || []).map(cp => {
    const w = cp.hourly_risk[Math.min(hour, 48)] || cp.weather;
    return { ...cp, viewWeather:w, viewRisk:w.risk };
  }), [route, hour]);

  useEffect(() => {
    if (!result || !mapRef.current) return;
    const layers = layersRef.current; layers.clearLayers();
    const bounds = [];
    result.routes.forEach((r, i) => {
      L.polyline(r.geometry, { color:ROUTE_COLORS[i % 3], weight:i === selected ? 6 : 3,
        opacity:i === selected ? 0.95 : 0.45 }).addTo(layers)
        .bindTooltip(`Route ${i+1}${r.recommended ? " ★ recommended" : ""}`);
      if (i === selected) bounds.push(...r.geometry);
    });
    if (showHeat && checkpoints.length) {
      // Weather heatmap along the corridor; intensity = risk score at slider hour
      L.heatLayer(checkpoints.map(cp => [cp.lat, cp.lon, 0.25 + RISK_SCORE[cp.viewRisk] / 4]),
        { radius:38, blur:26, gradient:{0.2:"#2e9e5b",0.45:"#e6c229",0.65:"#e67e22",0.85:"#d63a2f",1:"#6c1d9e"} }
      ).addTo(layers);
    }
    checkpoints.forEach(cp => {
      L.circleMarker([cp.lat, cp.lon], { radius:7, color:"#fff", weight:2,
        fillColor:RISK_COLORS[cp.viewRisk], fillOpacity:0.95 }).addTo(layers)
        .bindPopup(`<b>Mile ${cp.mile}</b> — ${cp.viewRisk}<br/>ETA ${new Date(cp.eta).toLocaleString()}` +
          `<br/>Wind ${cp.viewWeather.wind_mph} mph · Rain ${cp.viewWeather.rain_in_hr} in/hr` +
          ` · Snow ${cp.viewWeather.snow_in_hr} in/hr`);
    });
    if (bounds.length) mapRef.current.fitBounds(bounds, { padding:[30,30] });
  }, [result, selected, checkpoints, showHeat]);

  async function submit(e) {
    e.preventDefault(); setLoading(true); setError("");
    try {
      const res = await fetch(`${API}/api/routes/`, { method:"POST",
        headers:{ "Content-Type":"application/json" },
        body: JSON.stringify({ ...form, load_lb:Number(form.load_lb),
          sample_miles:Number(form.sample_miles),
          departure:new Date(form.departure).toISOString() }) });
      const data = await res.json();
      if (!res.ok) throw new Error(data.error || `Request failed (${res.status})`);
      setResult(data); setSelected(data.recommended_route_id); setHour(0);
    } catch (err) { setError(err.message); }
    finally { setLoading(false); }
  }
  const set = k => e => setForm({ ...form, [k]:e.target.value });

  return (
    <div className="layout">
      <header><h1>🚚 Weather-Aware Truck Routing</h1>
        <p>Safest route by weather risk, load weight and travel time — by Shreya Singh</p></header>
      <form onSubmit={submit} className="panel">
        <label>Origin<input value={form.origin} onChange={set("origin")} required/></label>
        <label>Destination<input value={form.destination} onChange={set("destination")} required/></label>
        <label>Departure<input type="datetime-local" value={form.departure} onChange={set("departure")} required/></label>
        <label>Load (lb)<input type="number" min="0" value={form.load_lb} onChange={set("load_lb")} required/></label>
        <label>Weather every
          <select value={form.sample_miles} onChange={set("sample_miles")}>
            <option value={10}>10 miles</option><option value={25}>25 miles</option><option value={50}>50 miles</option>
          </select></label>
        <button disabled={loading}>{loading ? "Planning…" : "Find safest route"}</button>
        {error && <p className="error">{error}</p>}
      </form>

      <div id="map" aria-label="Route map"/>
      <div className="panel slider">
        <label>Forecast slider: departure + {hour}h (0–48h)
          <input type="range" min="0" max="48" value={hour} onChange={e => setHour(Number(e.target.value))}/></label>
        <label className="check"><input type="checkbox" checked={showHeat}
          onChange={e => setShowHeat(e.target.checked)}/> Weather heatmap</label>
        <div className="legend">{Object.entries(RISK_COLORS).map(([k,v]) =>
          <span key={k}><i style={{background:v}}/> {k}</span>)}</div>
      </div>

      {result && <>
        <section className="cards">
          {result.routes.map((r,i) => (
            <article key={r.id} className={i === selected ? "card active" : "card"}
              onClick={() => setSelected(i)}>
              <h3 style={{color:ROUTE_COLORS[i%3]}}>Route {i+1} {r.recommended && "★ Recommended"}</h3>
              <p>{r.distance_miles} mi · {Math.floor(r.duration_min/60)}h {r.duration_min%60}m</p>
              <p>ETA {new Date(r.eta).toLocaleString()}</p>
              <p>Worst: <b style={{color:RISK_COLORS[r.worst_risk]}}>{r.worst_risk}</b> ·
                 Severe {r.severe_miles} mi · High {r.high_miles} mi ·
                 No-Travel {r.no_travel_miles} mi · Avg risk {r.avg_risk}</p>
            </article>))}
        </section>
        <section className="panel">
          <h2>Checkpoints — Route {selected+1} (weather at ETA + {hour}h)</h2>
          <div className="table-wrap"><table>
            <thead><tr><th>Mile</th><th>ETA</th><th>Wind mph</th><th>Rain in/hr</th>
              <th>Snow in/hr</th><th>Risk</th></tr></thead>
            <tbody>{checkpoints.map((cp,i) => (
              <tr key={i}><td>{cp.mile}</td><td>{new Date(cp.eta).toLocaleString()}</td>
                <td>{cp.viewWeather.wind_mph}</td><td>{cp.viewWeather.rain_in_hr}</td>
                <td>{cp.viewWeather.snow_in_hr}</td>
                <td><span className="badge" style={{background:RISK_COLORS[cp.viewRisk]}}>{cp.viewRisk}</span></td></tr>))}
            </tbody></table></div>
        </section>
      </>}
      <footer>Routing: OSRM · Geocoding: Nominatim · Weather: Open-Meteo. Recommendation:
        fewest No-Travel → Severe → High miles, lowest average risk, shortest time.</footer>
    </div>
  );
}
