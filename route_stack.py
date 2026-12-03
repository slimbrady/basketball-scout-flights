import base64
import hashlib
import hmac
import json
import os
import time
import urllib.request
import uuid

BASE_URL = os.environ.get("MCP_BASE_URL", "https://mcp.routestack.ai")
API_KEY = os.environ.get("ROUTESTACK_API_KEY")
API_SECRET = os.environ.get("ROUTESTACK_API_SECRET")

try:
    import streamlit as st

    if "MCP_BASE_URL" not in os.environ:
        BASE_URL = st.secrets.get("MCP_BASE_URL", BASE_URL)
    if not API_KEY or not API_SECRET:
        API_KEY = API_KEY or st.secrets.get("ROUTESTACK_API_KEY")
        API_SECRET = API_SECRET or st.secrets.get("ROUTESTACK_API_SECRET")
except Exception:
    pass


def generate_auth_token():
    """Request a fresh RouteStack partner token."""
    if not API_KEY or not API_SECRET:
        raise RuntimeError(
            "Missing RouteStack credentials. Set ROUTESTACK_API_KEY and "
            "ROUTESTACK_API_SECRET in Streamlit secrets or environment variables."
        )
    timestamp = int(time.time())
    nonce = str(uuid.uuid4())
    payload = f"{API_KEY}:{timestamp}:{nonce}".encode("utf-8")
    signature = hmac.new(API_SECRET.encode("utf-8"), payload, hashlib.sha256).digest()
    hmac_value = base64.urlsafe_b64encode(signature).decode("ascii").rstrip("=")

    request_body = json.dumps(
        {"apiKey": API_KEY, "hmac": hmac_value, "timestamp": timestamp, "nonce": nonce}
    ).encode("utf-8")

    auth_req = urllib.request.Request(
        f"{BASE_URL.rstrip('/')}/mcp/auth/partner-token",
        data=request_body,
        headers={
            "Content-Type": "application/json",
            "User-Agent": "RouteStackClient/1.0",
        },
        method="POST",
    )

    with urllib.request.urlopen(auth_req) as response:
        return json.load(response)["token"]


def get_airport_code(term, token=None):
    """Look up an airport IATA code by city name or return the code if already provided."""
    clean_term = term.strip()
    if len(clean_term) == 3 and clean_term.isalpha():
        return clean_term.upper()

    if not token:
        token = generate_auth_token()

    loc_mcp_body = {
        "jsonrpc": "2.0",
        "method": "tools/call",
        "params": {
            "name": "flight_locations",
            "arguments": {"term": clean_term},
        },
        "id": 1,
    }

    req = urllib.request.Request(
        f"{BASE_URL.rstrip('/')}/mcp",
        data=json.dumps(loc_mcp_body).encode("utf-8"),
        headers={
            "Content-Type": "application/json",
            "Accept": "application/json, text/event-stream",
            "Authorization": f"Bearer {token}",
            "User-Agent": "RouteStackClient/1.0",
        },
        method="POST",
    )

    try:
        with urllib.request.urlopen(req) as resp:
            data = json.load(resp)
            content = data.get("result", {}).get("content", [])
            if content:
                raw_text = content[0].get("text", "")
                parsed = json.loads(raw_text)
                results = parsed.get("result", [])
                if results and "code" in results[0]:
                    return results[0]["code"]
    except Exception as e:
        print(f"Warning: Location lookup failed for '{term}': {e}")

    return clean_term.upper()


def create_flight_session(token):
    """Initialize a flight search session and return the dynamic sessionId."""
    session_mcp_body = {
        "jsonrpc": "2.0",
        "method": "tools/call",
        "params": {"name": "create_flight_session", "arguments": {}},
        "id": 2,
    }

    session_req = urllib.request.Request(
        f"{BASE_URL.rstrip('/')}/mcp",
        data=json.dumps(session_mcp_body).encode("utf-8"),
        headers={
            "Content-Type": "application/json",
            "Accept": "application/json, text/event-stream",
            "Authorization": f"Bearer {token}",
            "User-Agent": "RouteStackClient/1.0",
        },
        method="POST",
    )

    with urllib.request.urlopen(session_req) as response:
        session_data = json.load(response)
        structured = session_data.get("result", {}).get("structuredContent", {})
        if "sessionId" in structured:
            return structured["sessionId"]
        content = session_data.get("result", {}).get("content", [])
        if content:
            raw = json.loads(content[0].get("text", "{}"))
            return raw.get("sessionId", "FA83C7FE-442A-40D7-AB28-6BE972BA896B-25117")

    return "FA83C7FE-442A-40D7-AB28-6BE972BA896B-25117"


def fetch_flights(
    origin_input,
    dest_input,
    travel_date,
    cabin="Economy",
    adults=1,
    save_cache=True,
    cache_filename=None,
):
    """Fetch live flight schedules between two cities/airports for a given date."""
    if cache_filename is None:
        cache_filename = os.path.join(os.path.dirname(__file__), "flights_cache.json")
    token = generate_auth_token()

    # Resolve locations (supports city names like 'Las Vegas' or codes like 'LAS')
    origin_code = get_airport_code(str(origin_input), token)
    dest_code = get_airport_code(str(dest_input), token)
    session_id = create_flight_session(token)

    flight_mcp_body = {
        "jsonrpc": "2.0",
        "method": "tools/call",
        "params": {
            "name": "flight_search",
            "arguments": {
                "sessionId": session_id,
                "filter": {
                    "origin": origin_code,
                    "destination": dest_code,
                    "departureDate": str(travel_date),
                    "tripType": "ONE_WAY",
                    "adultCount": adults,
                    "cabin": cabin,
                },
            },
        },
        "id": 3,
    }

    flight_req = urllib.request.Request(
        f"{BASE_URL.rstrip('/')}/mcp",
        data=json.dumps(flight_mcp_body).encode("utf-8"),
        headers={
            "Content-Type": "application/json",
            "Accept": "application/json, text/event-stream",
            "Authorization": f"Bearer {token}",
            "User-Agent": "RouteStackClient/1.0",
        },
        method="POST",
    )

    flights_list = []
    with urllib.request.urlopen(flight_req) as response:
        flight_results = json.load(response)
        mcp_content = flight_results.get("result", {}).get("content", [])
        if isinstance(mcp_content, list) and len(mcp_content) > 0:
            raw_text_payload = mcp_content[0].get("text", "")
            if raw_text_payload.strip().startswith("{") or raw_text_payload.strip().startswith("["):
                try:
                    inner_data = json.loads(raw_text_payload)
                    raw_items = inner_data.get("result", [])
                    if isinstance(raw_items, list):
                        for item in raw_items:
                            segments = item.get("flights", [])
                            if not segments:
                                continue
                            first_seg = segments[0]
                            last_seg = segments[-1]

                            airlines = ", ".join(
                                dict.fromkeys(
                                    s.get("airline", "")
                                    for s in segments
                                    if s.get("airline")
                                )
                            )
                            flight_nums = " / ".join(
                                f"{s.get('flightCode', '')} {s.get('flightNumber', '')}".strip()
                                for s in segments
                            )

                            dep_time = first_seg.get("departureTime", "")
                            arr_time = last_seg.get("arrivalTime", "")

                            total_minutes = sum(s.get("triptime", 0) for s in segments)
                            hrs = total_minutes // 60
                            mins = total_minutes % 60
                            duration = f"{hrs}h {mins:02d}m" if hrs else f"{mins}m"

                            fare = item.get("totalFare") or item.get("ourprice") or 0
                            try:
                                price_val = round(float(fare), 2)
                            except Exception:
                                price_val = 0.0

                            flights_list.append(
                                {
                                    "Airline": airlines or "Unknown Airline",
                                    "Flight": flight_nums or "N/A",
                                    "Origin": first_seg.get("departure", origin_code),
                                    "DepartureCity": first_seg.get("departurelocation", ""),
                                    "Destination": last_seg.get("arrival", dest_code),
                                    "ArrivalCity": last_seg.get("arrivallocation", ""),
                                    "Route": f"{first_seg.get('departure', origin_code)} ➡️ {last_seg.get('arrival', dest_code)}",
                                    "Departure": dep_time,
                                    "Arrival": arr_time,
                                    "Duration": duration,
                                    "Stops": item.get("stops", len(segments) - 1),
                                    "Price": price_val,
                                    "PriceFormatted": f"${price_val:.2f}",
                                }
                            )
                except Exception as e:
                    print(f"Error parsing flight results: {e}")

    # Save to local JSON cache for Streamlit if requested
    if save_cache:
        cache_data = {
            "origin_input": str(origin_input),
            "origin_code": origin_code,
            "dest_input": str(dest_input),
            "dest_code": dest_code,
            "date": str(travel_date),
            "total_count": len(flights_list),
            "flights": flights_list,
        }

        with open(cache_filename, "w") as f:
            json.dump(cache_data, f, indent=2)

    if flights_list:
        print(f"\nSUCCESS: Found {len(flights_list)} flights between {origin_code} and {dest_code} on {travel_date}.")
    else:
        print(f"\nNo flights found between {origin_code} and {dest_code} on {travel_date}.")

    return flights_list


def fetch_round_trip(
    origin_input,
    dest_input,
    outbound_date,
    return_date_option="Same Day",
    custom_return_date=None,
    earliest_return_time="21:00",
    cabin="Economy",
    adults=1,
):
    """
    Fetch both outbound and return flights for a round trip.
    Applies earliest return time filter (default 9:00 PM).
    If no same-day flights match, automatically searches next day sorted by earliest departure.
    """
    from datetime import datetime, timedelta

    # 1. Outbound
    outbound_flights = fetch_flights(
        origin_input,
        dest_input,
        str(outbound_date),
        cabin=cabin,
        adults=adults,
        save_cache=False,
    )

    # 2. Determine target return date
    if isinstance(outbound_date, str):
        out_dt = datetime.strptime(outbound_date, "%Y-%m-%d").date()
    else:
        out_dt = outbound_date

    if return_date_option == "Next Day":
        target_return_date = out_dt + timedelta(days=1)
    elif return_date_option == "Custom Date" and custom_return_date:
        if isinstance(custom_return_date, str):
            target_return_date = datetime.strptime(custom_return_date, "%Y-%m-%d").date()
        else:
            target_return_date = custom_return_date
    else:  # "Same Day" (default)
        target_return_date = out_dt

    # 3. Fetch return flights for target date
    return_raw = fetch_flights(
        dest_input,
        origin_input,
        str(target_return_date),
        cabin=cabin,
        adults=adults,
        save_cache=False,
    )

    # Parse earliest return time
    if isinstance(earliest_return_time, str):
        try:
            target_time = datetime.strptime(earliest_return_time, "%H:%M").time()
        except ValueError:
            target_time = datetime.strptime("21:00", "%H:%M").time()
    else:
        target_time = earliest_return_time

    filtered_return = []
    for f in return_raw:
        dep_str = f.get("Departure", "")
        try:
            # Handle ISO timestamp e.g. "2026-11-20T21:30:00"
            dep_t = datetime.fromisoformat(dep_str).time()
            if dep_t >= target_time:
                filtered_return.append(f)
        except Exception:
            filtered_return.append(f)

    # Sort target return flights by departure time
    filtered_return = sorted(filtered_return, key=lambda x: x.get("Departure", ""))

    is_next_day_fallback = False
    effective_return_date = str(target_return_date)

    # 4. If same day was requested and none found after earliest return time, fallback to next day sorted by earliest departure!
    if return_date_option == "Same Day" and len(filtered_return) == 0:
        next_day = out_dt + timedelta(days=1)
        next_day_raw = fetch_flights(
            dest_input,
            origin_input,
            str(next_day),
            cabin=cabin,
            adults=adults,
            save_cache=False,
        )
        if next_day_raw:
            # Sorted by earliest flights as requested
            filtered_return = sorted(next_day_raw, key=lambda x: x.get("Departure", ""))
            is_next_day_fallback = True
            effective_return_date = str(next_day)

    # 5. Save combined cache for Streamlit
    cache_data = {
        "trip_type": "Round Trip",
        "origin_input": str(origin_input),
        "dest_input": str(dest_input),
        "date": str(outbound_date),
        "return_date": effective_return_date,
        "is_next_day_fallback": is_next_day_fallback,
        "earliest_return_time": target_time.strftime("%H:%M"),
        "flights": outbound_flights,  # for backward compatibility
        "outbound_flights": outbound_flights,
        "return_flights": filtered_return,
    }

    with open(os.path.join(os.path.dirname(__file__), "flights_cache.json"), "w") as f:
        json.dump(cache_data, f, indent=2)

    return {
        "outbound": outbound_flights,
        "return": filtered_return,
        "effective_return_date": effective_return_date,
        "is_next_day_fallback": is_next_day_fallback,
    }


if __name__ == "__main__":
    from datetime import date, timedelta
    test_date = (date.today() + timedelta(days=10)).isoformat()
    print(f"--- Running RouteStack Flight Search for Las Vegas -> Los Angeles ({test_date}) ---")
    results = fetch_flights("Las Vegas", "Los Angeles", test_date)
    print(f"Returned {len(results)} flights.")
    if results:
        print("\nFirst 3 flight options:")
        for i, f in enumerate(results[:3], start=1):
            print(f"  {i}. {f['Airline']} ({f['Flight']}) | {f['Route']} | Dep: {f['Departure']} | Price: {f['PriceFormatted']} | Stops: {f['Stops']}")