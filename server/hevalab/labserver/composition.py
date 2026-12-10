"""Composition root: the one place lab drivers are wired (Fase 2 Gate B).

``build_server`` replaces the duplicated wiring blocks that used to live
in app.main and app.run_replay (and, in their own conditional forms, in
boot_probe and the golden Responder). Option flags mirror the caller
differences that already existed:

- live/replay (app): shop always on, tutorial/combat/warps per flags,
  persistence from the resolved profile path, quest+gm when persistence
  is on, progression attached with XP-loss callback.
- golden (Responder): shop/warps/tutorial/combat only, synthetic clock,
  practice_dummy off, no persistence/quest/gm.
- boot_probe: shop/tutor­ial/combat conditional on CLI flags and the
  fixture spawn map, separate worker when shop is off is unified to the
  one shared worker here (deliberate unification), progression attached
  WITH xp-loss (the old boot wiring forgot it - a known divergence).

Seed/bind phases that used to be caller-owned (default-world seeding,
filter_steps, apply_world + identity bind, attach_progression) happen
inside build_server in the historical order. ``close()`` owns log and
worker shutdown in one order for every caller; persistence snapshot
timing stays with the caller (replay snapshots before close, live
snapshots per connection close).
"""

from __future__ import annotations

import threading
from dataclasses import dataclass
from pathlib import Path

from .combat import open_zone_combat, scene_name_for_map
from .fixture_data import entry_spawn
from .gm import GmConsole
from .map_state import CurrentMap
from .config import load_config
from .persistence import open_persistence
from .quest import open_quest
from .session import log
from .shop import initial_shopping_state, open_shop, portal_state
from .tutorial import open_tutorial
from .warps import open_warps
from .worker import open_reply_worker

_UNSET_RESPAWN_SCENE = object()  # distinguishes "no override" from explicit None


def _zone_respawn(fixture: list[dict], shop):
    """Respawn scene (the session's entry map) and the live entry state."""
    spawn = entry_spawn(fixture)
    return (scene_name_for_map(spawn[1]) if spawn is not None else None,
            (lambda: portal_state(shop)) if shop is not None else None)


def _bind_shop_identity(persistence, shop) -> None:
    """Point generated zone entries at the currently selected character."""
    if persistence is None or shop is None:
        return
    character = persistence.selected_character()
    if character is not None:
        shop.character_id = int(character["id"])
        shop.character_name = character["name"]


def _resume_combat_map(persistence) -> int | None:
    """Map to arm zone combat for when the startup fixture has none.

    A profile character resumes in its saved map regardless of the
    startup fixture's entry map (Pirke), so combat must arm for the
    saved monster zone (e.g. Chico Beach after the tutorial) or that
    zone silently has no combat driver for the whole session.
    """
    if persistence is None:
        return None
    for character in persistence.characters:
        map_id = (character.get("world") or {}).get("map_id")
        if map_id and int(map_id) != 36:
            return int(map_id)
    return None


@dataclass
class ServerContext:
    worker: object | None
    shop: object | None
    warps: object | None
    tutorial: object | None
    combat: object | None
    persistence: object | None
    quest: object | None
    gm: object | None
    fixture: list
    map_state: dict

    def close(self) -> None:
        """Close domain logs and the reply worker (snapshot stays caller's)."""
        if self.shop is not None:
            self.shop.purchase_log.close()
            self.shop.use_log.close()
            self.shop.move_log.close()
            self.shop.drop_log.close()
            self.shop.delete_log.close()
            self.shop.loot_log.close()
        if self.worker is not None:
            self.worker.close()
        if self.warps is not None:
            self.warps.warp_log.close()


def build_server(fixture: list[dict], out: Path, events: list, lock: threading.Lock,
                 *, item_delivery: str = "additem", appearance_updates: bool = True,
                 no_portals: bool = False, self_warp: str | None = None,
                 no_tutorial: bool = False, practice_dummy: bool = True,
                 profile: Path | None = None, tutorial_fixture: list[dict] | None = None,
                 map_state: dict | None = None, clock=None,
                 enable_shop: bool = True, enable_warps: bool = True,
                 enable_tutorial: bool = True, enable_combat: bool = True,
                 enable_persistence: bool = True, enable_quest: bool = True,
                 enable_gm: bool = True, counter_damage: int | None = None,
                 share_map_state: bool = True, tutorial_map_state: bool = True,
                 combat_entry_state: bool = True, combat_clone_provider: bool = True,
                 combat_map_state: bool = True,
                 respawn_scene_override=_UNSET_RESPAWN_SCENE,
                 progression_exp_bonus: int = 0,
                 attach_xp_loss: bool = True, log_event=None) -> ServerContext:
    """Wire the lab drivers exactly as app.main/run_replay used to inline.

    ``enable_*`` flags encode the per-caller subsets (golden, boot_probe);
    defaults reproduce the live app wiring byte for byte.
    """
    load_config().assert_critical()
    _log = log_event if log_event is not None else (lambda event: log(events, lock, event))
    if map_state is None:
        map_state = CurrentMap()
    driver_map = map_state if share_map_state else None
    if enable_shop:
        worker, shop = open_shop(fixture, item_delivery, out, events, lock,
                                 appearance_updates=appearance_updates,
                                 clock=clock, map_state=driver_map)
    else:
        worker, shop = open_reply_worker(out, events, lock), None
    if tutorial_fixture is not None and shop is not None:
        # apply_world(None) on selecting a character without a world must
        # restore the tutorial seed, not this startup fixture's.
        shop.set_default_world(initial_shopping_state(tutorial_fixture))
    warps = None
    if enable_warps and not no_portals:
        warps = open_warps(fixture, worker, shop, out, events, lock,
                           self_warp=self_warp, clock=clock, map_state=driver_map)
    tutorial = None
    if enable_tutorial and not no_tutorial and worker is not None:
        tutorial = open_tutorial(tutorial_fixture or fixture, worker, out, events, lock,
                                 shop=shop, practice_dummy=practice_dummy,
                                 clock=clock,
                                 map_state=driver_map if tutorial_map_state else None)
    respawn_scene, entry_state = _zone_respawn(fixture, shop)
    if respawn_scene_override is not _UNSET_RESPAWN_SCENE:
        respawn_scene = respawn_scene_override
    if not combat_entry_state:
        respawn_scene, entry_state = None, None
    combat_map = driver_map if combat_map_state else None
    clone_provider = (shop.clone_cast_info
                      if shop is not None and combat_clone_provider else None)
    combat = None
    if enable_combat and worker is not None:
        combat = open_zone_combat(fixture, worker, out, events, lock,
                                  vitals=shop.vitals if shop is not None else None,
                                  respawn_scene=respawn_scene,
                                  entry_state=entry_state, clock=clock,
                                  counter_damage=counter_damage,
                                  map_state=combat_map,
                                  clone_provider=clone_provider)
    persistence = None
    if enable_persistence:
        persistence = open_persistence(profile, worker,
                                       _log, fixture,
                                       map_state=driver_map, shop=shop,
                                       tutorial_fixture=tutorial_fixture)
    if combat is None and enable_combat and worker is not None \
            and (resume_map := _resume_combat_map(persistence)) is not None:
        combat = open_zone_combat(fixture, worker, out, events, lock,
                                  vitals=shop.vitals if shop is not None else None,
                                  respawn_scene=respawn_scene,
                                  entry_state=entry_state, clock=clock,
                                  counter_damage=counter_damage,
                                  map_state=combat_map,
                                  clone_provider=clone_provider,
                                  map_id_override=resume_map)
    if persistence is not None:
        fixture = persistence.filter_steps(fixture)
        if persistence.world is not None and shop is not None:
            shop.apply_world(persistence.world)
            _bind_shop_identity(persistence, shop)
        if combat is not None:
            combat.attach_progression(
                persistence.character_level(),
                persistence.world_exp() + progression_exp_bonus,
                on_level_up=persistence.record_level_up,
                on_xp_loss=persistence.record_xp_loss if attach_xp_loss else None)
    quest = None
    if enable_quest and persistence is not None:
        quest = open_quest(fixture, worker, out, events, lock,
                           persistence=persistence, shop=shop, map_state=driver_map)
    gm = None
    if enable_gm:
        gm = GmConsole(shop=shop, warps=warps, persistence=persistence,
                       map_state=driver_map, combat=combat,
                       build=worker.build if worker is not None else None,
                       log_event=_log)
    return ServerContext(worker=worker, shop=shop, warps=warps, tutorial=tutorial,
                         combat=combat, persistence=persistence, quest=quest,
                         gm=gm, fixture=fixture, map_state=map_state)
