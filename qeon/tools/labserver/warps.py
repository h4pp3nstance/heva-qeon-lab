"""Portal warp domain: PortalWarps and open_warps (moved verbatim)."""

from __future__ import annotations

import json
import threading
import time
from pathlib import Path

from . import constants as _constants
from .constants import PORTAL_RADIUS_UNITS
from .fixture_data import entry_spawn
from .proto import parse_position_frame, unpack_position
from .session import log
from .shop import portal_state


class PortalWarps:
    """Server-driven [Potal] warps for the interactive lab.

    The Qeon client never sends a portal request: the original server watched
    the client's own position reports and answered a gate crossing with a fresh
    zone entry (0x15 spawn plus the container/ready pushes), which is what makes
    the client load the destination map. The lab responder mirrors that here:
    every decoded position report updates the tracked position, and crossing
    into a [Potal] type-0 gate region returns one generated zone-entry reply
    (built by the Node encoder from the live shop state and the destination
    zone's own spawn catalog). The reply rides on the client frame being
    answered, so no socket writes happen outside the connection's own loop.
    Firing is edge-triggered (outside -> inside): standing in a gate does not
    re-fire it, and leaving re-arms it, so gates and launchers can be reused.

    ``--self-warp PORTAL@SECONDS`` is the test hook: fire the named portal
    ``SECONDS`` after the world-entry position report, on the next client frame.
    """

    def __init__(self, worker, map_id: int, connection: int, log_path: Path, log_event,
                 state=None, self_warp: str | None = None, clock=time.monotonic,
                 radius: int = PORTAL_RADIUS_UNITS, map_state: dict | None = None):
        self.worker = worker
        self.map_id = map_id
        self.map_state = map_state
        if map_state is not None:
            map_state["map_id"] = map_id
        self.connection = connection
        self.state = state or (lambda: {})
        self.clock = clock
        self.radius = int(radius)
        self.position: str | None = None
        self.entry_at: float | None = None
        # (map_id, portal index) keys, not names: distinct gates share a
        # name in some MIFs and must arm/disarm independently.
        self.inside: set[tuple[int, int]] = set()
        self.self_warp = self.parse_self_warp(self_warp, map_id)
        self.self_warp_fired = False
        self.warp_log = log_path.open("x")
        self.log_event = log_event

    @staticmethod
    def parse_self_warp(value: str | None, map_id: int):
        if value is None:
            return None
        name, separator, seconds = value.partition("@")
        if not separator:
            raise ValueError(f"--self-warp wants PORTAL@SECONDS, got {value!r}")
        try:
            delay = float(seconds)
        except ValueError:
            raise ValueError(f"--self-warp wants PORTAL@SECONDS, got {value!r}") from None
        for portal in _constants.PORTALS_BY_MAP_ID.get(map_id, ()):
            if portal["name"] == name:
                return portal, delay
        raise ValueError(f"--self-warp: no portal {name!r} for mapId {map_id}")

    def answer(self, frame: dict) -> tuple[str, bytes] | None:
        packed = parse_position_frame(frame.get("logicalHex", ""))
        if packed is not None:
            self.position = packed
            if self.entry_at is None:
                self.entry_at = self.clock()
        self._sync_map()
        portal = self._due()
        if portal is None:
            return None
        return self._warp(portal)

    def warp_to(self, name: str) -> tuple[str, bytes] | None:
        """GM `!warp <name>`: fire a portal of the current map on demand."""
        self._sync_map()
        for portal in _constants.PORTALS_BY_MAP_ID.get(self.map_id, ()):
            if portal["name"] == name:
                return self._warp(portal)
        return None

    def _sync_map(self) -> None:
        # Other drivers move the player between maps without going through
        # this watcher (scroll-item warp in shop.py, GM !warp, persistence
        # map resume): they update the shared map_state, so adopt it here.
        # Without this the watcher kept testing the fixture-start map's
        # portals forever and Chico cannons (map 4) could never fire.
        if self.map_state is None:
            return
        current = self.map_state.get("map_id")
        if current is None or int(current) == self.map_id:
            return
        self.map_id = int(current)
        self.inside.clear()

    def _due(self):
        if self.self_warp is not None and not self.self_warp_fired:
            portal, delay = self.self_warp
            if self.entry_at is not None and self.clock() - self.entry_at >= delay:
                return portal
            return None
        if self.position is None:
            return None
        decoded = unpack_position(self.position)
        if decoded is None:
            return None
        x, z, y, _heading = decoded
        for index, portal in enumerate(_constants.PORTALS_BY_MAP_ID.get(self.map_id, ())):
            dx = x - portal["x"]
            dz = z - portal["z"]
            # 3D region, not an x/z cylinder: vertical-lift gates
            # (@UP_POTAL@, rows 190/191) share x/z with their arrival marker
            # ~27 m above the gate floor, so an x/z-only test would re-fire
            # the lift on every position report after landing.
            inside = (dx * dx + dz * dz <= self.radius * self.radius
                      and abs(y - portal["y"]) <= self.radius)
            key = (self.map_id, index)
            if not inside:
                # Leaving a gate re-arms it: launchers and gates can be used
                # again on the next crossing without a session restart.
                self.inside.discard(key)
                continue
            if key not in self.inside:
                self.inside.add(key)
                return portal
        return None

    def _warp(self, portal) -> tuple[str, bytes] | None:
        origin = self.map_id
        position = self.position
        mode = portal.get("mode", "entry")
        try:
            if mode == "link":
                # Native launcher (Avalon cannon): S2C 0x5e LINK_TO_DEVICE.
                # The client resolves the character + device, reads the device
                # row's impact type (3) and jump power (1500) and runs its own
                # jump arc between the two packed positions. 0x19 cannot animate
                # the launch (it only snaps a position), which is why the lab
                # teleported instead of firing the cannon.
                decoded = unpack_position(position) if position else None
                start = ({"x": decoded[0], "y": decoded[2], "z": decoded[1], "heading": 0}
                         if decoded else {"x": portal["x"], "y": portal["y"],
                                          "z": portal["z"], "heading": 0})
                reply = self.worker.build({"kind": "device-link", "characterId": 1,
                                           "deviceId": portal["deviceId"],
                                           "start": start,
                                           "end": {"x": portal["dest"]["x"],
                                                   "y": portal["dest"]["y"],
                                                   "z": portal["dest"]["z"],
                                                   "heading": 0}})
            elif mode == "move":
                # Same-zone launch (cannons, Marimo tornado gates): a second
                # 0x15 entry inside a loaded zone trips AObjManager.cpp:415
                # (m_listObject.IsEmpty()), so the destination is delivered as
                # an S2C 0x19 entity position update instead of a zone reload.
                reply = self.worker.build({"kind": "entity-move", "entityId": 1,
                                           "position": {"x": portal["dest"]["x"],
                                                        "y": portal["dest"]["y"],
                                                        "z": portal["dest"]["z"],
                                                        "heading": 0}})
            else:
                # The destination scene only picks the zone (and its spawn
                # catalog); the packed spawn position is the gate's arrival
                # marker, so any zone can be entered at any of its markers.
                dest = portal["dest"]
                reply = self.worker.build(
                    {"kind": "entry", "scene": portal["scene"],
                     **self.state(),
                     "position": {"x": dest["x"], "y": dest["y"], "z": dest["z"],
                                  "heading": 0}})
        except (OSError, RuntimeError, ValueError) as error:
            self.record({"kind": "portal_warp_failed", "portal": portal["name"],
                         "error": str(error)})
            return None
        if self.self_warp is not None and portal is self.self_warp[0]:
            self.self_warp_fired = True
        self.map_id = portal["dest"]["map_id"]
        if self.map_state is not None:
            self.map_state["map_id"] = self.map_id
        self.position = None
        if portal.get("dest_portal"):
            # Landing on the linked cannon must not fire it again until the
            # player walks out of its region (edge trigger re-arms on exit).
            for index, other in enumerate(
                    _constants.PORTALS_BY_MAP_ID.get(self.map_id, ())):
                if other["name"] == portal["dest_portal"]:
                    self.inside.add((self.map_id, index))
                    break
        self.record({"kind": "portal_warp", "portal": portal["name"], "gate": portal["gate"],
                     "mode": mode, "from_map_id": origin, "to_zone": portal["dest"]["zone"],
                     "to_map_id": portal["dest"]["map_id"], "marker": portal["dest"]["marker"],
                     "origin_position": position, "frames": reply.get("frames"),
                     "devices": reply.get("devices"), "npcs": reply.get("npcs"),
                     "bytes": len(reply["wire"])})
        return f"warp:{portal['name']}", reply["wire"]

    def record(self, event: dict) -> None:
        self.warp_log.write(json.dumps(event) + "\n")
        self.warp_log.flush()
        self.log_event(event)


def open_warps(fixture: list[dict], worker, shop, out: Path, events: list,
               lock: threading.Lock, self_warp: str | None = None, clock=None,
               map_state: dict | None = None):
    """Arm the [Potal] watcher when the fixture names a lab zone with portals."""
    if worker is None:
        return None
    spawn = entry_spawn(fixture)
    if spawn is None:
        log(events, lock, {"kind": "warps_idle", "reason": "fixture has no 0x15 entry frame"})
        return None
    connection, map_id = spawn
    if map_id not in _constants.PORTALS_BY_MAP_ID:
        log(events, lock, {"kind": "warps_idle", "map_id": map_id,
                           "reason": "no [Potal] table for this mapId"})
        return None
    try:
        warps = PortalWarps(worker, map_id, connection, out / "warps.jsonl",
                            lambda event: log(events, lock, event),
                            state=lambda: portal_state(shop), self_warp=self_warp,
                            clock=clock or time.monotonic, map_state=map_state)
    except (OSError, ValueError) as error:
        log(events, lock, {"kind": "warps_unavailable", "error": str(error)})
        print(f"Portal warps disabled ({error})", flush=True)
        return None
    log(events, lock, {"kind": "warps_ready", "map_id": map_id, "connection": connection,
                       "portals": [portal["name"] for portal in _constants.PORTALS_BY_MAP_ID[map_id]],
                       "self_warp": self_warp})
    print(f"Portal warps armed for mapId {map_id} (conn {connection}): "
          + ", ".join(portal["name"] for portal in _constants.PORTALS_BY_MAP_ID[map_id]), flush=True)
    return warps
