import unittest

from submission.bot import Bot, Rover


def init_lines():
    return [
        "INIT 0 2 8 8 100",
        "CONFIG 6",
        "base_cargo 60",
        "up_cargo 30",
        "base_mine 10",
        "up_mine 5",
        "deposit_range 1",
        "max_rovers 40",
        "VAULTS 2",
        "0 1 1",
        "1 6 6",
    ]


def make_bot():
    bot = Bot(init_lines())
    bot.read_turn([
        "TURN 10",
        "PLAYERS 2",
        "0 500 1 0 0 0 0 0",
        "1 500 1 0 0 0 0 0",
        "ROVERS 2",
        "1 0 1 1 100 0 STANDARD 0",
        "2 0 2 1 100 0 MINER 0",
        "CELLS 3",
        "1 1 . 20 0",
        "2 1 . 0 0",
        "3 1 ~ 50 0",
        "PORTALS 0",
        "WARNINGS 0",
    ])
    return bot


class BotTests(unittest.TestCase):
    def test_turn_parser_retains_fog_memory_and_updates_visible_resources(self):
        bot = make_bot()
        bot.read_turn([
            "TURN 11",
            "PLAYERS 2",
            "0 500 1 0 0 0 0 0",
            "1 500 1 0 0 0 0 0",
            "ROVERS 1",
            "2 0 2 1 100 20 MINER 0",
            "CELLS 1",
            "2 1 . 0 3",
            "PORTALS 0",
            "WARNINGS 0",
        ])
        self.assertEqual(bot.tile[(1, 1)], ".")
        self.assertEqual(bot.ore[(1, 1)], 20)
        self.assertEqual(bot.coins[(2, 1)], 3)
        self.assertNotIn(1, {rover.id for rover in bot.rovers})

    def test_router_avoids_known_rock_and_prices_oil_as_extra_turn(self):
        bot = make_bot()
        bot.tile[(2, 1)] = "#"
        bot.tile[(1, 2)] = "~"
        distances, first = bot.route_map((1, 1), set())
        self.assertEqual(first[(1, 2)], "S")
        self.assertEqual(distances[(1, 2)], 20)
        self.assertNotIn((2, 1), distances)

    def test_router_uses_a_discovered_portal_pair(self):
        bot = make_bot()
        bot.tile[(2, 1)] = "P"
        bot.tile[(5, 5)] = "P"
        bot.portals = {(2, 1): (5, 5), (5, 5): (2, 1)}
        distances, first = bot.route_map((1, 1), set())
        self.assertEqual(first[(5, 6)], "E")
        self.assertEqual(distances[(5, 6)], 22)

    def test_rover_mines_visible_ore_under_its_position(self):
        bot = make_bot()
        miner = Rover(2, 0, 3, 1, 100, 0, "MINER", False)
        bot.rovers = [miner]
        bot.ore[(3, 1)] = 40
        self.assertEqual(bot.rover_commands(), ["X 2"])

    def test_loaded_miner_returns_toward_vault_instead_of_mining(self):
        bot = make_bot()
        miner = Rover(2, 0, 4, 1, 100, 80, "MINER", False)
        bot.rovers = [miner]
        bot.players[0].bank = 0
        commands = bot.rover_commands()
        self.assertEqual(len(commands), 1)
        self.assertTrue(commands[0].startswith("M 2 "))

    def test_stuck_miner_does_not_move_while_returning_to_deposit(self):
        bot = make_bot()
        bot.rovers = [Rover(2, 0, 4, 1, 100, 80, "MINER", True)]
        commands = bot.rover_commands()
        self.assertFalse(any(command.startswith("M 2 ") for command in commands))

    def test_team_commands_do_not_spawn_on_an_enemy_occupied_vault(self):
        bot = make_bot()
        bot.rovers = [Rover(2, 0, 3, 1, 100, 0, "MINER", False)]
        bot.enemies = [Rover(99, 1, 1, 1, 100, 0, "STANDARD", False)]
        self.assertFalse(any(command.startswith("S ") for command in bot.team_commands()))

    def test_decide_does_not_spawn_when_a_rover_moves_onto_the_vault(self):
        bot = make_bot()
        bot.rovers = [Rover(2, 0, 2, 1, 100, 0, "MINER", False)]
        bot.rover_commands = lambda: ["M 2 W"]
        self.assertFalse(any(command.startswith("S ") for command in bot.decide()))

    def test_decide_still_spawns_when_the_vault_will_be_clear(self):
        bot = make_bot()
        bot.rovers = [Rover(2, 0, 3, 1, 100, 0, "MINER", False)]
        bot.enemies = []
        bot.rover_commands = lambda: []
        self.assertIn("S MINER", bot.decide())

    def test_each_rover_receives_at_most_one_action(self):
        bot = make_bot()
        commands = bot.decide()
        rover_ids = []
        for command in commands:
            parts = command.split()
            if parts[0] in ("M", "X", "A", "T", "R"):
                rover_ids.append(int(parts[1]))
        self.assertEqual(len(rover_ids), len(set(rover_ids)))

    def test_vacated_cell_allows_trailing_rover_to_follow(self):
        bot = make_bot()
        bot.ore[(1, 1)] = 0
        bot.rovers = [
            Rover(1, 0, 1, 1, 100, 0, "MINER", False),
            Rover(2, 0, 2, 1, 100, 80, "MINER", False),
        ]
        bot.ore[(4, 1)] = 50
        bot.players[0].bank = 0
        cmds = bot.rover_commands()
        # Rover 1 on home (1,1) clears home; Rover 2 can move onto (1,1) or adjacent deposit cell
        self.assertTrue(any(c.startswith("M 1 ") for c in cmds))
        self.assertTrue(any(c.startswith("M 2 ") for c in cmds))

    def test_assign_attacks_combines_focus_fire_without_overkill(self):
        bot = make_bot()
        # Three adjacent Standards (20 atk each): two (40) suffice for 40-HP enemy 90, freeing the third for enemy 91
        bot.rovers = [
            Rover(1, 0, 2, 2, 100, 0, "STANDARD", False),
            Rover(2, 0, 3, 1, 100, 0, "STANDARD", False),
            Rover(3, 0, 4, 2, 100, 0, "STANDARD", False),
        ]
        bot.enemies = [
            Rover(90, 1, 3, 2, 40, 0, "STANDARD", False),
            Rover(91, 1, 5, 2, 100, 0, "STANDARD", False),
        ]
        atk_map = bot._assign_attacks()
        assigned_to_90 = [rid for rid, eid in atk_map.items() if eid == 90]
        self.assertEqual(len(assigned_to_90), 2)
        self.assertEqual(atk_map.get(3), 91)

    def test_endgame_upgrade_cutoff_prevents_wasting_bank(self):
        bot = make_bot()
        bot.turn = 95  # max_turns = 100 -> 5 turns left
        bot.players[0].bank = 1000
        bot.rovers = [
            Rover(1, 0, 2, 1, 100, 0, "MINER", False),
            Rover(2, 0, 3, 1, 100, 0, "MINER", False),
            Rover(3, 0, 4, 1, 100, 0, "STANDARD", False),
        ]
        cmds = bot.team_commands([])
        self.assertFalse(any(c.startswith("U ") for c in cmds))
        self.assertFalse(any(c.startswith("S ") for c in cmds))

    def test_scan_spend_is_reserved_before_upgrade_and_spawn(self):
        bot = make_bot()
        bot.turn = 20
        bot.players[0].bank = 160
        bot.cfg["scan_cost"] = 25
        bot._scan_spent_this_turn = 25
        bot.rovers = [
            Rover(1, 0, 2, 1, 100, 0, "MINER", False),
            Rover(2, 0, 3, 1, 100, 0, "MINER", False),
        ]
        cmds = bot.team_commands([])
        # Remaining bank after scan is 135, which cannot afford a 150-cost upgrade
        self.assertFalse(any(c.startswith("U ") for c in cmds))

    def test_turret_danger_is_computed_and_penalized_in_routing(self):
        bot = make_bot()
        bot.cfg["turret_range"] = 2
        bot._compute_turret_danger()
        self.assertIn((6, 6), bot._turret_danger)
        self.assertIn((5, 5), bot._turret_danger)
        distances, _ = bot.route_map((4, 5), set())
        self.assertGreater(distances[(5, 5)], 200)

    def test_four_player_init_and_orbit_symmetry(self):
        bot = Bot([
            "INIT 0 4 16 16 100",
            "CONFIG 1",
            "max_rovers 40",
            "VAULTS 4",
            "0 2 2",
            "1 13 2",
            "2 13 13",
            "3 2 13",
        ])
        self.assertTrue(bot.sym_enabled)
        self.assertEqual(bot._orbit((2, 2)), [(2, 2), (13, 2), (13, 13), (2, 13)])

    def test_main_loop_recovers_from_decide_exception(self):
        import io
        from unittest.mock import patch
        from submission import bot as bot_mod

        fake_in = io.StringIO(
            "\n".join(init_lines() + ["END", "TURN 1", "PLAYERS 2", "0 100 1 0 0 0 0 0", "1 100 1 0 0 0 0 0", "ROVERS 0", "CELLS 0", "PORTALS 0", "WARNINGS 0", "END"]) + "\n"
        )
        fake_out = io.StringIO()
        with patch.object(bot_mod.sys, "stdin", fake_in), patch.object(bot_mod.sys, "stdout", fake_out), patch.object(bot_mod.Bot, "decide", side_effect=RuntimeError("boom")):
            bot_mod.main()
        lines = fake_out.getvalue().splitlines()
        self.assertEqual(lines, ["READY", "1"])


if __name__ == "__main__":
    unittest.main()
