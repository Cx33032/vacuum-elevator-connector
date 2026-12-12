# Elevator-Vacuum Connector

Let a Roborock robot vacuum clean every floor of a house by riding the home elevator on its own.

The robot docks on one floor. When you ask it to clean another floor, this program:

1. calls the elevator to the dock floor and drives the robot in front of the door,
2. drives the robot into the elevator and presses the target floor's button,
3. drives the robot out, switches it to that floor's saved map and cleans the rooms you picked,
4. rides back down, docks, washes the mop and empties the dust bin.

It was built and tested with a **Roborock G20S Ultra** and **Xiaomi `giot.switch.v51ksm`** smart switches.

## How it works

| Part | Talks to | Used for |
| --- | --- | --- |
| `vacuum.py` | Roborock cloud (login) and the robot on your LAN (python-roborock) | Sending commands: go to a point, clean a room, change map, dock, wash mop |
| `vacuum.py` | Home Assistant REST API | Reading the robot's state (`idle`, `cleaning`, `returning`, `docked`, ...) to know when a move has finished |
| `elevator.py` | Mijia cloud (mijiaAPI) | Toggling the smart switch wired to each floor's elevator button |
| `sweep.py` | both of the above | The full cleaning routine and the command line entry point |

## Hardware setup

Most home elevators can't be controlled remotely. The simplest workaround is to wire a smart switch in parallel with each floor's call button on the elevator panel, so that toggling the switch "presses" the button.

- Use one switch per floor (this project uses Xiaomi `giot.switch.v51ksm`).
- In the Mijia app, name each switch `<floor>楼电梯`, for example `1楼电梯`, `2楼电梯`, `3楼电梯`. The code finds the right switch by that name (the suffix is `ELEVATOR_SWITCH_NAME_SUFFIX` in `const.py`).
- In the Roborock app, save one map per floor (multi-map). Map order must match `FLOOR_MAP_REFERENCE` in `const.py` (by default floor 1 = map 0, floor 2 = map 1, floor 3 = map 2).

> Wiring anything into an elevator panel is at your own risk. Check your elevator's manual and local regulations, or ask a qualified technician.

## Requirements

- Python 3.11 or newer (required by python-roborock)
- A Home Assistant instance with the community [homeassistant-roborock](https://github.com/humbertogontijo/homeassistant-roborock) integration (install it through HACS)
- A Roborock account with the robot added, and a Mijia (Xiaomi Home) account with the switches added
- The computer running this program must be on the same local network as the robot

## Installation

```shell
git clone https://github.com/Cx33032/vacuum-elevator-connector.git
cd vacuum-elevator-connector
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
python -m pip install -r requirements.txt
```

The library versions are pinned on purpose: newer major versions of `mijiaAPI` and `python-roborock` removed classes this project uses.

## Configuration

Run every command from the repository root: data files are read from the relative folders `jsons/` and `dev_info/`.

### 1. Home Assistant

1. Create a long-lived access token in Home Assistant (your profile → Security → Long-lived access tokens). The steps are the same as in the [HASS.Agent guide](https://www.hass-agent.io/2.1/getting-started/initial-setup/).
2. Set the connection details, either as environment variables (recommended, keeps the token out of git) or by editing the defaults in `const.py`:

| Variable | Default | Meaning |
| --- | --- | --- |
| `HOME_ASSISTANT_URL` | `http://192.168.50.218` | Address of Home Assistant, without the port |
| `HOME_ASSISTANT_PORT` | `8123` | Port |
| `HOME_ASSISTANT_API_KEY` | placeholder | The long-lived access token |
| `VACUUM_ENTITY_ID` | `vacuum.g20s_ultra` | Entity id of the robot in Home Assistant |

```shell
export HOME_ASSISTANT_URL="http://192.168.1.10"
export HOME_ASSISTANT_API_KEY="eyJhbGciOi..."
```

### 2. Accounts (`jsons/credentials.json`)

```json
{
    "username": "your Mijia username",
    "email": "your Roborock account email",
    "password": "your Roborock account password"
}
```

Don't commit this file with real values.

- **Roborock**: the first run logs in with the email and password and caches the token in `jsons/auth_roborock.json`. Later runs reuse the token and only fall back to the password when it stops working.
- **Mijia**: the first run prints a QR code in the terminal. Scan it with the Mijia app; the token is saved to `jsons/auth_mijia.json`.

### 3. Discover the elevator switches

```shell
python elevator.py
```

This logs in to Mijia, saves all your devices to `jsons/devices.json`, and saves the switches of model `SWITCH_MODEL_ID` to `jsons/elevator_did.json`. Check that every floor appears with the right name.

The switch spec is read from `dev_info/giot.switch.v51ksm.json` (already included). For a different switch model, change `SWITCH_MODEL_ID` in `const.py` and download its spec with `Elevator.get_device_details()`.

### 4. Key coordinates (`jsons/positions.json`)

For each floor, give four points in the robot's map coordinates (millimetres, as used by the Roborock `app_goto_target` command):

| Point | Where it is |
| --- | --- |
| `dock` | The dock, or the robot's start point on that floor |
| `recognition` | A spot outside the elevator from which the robot waits, and where it drives to leave the elevator |
| `waiting` | Right in front of the elevator door |
| `elevator` | Inside the elevator car |

```json
{
    "2": {
        "dock":        {"x": 25500, "y": 26000},
        "waiting":     {"x": 25500, "y": 26500},
        "elevator":    {"x": 25500, "y": 27500},
        "recognition": {"x": 25500, "y": 26000}
    }
}
```

When the robot leaves the elevator it is still on the previous floor's map, so it drives to that floor's `recognition` point before the map is switched. Pick `recognition` points that are reachable from the elevator on every floor.

### 5. Rooms to clean (`jsons/rooms_f.json`)

Map each floor to a list of **trips**. Each trip is a list of room (segment) ids that are cleaned before the robot comes back down to dock and wash the mop:

```json
{
    "3": [[5]],
    "2": [[5], [3]],
    "1": [[1], [3], [4], [5], [6], [7]]
}
```

Here floor 2 makes two trips: room 5, back to the dock, then room 3. Put several ids in one list (`[[5, 3]]`) to clean them in a single trip.

To find segment ids, load the floor's map and call `Vacuum.refresh_rooms()`, which writes `jsons/rooms.json`. The files in `jsons/level/` are a human-readable reference of room names to segment ids for each floor.

### 6. Timings (`const.py`)

| Setting | Meaning |
| --- | --- |
| `DOCK_FLOOR` | Floor where the dock is |
| `MOP_WASHING_TIME` | Seconds the mop is washed before and after cleaning |
| `DUST_COLLECTING_TIME` | Seconds of dust collection after docking |
| `FLOOR_MAP_REFERENCE` | Floor → Roborock map index |
| `STATE_POLL_INTERVAL` | Seconds between two state checks in Home Assistant |

The waits in `sweep.goto_level` (30 s to reach a point, about 10 s per floor of elevator travel, ...) are tuned for one house; adjust them if your elevator is slower.

## Usage

Clean the rooms configured for floor 2 in `jsons/rooms_f.json`:

```shell
python sweep.py --floor 2
```

Clean rooms 5 and 3 on floor 3 in one trip:

```shell
python sweep.py --floor 3 --segments 5 3
```

Progress is logged to the terminal. Stay nearby the first few times to make sure the robot gets in and out of the elevator cleanly.

You can also drive the pieces from Python:

```python
import asyncio
from elevator import build_elevator
from vacuum import build_vacuum
from sweep import sweep_main

asyncio.run(sweep_main(build_vacuum(), build_elevator(), floor=2, clean_segment_id_list=[[5]]))
```

## Project structure

```
.
├── const.py                 # Settings: Home Assistant, file names, floors, timings
├── elevator.py              # Elevator class: presses floor buttons via Mijia switches; run it to discover switches
├── vacuum.py                # Vacuum class: Roborock login, movement, map change, state polling
├── sweep.py                 # Cleaning routine and command line entry point
├── utils.py                 # JSON helpers, Mijia QR login, state matching
├── gradio_mijia_login.py    # Mijia QR login that returns the QR code as an image, for a GUI
├── requirements.txt
├── dev_info/
│   └── giot.switch.v51ksm.json   # Spec of the smart switch (properties and actions)
└── jsons/
    ├── credentials.json     # Mijia username, Roborock email and password
    ├── auth_mijia.json      # Cached Mijia token (written by the program)
    ├── auth_roborock.json   # Cached Roborock token (written by the program)
    ├── devices.json         # All Mijia devices (written by elevator.py)
    ├── elevator_did.json    # Elevator switches: name and device id (written by elevator.py)
    ├── positions.json       # Key coordinates per floor
    ├── rooms_f.json         # Rooms to clean per floor, grouped into trips
    └── level/               # Room name → segment id reference per floor
```

## Troubleshooting

- **`No elevator switch named '2楼电梯'`**: run `python elevator.py` again and check the switch names in the Mijia app.
- **`Could not read vacuum state from Home Assistant`** repeating: check `HOME_ASSISTANT_URL`, the port, the token and `VACUUM_ENTITY_ID`. The program keeps retrying, so it resumes once Home Assistant answers.
- **The robot doesn't switch maps**: the robot must be stopped before a map change. Check `FLOOR_MAP_REFERENCE` against the map order in the Roborock app.
- **Roborock login fails**: delete the content of `jsons/auth_roborock.json` (leave `{}`) and check the email and password.
- **Mijia login fails**: replace `jsons/auth_mijia.json` with `{}` to get a new QR code.

## Limitations

- Basement floors are not supported yet (`B2` is skipped and `FLOOR_MINIMUM` is 1).
- Only the first robot on the Roborock account is used.
- Waits are fixed delays plus state polling, so very slow or busy elevators may need longer delays.

## License

This project is released under the GNU Affero General Public License v3.0; see [LICENSE](LICENSE). Please contact the author before any commercial use.

## References

- Home Assistant Roborock: <https://github.com/humbertogontijo/homeassistant-roborock>
- Roborock Python API: <https://github.com/Python-roborock/python-roborock>
- Mijia API: <https://github.com/Do1e/mijia-api>
