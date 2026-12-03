import json
import os
from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo
import pandas as pd
import streamlit as st
try:
    from st_aggrid import AgGrid, GridOptionsBuilder
except ImportError:
    AgGrid = None
    GridOptionsBuilder = None
# Import the fetching engines included with this app.
try:
    from .route_stack import fetch_flights, fetch_round_trip
    from .game_stack import get_games_for_date_range
except ImportError:
    from route_stack import fetch_flights, fetch_round_trip
    from game_stack import get_games_for_date_range

CITY_TO_AIRPORT = {
    "Las Vegas": "LAS",
    "Los Angeles": "LAX",
    "San Diego": "SAN",
    "Phoenix": "PHX",
    "Seattle": "SEA",
    "San Francisco": "SFO",
    "Salt Lake City": "SLC",
    "Denver": "DEN",
}

CITY_TO_TIMEZONE = {
    "Las Vegas": "America/Los_Angeles",
    "Los Angeles": "America/Los_Angeles",
    "San Diego": "America/Los_Angeles",
    "Phoenix": "America/Phoenix",
    "Seattle": "America/Los_Angeles",
    "San Francisco": "America/Los_Angeles",
    "Salt Lake City": "America/Denver",
    "Denver": "America/Denver",
}


def parse_iso_datetime(value, destination_city=None):
    if not value:
        return None
    try:
        parsed = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except (TypeError, ValueError):
        return None

    timezone_name = CITY_TO_TIMEZONE.get(destination_city)
    if timezone_name:
        local_zone = ZoneInfo(timezone_name)
        if parsed.tzinfo is not None:
            return parsed.astimezone(local_zone).replace(tzinfo=None)
        return parsed
    return parsed.replace(tzinfo=None) if parsed.tzinfo else parsed


def parse_tipoff_utc(value, destination_city):
    if not value:
        return None
    try:
        parsed = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except (TypeError, ValueError):
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    timezone_name = CITY_TO_TIMEZONE.get(destination_city)
    if timezone_name:
        return parsed.astimezone(ZoneInfo(timezone_name)).replace(tzinfo=None)
    return parsed.astimezone(timezone.utc).replace(tzinfo=None)

st.markdown(
    """
<style>
    @import url('https://fonts.googleapis.com/css2?family=Outfit:wght@400;800;1000&display=swap');
    
    /* 1.Target main content selectbox labels: Game Date */
    div[data-testid="stSelectbox"] label p,
    div[data-testid="stMultiSelect"] label p,
    div[data-testid="stDateInput"] label p {
        font-size: 22px !important;
        font-weight: 1000 !important;
        color: DodgerBlue !important;
        border-radius: 12px !important;
        border-padding: 1px !important;
        border-top: 1px solid SteelBlue !important;
        border-left: 1px solid SteelBlue !important;
        border-right: 1px solid SteelBlue !important;
        border-bottom: 1px solid SteelBlue !important;
        padding: 1.5px 8.5px 1.5px 8.5px !important;
        margin-top: 3px !important;
        margin-bottom: 1px !important;
        display: inline-flex !important;
        width: 100% !important;
        background-color: white !important;
        align-items: left !important;
        justify-content: left !important;
        box-shadow: 0 2px 6px rgba(0, 0, 0, 0.2) !important;
        font-family: 'Inter' !important;
        width: 100% !important;
    }

    
    /* 1. Outer dropdown container */
    div[data-testid="stSelectbox"] div[data-baseweb="select"] > div,
    div[data-testid="stTimeInput"] div[data-baseweb="select"] > div,
    div[data-testid="stDateInput"] input {
        text-transform: uppercase !important;
        font-size: 25px !important; 
        padding: 6px 32px 6px 8px !important;
        color: black !important;
        line-height: 1.2 !important;
        min-height: 48px !important;
        display: flex !important;
        align-items: center !important;
        justify-content: flex-start !important;
        text-align: left !important;
        font-family: 'Inter', sans-serif !important;
        font-weight: 900 !important;
        width: 100% !important;
        box-sizing: border-box !important;
        letter-spacing: -0.02rem !important;
        overflow: visible !important;
        height: auto !important;
        border-top: 3.8px solid SteelBlue !important;
        border-left: 3.5px solid SteelBlue !important;
        border-right: 1px solid SteelBlue !important;
        border-bottom: 1px solid SteelBlue !important;
    /* Crisp light-glow / drop shadow for black text */
        text-shadow: 
            1px 1px 0px #888888,
            2px 2px 0px #777777,
            3px 3px 0px #666666,
            4px 4px 5px rgba(0, 0, 0, 0.35) !important;


    }


    /* 2. Inner BaseWeb text wrappers */
    div[data-testid="stSelectbox"] div[data-baseweb="select"] > div > div:first-child,
    div[data-testid="stSelectbox"] div[data-baseweb="select"] > div > div:first-child *,
    div[data-testid="stTimeInput"] div[data-baseweb="select"] > div > div:first-child,
    div[data-testid="stTimeInput"] div[data-baseweb="select"] > div > div:first-child * {
        overflow: visible !important;
        text-overflow: clip !important;
        white-space: normal !important;
        max-width: 100% !important;
        flex: 1 1 auto !important;
        text-shadow: 
            0px 1px 0px #888888,
            0px 2px 0px #777777,
            0px 3px 0px #666666,
            0px 4px 5px rgba(0, 0, 0, 0.35) !important;
    }

    
        /* 2.5 Selected pill tags inside the multiselect box ("Airlines") */
    div[data-testid="stMultiSelect"] span[data-baseweb="tag"] {
        background-color: dodgerblue !important; /* Change to match your theme */
        border-color: #334155 !important;
        height: auto !important;
        padding: 4px 10px !important;
    }

    div[data-testid="stMultiSelect"] span[data-baseweb="tag"] span {
        font-size: 16px !important;
        font-weight: 700 !important;
        color: #ffffff !important;
        font-family: 'Inter', sans-serif !important;
    }

    /* Close "x" icon inside the pill */
    div[data-testid="stMultiSelect"] span[data-baseweb="tag"] svg {
        color: #ffffff !important;
        fill: #ffffff !important;
    }
    
    /* 3. Labeling the Max Price and Latest Departure labels*/
    div[data-testid="stSlider"] label p,
    div[data-testid="stTimeInput"] label p {
        font-size: 22px !important;
        font-weight: 1000 !important;
        font-family: 'Inter', sans-serif !important;
        color: DodgerBlue !important;
        background-color: white !important;
        border-radius: 10px !important;
        border-padding: 10px !important;
        border: 3px solid steelblue !important;
        padding: 5px 10px 5px 10px !important;
        margin-bottom: 15px !important;
        margin-top:6px !important;
        border-top: 1px solid steelblue !important;
        border-right: 1px solid steelblue !important;
    }
    
    
    div[data-testid="stSlider"] div[data-testid="stSliderThumbValue"] {
        font-size: 20px !important;
        font-weight: 1000 !important;
        font-family: 'Inter', sans-serif !important;
        color: white !important;
        background-color: dodgerblue !important;
        padding: .5px !important;
        border: 3px solid clear !important;
        border-radius: 1px !important;
        margin: 1px !important;
        
    }
    
    
    /* 4. Slider Value & Min/Max Tick Labels */
    
    div[data-testid="stSlider"] div[data-testid="stSliderTickBarMin"],
    div[data-testid="stSlider"] div[data-testid="stSliderTickBarMax"] {
        font-size: 20px !important;
        font-weight: 1000 !important;
        font-family: 'Inter', sans-serif !important;
        color: red !important;
        background-color: eggshell !important;
        padding: 3px 8px 3px 8px !important;
    }
    
    /* 5. Time Input Header / Label */
    div[data-testid="stTimeInput"] label p,
    div[data-testid="stTimeInput"] [data-testid="stWidgetLabel"] p {
        font-size: 24px !important;
        font-weight: 1000 !important;
        color: dodgerblue !important;
        text-shadow: 
            0px -1.5px 0 #000,  
            3px -1.5px 0 #000,
            0px  1.5px 0 #000,
            3px  1.5px 0 #000;
        margin-bottom: 3px !important;
    }


    /* 7. Time options inside the open dropdown list */
    div[data-baseweb="popover"] ul li {
        font-size: 22px !important;
        font-weight: 1000 !important;
        color: DodgerBlue !important;
    }
    
    /* 9. Sidebar button text */
    section[data-testid="stSidebar"] div[data-testid="stButton"] button strong,
    section[data-testid="stSidebar"] div[data-testid="stButton"] button div {
        color: white !important;
        font-size: 28px !important;
        font-weight: 1000 !important;
    }

    /* 10. Header parameters */
    section[data-testid="stSidebar"] div[data-testid="stHeading"] h2, 
    section[data-testid="stHeader"] {
        font-size: 31px !important;
        font-weight: 800 !important;
        font-family: 'Inter', sans-serif !important;
        color: #ffffff !important;
        background-color: DodgerBlue !important;
        border-radius: 12px !important;
        padding: 8px 8px 8px 12px !important;
        margin-bottom: 15px !important;
        margin-top: 5px !important;
    }


    html, body, [class*="css"] {
        font-family: 'Montserrat', -apple-system, sans-serif !important;
    }

    /* Textured Atmospheric Background */
    .stApp {
        background: radial-gradient(circle at 15% 15%, #e2e8f0 0%, #cbd5e1 45%, #94a3b8 100%);
    }

    /* Main Display Box: Frosted Glassmorphism + 3D Bevel */
    .block-container,
    div[data-testid="stMainBlockContainer"] {
        width: 100% !important;
        max-width: 92% !important;
        background: rgba(255, 255, 255, 0.58);
        backdrop-filter: blur(18px) saturate(160%);
        -webkit-backdrop-filter: blur(18px) saturate(160%);
        border-radius: 24px;
        border-top: 1.5px solid rgba(255, 255, 255, 0.9);
        border-left: 1.5px solid rgba(255, 255, 255, 0.85);
        border-right: 1px solid rgba(255, 255, 255, 0.4);
        border-bottom: 1.5px solid rgba(15, 23, 42, 0.12);
        box-shadow: 
            0 25px 50px -12px rgba(15, 23, 42, 0.18),
            inset 0 2px 4px rgba(255, 255, 255, 0.7);
        padding: 2rem 2.5rem !important;
        margin-top: 5rem;
    }

    /* 3D Extruded Tactile Header / Logo */
    .tactile-brand-header {
        font-family: 'Montserrat', sans-serif;
        font-weight: 800;
        font-size: 3.0rem;
        letter-spacing: -0.04em;
        color: dodgerblue;
        text-transform: uppercase;
        text-shadow: 
            0 1.5px 0 #cbd5e1,
            0 4px 0 #94a3b8,
            0 4px 0 #64748b,
            0 4px 12px rgba(15, 23, 42, 0.25);
        margin-bottom: 1rem;
    }


    

    /* 3D Tactile Buttons */
    .stButton > button, .stDownloadButton > button {
        background: linear-gradient(180deg, #1e293b 0%, #0f172a 100%) !important;
        color: #f8fafc !important;
        font-weight: 300 !important;
        letter-spacing: 0.05em;
        border-radius: 12px !important;
        border-top: 1px solid rgba(255, 255, 255, 0.35) !important;
        border-bottom: 1px solid #020617 !important;
        box-shadow: 0 8px 16px -4px rgba(15, 23, 42, 0.35) !important;
    }

    /* Tabs styling matching tactile glass theme */
    div[data-baseweb="tab-list"] {
        background-color: rgba(255, 255, 255, 0.6) !important;
        border-radius: 14px !important;
        padding: 4px !important;
        margin-bottom: 16px !important;
        border: 1.5px solid steelblue !important;
        display: inline-flex !important;
    }
    div[data-baseweb="tab"] {
        font-size: 19px !important;
        font-weight: 800 !important;
        font-family: 'Inter', sans-serif !important;
        color: #334155 !important;
        border-radius: 10px !important;
        padding: 8px 20px !important;
    }
    div[data-baseweb="tab"][aria-selected="true"] {
        background-color: dodgerblue !important;
        color: white !important;
        box-shadow: 0 4px 12px rgba(30, 144, 255, 0.35) !important;
    }

    /* Bold, readable table and grid column headers */
    [data-testid="stDataFrame"] th,
    [data-testid="stDataFrame"] [role="columnheader"],
    .ag-header-cell-label,
    .ag-header-cell-text {
        font-family: 'Inter', sans-serif !important;
        font-weight: 1000 !important;
        text-transform: uppercase;
        letter-spacing: 0.04em;
        color: #0f172a !important;
    }
</style>
""",
    unsafe_allow_html=True,
)

# 3D Brand Header (Replace text with your app's title)
st.markdown(
    '<div class="tactile-brand-header">FLIGHT INDEX</div>',
    unsafe_allow_html=True,
)

CACHE_FILE = os.path.join(os.path.dirname(__file__), "flights_cache.json")


def load_cached_data():
    """Load cached flight results from local JSON file if available."""
    if os.path.exists(CACHE_FILE):
        try:
            with open(CACHE_FILE, "r") as f:
                return json.load(f)
        except Exception:
            return None
    return None


cached_info = load_cached_data()

# Initialize session state for flights and search parameters
if "flights" not in st.session_state:
    if cached_info:
        st.session_state["trip_type_val"] = cached_info.get("trip_type", "Round Trip")
        st.session_state["outbound_flights"] = cached_info.get(
            "outbound_flights", cached_info.get("flights", [])
        )
        st.session_state["return_flights"] = cached_info.get("return_flights", [])
        st.session_state["flights"] = cached_info.get("flights", [])
        st.session_state["origin_val"] = cached_info.get("origin_input", "Las Vegas")
        st.session_state["dest_val"] = cached_info.get("dest_input", "Los Angeles")
        st.session_state["return_date_val"] = cached_info.get("return_date", "")
        st.session_state["is_next_day_fallback"] = cached_info.get("is_next_day_fallback", False)
        try:
            earliest_raw = cached_info.get("earliest_return_time", "21:00")
            st.session_state["earliest_return_val"] = datetime.strptime(earliest_raw, "%H:%M").time()
        except Exception:
            st.session_state["earliest_return_val"] = datetime.strptime("21:00", "%H:%M").time()

        try:
            parsed_date = datetime.strptime(
                cached_info.get("date", ""), "%Y-%m-%d"
            ).date()
            st.session_state["date_val"] = max(parsed_date, date.today())
        except Exception:
            st.session_state["date_val"] = date.today() + timedelta(days=7)
    else:
        st.session_state["trip_type_val"] = "Round Trip"
        st.session_state["flights"] = []
        st.session_state["outbound_flights"] = []
        st.session_state["return_flights"] = []
        st.session_state["origin_val"] = "Las Vegas"
        st.session_state["dest_val"] = "Los Angeles"
        st.session_state["date_val"] = date.today() + timedelta(days=7)
        st.session_state["return_date_val"] = ""
        st.session_state["is_next_day_fallback"] = False
        st.session_state["earliest_return_val"] = datetime.strptime("21:00", "%H:%M").time()

# --- SIDEBAR: SEARCH PARAMETERS ---
st.sidebar.header("Search Parameters")
st.markdown(
    "<style> .css-1d391kg { font-weight: 800 !important; font-size: 28px !important; !important; } </style>",
    unsafe_allow_html=True,
)

city_choices = [
    "Los Angeles",
    "San Diego",
    "Phoenix",
    "Seattle",
    "San Francisco",
    "Salt Lake City",
    "Denver",
]
orig_default = st.session_state.get("origin_val", "Las Vegas")
dest_default = st.session_state.get("dest_val", "Los Angeles")

origin_input = "Las Vegas"
st.sidebar.selectbox(
    "Depart City or Airport",
    ["Las Vegas"],
    index=0,
    disabled=True,
    help="This app always starts your trip in Las Vegas.",
)
st.sidebar.markdown(
    """<hr style="
        margin-top: 3px;
        margin-bottom: 3px;
        border-top: 2px solid steelblue;
        "></hr>
    """,
    unsafe_allow_html=True,
)

dest_input = st.sidebar.selectbox(
    "Arrival City or Arpt",
    city_choices,
    index=city_choices.index(dest_default) if dest_default in city_choices else 1,
    help="Choose arrival location from the list",
)

st.sidebar.markdown(
    """<hr style="
        margin-top: 3px;
        margin-bottom: 3px;
        border-top: 2px solid steelblue;
        "></hr>
    """,
    unsafe_allow_html=True,
)

# Trip Type Selector (Round Trip vs One Way)
trip_type = st.sidebar.selectbox(
    "Trip Type",
    ["Round Trip", "One Way"],
    index=0 if st.session_state.get("trip_type_val", "Round Trip") == "Round Trip" else 1,
)

st.sidebar.markdown(
    """<hr style="
        margin-top: 3px;
        margin-bottom: 3px;
        border-top: 2px solid steelblue;
        "></hr>
    """,
    unsafe_allow_html=True,
)

date_selection = st.sidebar.date_input(
    "Game Date Range 📅",
    help=(
        "Select one date or a date range. The first date is used for the existing "
        "single-flight search; the full range is used for basketball + fare searches."
    ),
    value=(
        st.session_state.get("date_val", date.today() + timedelta(days=7)),
        st.session_state.get(
            "date_range_end_val",
            date.today() + timedelta(days=14),
        ),
    ),
    min_value=date.today(),
)

if isinstance(date_selection, tuple):
    flight_date = date_selection[0]
    if len(date_selection) > 1:
        flight_date_end = date_selection[1]
    else:
        flight_date_end = date_selection[0]
elif isinstance(date_selection, list):
    flight_date = date_selection[0]
    flight_date_end = date_selection[-1]
else:
    flight_date = date_selection
    flight_date_end = date_selection

custom_return_date = None
return_date_option = "Same Day"
earliest_return_choice = pd.to_datetime("21:00").time()

if trip_type == "Round Trip":
    st.sidebar.markdown(
        """<hr style="
            margin-top: 3px;
            margin-bottom: 3px;
            border-top: 2px solid steelblue;
            "></hr>
        """,
        unsafe_allow_html=True,
    )
    return_date_option = st.sidebar.selectbox(
        "Return Date Option",
        ["Same Day", "Next Day", "Custom Date"],
        index=0,
        help="Default is same day. If no flights match after earliest return time, the search will automatically check next day.",
    )
    if return_date_option == "Custom Date":
        custom_return_date = st.sidebar.date_input(
            "Return Date 📅",
            value=flight_date,
            min_value=flight_date,
        )

    st.sidebar.markdown(
        """<hr style="
            margin-top: 3px;
            margin-bottom: 3px;
            border-top: 2px solid steelblue;
            "></hr>
        """,
        unsafe_allow_html=True,
    )
    earliest_return_choice = st.sidebar.time_input(
        "Earliest Return Time",
        value=st.session_state.get("earliest_return_val", pd.to_datetime("21:00").time()),
        help="Default is 9:00 PM. Return flights departing before this time will be excluded.",
    )

st.sidebar.markdown(
    """<hr style="
        margin-top: 3px;
        margin-bottom: 3px;
        border-top: 2px solid steelblue;
        "></hr>
    """,
    unsafe_allow_html=True,
)

col_s1, col_s2 = st.sidebar.columns(2)
with col_s1:
    cabin = st.selectbox("Cabin", ["Economy", "Business", "First"])
with col_s2:
    adults = st.selectbox("Adults", [i for i in range(1, 9)], index=0)

max_trip_price = st.sidebar.slider(
    "Max Trip Price ($)",
    min_value=50,
    max_value=5000,
    value=500,
    step=25,
)

st.sidebar.markdown(
    """<hr style="
        margin-top: 3px;
        margin-bottom: 3px;
        border-top: 2px solid steelblue;
        "></hr>
    """,
    unsafe_allow_html=True,
)

if st.sidebar.button("🔍 **Search Live Flights**", type="primary"):
    with st.spinner(f"Fetching live flight data ({origin_input} ➡️ {dest_input})..."):
        try:
            if trip_type == "Round Trip":
                res = fetch_round_trip(
                    origin_input=origin_input,
                    dest_input=dest_input,
                    outbound_date=str(flight_date),
                    return_date_option=return_date_option,
                    custom_return_date=str(custom_return_date) if custom_return_date else None,
                    earliest_return_time=earliest_return_choice.strftime("%H:%M"),
                    cabin=cabin,
                    adults=adults,
                )
                st.session_state["trip_type_val"] = "Round Trip"
                st.session_state["outbound_flights"] = res["outbound"]
                st.session_state["return_flights"] = res["return"]
                st.session_state["flights"] = res["outbound"]
                st.session_state["return_date_val"] = res["effective_return_date"]
                st.session_state["is_next_day_fallback"] = res["is_next_day_fallback"]
                st.session_state["earliest_return_val"] = earliest_return_choice
            else:
                live_flights = fetch_flights(
                    origin_input=origin_input,
                    dest_input=dest_input,
                    travel_date=str(flight_date),
                    cabin=cabin,
                    adults=adults,
                )
                st.session_state["trip_type_val"] = "One Way"
                st.session_state["flights"] = live_flights
                st.session_state["outbound_flights"] = live_flights
                st.session_state["return_flights"] = []
                st.session_state["is_next_day_fallback"] = False

            st.session_state["origin_val"] = origin_input
            st.session_state["dest_val"] = dest_input
            st.session_state["date_val"] = flight_date
            st.session_state["date_range_end_val"] = flight_date_end
            st.rerun()
        except Exception as e:
            st.sidebar.error(f"Search failed: {e}")


def format_flight_dataframe(raw_list):
    if not raw_list:
        return pd.DataFrame()
    df = pd.DataFrame(raw_list)
    dep_dt = pd.to_datetime(df["Departure"])
    arr_dt = pd.to_datetime(df["Arrival"])
    df["Departure Date"] = dep_dt.dt.strftime("%m-%d-%y")
    df["Departure Time"] = dep_dt.dt.strftime("%H:%M")
    df["Arrival Date"] = arr_dt.dt.strftime("%m-%d-%y")
    df["Arrival Time"] = arr_dt.dt.strftime("%H:%M")
    return df


def create_round_trip_combos(out_df, ret_df, airline_pairing="Any Airline Combo"):
    if out_df.empty or ret_df.empty:
        return pd.DataFrame()

    combos = []
    # Cap candidates to keep grid fast while providing thousands of pairs
    out_subset = out_df.sort_values(by="Price").head(80)
    ret_subset = ret_df.sort_values(by="Price").head(50)

    for _, out in out_subset.iterrows():
        for _, ret in ret_subset.iterrows():
            same_airline = out["Airline"].strip() == ret["Airline"].strip()
            if airline_pairing == "Same Airline Only" and not same_airline:
                continue

            tot_price = round(float(out["Price"]) + float(ret["Price"]), 2)
            combo_airline = (
                f"{out['Airline']}"
                if same_airline
                else f"{out['Airline']} + {ret['Airline']}"
            )

            combos.append(
                {
                    "Combo Airline": combo_airline,
                    "Price": tot_price,
                    "PriceFormatted": f"${tot_price:.2f}",
                    "Same Airline": "Yes" if same_airline else "No",
                    "Outbound Airline": out["Airline"],
                    "Outbound Flight": out["Flight"],
                    "Outbound Dep Date": out["Departure Date"],
                    "Outbound Dep Time": out["Departure Time"],
                    "Outbound Arr Time": out["Arrival Time"],
                    "Outbound Stops": out["Stops"],
                    "Outbound Duration": out["Duration"],
                    "Return Airline": ret["Airline"],
                    "Return Flight": ret["Flight"],
                    "Return Dep Date": ret["Departure Date"],
                    "Return Dep Time": ret["Departure Time"],
                    "Return Arr Time": ret["Arrival Time"],
                    "Return Stops": ret["Stops"],
                    "Return Duration": ret["Duration"],
                    "Outbound Raw Dep": out["Departure"],
                    "Return Raw Dep": ret["Departure"],
                    "Route": f"{out['Origin']} 🔁 {out['Destination']}",
                }
            )
    return pd.DataFrame(combos)


custom_grid_css = {
    ".ag-root-wrapper": {
        "border-radius": "16px",
        "border": "1px solid rgba(255, 255, 255, 0.85)",
        "box-shadow": "0 14px 30px rgba(15, 23, 42, 0.12)",
        "background": "rgba(255, 255, 255, 0.7)",
        "overflow": "hidden",
    },
    ".ag-header": {
        "background": (
            "linear-gradient(180deg, #ffffff 0%, #e2e8f0 100%) !important"
        ),
        "border-bottom": "2px solid #cbd5e1 !important",
        "box-shadow": (
            "inset 0 1px 0 #ffffff, 0 4px 8px rgba(15, 23, 42, 0.06)"
        ),
    },
    ".ag-header-cell-label": {
        "font-family": "'Inter', sans-serif !important",
        "font-weight": "800 !important",
        "font-size": "18px !important",
        "text-transform": "uppercase",
        "letter-spacing": "0.06em",
        "color": "#0f172a !important",
    },
    ".ag-row": {
        "background-color": "rgba(255, 255, 255, 0.55) !important",
        "border-bottom": "1px solid rgba(203, 213, 225, 0.55) !important",
    },
    ".ag-row-hover": {
        "background-color": "rgba(255, 255, 255, 0.95) !important",
        "box-shadow": "inset 0 0 0 1px rgba(148, 163, 184, 0.4)",
    },
}


def render_ag_grid(df_to_render, key_suffix=""):
    if AgGrid is None or GridOptionsBuilder is None:
        st.dataframe(df_to_render, use_container_width=True, height=480)
        return None

    gb = GridOptionsBuilder.from_dataframe(df_to_render)
    gb.configure_default_column(
        sortable=True,
        filter=True,
        resizable=True,
        cellStyle={
            "fontFamily": "'Inter', sans-serif",
            "fontSize": "16px",
            "fontWeight": "800",
            "display": "flex",
            "alignItems": "center",
        },
    )

    if "Price" in df_to_render.columns:
        gb.configure_column(
            "Price",
            cellStyle={
                "fontFamily": "'Inter', monospace",
                "fontWeight": "800",
                "fontSize": "18px",
                "color": "#0f2942",
                "backgroundColor": "#e8f4f8",
                "borderLeft": "1px solid rgba(15, 41, 66, 0.12)",
                "borderRight": "1px solid rgba(15, 41, 66, 0.12)",
            },
        )

    for dur_col in ["Duration", "Outbound Duration", "Return Duration"]:
        if dur_col in df_to_render.columns:
            gb.configure_column(
                dur_col,
                cellStyle={
                    "fontWeight": "800",
                    "fontSize": "16px",
                    "color": "#0f172a",
                    "fontFamily": "'Inter', monospace",
                },
            )

    gridOptions = gb.build()
    return AgGrid(
        df_to_render,
        gridOptions=gridOptions,
        custom_css=custom_grid_css,
        theme="alpine",
        fit_columns_on_grid_load=True,
        height=480,
        key=f"grid_{key_suffix}",
    )


# --- MAIN DISPLAY & FILTERING ---
active_trip_type = st.session_state.get("trip_type_val", "Round Trip")
outbound_raw = st.session_state.get("outbound_flights", st.session_state.get("flights", []))
return_raw = st.session_state.get("return_flights", [])

if not outbound_raw:
    st.info(
        "Welcome! Enter your departure and arrival cities/airports in the sidebar and click **Search Live Flights**.\n\n"
        "*(You can also run `python route_stack.py` in your terminal to pre-populate the cache.)*"
    )
else:
    out_df_raw = format_flight_dataframe(outbound_raw)
    ret_df_raw = format_flight_dataframe(return_raw)

    # --- SIDEBAR: FILTERS ---
    st.sidebar.markdown("---")
    st.sidebar.header("Filter Options")

    # Stops filter
    stop_options = ["All", "Non-stop (0 stops)", "≤1 stop"]
    stop_choice = st.sidebar.selectbox("Stops", stop_options)

    # Airline Pairing filter (for Round Trip)
    airline_pairing = "Any Airline Combo"
    if active_trip_type == "Round Trip":
        airline_pairing = st.sidebar.selectbox(
            "Airline Pairing",
            ["Any Airline Combo", "Same Airline Only"],
            index=0,
            help="Choose whether to allow different airlines for outbound and return legs or enforce the same airline.",
        )

    # Airlines filter (combined unique from available flights)
    all_airlines = set(out_df_raw["Airline"].dropna().unique())
    if not ret_df_raw.empty:
        all_airlines = all_airlines.union(set(ret_df_raw["Airline"].dropna().unique()))
    available_airlines = sorted(list(all_airlines))

    selected_airlines = st.sidebar.multiselect(
        "Airlines", available_airlines, default=available_airlines
    )

    # Latest Outbound Dep. Time filter
    dep_time_choice = st.sidebar.time_input(
        "Latest Outbound Dep.", value=pd.to_datetime("23:59").time()
    )

    # Apply base filters to Outbound
    filtered_out = out_df_raw.copy()
    if stop_choice == "Non-stop (0 stops)":
        filtered_out = filtered_out[filtered_out["Stops"] == 0]
    elif stop_choice == "≤1 stop":
        filtered_out = filtered_out[filtered_out["Stops"] <= 1]

    if dep_time_choice:
        filtered_out = filtered_out[
            pd.to_datetime(filtered_out["Departure"]).dt.time <= dep_time_choice
        ]

    if selected_airlines:
        filtered_out = filtered_out[filtered_out["Airline"].isin(selected_airlines)]

    # Apply base filters to Return
    filtered_ret = ret_df_raw.copy()
    if not filtered_ret.empty:
        if stop_choice == "Non-stop (0 stops)":
            filtered_ret = filtered_ret[filtered_ret["Stops"] == 0]
        elif stop_choice == "≤1 stop":
            filtered_ret = filtered_ret[filtered_ret["Stops"] <= 1]

        if selected_airlines:
            filtered_ret = filtered_ret[filtered_ret["Airline"].isin(selected_airlines)]

    # Dynamic Price slider & Sort options based on trip type
    if active_trip_type == "Round Trip" and not filtered_ret.empty:
        combos_df = create_round_trip_combos(
            filtered_out, filtered_ret, airline_pairing=airline_pairing
        )

        min_p = float(combos_df["Price"].min()) if not combos_df.empty else 0.0
        max_p = float(combos_df["Price"].max()) if not combos_df.empty else 1000.0

        if min_p < max_p:
            price_limit = st.sidebar.slider(
                "Max Price ($)",
                min_value=min_p,
                max_value=max_p,
                value=min(max_p, 500.0),
                step=5.0,
            )
        else:
            price_limit = max_p

        sort_by = st.sidebar.selectbox(
            "Sort By",
            [
                "Price (Low to High)",
                "Earliest Outbound Departure",
                "Earliest Return Departure",
                "Shortest Outbound Duration",
            ],
        )

        if not combos_df.empty:
            combos_df = combos_df[combos_df["Price"] <= price_limit]
            if sort_by == "Price (Low to High)":
                combos_df = combos_df.sort_values(by="Price", ascending=True)
            elif sort_by == "Earliest Outbound Departure":
                combos_df = combos_df.sort_values(by="Outbound Raw Dep", ascending=True)
            elif sort_by == "Earliest Return Departure":
                combos_df = combos_df.sort_values(by="Return Raw Dep", ascending=True)
            elif sort_by == "Shortest Outbound Duration":
                combos_df = combos_df.sort_values(by="Outbound Duration", ascending=True)
    else:
        combos_df = pd.DataFrame()
        min_p = float(filtered_out["Price"].min()) if not filtered_out.empty else 0.0
        max_p = float(filtered_out["Price"].max()) if not filtered_out.empty else 1000.0

        if min_p < max_p:
            price_limit = st.sidebar.slider(
                "Max Price ($)",
                min_value=min_p,
                max_value=max_p,
                value=min(max_p, 500.0),
                step=5.0,
            )
        else:
            price_limit = max_p

        sort_by = st.sidebar.selectbox(
            "Sort By", ["Price (Low to High)", "Earliest Departure", "Shortest Duration"]
        )

        if not filtered_out.empty:
            filtered_out = filtered_out[filtered_out["Price"] <= price_limit]
            if sort_by == "Price (Low to High)":
                filtered_out = filtered_out.sort_values(by="Price", ascending=True)
            elif sort_by == "Earliest Departure":
                filtered_out = filtered_out.sort_values(by="Departure", ascending=True)
            elif sort_by == "Shortest Duration":
                filtered_out = filtered_out.sort_values(by="Duration", ascending=True)

    # Header & Status
    cur_orig = st.session_state.get("origin_val", "Origin")
    cur_dest = st.session_state.get("dest_val", "Destination")
    cur_date = st.session_state.get("date_val", "")
    eff_ret_date = st.session_state.get("return_date_val", str(cur_date))
    is_next_day = st.session_state.get("is_next_day_fallback", False)

    if active_trip_type == "Round Trip":
        st.subheader(
            f"Results for - **{cur_orig}** 🔁 **{cur_dest}** (Outbound: `{cur_date}`, Return: `{eff_ret_date}`)"
        )
        if is_next_day:
            st.info(
                f"ℹ️ **Next-Day Return Active:** No same-day return flights were found after the earliest return cutoff. "
                f"Showing next-day return flights for **{eff_ret_date}**, sorted by earliest departure."
            )

        # Metrics Row for Round Trip
        m1, m2, m3, m4 = st.columns(4)
        with m1:
            st.metric(
                "Total Matches",
                len(combos_df),
                f"{len(filtered_out)} out & {len(filtered_ret)} ret",
            )
        with m2:
            if not combos_df.empty:
                cheapest_val = combos_df["Price"].min()
                st.metric("Lowest Fare", f"${cheapest_val:.2f}")
            else:
                st.metric("Lowest Fare", "N/A")
        with m3:
            nonstop_both = (
                len(
                    combos_df[
                        (combos_df["Outbound Stops"] == 0)
                        & (combos_df["Return Stops"] == 0)
                    ]
                )
                if not combos_df.empty
                else 0
            )
            st.metric("Non-stop Options", nonstop_both)
        with m4:
            if not combos_df.empty:
                avg_p = combos_df["Price"].mean()
                st.metric("Average Fare", f"${avg_p:.2f}")
            else:
                st.metric("Average Fare", "N/A")

        if combos_df.empty:
            st.warning("No round-trip combinations match your filter criteria. Try adjusting the sidebar filters.")
        else:
            best = combos_df.iloc[0]
            st.markdown(
                f"""
                    <div style="
                        font-size: 25px; 
                        font-weight: 600;
                        background: linear-gradient(135deg, rgba(255,255,255,0.85), rgba(241,245,249,0.75));
                        border-radius: 16px;
                        border-top: 4px solid dodgerblue;
                        border-left: 3.5px solid dodgerblue;
                        border-bottom: 1.5px solid rgba(15,23,42,0.12);
                        box-shadow: 0 10px 25px -5px rgba(15,23,42,0.12), inset 0 1px 0 #ffffff;
                        padding: 16px 22px;
                        margin-bottom: 20px;
                        font-family: 'Inter', sans-serif;
                        color: #0f172a;
                    ">
                            <strong>Optimal Fare Match</strong>
                        </div>
                        <div style="font-size: 24px; font-weight: 600;">
                            <strong style="font-weight: 800;">{best['Combo Airline']}</strong> ({'Same' if best['Same Airline'] == 'Yes' else 'Combo'}) 
                            \n <strong>&bull;</strong>   Outbound: <strong style="font-weight: 700;">{best['Outbound Flight']}</strong> ({best['Outbound Dep Time']} ➡️ {best['Outbound Arr Time']}, {best['Outbound Stops']} stops) \n &bull; 
                            Return: <strong style="font-weight: 700;">{best['Return Flight']}</strong> ({best['Return Dep Time']} ➡️ {best['Return Arr Time']}, {best['Return Stops']} stops) &mdash; 
                            <span style="font-family: 'JetBrains Mono', monospace; font-weight: 800; font-size: 18px; color: #0f2942;">{best['PriceFormatted']}</span>
                        </div>
                    </div>
                    """,
                unsafe_allow_html=True,
            )

            # Interactive Tabs for Round-Trip Combos, Outbound, and Return
            tab_combos, tab_outbound, tab_return = st.tabs(
                ["🔄 Round-Trip Comb", "🛫 Outbound Flts", "🛬 Return Flights"]
            )

            with tab_combos:
                combo_cols = [
                    "Combo Airline",
                    "PriceFormatted",
                    "Same Airline",
                    "Outbound Flight",
                    "Outbound Dep Date",
                    "Outbound Dep Time",
                    "Outbound Arr Time",
                    "Outbound Stops",
                    "Return Flight",
                    "Return Dep Date",
                    "Return Dep Time",
                    "Return Arr Time",
                    "Return Stops",
                ]
                df_combo_display = combos_df[combo_cols].rename(
                    columns={"PriceFormatted": "Price",
                            "Combo Airline": "Airln",
                            "Same Airline": "Same Air",
                            "Outbound Flight": "Out Flight",
                            "Return Flight": "Ret Flight",
                            "Outbound Dep Date": "Out Dep Date",
                            "Outbound Dep Time": "Out Dep Time",
                            "Outbound Arr Time": "Out Arr Time",
                            "Outbound Stops": "Out Stops",
                            "Return Dep Date": "Ret Dep Date",
                            "Return Dep Time": "Ret Dep Time",
                            "Return Arr Time": "Ret Arr Time",
                            "Return Stops": "Ret Stops"
                    }
                )
                render_ag_grid(df_combo_display, key_suffix="combos")

                csv_combos = combos_df.to_csv(index=False).encode("utf-8")
                st.download_button(
                    label="Download Flight Results as CSV",
                    data=csv_combos,
                    file_name=f"roundtrip_{cur_orig}_{cur_dest}_{cur_date}.csv",
                    mime="text/csv",
                )

            with tab_outbound:
                out_display_cols = [
                    "Airline",
                    "PriceFormatted",
                    "Route",
                    "Departure Date",
                    "Departure Time",
                    "Arrival Date",
                    "Arrival Time",
                    "Duration",
                    "Flight",
                    "Stops",
                ]
                df_out_display = filtered_out[out_display_cols].rename(
                    columns={
                        "PriceFormatted": "Price",
                        "Combo Airline": "Airln",
                        "Same Airline": "Same Air",
                        "Outbound Flight": "Out Flight",
                        "Return Flight": "Rt Flight",
                        "Outbound Dep Date": "Out Dp Date",
                        "Outbound Dep Time": "Out Dp Time",
                        "Outbound Arr Time": "Out Ar Time",
                        "Outbound Stops": "Out Stops",
                        "Return Dep Date": "Rt Dep Date",
                        "Return Dep Time": "Rt Dep Time",
                        "Return Arr Time": "Rt Arr Time",
                        "Return Stops": "Rt Stops"
                    }
                )
                render_ag_grid(df_out_display, key_suffix="outbound")

                csv_out = filtered_out.to_csv(index=False).encode("utf-8")
                st.download_button(
                    label="Download Outbound Flights as CSV",
                    data=csv_out,
                    file_name=f"outbound_{cur_orig}_{cur_dest}_{cur_date}.csv",
                    mime="text/csv",
                )

            with tab_return:
                ret_display_cols = [
                    "Airline",
                    "PriceFormatted",
                    "Route",
                    "Departure Date",
                    "Departure Time",
                    "Arrival Date",
                    "Arrival Time",
                    "Duration",
                    "Flight",
                    "Stops",
                ]
                df_ret_display = filtered_ret[ret_display_cols].rename(
                    columns={"PriceFormatted": "Price",
                            "Combo Airline": "Airln",
                            "Same Airline": "Same Air",
                            "Outbound Flight": "Out Flight",
                            "Return Flight": "Rt Flight",
                            "Outbound Dep Date": "Out Dp Date",
                            "Outbound Dep Time": "Out Dp Time",
                            "Outbound Arr Time": "Out Ar Time",
                            "Outbound Stops": "Out Stops",
                            "Return Dep Date": "Rt Dep Date",
                            "Return Dep Time": "Rt Dep Time",
                            "Return Arr Time": "Rt Arr Time",
                            "Return Stops": "Rt Stops"
                    }
                )
                render_ag_grid(df_ret_display, key_suffix="return")

                csv_ret = filtered_ret.to_csv(index=False).encode("utf-8")
                st.download_button(
                    label="Download Return Flights as CSV",
                    data=csv_ret,
                    file_name=f"return_{cur_dest}_{cur_orig}_{eff_ret_date}.csv",
                    mime="text/csv",
                )

    else:
        # One Way Display (exact original layout & styling)
        st.subheader(f"Results for - **{cur_orig}** ➡️ **{cur_dest}** on `{cur_date}`")

        # Metrics Row
        m1, m2, m3, m4 = st.columns(4)
        with m1:
            st.metric("Total Matches", len(filtered_out), f"{len(out_df_raw)} total retrieved")
        with m2:
            if not filtered_out.empty:
                cheapest_val = filtered_out["Price"].min()
                st.metric("Lowest Fare", f"${cheapest_val:.2f}")
            else:
                st.metric("Lowest Fare", "N/A")
        with m3:
            nonstop_cnt = len(filtered_out[filtered_out["Stops"] == 0])
            st.metric("Non-stop Options", nonstop_cnt)
        with m4:
            if not filtered_out.empty:
                avg_p = filtered_out["Price"].mean()
                st.metric("Average Fare", f"${avg_p:.2f}")
            else:
                st.metric("Average Fare", "N/A")

        if filtered_out.empty:
            st.warning("No flights match your filter criteria. Try adjusting the sidebar filters.")
        else:
            best = filtered_out.iloc[0]
            st.markdown(
                f"""
                    <div style="
                        background: linear-gradient(135deg, rgba(255,255,255,0.85), rgba(241,245,249,0.75));
                        border-radius: 16px;
                        border-top: 4px solid #ffffff;
                        border-left: 4px solid cornflowerblue;
                        border-bottom: 1.5px solid rgba(15,23,42,0.12);
                        box-shadow: 0 10px 25px -5px rgba(15,23,42,0.12), inset 0 1px 0 #ffffff;
                        padding: 16px 22px;
                        margin-bottom: 20px;
                        font-family: 'Montserrat', sans-serif;
                        color: #0f172a;
                    ">
                        <div style="font-size: 20px; font-weight: 800; letter-spacing: 0.03em; text-transform: uppercase; color: #475569; margin-bottom: 4px;">
                            Optimal Fare Match
                        </div>
                        <div style="font-size: 18px; font-weight: 500;">
                            <strong style="font-weight: 800;">{best['Airline']}</strong> ({best['Flight']}) &bull; 
                            Departs <strong style="font-weight: 700;">{best['Departure']}</strong>, Arrives <strong style="font-weight: 700;">{best['Arrival']}</strong> 
                            ({best['Duration']}, {best['Stops']} stops) &mdash; 
                            <span style="font-family: 'JetBrains Mono', monospace; font-weight: 800; font-size: 18px; color: #0f2942;">{best['PriceFormatted']}</span>
                        </div>
                    </div>
                    """,
                unsafe_allow_html=True,
            )

            display_cols = [
                "Airline",
                "PriceFormatted",
                "Route",
                "Departure Date",
                "Departure Time",
                "Arrival Date",
                "Arrival Time",
                "Duration",
                "Flight",
                "Stops",
            ]
            df_display = filtered_out[display_cols].rename(columns={"PriceFormatted": "Price"})

            render_ag_grid(df_display, key_suffix="oneway")

            csv_bytes = filtered_out.to_csv(index=False).encode("utf-8")
            st.download_button(
                label="Download Flight Results as CSV",
                data=csv_bytes,
                file_name=f"flights_{cur_orig}_{cur_dest}_{cur_date}.csv",
                mime="text/csv",
            )

st.markdown("---")
st.subheader("🏀 D1 Men's & Women's Basketball + Cheapest Flights")
st.caption(
    "Fixed trip rule: depart Las Vegas, arrive at least 3 hours before tipoff, "
    "and depart the game city at least 3 hours after tipoff."
)
game_radius = 25

basketball_col1, basketball_col2, basketball_col3, basketball_col4 = st.columns(4)
with basketball_col1:
    combined_max_price = st.slider(
        "Max Combined Price ($)",
        min_value=50,
        max_value=5000,
        value=500,
        step=25,
        key="combined_max_price",
    )
with basketball_col2:
    target_game_cities = st.multiselect(
        "Airport / Destination Cities",
        city_choices,
        default=[dest_input] if dest_input in city_choices else city_choices[:2],
        help="Vegas is always the departure city. Games within this radius are included.",
    )
with basketball_col3:
    divisions = st.multiselect(
        "Division",
        ["Men", "Women"],
        default=["Men", "Women"],
    )
with basketball_col4:
    combined_return_option = st.selectbox(
        "Return Flight",
        ["Same Day", "Next Day"],
        index=0,
    )

if combined_return_option == "Next Day":
    earliest_next_day_return = st.time_input(
        "Earliest Next-Day Return Time",
        value=datetime.strptime("06:00", "%H:%M").time(),
        help="Choose the earliest local departure time for next-day return flights.",
    )
else:
    earliest_next_day_return = datetime.strptime("06:00", "%H:%M").time()


@st.cache_data(ttl=3600)
def get_game_trip_fare(
    destination_city,
    game_date,
    tipoff_iso,
    selected_cabin,
    passenger_count,
    return_option="Same Day",
    earliest_next_day_time=None,
):
    tipoff = parse_tipoff_utc(tipoff_iso, destination_city)
    if tipoff is None:
        return None

    arrival_cutoff = tipoff - timedelta(hours=3)
    departure_cutoff = tipoff + timedelta(hours=3)

    outbound_flights = []
    for travel_date in (game_date - timedelta(days=1), game_date):
        outbound_flights.extend(
            fetch_flights(
                "Las Vegas",
                destination_city,
                str(travel_date),
                cabin=selected_cabin,
                adults=passenger_count,
                save_cache=False,
            )
        )

    valid_outbound = []
    for flight in outbound_flights:
        arrival = parse_iso_datetime(
            flight.get("Arrival", ""),
            destination_city,
        )
        departure = parse_iso_datetime(
            flight.get("Departure", ""),
            "Las Vegas",
        )
        if arrival is not None and arrival <= arrival_cutoff:
            valid_outbound.append(
                {
                    "flight": flight,
                    "departure": departure,
                    "arrival": arrival,
                    "price": float(flight.get("Price", 0) or 0),
                }
            )

    return_flights = []
    if return_option == "Next Day":
        return_dates = (game_date + timedelta(days=1),)
    else:
        return_dates = (game_date,)
    for travel_date in return_dates:
        return_flights.extend(
            fetch_flights(
                destination_city,
                "Las Vegas",
                str(travel_date),
                cabin=selected_cabin,
                adults=passenger_count,
                save_cache=False,
            )
        )

    valid_return = []
    for flight in return_flights:
        departure = parse_iso_datetime(
            flight.get("Departure", ""),
            destination_city,
        )
        arrival = parse_iso_datetime(
            flight.get("Arrival", ""),
            "Las Vegas",
        )
        if departure is not None:
            if return_option == "Next Day":
                if earliest_next_day_time is None:
                    earliest_next_day_time = datetime.strptime("06:00", "%H:%M").time()
                next_day_departure_cutoff = datetime.combine(
                    game_date + timedelta(days=1),
                    earliest_next_day_time,
                )
                return_is_valid = departure >= next_day_departure_cutoff
            else:
                return_is_valid = departure >= departure_cutoff
        else:
            return_is_valid = False

        if return_is_valid:
            valid_return.append(
                {
                    "flight": flight,
                    "departure": departure,
                    "arrival": arrival,
                    "price": float(flight.get("Price", 0) or 0),
                }
            )

    cheapest = None
    for outbound in valid_outbound:
        for ret in valid_return:
            total = outbound["price"] + ret["price"]
            if cheapest is None or total < cheapest["Cheapest Fare"]:
                cheapest = {
                    "Cheapest Fare": round(total, 2),
                    "Outbound Airline": outbound["flight"].get("Airline", ""),
                    "Outbound Flight": outbound["flight"].get("Flight", ""),
                    "Outbound Departure": outbound["flight"].get("Departure", ""),
                    "Outbound Arrival": outbound["flight"].get("Arrival", ""),
                    "Outbound Stops": outbound["flight"].get("Stops", ""),
                    "Return Airline": ret["flight"].get("Airline", ""),
                    "Return Flight": ret["flight"].get("Flight", ""),
                    "Return Departure": ret["flight"].get("Departure", ""),
                    "Return Arrival": ret["flight"].get("Arrival", ""),
                    "Return Stops": ret["flight"].get("Stops", ""),
                }
    return cheapest


if st.button("Find D1 Games and Cheapest Flights for Date Range", type="primary"):
    if flight_date > flight_date_end:
        st.warning("The start date must be on or before the end date.")
    elif not target_game_cities:
        st.warning("Select at least one airport/destination city.")
    elif not divisions:
        st.warning("Select Men's and/or Women's basketball.")
    else:
        day_count = (flight_date_end - flight_date).days + 1
        if day_count > 31:
            st.warning("Please keep basketball + flight searches to 31 days or fewer.")
        else:
            with st.spinner(
                f"Searching {day_count} dates, {len(target_game_cities)} cities, "
                "and both selected basketball divisions..."
            ):
                try:
                    games = get_games_for_date_range(
                        flight_date,
                        flight_date_end,
                        target_game_cities,
                        radius_miles=float(game_radius),
                        divisions=tuple(divisions),
                    )
                except Exception as e:
                    st.warning(f"Could not load basketball schedules: {e}")
                    games = []

                fare_lookup = {}
                progress = st.progress(0)
                unique_trip_searches = list(
                    {
                        (
                            game["Nearby Airport City"],
                            game["Date"],
                            game["Tipoff"],
                        )
                        for game in games
                    }
                )
                search_count = max(1, len(unique_trip_searches))
                completed = 0
                for destination_city, game_date_iso, tipoff_iso in unique_trip_searches:
                    key = (destination_city, game_date_iso, tipoff_iso)
                    try:
                        fare_lookup[key] = get_game_trip_fare(
                            destination_city,
                            datetime.strptime(game_date_iso, "%Y-%m-%d").date(),
                            tipoff_iso,
                            cabin,
                            adults,
                            combined_return_option,
                            earliest_next_day_return,
                        )
                    except Exception as e:
                        fare_lookup[key] = {"Error": str(e)}
                    completed += 1
                    progress.progress(completed / search_count)

                if games:
                    combined_rows = []
                    for game in games:
                        search_key = (
                            game["Nearby Airport City"],
                            game["Date"],
                            game["Tipoff"],
                        )
                        fare = fare_lookup.get(search_key)
                        row = dict(game)
                        if fare and "Cheapest Fare" in fare:
                            row["Cheapest Flight Fare"] = fare["Cheapest Fare"]
                            row["Outbound Airline"] = fare["Outbound Airline"]
                            row["Outbound Flight"] = fare["Outbound Flight"]
                            row["Outbound Departure"] = fare["Outbound Departure"]
                            row["Outbound Arrival"] = fare["Outbound Arrival"]
                            row["Outbound Stops"] = fare["Outbound Stops"]
                            row["Return Airline"] = fare["Return Airline"]
                            row["Return Flight"] = fare["Return Flight"]
                            row["Return Departure"] = fare["Return Departure"]
                            row["Return Arrival"] = fare["Return Arrival"]
                            row["Return Stops"] = fare["Return Stops"]
                        elif fare and "Error" in fare:
                            row["Cheapest Flight Fare"] = None
                            row["Cheapest Flight"] = f"Error: {fare['Error']}"
                        else:
                            row["Cheapest Flight Fare"] = None
                            row["Cheapest Flight"] = "No flight found"

                        combined_rows.append(row)

                    combined_df = pd.DataFrame(combined_rows)
                    if "Cheapest Flight Fare" in combined_df:
                        combined_df = combined_df[
                            combined_df["Cheapest Flight Fare"].fillna(
                                float("inf")
                            )
                            <= combined_max_price
                        ]
                    if "Cheapest Flight Fare" in combined_df:
                        combined_df = combined_df.sort_values(
                            by=["Cheapest Flight Fare", "Distance Miles"],
                            na_position="last",
                        )

                    st.success(
                        f"Found {len(combined_df)} D1 basketball games "
                        f"within {game_radius} miles."
                    )
                    st.dataframe(combined_df, use_container_width=True)
                    st.download_button(
                        "Download Games and Cheapest Flights as CSV",
                        data=combined_df.to_csv(index=False).encode("utf-8"),
                        file_name=(
                            f"d1_games_{flight_date}_{flight_date_end}.csv"
                        ),
                        mime="text/csv",
                    )
                else:
                    st.info(
                        "No D1 men's or women's games were found for the "
                        "selected dates and airport cities."
                    )
