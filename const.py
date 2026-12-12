"""Project-wide configuration.

Values that are specific to your home (Home Assistant address, API key, ...)
can be overridden with environment variables so you don't have to edit this
file or commit secrets.
"""
import os

# --- Home Assistant -----------------------------------------------------------
HOME_ASSISTANT_URL = os.environ.get("HOME_ASSISTANT_URL", "http://192.168.50.218")
HOME_ASSISTANT_PORT = os.environ.get("HOME_ASSISTANT_PORT", "8123")
HOME_ASSISTANT_API_KEY = os.environ.get("HOME_ASSISTANT_API_KEY", "HOME_ASSISTANT_API_KEY")
VACUUM_ENTITY_ID = os.environ.get("VACUUM_ENTITY_ID", "vacuum.g20s_ultra")
HOME_ASSISTANT_TIMEOUT = 10  # seconds per HTTP request
STATE_POLL_INTERVAL = 5  # seconds between two vacuum state checks

# --- Elevator (Mijia IoT switch) ----------------------------------------------
SWITCH_MODEL_ID = "giot.switch.v51ksm"
# Each floor button is a separate switch named "<floor>" + this suffix in the
# Mijia app, e.g. "1楼电梯", "2楼电梯".
ELEVATOR_SWITCH_NAME_SUFFIX = "楼电梯"

# --- File locations -----------------------------------------------------------
JSON_FILE_PATH = "jsons"
DEV_INFO_PATH = "dev_info"
LEVELS_DATA_PATH = "level"

MIJIA_AUTH = "auth_mijia.json"
ROBOROCK_AUTH = "auth_roborock.json"
CREDENTIALS = "credentials.json"
DEVICES_LIST = "devices.json"
ELEVATOR_DEVICE_ID = "elevator_did.json"
POSITION_DATA = "positions.json"
ROOMS_DATA = "rooms_f.json"

# --- House layout & timings ---------------------------------------------------
DOCK_FLOOR = 1
FLOOR_MINIMUM = 1  # Need to CHANGE in the future (basement support)
FLOOR_MAXIMUM = 3
MOP_WASHING_TIME = 240  # seconds
DUST_COLLECTING_TIME = 20  # seconds

# Floor number -> index of the saved map in the Roborock app (multi-map).
FLOOR_MAP_REFERENCE = {
    "3": 2,
    "2": 1,
    "1": 0,
}
