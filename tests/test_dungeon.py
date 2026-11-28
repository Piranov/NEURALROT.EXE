import json
import unittest
from collections import Counter

from neuralrot.dungeon import Dungeon, atmosphere, command_key, valid_status
from neuralrot.dungeon_content import TAPES


def game_for(index=0):
    game = Dungeon("test")
    game.seed = index
    game.restart(1)
    return game


class DungeonTests(unittest.TestCase):
    def test_locked_door_absent_items_and_revisits(self):
        game = game_for()
        self.assertEqual(game.resolve("UP").text, "You can't go that way.")
        self.assertEqual(game.resolve("TAKE LANTERN").text, "You don't see that here.")
        self.assertEqual((game.room, game.inventory), ("start", []))
        game.resolve("N")
        game.resolve("N")
        first = game.resolve("E")
        self.assertIn("round windows", first.text)
        self.assertIn("North is blocked. The iron door is locked.", first.text)
        for command in ("N", "OPEN DOOR", "USE BRASS KEY ON DOOR"):
            result = game.resolve(command)
            self.assertFalse(result.success)
            self.assertEqual(game.room, "gallery")
        self.assertEqual(atmosphere("The door opens. You take the lantern.", first.air), "")
        self.assertEqual(atmosphere(first.air[0].removesuffix("."), first.air), "")
        self.assertEqual(atmosphere(first.air[0] + " You open the door.", first.air), "")
        self.assertEqual(atmosphere("\x1b[31m" + first.air[0], first.air), first.air[0])
        score = game.score
        game.resolve("W")
        again = game.resolve("E")
        self.assertLess(len(again.text), len(first.text))
        self.assertEqual(again.air, ())
        self.assertEqual(game.score, score)

    def test_trade_light_drop_and_concealed_exit_are_canonical(self):
        game = game_for()
        initial = game.situation(game.suggestions()).casefold()
        self.assertNotIn("brass key", initial)
        self.assertNotIn("sluice", initial)
        for command in ("W", "TAKE TOKEN", "N"):
            self.assertTrue(game.resolve(command).success)
        self.assertNotIn("brass key", game.visible())
        self.assertNotIn("give ferry token", game.suggestions())
        game.resolve("TALK TO FERRYMAN")
        self.assertIn("give ferry token to ferryman", game.suggestions())
        result = game.resolve("GIVE TOKEN TO FERRYMAN")
        self.assertIn("gives you a brass key", result.text)
        self.assertEqual(game.inventory, ["brass key"])
        score = game.score
        self.assertFalse(game.resolve("GIVE FERRY TOKEN TO FERRYMAN").success)
        self.assertEqual(game.score, score)
        game.resolve("DROP KEY")
        self.assertEqual(game.inventory, [])
        self.assertIn("brass key", game.visible())
        game.resolve("TAKE KEY")
        game.resolve("E")
        self.assertNotIn("down", game.exits())
        self.assertTrue(game.resolve("LOOK UNDER MARKER").text)
        self.assertIn("descends", game.resolve("PUSH MARKER").text)
        self.assertIn("down", game.exits())
        self.assertFalse(game.resolve("SEARCH MARKER").success)
        self.assertEqual(game.resolve("DOWN").text.splitlines()[0], "Sluice Chamber")
        snapshot = json.loads(json.dumps(game.snapshot()))
        restored = Dungeon("different ID", snapshot)
        self.assertEqual(restored.snapshot(), snapshot)
        self.assertTrue(valid_status(restored.context_status(), snapshot))
        self.assertFalse(valid_status(dict(restored.context_status(), score=999), snapshot))

    def test_scripted_solutions_complete_both_tapes_at_full_score(self):
        keep = (
            "W", "TAKE TOKEN", "N", "TALK FERRYMAN", "GIVE TOKEN TO FERRYMAN",
            "E", "PUSH MARKER", "DOWN", "E", "TAKE HANDLE", "UP", "TAKE LANTERN", "TAKE TINDERBOX",
            "LIGHT LANTERN", "W", "N", "READ LETTER", "LOOK UNDER TABLE", "E",
            "UNLOCK DOOR WITH KEY", "N", "USE HANDLE ON WINCH", "UP", "RING BELL",
        )
        observatory = (
            "W", "TAKE LAMP", "N", "READ LOG", "TAKE TIN", "N", "TALK KEEPER", "GIVE TIN TO KEEPER",
            "USE CELL ON LAMP", "S", "E", "N", "W", "E", "SEARCH SHELF", "E", "OPEN CASE",
            "TAKE LENS", "TAKE COUNTERWEIGHT", "W", "S", "E", "N", "USE COUNTERWEIGHT ON LEVER",
            "UP", "USE LENS ON BRACKET", "E", "OPEN SHUTTER",
        )
        for index, commands in enumerate((keep, observatory)):
            with self.subTest(tape=TAPES[index].title):
                game = game_for(index)
                for command in commands:
                    result = game.resolve(command)
                    self.assertTrue(result.success, (command, result.text))
                self.assertEqual(game.ending, "won")
                self.assertEqual(game.score, game.tape.maximum)
                self.assertIn(f"in {len(commands)} moves.", result.text)
                self.assertIn("Master Adventurer", result.text)
                self.assertTrue(result.text.endswith("END OF ADVENTURE"))

    def test_failure_and_new_tapes_clear_state(self):
        game = game_for(1)
        for command in ("N", "N", "W", "CROSS STAIR"):
            result = game.resolve(command)
        self.assertEqual(game.ending, "death")
        self.assertEqual(game.health, 0)
        self.assertIn("Lost Traveller", result.text)
        game.restart(2)
        self.assertEqual((game.room, game.moves, game.health, game.inventory), ("start", 0, 1, []))
        self.assertIn("Loading Adventure Tape B...", game.opening())
        self.assertIn(TAPES[0].title.upper(), game.opening())

    def test_stagnation_uses_visible_opportunities_without_changing_state(self):
        game = game_for()
        for command in ("GO SOUTH", "GO SOUTH"):
            game.resolve(command)
        self.assertEqual(game.loop(), "repeated unsuccessful command")
        suggestions = game.suggestions()
        before = game.situation(suggestions)
        hint = game.reconsider(suggestions)
        self.assertNotEqual(game.situation(suggestions, hint), before)
        self.assertEqual((game.room, game.score, game.inventory), ("start", 2, []))
        self.assertEqual(game.player_command("go south", suggestions), "")
        other = game_for()
        for command in ("N", "S") * 3:
            other.resolve(command)
        self.assertEqual(other.loop(), "two-room loop")

    def test_bounded_fallback_solves_both_tapes_across_session_seeds(self):
        outcomes = Counter()
        for seed in range(32):
            game = Dungeon(str(seed))
            for chapter in (1, 2):
                game.restart(chapter)
                while not game.ending:
                    command = game.suggestions()[0]
                    self.assertEqual(command_key(command), command)
                    game.resolve(command)
                outcomes[game.tape.title, game.ending] += 1
        self.assertEqual(outcomes, {(tape.title, "won"): 32 for tape in TAPES})
