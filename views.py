from datetime import datetime, timezone

from rest_framework.decorators import api_view
from rest_framework.response import Response

from .risk import recommend
from .services import UpstreamError, build_route, fetch_routes, geocode

@api_view(["GET"])
def health(request):
    return Response({"status": "ok", "service": "weather-aware-truck-routing"})

@api_view(["POST"])
def plan_routes(request):
    """POST {origin, destination, departure, load_lb, sample_miles: 10|25|50}
    -> {origin, destination, routes[3], recommended_route_id}"""
    data = request.data
    try:
        load_lb = float(data.get("load_lb", 0))
        sample_miles = int(data.get("sample_miles", 25))
        if sample_miles not in (10, 25, 50):
            return Response({"error": "sample_miles must be 10, 25 or 50"}, status=400)
        departure = datetime.fromisoformat(str(data["departure"]).replace("Z", "+00:00"))
        if departure.tzinfo is None:
            departure = departure.replace(tzinfo=timezone.utc)
        origin, destination = geocode(data["origin"]), geocode(data["destination"])
    except (KeyError, TypeError, ValueError) as exc:
        return Response({"error": f"Invalid request: {exc}"}, status=400)
    except UpstreamError as exc:
        return Response({"error": str(exc)}, status=502)
    try:
        routes = [build_route(i, r, departure, load_lb, sample_miles)
                  for i, r in enumerate(fetch_routes(origin, destination))]
    except UpstreamError as exc:
        return Response({"error": str(exc)}, status=502)
    best = recommend(routes)
    for route in routes:
        route["recommended"] = route["id"] == best["id"]
    return Response({
        "origin": {"lat": origin[0], "lon": origin[1], "label": origin[2]},
        "destination": {"lat": destination[0], "lon": destination[1], "label": destination[2]},
        "departure": departure.isoformat(), "load_lb": load_lb,
        "sample_miles": sample_miles, "routes": routes,
        "recommended_route_id": best["id"]})
