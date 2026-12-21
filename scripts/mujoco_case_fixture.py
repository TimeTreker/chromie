"""Restore the dedicated local MuJoCo fixture between independent live cases.

This runs inside the paired runtime container, which owns the simulator client.
It receives no user text, expected outcomes or scenario identifiers.
"""

from __future__ import annotations

import asyncio
import json
import math
import os
from typing import Any


def marker_positions(scene: dict[str, Any]) -> dict[str, tuple[float, float]]:
    positions = {
        obj["object_ref"]: (float(obj["distance_m"]), float(obj["bearing_rad"]))
        for obj in scene["objects"]
    }
    if not positions or len(positions) != len(scene["objects"]) or not all(
        math.isfinite(distance) and distance >= 0 and math.isfinite(bearing)
        for distance, bearing in positions.values()
    ):
        raise RuntimeError("Missing, duplicate or invalid MuJoCo marker positions")
    return positions


def check_positions(reference: dict[str, tuple[float, float]], scene: dict[str, Any]) -> None:
    """Allow a settling tick (one centimetre and 0.01 radian) after the home keyframe."""
    actual = marker_positions(scene)
    if reference.keys() != actual.keys() or any(
        abs(actual[key][0] - distance) > 0.01
        or abs(math.remainder(actual[key][1] - bearing, math.tau)) > 0.01
        for key, (distance, bearing) in reference.items()
    ):
        raise RuntimeError("MuJoCo scene differs from the initial case after reset")


async def _snapshot(
    session: Any, robot: Any, *, scene: dict[str, Any] | None = None
) -> dict[str, Any]:
    status = (await session.call_tool("soridormi.robot.get_status", {})).structuredContent
    if not status or not (
        status.get("mode") == "sim" and status.get("standing") is True
        and status.get("safe_idle") is True and status.get("activity_idle") is True
        and status.get("active_task", False) is None and status.get("active_lanes") == {}
        and status.get("emergency_stop") is False and status.get("fallen") is False
    ):
        raise RuntimeError("MuJoCo fixture requires a standing, safe, idle simulator")
    attention = (await session.call_tool("soridormi.attention.status", {})).structuredContent
    if not attention or attention.get("active") is not False:
        raise RuntimeError("MuJoCo fixture requires inactive sustained attention")
    if scene is None:
        scene = robot.observe_scene()
    if scene.get("mocked_simulation") is not True or scene.get("source_kind") != "mujoco_scene_marker":
        raise RuntimeError("Expected MuJoCo scene markers")
    marker_positions(scene)
    generation = robot.read_state().reset_count
    if type(generation) is not int:
        raise RuntimeError("Simulator reset count unavailable")
    return {"status": status, "attention_active": False, "scene": scene, "reset_count": generation}


async def restore_fixture(session: Any, robot: Any) -> dict[str, Any]:
    before = await _snapshot(session, robot)
    robot.reset()
    # Both get_status and read_state advance MuJoCo. Capture the restored
    # pose first, then verify the post-reset idle state and generation.
    after = await _snapshot(session, robot, scene=robot.observe_scene())
    if after["reset_count"] != before["reset_count"] + 1:
        raise RuntimeError("Expected exactly one simulator reset")
    return {"before": before, "after": after}


async def main() -> None:
    if (os.getenv("SORIDORMI_BACKEND"), os.getenv("SIM_HOST"), os.getenv("SIM_PORT")) != (
        "sim", "127.0.0.1", "5555"
    ):
        raise RuntimeError("Only the local, dedicated Soridormi simulator is supported")

    import httpx
    from mcp import ClientSession
    from mcp.client.streamable_http import streamable_http_client
    from soridormi_runtime.backends.sim import SimRobot

    async with httpx.AsyncClient(trust_env=False, timeout=10) as client:
        async with streamable_http_client("http://127.0.0.1:8000/mcp", http_client=client) as (read, write, _):
            async with ClientSession(read, write) as session:
                await session.initialize()
                robot = SimRobot("127.0.0.1", 5555)
                try:
                    print(json.dumps(await restore_fixture(session, robot)))
                finally:
                    robot.client.close()


if __name__ == "__main__":
    asyncio.run(main())
