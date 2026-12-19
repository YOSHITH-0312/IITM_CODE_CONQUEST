import unittest
from submission.bot import Bot, Rover

class ExploreParityTests(unittest.TestCase):
    def test_large_map_frontier_on_odd_odd_coordinates_is_eventually_selected(self):
        bot = Bot([
            "INIT 0 2 8 8 100", "CONFIG 2", "deposit_range 1", "max_rovers 40",
            "VAULTS 2", "0 1 1", "1 6 6",
        ])
        bot.width = 40
        bot.height = 40
        rover = Rover(7, 0, 20, 20, 100, 0, "STANDARD", False)
        frontier = (3, 3)
        bot.tile = {(x, y): "." for y in range(40) for x in range(40) if (x, y) != frontier}
        bot.turn = 1  # (turn + id) % 4 starts at the even/even parity
        selected = []
        for _ in range(4):
            target = bot._pick_explore_target(rover, set())
            if target is not None:
                selected.append(target)
            bot.turn += 1
        self.assertIn(frontier, selected)


if __name__ == "__main__":
    unittest.main()
