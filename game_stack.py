from datetime import date, datetime, timedelta
import json
import math
import os
import urllib.parse
import urllib.request
from zoneinfo import ZoneInfo


CITY_COORDINATES = {
    "Las Vegas": (36.1699, -115.1398),
    "Los Angeles": (34.0522, -118.2437),
    "San Diego": (32.7157, -117.1611),
    "Phoenix": (33.4484, -112.0740),
    "Seattle": (47.6062, -122.3321),
    "San Francisco": (37.7749, -122.4194),
    "Salt Lake City": (40.7608, -111.8910),
    "Denver": (39.7392, -104.9903),
}

CITY_TIMEZONES = {
    "Las Vegas": "America/Los_Angeles",
    "Los Angeles": "America/Los_Angeles",
    "San Diego": "America/Los_Angeles",
    "Phoenix": "America/Phoenix",
    "Seattle": "America/Los_Angeles",
    "San Francisco": "America/Los_Angeles",
    "Salt Lake City": "America/Denver",
    "Denver": "America/Denver",
}

METRO_SCHOOL_ALIASES = {
    "Los Angeles": {
        "USC": (34.0209, -118.2851),
        "UCLA": (34.0699, -118.4452),
        "Pepperdine": (34.0414, -118.7081),
        "LMU": (33.9672, -118.4179),
        "Cal State Northridge": (34.2366, -118.5280),
        "CSUN": (34.2366, -118.5280),
        "Long Beach State": (33.7829, -118.1139),
        "Cal State Fullerton": (33.8819, -117.8851),
        "UC Irvine": (33.6438, -117.8428),
        "UC Riverside": (33.9756, -117.3311),
        "Cal Baptist": (33.9279, -117.4250),
        "California Baptist": (33.9279, -117.4250),
    },
    "San Diego": {
        "San Diego State": (32.7757, -117.0712),
        "UC San Diego": (32.8801, -117.2340),
        "UCSD": (32.8801, -117.2340),
        "San Diego": (32.7718, -117.1880),
        "USD": (32.7718, -117.1880),
    },
}

GEOCODE_CACHE_FILE = os.path.join(
    os.path.dirname(__file__), "basketball_venue_geocodes.json"
)


def _load_geocode_cache():
    if os.path.exists(GEOCODE_CACHE_FILE):
        try:
            with open(GEOCODE_CACHE_FILE, "r") as f:
                return json.load(f)
        except (json.JSONDecodeError, OSError):
            pass
    return {}


def _save_geocode_cache(cache):
    with open(GEOCODE_CACHE_FILE, "w") as f:
        json.dump(cache, f, indent=2)


def geocode_venue(venue, address):
    venue_name = venue.get("fullName", "").strip()
    city = address.get("city", "").strip()
    state = address.get("state", "").strip()
    query = ", ".join(part for part in (venue_name, city, state) if part)
    if not query:
        return None

    cache = _load_geocode_cache()
    if query in cache:
        return tuple(cache[query])

    params = urllib.parse.urlencode({"q": query, "format": "json", "limit": 1})
    request = urllib.request.Request(
        f"https://nominatim.openstreetmap.org/search?{params}",
        headers={"User-Agent": "IPYNB-Flight-Game-Search/1.0"},
    )
    try:
        with urllib.request.urlopen(request, timeout=10) as resp:
            results = json.load(resp)
        if not results:
            return None
        coordinates = (float(results[0]["lat"]), float(results[0]["lon"]))
        cache[query] = coordinates
        _save_geocode_cache(cache)
        return coordinates
    except (OSError, ValueError, json.JSONDecodeError, KeyError):
        return None


def _haversine_miles(origin, destination):
    lat1, lon1 = map(math.radians, origin)
    lat2, lon2 = map(math.radians, destination)
    dlat = lat2 - lat1
    dlon = lon2 - lon1
    a = (
        math.sin(dlat / 2) ** 2
        + math.cos(lat1) * math.cos(lat2) * math.sin(dlon / 2) ** 2
    )
    return 3959 * 2 * math.asin(min(1, math.sqrt(a)))


def _format_tipoff_local(iso_tipoff, nearby_city):
    if not iso_tipoff:
        return ""
    try:
        tipoff = datetime.fromisoformat(iso_tipoff.replace("Z", "+00:00"))
        timezone_name = CITY_TIMEZONES.get(nearby_city)
        if timezone_name and tipoff.tzinfo is not None:
            tipoff = tipoff.astimezone(ZoneInfo(timezone_name))
        return tipoff.strftime("%Y-%m-%d %I:%M %p")
    except (ValueError, TypeError):
        return iso_tipoff


def get_games_for_cities(
    game_date: date,
    target_cities: list[str],
    radius_miles: float = 25,
    divisions=("Men", "Women"),
) -> list[dict]:
    """Fetch D1 men's and women's college basketball games near target cities."""
    date_str = game_date.strftime("%Y%m%d")
    target_coordinates = {
        city: CITY_COORDINATES[city]
        for city in target_cities
        if city in CITY_COORDINATES
    }

    matches = []
    league_names = {
        "Men": "mens-college-basketball",
        "Women": "womens-college-basketball",
    }

    for division in divisions:
        league = league_names.get(division)
        if not league:
            continue
        url = (
            "https://site.api.espn.com/apis/site/v2/sports/basketball/"
            f"{league}/scoreboard?dates={date_str}"
        )
        try:
            with urllib.request.urlopen(url, timeout=15) as resp:
                payload = json.load(resp)
        except (OSError, json.JSONDecodeError):
            continue

        for event in payload.get("events", []):
            competition = (event.get("competitions") or [{}])[0]
            venue = competition.get("venue") or {}
            address = venue.get("address") or {}
            city = (address.get("city") or "").strip()
            competitors = competition.get("competitors") or []
            teams = [
                competitor.get("team", {}).get("displayName", "TBD")
                for competitor in competitors
            ]
            event_text = " ".join(
                part
                for part in (
                    event.get("name", ""),
                    venue.get("fullName", ""),
                    city,
                    " ".join(teams),
                )
            )

            venue_coordinates = geocode_venue(venue, address)
            nearby_city = None
            distance = None
            for target_city, school_aliases in METRO_SCHOOL_ALIASES.items():
                if target_city not in target_coordinates:
                    continue
                for school_name, school_coordinates in school_aliases.items():
                    if school_name.lower() in event_text.lower():
                        if venue_coordinates:
                            venue_to_school_miles = _haversine_miles(
                                venue_coordinates,
                                school_coordinates,
                            )
                            if venue_to_school_miles > 25:
                                continue
                        miles = _haversine_miles(
                            target_coordinates[target_city],
                            school_coordinates,
                        )
                        if distance is None or miles < distance:
                            nearby_city = target_city
                            distance = miles
                        break

            if venue_coordinates:
                for target_city, target_coordinates_value in target_coordinates.items():
                    miles = _haversine_miles(target_coordinates_value, venue_coordinates)
                    if miles <= radius_miles and (
                        distance is None or miles < distance
                    ):
                        distance = miles
                        nearby_city = target_city
            elif city:
                for target_city in target_coordinates:
                    if city.lower() == target_city.lower():
                        nearby_city = target_city
                        distance = 0.0
                        break

            if nearby_city is None:
                continue

            matches.append(
                {
                    "Date": game_date.isoformat(),
                    "Division": f"D1 {division}",
                    "Matchup": " vs. ".join(teams) if teams else event.get("name", "Game"),
                    "City": city or nearby_city,
                    "Nearby Airport City": nearby_city,
                    "Distance Miles": round(distance, 1),
                    "Venue": venue.get("fullName", "Unknown Venue"),
                    "Tipoff": event.get("date", ""),
                    "Tipoff Local": _format_tipoff_local(
                        event.get("date", ""),
                        nearby_city,
                    ),
                }
            )

    return sorted(matches, key=lambda g: (g["Date"], g["Distance Miles"], g["Tipoff"]))


def get_games_for_date_range(
    start_date: date,
    end_date: date,
    target_cities: list[str],
    radius_miles: float = 25,
    divisions=("Men", "Women"),
) -> list[dict]:
    matches = []
    current = start_date
    while current <= end_date:
        matches.extend(
            get_games_for_cities(
                current,
                target_cities,
                radius_miles=radius_miles,
                divisions=divisions,
            )
        )
        current += timedelta(days=1)
    return matches