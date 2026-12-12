"""Multi-floor cleaning routine: take the elevator, clean rooms, come back.

Run ``python sweep.py --help`` for the command line options.
"""
import argparse
import asyncio
import logging

from roborock import RoborockCommand

from const import DOCK_FLOOR, DUST_COLLECTING_TIME, MOP_WASHING_TIME
from elevator import Elevator, build_elevator
from utils import refresh_vacuum_state
from vacuum import Vacuum, build_vacuum

logger = logging.getLogger(__name__)


async def goto_level(vacuum: Vacuum, elevator: Elevator, current_level: int, target_level: int) -> None:
    """Ride the elevator from ``current_level`` to ``target_level``."""
    if current_level == target_level:
        return

    logger.info("Currently at Level %s. On the way to Level %s", current_level, target_level)

    # Call the elevator and wait in front of it
    await vacuum.send(RoborockCommand.APP_STOP, params=[])
    await asyncio.sleep(5)
    elevator.click_floor(current_level)
    await vacuum.move_to_recognition_position()
    await asyncio.sleep(30)
    await refresh_vacuum_state(vacuum, "idle, paused")
    await vacuum.move_to_transition_point()
    await asyncio.sleep(30)
    await refresh_vacuum_state(vacuum, "idle, paused")
    await asyncio.sleep(15)

    # Enter the elevator (twice, in case the first attempt stops short)
    for _ in range(2):
        await vacuum.enter_elevator()
        await asyncio.sleep(25)
        await refresh_vacuum_state(vacuum, "idle, paused")
        await asyncio.sleep(10)

    elevator.click_floor(current_level)

    # Move to the destination floor (about 10 s per floor plus door time)
    elevator.click_floor(target_level)
    await asyncio.sleep(10 * abs(current_level - target_level) + 30)
    await vacuum.exit_elevator(target_level)

    await asyncio.sleep(2)
    elevator.click_floor(target_level)
    logger.info("Arrived at Level %s", target_level)


async def clean_room(vacuum: Vacuum, floor: int, segment_id: int) -> None:
    """Start cleaning one room (segment) on the current map."""
    await vacuum.send(RoborockCommand.APP_STOP, params=[])
    await asyncio.sleep(2)

    try:
        await vacuum.send(RoborockCommand.APP_SEGMENT_CLEAN, params=[segment_id])
    except Exception:
        logger.exception("App start error")

    logger.info("Start to clean Level %s, Room %s", floor, segment_id)


async def wash_mop(vacuum: Vacuum) -> None:
    await vacuum.send(RoborockCommand.APP_START_WASH, params=[])
    await asyncio.sleep(MOP_WASHING_TIME)
    await vacuum.send(RoborockCommand.APP_STOP_WASH, params=[])


async def return_to_base(vacuum: Vacuum, elevator: Elevator, current_floor: int) -> None:
    """Go back to the dock floor, dock, wash the mop and empty the dust bin."""
    await goto_level(vacuum=vacuum, elevator=elevator, current_level=current_floor, target_level=DOCK_FLOOR)

    try:
        logger.info("Returning to the dock")
        await vacuum.send(RoborockCommand.APP_CHARGE, params=[])
        await refresh_vacuum_state(vacuum, "docked")

        logger.info("Start to wash the mop")
        await wash_mop(vacuum)
        await asyncio.sleep(3)

        logger.info("Start to collect the dust")
        await vacuum.send(RoborockCommand.APP_START_COLLECT_DUST, params=[])
        await asyncio.sleep(DUST_COLLECTING_TIME)
        await vacuum.send(RoborockCommand.APP_STOP_COLLECT_DUST, params=[])
    except Exception:
        logger.exception("Return error")


async def sweep_main(vacuum: Vacuum, elevator: Elevator, floor: int, clean_segment_id_list: list) -> None:
    """Clean ``floor``.

    ``clean_segment_id_list`` is a list of groups of segment ids, e.g.
    ``[[5], [3]]``. Each group is one trip: ride up, clean the rooms in the
    group, ride back down, dock and wash the mop.
    """
    logger.info("Starting to clean")
    await vacuum.login()
    await asyncio.sleep(2)

    elevator.click_floor(DOCK_FLOOR)
    await asyncio.sleep(1)
    elevator.click_floor(DOCK_FLOOR)

    logger.info("Washing the mop")
    await wash_mop(vacuum)

    for segment_ids in clean_segment_id_list:
        await goto_level(vacuum=vacuum, elevator=elevator, current_level=DOCK_FLOOR, target_level=floor)
        for segment_id in segment_ids:
            await clean_room(vacuum=vacuum, floor=floor, segment_id=segment_id)
            await refresh_vacuum_state(vacuum, "returning")
            try:
                # Very IMPORTANT, otherwise the robot can not change the map
                await vacuum.send(RoborockCommand.APP_STOP, params=[])
                await asyncio.sleep(3)
            except Exception:
                logger.exception("App stop error")
        await return_to_base(vacuum=vacuum, elevator=elevator, current_floor=floor)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Clean one floor using the elevator.")
    parser.add_argument("--floor", type=int, required=True, help="floor to clean, e.g. 2")
    parser.add_argument(
        "--segments",
        type=int,
        nargs="+",
        help="segment (room) ids to clean in a single trip; "
        "defaults to the groups listed for this floor in jsons/rooms_f.json",
    )
    return parser.parse_args()


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    args = parse_args()

    vacuum = build_vacuum()
    elevator = build_elevator()

    if args.segments:
        groups = [args.segments]
    else:
        groups = vacuum.rooms.get(str(args.floor))
        if not groups:
            raise SystemExit(f"No rooms configured for floor {args.floor} in jsons/rooms_f.json")

    asyncio.run(sweep_main(vacuum, elevator, args.floor, groups))


if __name__ == "__main__":
    main()
