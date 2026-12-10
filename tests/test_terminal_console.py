"""Terminal console (HEVA> ): parser, dispatcher, registry, headless guard.

The dispatcher handlers only reply through the callback and only call the
same domain helpers as the in-game GM chat (shop.grant_by_name,
warps.warp_to, GmConsole !map, worker S2C 0x33 message). Stubs record those
calls; no socket, client, or worker process is started here.
"""

from pathlib import Path
import io
import sys
import threading
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "server" / "hevalab"))
from labserver.console import (  # noqa: E402
    ParseError, PendingCall, SessionHandle, SessionRegistry, TerminalContext,
    build_dispatcher, console_enabled, drain_inbox, parse_command,
    start_terminal_console,
)
from labserver.gm import parse_chat  # noqa: E402


class InlineSession(SessionHandle):
    """Session that executes console calls immediately (the test thread
    plays the connection thread) and records wires instead of socket I/O."""

    def __init__(self, conn_id=2, name="teste"):
        super().__init__(conn_id=conn_id, peer="127.0.0.1:50000",
                         character=lambda: name)
        self.sent = []
        self.kicked = []

    def call(self, fn, timeout=15.0):
        return fn()

    def send_wire(self, step, wire):
        self.sent.append((step, wire))

    def kick(self, reason=""):
        self.kicked.append(reason)


class StubShop:
    def __init__(self):
        self.granted = []
        self.clones = []
        self.unequip_calls = 0

    def grant_by_name(self, name, count=1):
        self.granted.append((name, count))
        if name == "tidak-ada":
            return None
        return ("gm:item", b"item-wire")

    def equip_clone_by_name(self, name):
        self.clones.append(name)
        if name == "tidak-ada":
            return None
        return ("console-clone-equip", b"clone-wire")

    def unequip_clone_console(self):
        self.unequip_calls += 1
        return ("console-clone-unequip", b"clone-wire")


class StubWarps:
    def __init__(self):
        self.map_id = 97
        self.names = []

    def warp_to(self, name):
        self.names.append(name)
        if name != "PirkeTown_S":
            return None
        return (f"warp:{name}", b"warp-wire")


class StubWorker:
    def __init__(self):
        self.requests = []

    def build(self, request):
        self.requests.append(request)
        return {"wire": b"announce-wire"}


class StubPersistence:
    def selected_character(self):
        return {"name": "teste"}


class StubGm:
    def __init__(self, map_state):
        self.map_state = map_state
        self.texts = []

    def answer(self, frame):
        text = parse_chat(frame)
        self.texts.append(text)
        if text and text.startswith("!map "):
            self.map_state["map_id"] = int(text.split()[1])
            return [("gm:say", b"say-wire"), ("entry", b"entry-wire")]
        return [("gm:say", b"say-wire")]


class FakeTty(io.StringIO):
    def isatty(self):
        return True


class ParseCommandTest(unittest.TestCase):
    def test_plain_and_prefixed_commands(self):
        self.assertEqual(parse_command("status"), ("status", []))
        self.assertEqual(parse_command(".status"), ("status", []))
        self.assertEqual(parse_command("/online"), ("online", []))
        self.assertEqual(parse_command("KICK teste alasan"), ("kick", ["teste", "alasan"]))

    def test_quoted_strings_group(self):
        self.assertEqual(parse_command('announce "halo dunia" sekarang'),
                         ("announce", ["halo dunia", "sekarang"]))
        self.assertEqual(parse_command("additem teste 'cu HP Potion' 3"),
                         ("additem", ["teste", "cu HP Potion", "3"]))

    def test_blank_lines_are_none(self):
        self.assertIsNone(parse_command(""))
        self.assertIsNone(parse_command("   "))

    def test_unbalanced_quotes_raise(self):
        with self.assertRaises(ParseError):
            parse_command('announce "tidak ditutup')


class HeadlessGuardTest(unittest.TestCase):
    def test_pipe_and_stringio_are_not_consoles(self):
        self.assertFalse(console_enabled(io.StringIO()))
        self.assertFalse(console_enabled(environ={"HEVA_NO_CONSOLE": "1"}))

    def test_start_returns_none_without_tty(self):
        dispatcher = build_dispatcher(TerminalContext(registry=SessionRegistry()))
        self.assertIsNone(start_terminal_console(dispatcher, stdin=io.StringIO(),
                                                 stdout=io.StringIO()))

    def test_tty_console_dispatches_and_eof_only_ends_the_thread(self):
        registry = SessionRegistry()
        registry.register(InlineSession())
        dispatcher = build_dispatcher(TerminalContext(registry=registry))
        stdin = FakeTty("status\n")
        stdout = io.StringIO()
        thread = start_terminal_console(dispatcher, stdin=stdin, stdout=stdout)
        self.assertIsNotNone(thread)
        thread.join(timeout=5)
        self.assertFalse(thread.is_alive())
        output = stdout.getvalue()
        self.assertIn("HEVA> ", output)
        self.assertIn("sesi online: 1", output)


class RegistryTest(unittest.TestCase):
    def test_register_find_unregister(self):
        registry = SessionRegistry()
        session = InlineSession()
        registry.register(session)
        self.assertEqual([s.conn_id for s in registry.find_by_character("TESTE")], [2])
        registry.unregister(2)
        self.assertEqual(registry.list(), [])

    def test_pending_call_runs_via_drain_and_wires_are_sent(self):
        handle = SessionHandle(conn_id=1, peer="127.0.0.1:1")
        sent = []
        result = {}

        def call_it():
            result["value"] = handle.call(lambda: 42, timeout=5)

        thread = threading.Thread(target=call_it)
        thread.start()
        drain_inbox(handle.inbox, lambda step, wire: sent.append((step, wire)))
        thread.join(timeout=5)
        self.assertEqual(result["value"], 42)
        handle.send_wire("console:announce", b"wire")
        drain_inbox(handle.inbox, lambda step, wire: sent.append((step, wire)))
        self.assertEqual(sent, [("console:announce", b"wire")])

    def test_pending_call_error_is_delivered_to_caller(self):
        def boom():
            raise ValueError("rusak")

        pending = PendingCall(boom)
        pending.run()
        self.assertIsInstance(pending.error, ValueError)
        self.assertTrue(pending.done.is_set())


class CommandTest(unittest.TestCase):
    def setUp(self):
        self.session = InlineSession()
        self.registry = SessionRegistry()
        self.registry.register(self.session)
        self.shop = StubShop()
        self.warps = StubWarps()
        self.worker = StubWorker()
        self.map_state = {"map_id": 97}
        self.context = TerminalContext(
            registry=self.registry, persistence=StubPersistence(),
            map_state=self.map_state, shop=self.shop, warps=self.warps,
            worker=self.worker, gm=StubGm(self.map_state))
        self.dispatcher = build_dispatcher(self.context)

    def run_command(self, line):
        replies = []
        self.dispatcher.dispatch(line, replies.append)
        return replies

    def test_help_lists_commands_and_details(self):
        replies = self.run_command("help")
        text = "\n".join(replies)
        for name in ("help", "status", "online", "kick", "announce", "additem", "warp"):
            self.assertIn(name, text)
        detail = self.run_command("help kick")
        self.assertIn("kick <charName>", "\n".join(detail))

    def test_unknown_command_hints_help(self):
        replies = self.run_command("ngawur")
        self.assertIn("tidak dikenal", replies[0])

    def test_status_reports_uptime_and_session(self):
        replies = self.run_command("status")
        text = "\n".join(replies)
        self.assertIn("sesi online: 1", text)
        self.assertIn("teste", text)
        self.assertIn("map 97", text)
        self.assertEqual(self.run_command("/online"), replies)

    def test_kick_matches_character_and_logs_reason(self):
        replies = self.run_command("kick teste sudah malam")
        self.assertEqual(self.session.kicked, ["sudah malam"])
        self.assertIn("diputus", replies[0])

    def test_kick_unknown_character_reports(self):
        replies = self.run_command("kick hantu")
        self.assertEqual(self.session.kicked, [])
        self.assertIn("tidak ada sesi online", replies[0])

    def test_announce_builds_the_verified_message_packet(self):
        replies = self.run_command('announce "server restart 5 menit lagi"')
        request = self.worker.requests[-1]
        self.assertEqual(request["kind"], "message")
        self.assertEqual(request["subtype"], 0)
        self.assertEqual(request["name"], "server restart 5 menit lagi")
        self.assertEqual(self.session.sent, [("console:announce", b"announce-wire")])
        self.assertIn("terkirim ke 1 sesi", replies[0])

    def test_announce_without_worker_is_reported_not_invented(self):
        self.context.worker = None
        replies = self.run_command("announce halo")
        self.assertIn("reply worker tidak aktif", replies[0])
        self.assertEqual(self.session.sent, [])

    def test_additem_with_character_and_qty(self):
        replies = self.run_command("additem teste cu_HPPotion_Lower 3")
        self.assertEqual(self.shop.granted, [("cu_HPPotion_Lower", 3)])
        self.assertEqual(self.session.sent, [("console:additem", b"item-wire")])
        self.assertIn("teste", replies[0])

    def test_additem_without_character_on_the_only_session(self):
        replies = self.run_command("additem cu_MPPotion_Lower")
        self.assertEqual(self.shop.granted, [("cu_MPPotion_Lower", 1)])
        self.assertIn("terkirim", replies[0])

    def test_cloneequip_with_character_and_spawnclone_alias(self):
        replies = self.run_command("cloneequip teste P_CI_bird_02_01")
        self.assertEqual(self.shop.clones, ["P_CI_bird_02_01"])
        self.assertEqual(self.session.sent, [("console:cloneequip", b"clone-wire")])
        self.assertIn("terpasang", replies[0])
        replies = self.run_command("spawnclone P_CI_echinoid_01")
        self.assertEqual(self.shop.clones[-1], "P_CI_echinoid_01")
        self.assertIn("terpasang", replies[0])

    def test_cloneequip_unknown_clone_is_reported(self):
        replies = self.run_command("cloneequip teste tidak-ada")
        self.assertIn("tidak ditemukan", replies[0])
        self.assertEqual(self.session.sent, [])

    def test_cloneunequip_sends_the_despawn_wire(self):
        replies = self.run_command("cloneunequip teste")
        self.assertEqual(self.shop.unequip_calls, 1)
        self.assertEqual(self.session.sent,
                         [("console:cloneunequip", b"clone-wire")])
        self.assertIn("dilepas", replies[0])

    def test_additem_unknown_item_is_reported(self):
        replies = self.run_command("additem teste tidak-ada")
        self.assertIn("tidak ditemukan", replies[0])
        self.assertEqual(self.session.sent, [])

    def test_warp_to_portal_on_current_map(self):
        replies = self.run_command("warp teste PirkeTown_S")
        self.assertEqual(self.warps.names, ["PirkeTown_S"])
        self.assertEqual(self.session.sent, [("console:warp", b"warp-wire")])
        self.assertIn("terkirim", replies[0])

    def test_warp_to_numeric_map_loads_through_gm(self):
        replies = self.run_command("warp 75")
        self.assertEqual(self.map_state["map_id"], 75)
        self.assertIn(("entry", b"entry-wire"), self.session.sent)
        self.assertIn("map 75", replies[0])
        self.assertIn("dimuat", replies[0])

    def test_warp_unknown_target_is_reported(self):
        replies = self.run_command("warp bukanapaapa")
        self.assertIn("bukan mapId", replies[0])

    def test_no_session_reports_instead_of_crashing(self):
        self.registry.unregister(self.session.conn_id)
        replies = self.run_command("status")
        self.assertIn("sesi online: 0", replies[0])
        replies = self.run_command("additem cu_HPPotion_Lower")
        self.assertIn("tidak ada sesi terhubung", replies[0])


if __name__ == "__main__":
    unittest.main()
