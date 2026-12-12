"""Control the Roborock vacuum.

Commands go to the robot over the local network (python-roborock). The
robot's state (idle, cleaning, returning, docked, ...) is read from Home
Assistant, which is more reliable for polling.
"""
import asyncio
import logging

import requests
from roborock import DeviceData, HomeDataProduct, RoborockCommand, UserData
from roborock.version_1_apis import RoborockLocalClientV1, RoborockMqttClientV1
from roborock.web_api import RoborockApiClient

from const import (
    CREDENTIALS,
    DOCK_FLOOR,
    FLOOR_MAP_REFERENCE,
    HOME_ASSISTANT_API_KEY,
    HOME_ASSISTANT_PORT,
    HOME_ASSISTANT_TIMEOUT,
    HOME_ASSISTANT_URL,
    JSON_FILE_PATH,
    POSITION_DATA,
    ROBOROCK_AUTH,
    ROOMS_DATA,
    STATE_POLL_INTERVAL,
    VACUUM_ENTITY_ID,
)
from utils import load_json, save_json, state_matches

logger = logging.getLogger(__name__)


class Vacuum:
    def __init__(
        self,
        credentials: str,
        auth: str,
        positions: str,
        rooms: str,
        entity_id: str = VACUUM_ENTITY_ID,
    ):
        """``credentials``, ``auth``, ``positions`` and ``rooms`` are paths to JSON files."""
        self.credentials = load_json(credentials)
        self.auth_path = auth
        self.auth = load_json(auth)
        self.user_data = None  # set by login(); the cached auth file may be empty
        self.position_data = load_json(positions)
        self.rooms = load_json(rooms)
        self.api = None
        self.home_data = None
        self.device_data = None
        self.map_floor = DOCK_FLOOR
        self.entity_id = entity_id
        self.is_available = True  # Flag to check if the vacuum is available

    def get_availability(self) -> bool:
        return self.is_available

    # --- State (Home Assistant) ----------------------------------------------

    def get_vacuum_status(self) -> str:
        """Return the vacuum state from Home Assistant (idle, cleaning, docked, ...)."""
        url = f"{HOME_ASSISTANT_URL}:{HOME_ASSISTANT_PORT}/api/states/{self.entity_id}"
        headers = {
            "Authorization": f"Bearer {HOME_ASSISTANT_API_KEY}",
            "content-type": "application/json",
        }
        response = requests.get(url, headers=headers, timeout=HOME_ASSISTANT_TIMEOUT)
        response.raise_for_status()
        return response.json()["state"]

    async def refresh_vacuum_state(self, state: str) -> None:
        """Poll Home Assistant until the vacuum reaches ``state``.

        ``state`` can list several states, e.g. ``"idle, paused"``. Typical use:
        idle/paused means "arrived at the target point", cleaning means "on the
        way", returning means "room finished". Network errors are logged and
        retried instead of aborting the whole run.
        """
        while True:
            try:
                current_state = self.get_vacuum_status()
            except (requests.RequestException, KeyError, ValueError) as e:
                logger.warning("Could not read vacuum state from Home Assistant: %s", e)
            else:
                if state_matches(state, current_state):
                    return
            await asyncio.sleep(STATE_POLL_INTERVAL)

    # --- Login ---------------------------------------------------------------

    async def login(self) -> None:
        """Log in to Roborock and connect to the robot over the local network."""
        try:
            # Try the cached login information first
            self.auth = load_json(self.auth_path)
            self.user_data = UserData.from_dict(self.auth)
            self.home_data = await RoborockApiClient(
                username=self.credentials["email"]
            ).get_home_data_v2(user_data=self.user_data)
        except Exception as e:
            logger.info("Cached Roborock login failed (%s), logging in with password", e)
            await self.credentials_login()
            self.auth = load_json(self.auth_path)
            self.user_data = UserData.from_dict(self.auth)
            self.home_data = await RoborockApiClient(
                username=self.credentials["email"]
            ).get_home_data_v2(user_data=self.user_data)

        if not self.home_data.devices:
            raise RuntimeError("No device found on this Roborock account")
        # Use the first robot on the account
        device = self.home_data.devices[0]
        product_info: dict[str, HomeDataProduct] = {
            product.id: product for product in self.home_data.products
        }
        model = product_info[device.product_id].model
        # Ask the cloud (MQTT) for the robot's local IP, then talk to it locally
        self.device_data = DeviceData(device, model)
        mqtt_client = RoborockMqttClientV1(self.user_data, self.device_data)
        networking = await mqtt_client.get_networking()
        if networking is None:
            raise RuntimeError("Could not get the vacuum's local IP address")
        local_device_data = DeviceData(device, model, networking.ip)
        self.api = RoborockLocalClientV1(local_device_data)

    async def credentials_login(self) -> None:
        """Log in with email + password and cache the token in the auth file."""
        web_api = RoborockApiClient(username=self.credentials["email"])
        user_data = await web_api.pass_login(password=str(self.credentials["password"]))
        save_json(self.auth_path, user_data.as_dict())

    async def refresh_rooms(self) -> None:
        """Save the room (segment) mapping of the current map to ``jsons/rooms.json``."""
        rooms_data_raw = await self.api.get_room_mapping()
        save_json(f"{JSON_FILE_PATH}/rooms.json", rooms_data_raw, default=lambda o: o.__dict__)

    # --- Movement ------------------------------------------------------------

    def _point(self, name: str) -> list:
        """Return ``[x, y]`` of a named point (dock, waiting, elevator, recognition) on the current floor."""
        point = self.position_data[str(self.map_floor)][name]
        return [point["x"], point["y"]]

    async def goto_point(self, name: str) -> None:
        await self.send(RoborockCommand.APP_GOTO_TARGET, self._point(name))

    async def move_to_recognition_position(self) -> None:
        """Move to the spot where the robot can see whether the elevator door is open."""
        await self.goto_point("recognition")

    async def move_to_transition_point(self) -> None:
        """Move to the waiting spot in front of the elevator."""
        await self.goto_point("waiting")

    async def enter_elevator(self) -> None:
        await self.goto_point("elevator")

    async def exit_elevator(self, target_floor: int) -> None:
        """Leave the elevator and switch the robot to ``target_floor``'s map.

        The robot still uses the previous floor's map, so it drives to that
        floor's recognition point (which lies outside the elevator), then the
        map is changed.
        """
        if target_floor == -2:
            return  # B2 support is still being developed

        try:
            await self.goto_point("recognition")
        except Exception:
            logger.exception("Goto error while exiting the elevator")
            await asyncio.sleep(2)
        await asyncio.sleep(15)
        await self.refresh_vacuum_state("idle, paused")
        try:
            await asyncio.sleep(4)
            await self.api.load_multi_map(FLOOR_MAP_REFERENCE[str(target_floor)])
            await asyncio.sleep(2)
            self.map_floor = target_floor
        except Exception:
            logger.exception("Map change error")
            await asyncio.sleep(2)

    async def send(self, command: RoborockCommand, params: list) -> None:
        """Send a raw command to the vacuum."""
        await self.api.send_command(command, params=params)

    async def stop(self) -> None:
        await self.send(RoborockCommand.APP_STOP, params=[])
        self.is_available = True

    def get_map_floor(self) -> int:
        return self.map_floor


def build_vacuum() -> Vacuum:
    """Create a ``Vacuum`` using the default file locations from ``const.py``."""
    return Vacuum(
        credentials=f"{JSON_FILE_PATH}/{CREDENTIALS}",
        auth=f"{JSON_FILE_PATH}/{ROBOROCK_AUTH}",
        positions=f"{JSON_FILE_PATH}/{POSITION_DATA}",
        rooms=f"{JSON_FILE_PATH}/{ROOMS_DATA}",
    )
