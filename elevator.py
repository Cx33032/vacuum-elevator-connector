"""Control the home elevator through Mijia IoT switches.

Each floor's call button is wired to a Xiaomi smart switch. "Pressing" a
button means toggling the switch that is named after that floor.
"""
import logging
import os
import time

from mijiaAPI import get_device_info, mijiaAPI, mijiaDevice

from const import (
    CREDENTIALS,
    DEV_INFO_PATH,
    DEVICES_LIST,
    ELEVATOR_DEVICE_ID,
    ELEVATOR_SWITCH_NAME_SUFFIX,
    JSON_FILE_PATH,
    MIJIA_AUTH,
    SWITCH_MODEL_ID,
)
from utils import load_json, qr_code_login, save_json

logger = logging.getLogger(__name__)


class Elevator:
    def __init__(
        self,
        credentials: str,
        auth: str,
        devices: str,
        elevator_did: str,
        dev_info: str,
        model: str = SWITCH_MODEL_ID,
    ):
        """All arguments except ``model`` are paths to JSON files."""
        self.credentials = load_json(credentials)
        self.auth_path = auth
        self.auth = load_json(auth)
        self.devices = load_json(devices)
        self.elevator_did = load_json(elevator_did)
        self.dev_info = load_json(dev_info)
        self.model = model

        try:
            self.api = mijiaAPI(self.auth)
        except Exception as e:
            # The saved token is missing or invalid: ask for a new QR code login.
            logger.warning("Mijia auth invalid (%s), starting QR code login", e)
            self.auth = qr_code_login(self.auth_path)
            self.api = mijiaAPI(self.auth)

    def get_floor_did(self, floor: int) -> str:
        """Return the Mijia device id of the switch that calls ``floor``."""
        name = f"{floor}{ELEVATOR_SWITCH_NAME_SUFFIX}"
        for elevator in self.elevator_did:
            if elevator.get("name") == name:
                return elevator["did"]
        raise ValueError(
            f"No elevator switch named '{name}' in {JSON_FILE_PATH}/{ELEVATOR_DEVICE_ID}. "
            "Run `python elevator.py` to refresh the device list."
        )

    def click_floor(self, target_floor: int) -> None:
        """Press the elevator button of ``target_floor`` (toggle its switch)."""
        device = mijiaDevice(
            api=self.api,
            dev_info=self.dev_info,
            did=self.get_floor_did(target_floor),
            sleep_time=2,
        )
        device.run_action("toggle")

    def get_device_details(self) -> None:
        """Download the switch model's spec into ``dev_info/<model>.json``."""
        info = get_device_info(self.model)
        os.makedirs(DEV_INFO_PATH, exist_ok=True)
        save_json(f"{DEV_INFO_PATH}/{self.model}.json", info)
        self.dev_info = info

    def refresh_device_list(self) -> None:
        """Fetch every device on the Mijia account into ``jsons/devices.json``."""
        devices = self.api.get_devices_list()["list"]
        save_json(f"{JSON_FILE_PATH}/{DEVICES_LIST}", devices)
        self.devices = devices

    def refresh_floor_list(self) -> None:
        """Keep only the elevator switches and save them to ``jsons/elevator_did.json``."""
        elevator_did_list = [
            {"name": device["name"], "did": device["did"]}
            for device in self.devices
            if device.get("model") == self.model
        ]
        save_json(f"{JSON_FILE_PATH}/{ELEVATOR_DEVICE_ID}", elevator_did_list)
        self.elevator_did = elevator_did_list


def build_elevator(model: str = SWITCH_MODEL_ID) -> Elevator:
    """Create an ``Elevator`` using the default file locations from ``const.py``."""
    return Elevator(
        credentials=f"{JSON_FILE_PATH}/{CREDENTIALS}",
        auth=f"{JSON_FILE_PATH}/{MIJIA_AUTH}",
        devices=f"{JSON_FILE_PATH}/{DEVICES_LIST}",
        elevator_did=f"{JSON_FILE_PATH}/{ELEVATOR_DEVICE_ID}",
        dev_info=f"{DEV_INFO_PATH}/{model}.json",
        model=model,
    )


if __name__ == "__main__":
    # One-time setup: log in to Mijia and discover the elevator switches.
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    elevator = build_elevator()
    logger.info("Switch model: %s", elevator.model)
    elevator.refresh_device_list()
    elevator.refresh_floor_list()
    logger.info("Found %d elevator switches: %s", len(elevator.elevator_did),
                ", ".join(e["name"] for e in elevator.elevator_did))
    time.sleep(1)
