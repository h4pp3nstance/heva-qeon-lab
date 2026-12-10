"""Skill casts sweep the area: one S2C 0x66 per victim per tick.

Wind Spin (2334) is a spin AoE (skill_list.xtb column 21 적용범위 350). The
live captures prove the shape: 20261020's cast damaged 4042 while a nearby
4043 only took the knockback 0x47, and 20261021's cast at t=108.65 damaged
4044 and, its second tick 1.2 s later, 4043 — one 0x66 frame per victim, the
server never bundles two victims into one frame. These tests pin that the lab
responder now resolves every living creature inside the sweep area and deals
the two live ticks to each of them.
"""

from pathlib import Path
import os
import sys
import unittest
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "server" / "hevalab"))
import interactive_server as lab  # noqa: E402


def pack_position(x, z, y=0, heading=0):
    value = ((heading & 0x1FF) | ((x & 0x7FFFF) << 9) | ((z & 0x7FFFF) << 28)
             | ((y & 0x1FFFF) << 47))
    return value.to_bytes(8, "little")


def cast_frame(x, z, slot=0):
    # Live C2S 0x62 body: slot byte + 8 packed position bytes + one trailing
    # byte (20261021: 0000 a33dc02681b9 0a00).
    body = bytes([slot]) + pack_position(x, z) + b"\x00"
    return {"opcode": 0x62, "bodyHex": body.hex(), "connection": 2}


class StubWorker:
    def __init__(self):
        self.requests = []

    def build(self, request):
        self.requests.append(request)
        # The wire carries the relevant id so the assertions can tell frames
        # apart without decoding hex.
        ident = request.get("targetId", request.get("actorId", 0))
        return {"ok": True, "kind": request["kind"],
                "wire": f"{request['kind']}:{ident}".encode()}


def make_responder(monsters, slots=None, schedule=None, position=None,
                   clock=None):
    worker = StubWorker()
    casts = []
    records = []

    def record(entry):
        records.append(entry)

    def damage(victim, skill):
        # Lab pacing: a third of the row's hp per cast round, applied
        # immediately (the record only reflects it after answer() returns).
        hit = max(1, victim["max_hp"] // 3)
        victim["hp"] -= hit
        casts.append(victim["id"])
        return hit, victim["hp"] <= 0

    if slots is None:
        slots = {"owned": [2334],
                 "skillInfo": {2334: {"name": "SK_W_ACT_WINDSPIN_TU",
                                      "targetType": 2, "range": 0,
                                      "area": 350}}}
    options = {"schedule": schedule, "position": position}
    if clock is not None:
        options["clock"] = clock
    responder = lab.SkillResponder(worker, record,
                                   lambda: monsters, damage, slots=slots,
                                   **options)
    return responder, worker, casts


class FakeScheduler:
    """Collects the deferred entries so a test can fire them on demand."""

    def __init__(self):
        self.items = []

    def __call__(self, delay, step, reply):
        self.items.append((delay, step, reply))

    def fire(self):
        # Take the due batch first: a builder may schedule its retry while it
        # runs, and that new entry must survive this call.
        items, self.items = self.items, []
        replies = []
        for _delay, step, reply in items:
            if callable(reply):
                reply = reply()
                if reply is None:
                    continue
            replies.append((step, reply))
        return replies


class SkillResponderAoETest(unittest.TestCase):
    def make_scene(self, hp=9000):
        monsters = [
            {"key": "A", "id": 2048, "row": 21, "x": 1_100, "z": 2_000,
             "hp": hp, "max_hp": hp, "exp": 10},
            {"key": "B", "id": 2049, "row": 21, "x": 1_250, "z": 2_000,
             "hp": hp, "max_hp": hp, "exp": 10},
            {"key": "FAR", "id": 2050, "row": 21, "x": 9_000, "z": 2_000,
             "hp": hp, "max_hp": hp, "exp": 10},
        ]
        return monsters

    def test_two_adjacent_monsters_both_take_the_sweep(self):
        responder, worker, casts = make_responder(self.make_scene())
        replies = responder.answer(cast_frame(1_000, 2_000))
        kinds = [(request["kind"], request.get("targetId", request.get("actorId")))
                 for request in worker.requests]
        # The impact frame carries no id at all — the caster id is the
        # worker's build default — so the stub pair stays None; the cast end
        # rides the caster's actorId.
        self.assertEqual(kinds, [
            ("skill-impact", None),
            ("skill-damage", 2048),
            ("skill-damage", 2049),
            ("skill-damage", 2048),  # tick two
            ("skill-damage", 2049),
            ("skill-cast-end", 1),
        ])
        # A third of the 9000 hp bar (3000) splits into two 1500 ticks per
        # victim, the lab's pacing of the live 2889+2883 round.
        self.assertEqual(worker.requests[1]["damage"], 1500)
        self.assertEqual(worker.requests[3]["damage"], 1500)
        self.assertEqual(worker.requests[2]["damage"], 1500)
        self.assertEqual(worker.requests[4]["damage"], 1500)
        # no settle survives on a living-target round — the cast end closes it
        self.assertEqual([kind for kind, _ident in kinds].count("skill-settle"), 0)
        self.assertEqual(list(dict.fromkeys(casts)), [2048, 2049])
        # Deferral of a living-target round keeps the live pacing: tick two at
        # 1.0 s and the cast end near 2.6 s were scheduled (no scheduler wired
        # here, so the frames joined the batch whose order asserts above).
        self.assertEqual(len(replies), 6)

    def test_the_selected_monster_is_swept_first(self):
        monsters = self.make_scene()
        responder, worker, _casts = make_responder(monsters)
        responder.select(2049)
        responder.answer(cast_frame(1_000, 2_000))
        self.assertEqual(worker.requests[1].get("targetId"), 2049)
        self.assertEqual(worker.requests[2].get("targetId"), 2048)

    def test_a_bar_emptying_victim_dies_on_the_killing_tick(self):
        monsters = self.make_scene(hp=100)
        # A third of the row's hp (33) empties 25: that victim answers with a
        # single flag-1 killing tick and never reaches tick two, while the
        # neighbour survives to both ticks.
        monsters[0]["hp"] = 25
        responder, worker, casts = make_responder(monsters)
        responder.answer(cast_frame(1_000, 2_000))
        kinds = [(request["kind"], request.get("targetId", request.get("actorId")))
                 for request in worker.requests]
        self.assertEqual(kinds, [
            ("skill-impact", None),
            ("skill-damage", 2048),  # killing hit, flag 1
            ("skill-damage", 2049),  # survives to tick two
            ("skill-damage", 2049),
            ("skill-cast-end", 1),
        ])
        self.assertEqual(worker.requests[1]["flags"], 1)
        self.assertEqual(len(casts), 2)  # one damage() call per victim

    def test_an_area_less_skill_stays_single_target(self):
        monsters = self.make_scene()
        slots = {"owned": [49],
                 "skillInfo": {49: {"name": "SK_c_act_QUICKMOVE_01",
                                    "targetType": 2, "range": 0, "area": 0}}}
        responder, worker, _casts = make_responder(monsters, slots=slots)
        responder.answer(cast_frame(1_000, 2_000))
        targets = [request.get("targetId") for request in worker.requests
                   if request["kind"] == "skill-damage"]
        self.assertEqual(targets, [2048, 2048])  # the nearest one only

    def test_nothing_in_reach_still_settles_and_sweep_ends(self):
        responder, worker, _casts = make_responder([])
        responder.answer(cast_frame(1_000, 2_000))
        kinds = [request["kind"] for request in worker.requests]
        self.assertEqual(kinds, ["skill-impact", "skill-settle",
                                 "skill-cast-end"])


class SkillResponderMovingPlayerTest(unittest.TestCase):
    """The sweep follows the player: the 1 s second tick is re-resolved.

    Run interactive-20261023-115854: the cast at t=39.468 swept Kasias2 at
    283 units (radius 350); by the tick at t=40.596 the player had reported
    (7564,4448), 420 units from that victim, yet the frame still went out.
    Run interactive-20261023-121038: the cast at t=50.895 was answered with a
    move start at (8015,4064) t=51.160 and a stop at (7534,4064) t=51.974 —
    the 1 s tick fell at t=51.895, between the two, so the player's position
    there is interpolated instead of using the stale start point.
    """

    def make_scene(self):
        return [{"key": "A", "id": 2048, "row": 21, "x": 1_100, "z": 2_000,
                 "hp": 9_000, "max_hp": 9_000, "exp": 10}]

    def test_second_tick_is_skipped_after_walking_out_of_the_area(self):
        monsters = self.make_scene()
        now = [0.0]
        samples = [(0.0, 1_000.0, 2_000.0), (2.0, 1_000.0, 3_000.0)]
        scheduler = FakeScheduler()
        responder, worker, _casts = make_responder(
            monsters, schedule=scheduler, position=lambda: samples,
            clock=lambda: now[0])
        records = []
        responder.record = records.append
        responder.answer(cast_frame(1_000, 2_000))
        # The round's full 3000 was booked at cast time; tick 1 only shows
        # half of it, so the skipped half is what the refund must restore.
        self.assertEqual(monsters[0]["hp"], 6_000)
        replies = scheduler.fire()
        self.assertNotIn("skill:damage:2048", [step for step, _wire in replies])
        self.assertEqual([step for step, _wire in replies], ["skill:cast-end:1"])
        # The tick is judged at due (t=1.0), halfway to the stop report:
        # z = 2500, 500 units from the victim, past the 350 sweep.
        self.assertEqual(monsters[0]["hp"], 7_500)
        skipped = [entry for entry in records
                   if entry.get("kind") == "skill_tick_skipped"]
        self.assertEqual(len(skipped), 1)
        self.assertEqual(skipped[0]["reason"], "out_of_area")
        self.assertEqual(skipped[0]["target_id"], 2048)
        self.assertEqual(skipped[0]["distance"], 510)

    def test_second_tick_still_lands_while_the_player_stands_in_the_sweep(self):
        monsters = self.make_scene()
        samples = [(0.0, 1_000.0, 2_000.0), (2.0, 1_000.0, 2_000.0)]
        scheduler = FakeScheduler()
        responder, worker, _casts = make_responder(
            monsters, schedule=scheduler, position=lambda: samples,
            clock=lambda: 0.0)
        responder.answer(cast_frame(1_000, 2_000))
        replies = scheduler.fire()
        self.assertIn("skill:damage:2048", [step for step, _wire in replies])
        self.assertEqual(monsters[0]["hp"], 6_000)

    def test_a_late_stop_report_closes_the_move_at_the_tick_time(self):
        monsters = self.make_scene()
        now = [0.0]
        samples = [(0.0, 1_000.0, 2_000.0)]
        scheduler = FakeScheduler()
        responder, worker, _casts = make_responder(
            monsters, schedule=scheduler, position=lambda: samples,
            clock=lambda: now[0])
        records = []
        responder.record = records.append
        responder.answer(cast_frame(1_000, 2_000))
        # No report after the tick yet: the builder holds the frame and asks
        # for another evaluation instead of guessing from the stale sample.
        first = scheduler.fire()
        self.assertNotIn("skill:damage:2048", [step for step, _wire in first])
        self.assertEqual(monsters[0]["hp"], 6_000)
        samples.append((1.3, 1_000.0, 3_000.0))
        replies = scheduler.fire()
        self.assertNotIn("skill:damage:2048", [step for step, _wire in replies])
        self.assertEqual(monsters[0]["hp"], 7_500)
        skipped = [entry for entry in records
                   if entry.get("kind") == "skill_tick_skipped"]
        self.assertEqual(len(skipped), 1)


class SkillResponderBuffTest(unittest.TestCase):
    """Self-targeted casts (targetType 1) land on the caster, never on a
    creature. Enemy-targeted type-7 rows are the opposite case, pinned in
    SkillResponderEnemyStatusTest below.

    Quick Move is skill_list.xtb row 49: c9 type 7 (Enhancing), c19 target
    type 1, and the buff data itself is client-table own (st_c_speed_inc,
    180 s, +70, chance 100). The wire only has to trigger the state
    application; no live capture shows a player buff cast, so the lab asks
    controlled probe shapes picked by QC_BUFF_PROBE, and "off" keeps the old
    pre-probe behavior as the control.
    """

    def make_slots(self):
        return {"owned": [2334, 49],
                "skillInfo": {
                    2334: {"name": "SK_W_ACT_WINDSPIN_TU", "type": 4,
                           "targetType": 2, "range": 0, "area": 350},
                    49: {"name": "SK_c_act_QUICKMOVE_01", "type": 7,
                         "targetType": 1, "range": 0}}}

    def buff_frame(self):
        # owned index 1 = Quick Move, cast standing at the dummy
        return cast_frame(1_000, 2_000, slot=1)

    def test_impact_probe_never_touches_a_creature(self):
        monsters = SkillResponderAoETest().make_scene()
        responder, worker, _casts = make_responder(monsters,
                                                   slots=self.make_slots())
        with mock.patch.dict(os.environ, {"QC_BUFF_PROBE": "impact"}):
            replies = responder.answer(self.buff_frame())
        kinds = [(request["kind"],
                  request.get("targetId", request.get("actorId")))
                 for request in worker.requests]
        self.assertEqual(kinds, [
            ("skill-impact", None),
            ("skill-settle", 1),
            ("skill-cast-end", 1),
        ])
        self.assertEqual(len(replies), 3)

    def test_selftick_probe_hits_only_the_caster(self):
        monsters = SkillResponderAoETest().make_scene()
        responder, worker, _casts = make_responder(monsters,
                                                   slots=self.make_slots())
        with mock.patch.dict(os.environ, {"QC_BUFF_PROBE": "selftick"}):
            responder.answer(self.buff_frame())
        kinds = [(request["kind"],
                  request.get("targetId", request.get("actorId")))
                 for request in worker.requests]
        self.assertEqual(kinds, [
            ("skill-impact", None),
            ("skill-damage", 1),   # the caster itself, not the dummy 2048
            ("skill-cast-end", 1),
        ])
        tick = worker.requests[1]
        self.assertEqual(tick["attackerId"], 1)
        self.assertEqual(tick["damage"], 0)
        self.assertEqual(tick["flags"], 0)
        self.assertEqual(tick["skillId"], 49)

    def test_selftick_settle_probe_appends_the_settle(self):
        monsters = SkillResponderAoETest().make_scene()
        responder, worker, _casts = make_responder(monsters,
                                                   slots=self.make_slots())
        records = []
        responder.record = records.append
        with mock.patch.dict(os.environ,
                             {"QC_BUFF_PROBE": "selftick-settle"}):
            responder.answer(self.buff_frame())
        kinds = [request["kind"] for request in worker.requests]
        self.assertEqual(kinds, ["skill-impact", "skill-damage",
                                 "skill-settle", "skill-cast-end"])
        record = records[-1]
        self.assertEqual(record["target_type"], "self-buff")
        self.assertEqual(record["buff_probe"], "selftick-settle")
        self.assertEqual(record["target_id"], 1)

    def test_off_probe_is_the_maskless_control(self):
        monsters = SkillResponderAoETest().make_scene()
        responder, worker, _casts = make_responder(monsters,
                                                   slots=self.make_slots())
        with mock.patch.dict(os.environ, {"QC_BUFF_PROBE": "off"}):
            responder.answer(self.buff_frame())
        # A self-target cast never falls through to the damage sweep (target
        # type 1 is the caster); "off" is the control that skips the status tick.
        kinds = [request["kind"] for request in worker.requests]
        self.assertEqual(kinds, ["skill-impact", "skill-cast-end"])


    def test_selftick_status_probe_sets_the_0x66_status_mask(self):
        monsters = SkillResponderAoETest().make_scene()
        responder, worker, _casts = make_responder(monsters,
                                                   slots=self.make_slots())
        with mock.patch.dict(os.environ, {"QC_BUFF_PROBE": "selftick-status"}):
            responder.answer(self.buff_frame())
        kinds = [request["kind"] for request in worker.requests]
        self.assertEqual(kinds, ["skill-impact", "skill-damage",
                                 "skill-cast-end"])
        tick = worker.requests[1]
        # body[9] of the 0x66 frame carries the status mask (bit 0 = slot 0 =
        # status 7 st_c_speed_inc for row 49); zero means "no status applied".
        self.assertEqual(tick["statusMask"], 1)
        self.assertEqual(tick["statusValues"], [70, 0, 0, 0])
        self.assertEqual(tick["damage"], 0)

    def test_default_type7_answer_is_the_extended_status_tick(self):
        monsters = SkillResponderAoETest().make_scene()
        responder, worker, _casts = make_responder(monsters,
                                                   slots=self.make_slots())
        with mock.patch.dict(os.environ, {}, clear=False):
            os.environ.pop("QC_BUFF_PROBE", None)
            responder.answer(self.buff_frame())
        kinds = [request["kind"] for request in worker.requests]
        self.assertEqual(kinds, ["skill-impact", "skill-damage",
                                 "skill-cast-end"])
        tick = worker.requests[1]
        # The extended branch (body[10] & 0x40) is the only one that reaches
        # the status application; the mask bits select the row's status slots.
        self.assertTrue(tick["extended"])
        self.assertEqual(tick["statusMask"], 1)
        self.assertEqual(tick["statusValues"], [70, 0, 0, 0])
        self.assertEqual(tick["targetId"], responder.player_id)
        self.assertEqual(tick["attackerId"], responder.player_id)
        self.assertEqual(tick["damage"], 0)

    def test_heal_sync_probe_mirrors_the_live_jar_shape(self):
        monsters = SkillResponderAoETest().make_scene()
        responder, worker, _casts = make_responder(monsters,
                                                   slots=self.make_slots())
        env = {"QC_BUFF_PROBE": "heal-sync",
               "QC_BUFF_SYNC_HP": "5699", "QC_BUFF_SYNC_MP": "3179"}
        with mock.patch.dict(os.environ, env):
            responder.answer(self.buff_frame())
        kinds = [(request["kind"],
                  request.get("targetId", request.get("actorId")))
                 for request in worker.requests]
        # live 20261021's type-7 self-cast answer: impact, plain stat sync,
        # settle, then the cast end — and never a status frame or a hit on a
        # creature.
        self.assertEqual(kinds, [
            ("skill-impact", None),
            ("player-stats", 1),
            ("skill-settle", 1),
            ("skill-cast-end", 1),
        ])
        stats = worker.requests[1]
        self.assertEqual((stats["hp"], stats["mp"]), (5699, 3179))


class SkillResponderEnemyStatusTest(unittest.TestCase):
    """Enemy-targeted skills carry their row statuses to the victim.

    Sword Crash (547) is skill_list.xtb type 7 (Enhancing) but target type
    2 with status slot 0 = st_c_stun (70%, 3 s). Branching the buff probe on
    type 7 sent its casts to the caster (selftick on the player, "Stun
    diaktifkan" on the player — user report 9 Des). The split is target
    type: 547/534 take the damage sweep, and because their rows have status
    slots the 0x66 ticks ride the extended shape (mask bit 0) — the same
    shape live used for skill 2331's hit at t=28.762 in 20261020.
    """

    def sword_crash_slots(self):
        # No statuses here on purpose: the stun slot comes from the skill's
        # skill_list.xtb row (columns 28-31), not from the quick-slots
        # catalog — that is the source the responder reads directly.
        return {"owned": [547],
                "skillInfo": {547: {"name": "SK_W_ACT_swordcrash_01",
                                    "type": 7, "targetType": 2,
                                    "range": 300, "area": 500}}}

    def test_type7_enemy_skill_stuns_the_creature_not_the_caster(self):
        monsters = SkillResponderAoETest().make_scene()
        responder, worker, casts = make_responder(
            monsters, slots=self.sword_crash_slots())
        records = []
        responder.record = records.append
        responder.answer(cast_frame(1_000, 2_000))
        kinds = [(request["kind"],
                  request.get("targetId", request.get("actorId")))
                 for request in worker.requests]
        self.assertEqual(kinds, [
            ("skill-impact", None),
            ("skill-damage", 2048),   # tick 1 on creature A
            ("skill-damage", 2049),   # tick 1 on creature B
            ("skill-damage", 2048),   # tick 2
            ("skill-damage", 2049),   # tick 2
            ("skill-cast-end", 1),
        ])
        # Every damage tick targets a creature (never the caster, id 1) and
        # carries the extended status shape with slot-0 mask (stun).
        ticks = [request for request in worker.requests
                 if request["kind"] == "skill-damage"]
        for tick in ticks:
            self.assertEqual(tick["attackerId"], 1)
            self.assertEqual(tick["skillId"], 547)
            self.assertTrue(tick["extended"])
            self.assertEqual(tick["statusMask"], 1)
            self.assertNotEqual(tick["targetId"], 1)
        self.assertEqual(list(dict.fromkeys(casts)), [2048, 2049])
        record = records[-1]
        self.assertEqual(record["target_type"], "area")
        self.assertEqual(record["target_id"], 2048)
        self.assertEqual([v["status_mask"] for v in record["victims"]], [1, 1])

    def test_two_status_slots_set_two_mask_bits(self):
        # Shadow Strike retail (267): slot 0 speed_dec + slot 1 defence_dec.
        slots = {"owned": [267],
                 "skillInfo": {267: {"name": "SK_W_ACT_SHADOWSTRIKE_01",
                                     "type": 9, "targetType": 2,
                                     "range": 500, "area": 150}}}
        monsters = SkillResponderAoETest().make_scene()
        responder, worker, _casts = make_responder(monsters, slots=slots)
        responder.answer(cast_frame(1_000, 2_000))
        ticks = [request for request in worker.requests
                 if request["kind"] == "skill-damage"]
        self.assertEqual([tick["targetId"] for tick in ticks], [2048, 2048])
        for tick in ticks:
            self.assertTrue(tick["extended"])
            self.assertEqual(tick["statusMask"], 3)

    def test_status_mask_reads_the_skill_list_row_directly(self):
        # The xtb rows are the source: 547 slot0 stun -> mask 1, 267 slots
        # 0+1 -> mask 3, 2334 (Wind Spin) has no status slots -> mask 0.
        self.assertEqual(lab.skill_status_slots(547)[:1], ("st_c_stun",))
        self.assertEqual(lab.skill_status_slots(999999), ())
        responder, _worker, _casts = make_responder(
            SkillResponderAoETest().make_scene(),
            slots=self.sword_crash_slots())
        self.assertEqual(responder._status_mask({"id": 547}), 1)
        self.assertEqual(responder._status_mask({"id": 267}), 3)
        self.assertEqual(responder._status_mask({"id": 2334}), 0)
        self.assertEqual(responder._status_mask({"id": None}), 0)


def target_cast_frame(slot, target_id, hit=0):
    # Live C2S 0x63 body: owned index + target world id + hit byte
    # (20261020 t=28.758: 00 c90f 00 for owned[0]=2331 on creature 4041).
    body = bytes([slot]) + int(target_id).to_bytes(2, "little") + bytes([hit])
    return {"opcode": 0x63, "bodyHex": body.hex(), "connection": 2}


class SkillResponderTargetCastTest(unittest.TestCase):
    """Targeted casts (C2S 0x63) name their creature; the answer is the
    live batch 0x63 confirm + 0x68 flag + one 0x66 hit. Shadow Strike TU
    (2331, type 8) is the live example: its xtb row carries the
    attack-speed-down status, so the hit rides the extended shape."""

    def make_slots(self):
        return {"owned": [2331],
                "skillInfo": {2331: {"name": "SK_W_ACT_SHADOWSTRIKE_TU",
                                     "type": 8, "targetType": 2,
                                     "range": 260, "area": 300}}}

    def test_named_creature_takes_one_extended_tick(self):
        monsters = SkillResponderAoETest().make_scene()
        responder, worker, casts = make_responder(monsters,
                                                  slots=self.make_slots())
        records = []
        responder.record = records.append
        responder.answer_target(target_cast_frame(0, 2048))
        kinds = [request["kind"] for request in worker.requests]
        self.assertEqual(kinds, ["skill-target-cast", "object-activate",
                                 "skill-damage"])
        confirm, flag, tick = worker.requests
        self.assertEqual((confirm["skillId"], confirm["actorId"],
                          confirm["targetId"], confirm["hit"]),
                         (2331, 1, 2048, 0))
        self.assertEqual((flag["objectId"], flag["state"]), (1, 0))
        self.assertEqual((tick["attackerId"], tick["targetId"],
                          tick["skillId"], tick["damage"], tick["flags"]),
                         (1, 2048, 2331, 3000, 0))
        self.assertTrue(tick["extended"])
        self.assertEqual(tick["statusMask"], 1)
        self.assertEqual(casts, [2048])
        record = records[-1]
        self.assertEqual(record["target_type"], "target")
        self.assertEqual(record["via"], "0x63")
        self.assertEqual(record["target_id"], 2048)
        self.assertEqual(record["victims"][0]["status_mask"], 1)

    def test_hit_byte_echoes_on_the_tick(self):
        monsters = SkillResponderAoETest().make_scene()
        responder, worker, _casts = make_responder(monsters,
                                                   slots=self.make_slots())
        responder.answer_target(target_cast_frame(0, 2049, hit=1))
        tick = worker.requests[-1]
        self.assertEqual(tick["targetId"], 2049)
        self.assertEqual(tick["flags"], 1)
        self.assertEqual(worker.requests[0]["hit"], 1)

    def test_missing_target_confirms_without_damage(self):
        monsters = SkillResponderAoETest().make_scene()
        responder, worker, casts = make_responder(monsters,
                                                  slots=self.make_slots())
        records = []
        responder.record = records.append
        responder.answer_target(target_cast_frame(0, 9999))
        kinds = [request["kind"] for request in worker.requests]
        self.assertEqual(kinds, ["skill-target-cast", "object-activate"])
        self.assertEqual(casts, [])
        self.assertEqual(records[-1]["target_type"], "target-missing")
        self.assertEqual(records[-1]["damage"], 0)

    def test_targeted_cast_out_of_reach_confirms_without_damage(self):
        # Regression (live-caught 10 Des): 0x63 had no reach gate at
        # all; the row range (260 for 2331) now bounds it from the
        # last reported player position, confirm frames only.
        monsters = SkillResponderAoETest().make_scene()
        responder, worker, casts = make_responder(
            monsters, slots=self.make_slots(),
            position=lambda: [(0.0, 1000.0, 2000.0)])
        records = []
        responder.record = records.append
        responder.answer_target(target_cast_frame(0, 2050))
        kinds = [request["kind"] for request in worker.requests]
        self.assertEqual(kinds, ["skill-target-cast", "object-activate"])
        self.assertEqual(casts, [])
        self.assertEqual(records[-1]["target_type"], "target-out-of-reach")
        self.assertEqual(records[-1]["damage"], 0)

    def test_unknown_slot_is_recorded_and_answered_silently(self):
        worker = StubWorker()
        records = []
        responder = lab.SkillResponder(worker, records.append,
                                        lambda: [],
                                        lambda victim, skill: (0, False),
                                        slots=self.make_slots())
        replies = responder.answer_target(target_cast_frame(9, 2048))
        self.assertEqual(replies, [])
        self.assertEqual(records, [{"kind": "skill_cast_unknown", "slot": 9,
                                     "opcode": lab.SKILL_TARGET_CAST_OPCODE}])


class SkillResponderUnknownSlotTest(unittest.TestCase):
    """A cast naming a slot outside the owned list must not take the session
    down: the AttributeError behind it killed 4 recorded lab runs (catatan riset,
    Fase 1.5). The responder records skill_cast_unknown and answers nothing."""

    def test_unknown_slot_is_recorded_and_answered_silently(self):
        worker = StubWorker()
        records = []
        responder = lab.SkillResponder(worker, records.append,
                                       lambda: [],
                                       lambda victim, skill: (0, False),
                                       slots={"owned": [2334],
                                              "skillInfo": {2334: {"name": "x"}}})
        replies = responder.answer(cast_frame(1_000, 2_000, slot=9))
        self.assertEqual(replies, [])
        self.assertEqual(records, [{"kind": "skill_cast_unknown", "slot": 9}])


class DeferredRepliesTest(unittest.TestCase):
    def test_a_callable_reply_is_resolved_when_due(self):
        now = [0.0]
        deferred = lab.DeferredReplies(clock=lambda: now[0])
        deferred.schedule(1.0, "tick", lambda: b"tick-two")
        deferred.schedule(1.0, "drop", lambda: None)
        self.assertEqual(deferred.flush_due(), [])
        now[0] = 1.0
        self.assertEqual(deferred.flush_due(), [("tick", b"tick-two")])


if __name__ == "__main__":
    unittest.main()


class SkillStatusValuesTest(unittest.TestCase):
    """Signed payload words per slot (live-caught 10 Des speed bug)."""

    def test_quick_move_flat_speed_up_is_positive_70(self):
        from labserver.combat import skill_status_values

        self.assertEqual(skill_status_values(49), (70, 0, 0, 0))

    def test_shadow_strike_attackspeed_dec_is_negative_ratio(self):
        from labserver.combat import skill_status_values

        self.assertEqual(skill_status_values(2331), (-20, 0, 0, 0))

    def test_shadow_strike_267_group_a_signed_group_b_magnitude(self):
        from labserver.combat import skill_status_values

        self.assertEqual(skill_status_values(267), (-60, 15, 0, 0))
