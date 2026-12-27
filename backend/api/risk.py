"""Weather risk classification — thresholds exactly as in the Spotter brief.

Wind mph:   <25 Low | 25-34 Moderate | 35-44 High | 45-54 Severe | >=55 No Travel
Rain in/hr: <0.10   | 0.10-0.25      | 0.25-0.50| 0.50-1.00 | >1.00 No Travel
Snow in/hr: <0.5    | 0.5-1.0        | 1.0-2.0  | 2.0-3.0   | >3.0 No Travel
Load rules: >=55 mph No Travel any load; 45-54 mph + >30,000 lb No Travel;
            35-44 mph + >40,000 lb Severe.
"""
LEVELS = ["Low", "Moderate", "High", "Severe", "No Travel"]
SCORE = {name: i for i, name in enumerate(LEVELS)}

def _band(value, cuts):
    for i, cut in enumerate(cuts):
        if value < cut:
            return i
    return 3

def classify(wind_mph, rain_in_hr, snow_in_hr, load_lb):
    wind, rain, snow, load = float(wind_mph), float(rain_in_hr), float(snow_in_hr), float(load_lb)
    if wind >= 55 or rain > 1.00 or snow > 3.0:
        return "No Travel"
    if 45 <= wind < 55 and load > 30000:
        return "No Travel"
    score = max(_band(wind, [25, 35, 45]), _band(rain, [0.10, 0.25, 0.50]),
                _band(snow, [0.5, 1.0, 2.0]))
    if 35 <= wind < 45 and load > 40000:
        score = max(score, SCORE["Severe"])
    return LEVELS[score]

def recommend(routes):
    """Fewest No-Travel miles, then Severe, then High, lowest avg risk, shortest time.
    (No-Travel first is a safety extension of the brief's ordering.)"""
    return sorted(routes, key=lambda r: (
        r.get("no_travel_miles", 0), r["severe_miles"], r["high_miles"],
        r["avg_risk"], r["duration_min"]))[0]
