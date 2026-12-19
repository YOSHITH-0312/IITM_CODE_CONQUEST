#!/usr/bin/env python3
"""ZERO_DAY NEXT: competitive, fog-aware Code Conquest bot."""

from __future__ import annotations

import heapq
import math
import sys
import time
from dataclasses import dataclass
from typing import Dict, Iterable, List, Optional, Set, TextIO, Tuple

Coord = Tuple[int, int]
DIRS: Tuple[Tuple[str, int, int], ...] = (("N", 0, -1), ("E", 1, 0), ("S", 0, 1), ("W", -1, 0))
DIR_DELTA: Dict[str, Tuple[int, int]] = {name: (dx, dy) for name, dx, dy in DIRS}
UPGRADES: Tuple[str, ...] = ("CARGO", "DRILL", "ARMOR", "WEAPON", "SENSOR")
CLASSES: Tuple[str, ...] = ("STANDARD", "MINER", "CARRIER", "SCOUT")

INF = 10**9
_LOG_BUDGET = [16000]


def log(msg: str) -> None:
    try:
        if _LOG_BUDGET[0] <= 0:
            return
        _LOG_BUDGET[0] -= len(msg) + 1
        sys.stderr.write(msg + "\n")
        sys.stderr.flush()
    except Exception:
        pass


@dataclass
class Rover:
    id: int
    owner: int
    x: int
    y: int
    hp: int
    cargo: int
    cls: str
    stuck: bool

    @property
    def pos(self) -> Coord:
        return (self.x, self.y)


@dataclass
class PlayerState:
    bank: int
    alive: int
    levels: Dict[str, int]


class Bot:
    def __init__(self, init_lines: List[str]) -> None:
        if not init_lines or len(init_lines[0].split()) != 6 or init_lines[0].split()[0] != "INIT":
            raise ValueError("invalid INIT header")
        _, me, players, width, height, max_turns = init_lines[0].split()
        self.me = int(me)
        self.player_count = int(players)
        self.width = int(width)
        self.height = int(height)
        self.max_turns = int(max_turns)
        self.cfg: Dict[str, int] = {}
        self.vaults: Dict[int, Coord] = {}
        self._parse_init_body(init_lines[1:])
        if self.me not in self.vaults:
            raise ValueError("INIT is missing the current player's vault")
        self.home = self.vaults[self.me]

        # Persistent map & fog memory
        self.tile: Dict[Coord, str] = {}
        self.ore: Dict[Coord, int] = {}
        self.coins: Dict[Coord, int] = {}
        self.seen: Dict[Coord, int] = {}
        self.portals: Dict[Coord, Coord] = {}
        self.safe_cells: Set[Coord] = set()
        self.scanned_cells: Set[Coord] = set()
        self.suspected_mines: Set[Coord] = set()
        self.inferred_tile: Dict[Coord, str] = {}
        self.inferred_ore: Dict[Coord, int] = {}

        # Symmetry inference validation (2P 180-deg / 4P 4-way)
        self.sym_enabled = self._check_vault_symmetry()
        self.sym_checked = 0
        self.sym_mismatches = 0

        # Mark vault spawn/safety zones (mines excluded within r^2 <= 16 in engine)
        for vx, vy in self.vaults.values():
            for dy in range(-4, 5):
                for dx in range(-4, 5):
                    if dx * dx + dy * dy <= 16:
                        p = (vx + dx, vy + dy)
                        if self.in_bounds(p):
                            self.safe_cells.add(p)

        # Dynamic per-turn & historical state
        self.assignments: Dict[int, Coord] = {}
        self.coin_claims: Dict[int, Coord] = {}
        self.players: Dict[int, PlayerState] = {}
        self.rovers: List[Rover] = []
        self.enemies: List[Rover] = []
        self.turn = 0
        self.warnings: List[str] = []
        self.last_moves: Dict[int, Tuple[Coord, Coord]] = {}
        self.prev_pos: Dict[int, Coord] = {}
        self.temp_penalties: Dict[Coord, Tuple[int, float]] = {}
        self.known_rover_ids: Set[int] = set()
        self.death_turns: List[int] = []
        self.enemy_std_history: List[Tuple[int, int]] = []
        self.prev_bank: Optional[int] = None
        self.spent_last = 0
        self.avg_income = 0.0
        self.scans_done = 0
        self.scouts_spawned = 0
        self.last_scan_turn = -100
        self.enemy_near_home_turns = 0
        self.enemy_raider_turns = 0
        self.enemy_aggressive = False

        # Cached turn fields
        self._home_dist: Dict[Coord, float] = {}
        self._turret_danger: Set[Coord] = set()
        self._turn_start = 0.0
        self._turn_deadline = 0.0
        self._scan_spent_this_turn = 0

    def _parse_init_body(self, lines: List[str]) -> None:
        i = 0
        while i < len(lines):
            parts = lines[i].split()
            i += 1
            if not parts:
                continue
            head = parts[0].upper()
            if head == "CONFIG":
                count = int(parts[1])
                for row in lines[i:i + count]:
                    kv = row.split()
                    if len(kv) >= 2:
                        self.cfg[kv[0]] = int(kv[1])
                i += count
            elif head == "VAULTS":
                count = int(parts[1])
                for row in lines[i:i + count]:
                    vals = row.split()
                    if len(vals) >= 3:
                        player, x, y = map(int, vals[:3])
                        self.vaults[player] = (x, y)
                i += count

    def _orbit(self, pos: Coord) -> List[Coord]:
        x, y = pos
        w, h = self.width, self.height
        if self.player_count == 4:
            return [(x, y), (w - 1 - x, y), (w - 1 - x, h - 1 - y), (x, h - 1 - y)]
        return [(x, y), (w - 1 - x, h - 1 - y)]

    def _check_vault_symmetry(self) -> bool:
        if self.player_count not in (2, 4) or len(self.vaults) != self.player_count:
            return False
        v0 = self.vaults.get(0)
        if v0 is None:
            return False
        expected = self._orbit(v0)
        return all(self.vaults.get(p) == expected[p] for p in range(self.player_count))

    def read_turn(self, lines: List[str]) -> None:
        if not lines or len(lines[0].split()) < 2 or lines[0].split()[0] != "TURN":
            raise ValueError("invalid TURN header")
        self.turn = int(lines[0].split()[1])
        self.players = {}
        self.rovers = []
        self.enemies = []
        self.warnings = []
        i = 1
        while i < len(lines):
            parts = lines[i].split()
            i += 1
            if not parts:
                continue
            section = parts[0].upper()
            count = int(parts[1]) if len(parts) > 1 else 0
            rows = lines[i:i + count]
            i += count
            if section == "PLAYERS":
                for row in rows:
                    values = list(map(int, row.split()))
                    if len(values) >= 3:
                        player, bank, alive = values[:3]
                        self.players[player] = PlayerState(bank, alive, dict(zip(UPGRADES, values[3:])))
            elif section == "ROVERS":
                for row in rows:
                    toks = row.split()
                    if len(toks) < 8:
                        continue
                    rid, owner, x, y, hp, cargo, cls, stuck = toks[:8]
                    rover = Rover(
                        int(rid), int(owner), int(x), int(y), int(hp), int(cargo),
                        cls.upper(), stuck == "1",
                    )
                    (self.rovers if rover.owner == self.me else self.enemies).append(rover)
            elif section == "CELLS":
                for row in rows:
                    toks = row.split()
                    if len(toks) < 5:
                        continue
                    x, y, terrain, ore_s, coins_s = toks[:5]
                    pos = (int(x), int(y))
                    ore_v = int(ore_s)
                    coins_v = int(coins_s)
                    if self.sym_enabled and pos not in self.tile and pos in self.inferred_tile:
                        self.sym_checked += 1
                        inf_t = self.inferred_tile[pos]
                        if inf_t != terrain and not (terrain == "H" and inf_t == "."):
                            self.sym_mismatches += 1
                    self.tile[pos] = terrain
                    self.ore[pos] = ore_v
                    self.coins[pos] = coins_v
                    self.seen[pos] = self.turn
                    self.inferred_tile.pop(pos, None)
                    self.inferred_ore.pop(pos, None)
                    if terrain != "H":
                        self.suspected_mines.discard(pos)
                    else:
                        self.safe_cells.add(pos)
                    if self.sym_enabled:
                        for m in self._orbit(pos):
                            if m == pos or m in self.tile:
                                continue
                            if terrain == "H":
                                if m not in self.safe_cells:
                                    self.suspected_mines.add(m)
                            else:
                                self.inferred_tile[m] = terrain
                                if m not in self.seen:
                                    self.inferred_ore[m] = ore_v
            elif section == "PORTALS":
                for row in rows:
                    vals = row.split()
                    if len(vals) >= 4:
                        ax, ay, bx, by = map(int, vals[:4])
                        a, b = (ax, ay), (bx, by)
                        self.portals[a] = b
                        self.portals[b] = a
                        self.tile.setdefault(a, "P")
                        self.tile.setdefault(b, "P")
                        self.safe_cells.add(a)
                        self.safe_cells.add(b)
                        self.suspected_mines.discard(a)
                        self.suspected_mines.discard(b)
            elif section == "WARNINGS":
                self.warnings = rows

        if self.sym_enabled and self.sym_checked >= 25 and self.sym_mismatches > 0.05 * self.sym_checked:
            self.sym_enabled = False
            self.inferred_tile.clear()
            self.inferred_ore.clear()
            self.suspected_mines.clear()

        # Mark cells passively sensed by vault / rovers as safe if no mine was shown
        self._update_sensed_safe()
        self._update_tracking()

        living_ids = {rover.id for rover in self.rovers}
        self.assignments = {
            rid: pos for rid, pos in self.assignments.items()
            if rid in living_ids and self.ore.get(pos, 0) > 0 and self.tile.get(pos) not in ("#", "H")
        }
        self.coin_claims.clear()

    def _update_sensed_safe(self) -> None:
        sources: List[Tuple[Coord, int]] = [(self.home, self.sense_radius("STANDARD"))]
        for r in self.rovers:
            sr = self.sense_radius(r.cls)
            if sr > 0:
                sources.append((r.pos, sr))
        for (sx, sy), sr in sources:
            if sr <= 0:
                continue
            lim = sr * sr + sr
            for dy in range(-sr, sr + 1):
                ny = sy + dy
                if not (0 <= ny < self.height):
                    continue
                for dx in range(-sr, sr + 1):
                    if dx * dx + dy * dy <= lim:
                        nx = sx + dx
                        if 0 <= nx < self.width:
                            p = (nx, ny)
                            self.safe_cells.add(p)
                            if self.tile.get(p) != "H":
                                self.suspected_mines.discard(p)

    def _update_tracking(self) -> None:
        if self.me in self.players:
            bank = self.bank()
            if self.prev_bank is not None:
                delta = bank - self.prev_bank + self.spent_last
                self.avg_income = 0.85 * self.avg_income + 0.15 * max(0, delta)
            self.prev_bank = bank

        living_ids = {r.id for r in self.rovers}
        if self.known_rover_ids:
            losses = len(self.known_rover_ids - living_ids)
            if losses > 0:
                self.death_turns.extend([self.turn] * losses)
                if len(self.death_turns) > 80:
                    self.death_turns = self.death_turns[-80:]
        self.known_rover_ids = living_ids

        # Process warnings (portal exit blocked, move bounce, etc.)
        if self.warnings:
            if self.turn <= 10 or self.turn % 25 == 0:
                log(f"T{self.turn} warnings: {' | '.join(self.warnings[:3])}")
            for w in self.warnings:
                wl = w.lower()
                parts = w.split()
                rid = None
                if len(parts) >= 2 and parts[0] in ("M", "A", "X", "T", "R"):
                    try:
                        rid = int(parts[1].rstrip(":"))
                    except ValueError:
                        rid = None
                if rid is not None and rid in self.last_moves:
                    src, dst = self.last_moves[rid]
                    if "portal exit is blocked" in wl:
                        landing = self.portals.get(dst, dst)
                        self.temp_penalties[landing] = (self.turn + 2, 14.0)
                    elif "blocked" in wl or "off the map" in wl:
                        self.temp_penalties[dst] = (self.turn + 2, 6.0)

        # Penalize unexpected move bounces if not stuck
        rover_by_id = {r.id: r for r in self.rovers}
        for rid, (src, dst) in self.last_moves.items():
            r = rover_by_id.get(rid)
            if r is not None and not r.stuck and r.pos == src and dst not in self.temp_penalties:
                self.temp_penalties[dst] = (self.turn + 2, 4.0)

        # Prune expired penalties
        for k in [k for k, (exp, _) in self.temp_penalties.items() if exp < self.turn]:
            del self.temp_penalties[k]

        # Opponent aggression & standard peak tracking
        estd = sum(1 for e in self.enemies if e.cls == "STANDARD")
        self.enemy_std_history.append((self.turn, estd))
        if len(self.enemy_std_history) > 80:
            self.enemy_std_history = self.enemy_std_history[-80:]

        def_rad = max(8, (self.width + self.height) // 6)
        near_home = sum(1 for e in self.enemies if self.manhattan(e.pos, self.home) <= def_rad)
        raiders = sum(1 for e in self.enemies if self.manhattan(e.pos, self.home) <= self.cfg.get("deposit_range", 1) + 2)
        if near_home > 0:
            self.enemy_near_home_turns += 1
        if raiders > 0:
            self.enemy_raider_turns += 1
        self.enemy_aggressive = (
            self.enemy_raider_turns >= 2
            or (self.enemy_near_home_turns >= 4 and len(self.enemies) >= 2)
            or self.recent_losses(40) >= 3
        )

    # ------------------------------------------------------------------ stats & config
    def level(self, name: str) -> int:
        ps = self.players.get(self.me)
        return ps.levels.get(name, 0) if ps else 0

    def bank(self) -> int:
        ps = self.players.get(self.me)
        return ps.bank if ps else 0

    def stat_percent(self, cls: str, stat: str) -> int:
        if cls == "STANDARD":
            return 100
        defaults = {
            "MINER": {"hp": 80, "cargo": 140, "mine": 200, "attack": 50},
            "CARRIER": {"hp": 120, "cargo": 300, "mine": 0, "attack": 50},
            "SCOUT": {"hp": 60, "cargo": 50, "mine": 50, "attack": 50},
        }
        fallback = defaults.get(cls, {}).get(stat, 100)
        return self.cfg.get(cls.lower() + "_" + stat, fallback)

    def max_hp(self, cls: str, armor_lvl: Optional[int] = None) -> int:
        lv = self.level("ARMOR") if armor_lvl is None else armor_lvl
        base = self.cfg.get("base_hp", 100) + self.cfg.get("up_hp", 40) * lv
        return max(1, base * self.stat_percent(cls, "hp") // 100)

    def capacity(self, rover: Rover) -> int:
        return self.class_capacity(rover.cls)

    def class_capacity(self, cls: str) -> int:
        base = self.cfg.get("base_cargo", 60) + self.cfg.get("up_cargo", 30) * self.level("CARGO")
        return max(1, base * self.stat_percent(cls, "cargo") // 100)

    def mining_rate(self, rover: Rover) -> int:
        return self.class_mining_rate(rover.cls)

    def class_mining_rate(self, cls: str) -> int:
        if cls == "CARRIER":
            return 0
        base = self.cfg.get("base_mine", 10) + self.cfg.get("up_mine", 5) * self.level("DRILL")
        return base * self.stat_percent(cls, "mine") // 100

    def attack_power(self, rover: Rover, weapon_lvl: Optional[int] = None) -> int:
        return self.class_attack_power(rover.cls, weapon_lvl)

    def class_attack_power(self, cls: str, weapon_lvl: Optional[int] = None) -> int:
        lv = self.level("WEAPON") if weapon_lvl is None else weapon_lvl
        base = self.cfg.get("base_attack", 20) + self.cfg.get("up_attack", 10) * lv
        return base * self.stat_percent(cls, "attack") // 100

    def sense_radius(self, cls: str) -> int:
        bonus = 0 if cls == "STANDARD" else self.cfg.get(cls.lower() + "_sense", 2 if cls == "SCOUT" else 0)
        return self.cfg.get("base_sense", 0) + self.cfg.get("up_sense", 1) * self.level("SENSOR") + bonus

    def cost(self, cls: str) -> int:
        key = "spawn_cost" if cls == "STANDARD" else cls.lower() + "_cost"
        defaults = {"STANDARD": 100, "MINER": 115, "CARRIER": 75, "SCOUT": 70}
        return self.cfg.get(key, defaults.get(cls, 100))

    def upgrade_cost(self, next_level: int) -> int:
        if next_level <= 3:
            defaults = {1: 150, 2: 300, 3: 600}
            return self.cfg.get(f"up_cost_{next_level}", defaults.get(next_level, 600))
        c3 = self.cfg.get("up_cost_3", 600)
        return c3 * (1 << (next_level - 3))

    def recent_losses(self, window: int = 40) -> int:
        cutoff = self.turn - window
        return sum(1 for t in self.death_turns if t >= cutoff)

    def enemy_max_level(self, name: str) -> int:
        best = 0
        for pid, ps in self.players.items():
            if pid != self.me:
                best = max(best, ps.levels.get(name, 0))
        return best

    def enemy_std_peak(self, window: int = 40) -> int:
        cutoff = self.turn - window
        return max((cnt for t, cnt in self.enemy_std_history if t >= cutoff), default=0)

    def in_bounds(self, pos: Coord) -> bool:
        return 0 <= pos[0] < self.width and 0 <= pos[1] < self.height

    @staticmethod
    def manhattan(a: Coord, b: Coord) -> int:
        return abs(a[0] - b[0]) + abs(a[1] - b[1])

    # ------------------------------------------------------------------ navigation
    def _effective_tile(self, pos: Coord) -> str:
        t = self.tile.get(pos)
        if t is not None:
            return t
        if pos in self.suspected_mines:
            return "H"
        return self.inferred_tile.get(pos, "?")

    def _tile_step_cost(self, pos: Coord, allow_danger: bool = False) -> float:
        t = self._effective_tile(pos)
        if t in ("#", "H"):
            return INF
        if t == "~":
            c = 2.0
        elif t == "?":
            c = 1.4 if pos in self.safe_cells else 2.8
        else:
            c = 1.0 if pos in self.safe_cells else 1.15
        if not allow_danger and pos in self._turret_danger:
            c += 35.0
        pen = self.temp_penalties.get(pos)
        if pen is not None and pen[0] >= self.turn:
            c += pen[1]
        return c

    def _compute_turret_danger(self) -> None:
        danger: Set[Coord] = set()
        tr = self.cfg.get("turret_range", 2)
        for pid, (vx, vy) in self.vaults.items():
            if pid == self.me:
                continue
            ps = self.players.get(pid)
            if ps is not None and ps.alive == 0:
                continue
            for dy in range(-tr, tr + 1):
                rem = tr - abs(dy)
                ny = vy + dy
                if not (0 <= ny < self.height):
                    continue
                for dx in range(-rem, rem + 1):
                    nx = vx + dx
                    if 0 <= nx < self.width:
                        danger.add((nx, ny))
        self._turret_danger = danger

    def _compute_home_field(self) -> None:
        radius = self.cfg.get("deposit_range", 1)
        dist: Dict[Coord, float] = {}
        heap: List[Tuple[float, int, int]] = []
        hx, hy = self.home
        for dy in range(-radius, radius + 1):
            rem = radius - abs(dy)
            ny = hy + dy
            if not (0 <= ny < self.height):
                continue
            for dx in range(-rem, rem + 1):
                nx = hx + dx
                if not (0 <= nx < self.width):
                    continue
                p = (nx, ny)
                if self._effective_tile(p) in ("#", "H"):
                    continue
                # Slight preference for non-vault deposit cells so spawn tile stays clear
                d0 = 1.2 if p == self.home else 0.0
                dist[p] = d0
                heapq.heappush(heap, (d0, ny, nx))

        # Reverse Dijkstra: distance from any cell to deposit zone
        # Edge u -> v costs step_cost(v); in reverse from v -> u, add step_cost(v)
        # Wait: when stepping u -> v (or u -> portal_entry -> v), the mover pays step_cost(entry)!
        # So reverse relax: from land, predecessor is u adjacent to entry (entry = portal_partner(land) or land).
        reverse_portals = self.portals  # symmetric pairs
        while heap:
            d, y, x = heapq.heappop(heap)
            land = (x, y)
            if d > dist.get(land, INF):
                continue
            # Direct arrival onto land (or via portal partner onto land)
            entries = [land]
            if land in reverse_portals:
                entries.append(reverse_portals[land])
            for entry in entries:
                sc = self._tile_step_cost(entry)
                if sc >= INF:
                    continue
                nd = d + sc
                ex, ey = entry
                for _, dx, dy in DIRS:
                    u = (ex + dx, ey + dy)
                    if not self.in_bounds(u):
                        continue
                    if self._effective_tile(u) in ("#", "H"):
                        continue
                    if nd < dist.get(u, INF):
                        dist[u] = nd
                        heapq.heappush(heap, (nd, u[1], u[0]))
        self._home_dist = dist

    def route_map(self, start: Coord, blocked: Set[Coord]) -> Tuple[Dict[Coord, int], Dict[Coord, Optional[str]]]:
        """Bounded weighted Dijkstra preserving integer costs (10/12/20) for compatibility & targeted queries."""
        distances: Dict[Coord, int] = {start: 0}
        first: Dict[Coord, Optional[str]] = {start: None}
        queue: List[Tuple[int, int, int]] = [(0, start[1], start[0])]
        expanded = 0
        expansion_limit = min(self.width * self.height, 1536)
        while queue and expanded < expansion_limit:
            distance, y, x = heapq.heappop(queue)
            pos = (x, y)
            if distance != distances.get(pos):
                continue
            expanded += 1
            for direction, dx, dy in DIRS:
                entry = (x + dx, y + dy)
                if not self.in_bounds(entry) or entry in blocked:
                    continue
                terrain = self.tile.get(entry, "?")
                if terrain in ("#", "H") or entry in self.suspected_mines:
                    continue
                destination = self.portals.get(entry, entry)
                if destination in blocked:
                    continue
                dest_terrain = self.tile.get(destination, "?")
                if dest_terrain in ("#", "H") or destination in self.suspected_mines:
                    continue
                step = 20 if terrain == "~" else (12 if terrain == "?" else 10)
                if entry in self._turret_danger or destination in self._turret_danger:
                    step += 300
                next_distance = distance + step
                if next_distance < distances.get(destination, INF):
                    distances[destination] = next_distance
                    first[destination] = direction if pos == start else first[pos]
                    heapq.heappush(queue, (next_distance, destination[1], destination[0]))
        return distances, first

    def _astar_dir(
        self,
        start: Coord,
        goal: Coord,
        step_blocked: Set[Coord],
        allow_danger: bool = False,
        max_exp: int = 900,
    ) -> Optional[str]:
        if start == goal:
            return None
        use_h = 0.0 if self.portals else 0.95
        gx, gy = goal
        best: Dict[Coord, float] = {start: 0.0}
        first: Dict[Coord, Optional[str]] = {start: None}
        heap: List[Tuple[float, float, int, int]] = [(0.0, 0.0, start[1], start[0])]
        exp = 0
        while heap and exp < max_exp:
            if (exp & 63) == 0 and time.perf_counter() > self._turn_deadline:
                break
            _, gc, y, x = heapq.heappop(heap)
            pos = (x, y)
            if pos == goal:
                return first[pos]
            if gc > best.get(pos, INF):
                continue
            exp += 1
            for direction, dx, dy in DIRS:
                entry = (x + dx, y + dy)
                if not self.in_bounds(entry):
                    continue
                sc = self._tile_step_cost(entry, allow_danger=allow_danger)
                if sc >= INF:
                    continue
                if pos == start and entry in step_blocked:
                    continue
                land = self.portals.get(entry, entry)
                if land != entry:
                    if pos == start and land in step_blocked:
                        continue
                    lsc = self._tile_step_cost(land, allow_danger=allow_danger)
                    if lsc >= INF:
                        continue
                # Avoid routing through currently occupied/claimed cells at depth >= 2 so rovers route around stationary miners
                if entry != goal and pos != start and (entry in step_blocked or entry in self._enemy_cells):
                    sc += 4.5
                ng = gc + sc
                if ng < best.get(land, INF):
                    best[land] = ng
                    first[land] = direction if pos == start else first[pos]
                    h = use_h * (abs(land[0] - gx) + abs(land[1] - gy))
                    heapq.heappush(heap, (ng + h, ng, land[1], land[0]))
        return None

    def deposit_cells(self, blocked: Set[Coord]) -> List[Coord]:
        radius = self.cfg.get("deposit_range", 1)
        return [
            (x, y)
            for x in range(max(0, self.home[0] - radius), min(self.width, self.home[0] + radius + 1))
            for y in range(max(0, self.home[1] - radius), min(self.height, self.home[1] + radius + 1))
            if abs(x - self.home[0]) + abs(y - self.home[1]) <= radius
            and (x, y) not in blocked
            and self._effective_tile((x, y)) not in ("#", "H")
        ]

    # ------------------------------------------------------------------ targeting & economy
    def _known_ore_items(self) -> List[Tuple[Coord, int, bool]]:
        items: List[Tuple[Coord, int, bool]] = []
        for pos, amount in self.ore.items():
            if amount > 0 and self.tile.get(pos) not in ("#", "H"):
                items.append((pos, amount, True))
        if self.sym_enabled:
            for pos, amount in self.inferred_ore.items():
                if amount > 0 and pos not in self.tile and self._effective_tile(pos) not in ("#", "H"):
                    items.append((pos, amount, False))
        return items

    def _avg_ore_dist(self) -> float:
        dists: List[float] = []
        for pos in self.assignments.values():
            d = self._home_dist.get(pos)
            if d is not None and d < INF:
                dists.append(d)
        if not dists:
            near = sorted(
                d for pos, amt in self.ore.items()
                if amt >= 15 for d in [self._home_dist.get(pos, INF)] if d < INF
            )[:4]
            if near:
                return max(4.0, sum(near) / len(near))
            return max(5.0, (self.width + self.height) * 0.14)
        return max(4.0, sum(dists) / len(dists))

    def _far_workers(self, far_thresh: float) -> List[Rover]:
        res: List[Rover] = []
        for r in self.rovers:
            if r.cls not in ("MINER", "STANDARD"):
                continue
            tgt = self.assignments.get(r.id, r.pos)
            hd = self._home_dist.get(tgt, float(self.manhattan(tgt, self.home)))
            if hd > far_thresh:
                res.append(r)
        return res

    def _cycle_turns(self, cap: int, rate: int, dist_home: float) -> float:
        r_eff = max(0.5, float(rate))
        c_eff = max(1.0, float(cap))
        return math.ceil(c_eff / r_eff) + 2.0 * dist_home + 2.0

    def _want_standards(self, alive: int, def_rad: int) -> int:
        threats = sum(1 for e in self.enemies if self.manhattan(e.pos, self.home) <= def_rad)
        peak_estd = self.enemy_std_peak(40)
        ew_lvl = max(self.enemy_max_level("WEAPON"), self.enemy_max_level("ARMOR"))
        base = 2 if (self.turn >= 18 and alive >= 4) else 1
        if peak_estd >= 3 or ew_lvl >= 1 or self.recent_losses(40) >= 2:
            base = max(base, min(12, int(math.ceil(1.1 * peak_estd)) + 1))
        if self.enemy_aggressive:
            base = max(base, min(14, int(0.32 * alive)))
        if threats > 0:
            base = max(base, threats + 2)
        return min(base, max(2, int(0.45 * alive) + 1))

    def best_resource(
        self,
        rover: Rover,
        distances: Dict[Coord, int],
        claimed: Set[Coord],
    ) -> Optional[Coord]:
        room = self.capacity(rover) - rover.cargo
        if room <= 0:
            return None
        candidates: List[Tuple[float, Coord]] = []
        for pos, amount in self.ore.items():
            if amount <= 0 or self.tile.get(pos) in ("#", "H") or pos not in distances:
                continue
            age = self.turn - self.seen.get(pos, self.turn)
            if age > 120:
                continue
            available = min(amount, room)
            freshness = max(0.2, 1.0 - age / 150.0)
            travel = distances[pos] / 10.0
            score = available * freshness / (1.0 + travel)
            if pos in claimed:
                score *= 0.35
            if self.assignments.get(rover.id) == pos:
                score *= 1.12
            candidates.append((score, pos))
        for pos, amount in self.coins.items():
            if amount <= 0 or pos not in distances:
                continue
            age = self.turn - self.seen.get(pos, self.turn)
            if age > 30:
                continue
            score = min(amount, room) * max(0.2, 1.0 - age / 40.0) / (1.0 + distances[pos] / 10.0)
            if pos in claimed:
                score *= 0.25
            candidates.append((score, pos))
        return max(candidates, key=lambda item: (item[0], -item[1][1], -item[1][0]))[1] if candidates else None

    def _pick_ore_target(
        self,
        rover: Rover,
        claimed: Set[Coord],
        ore_items: List[Tuple[Coord, int, bool]],
        enemy_threat: Set[Coord],
    ) -> Optional[Coord]:
        cap = self.capacity(rover)
        room = cap - rover.cargo
        if room <= 0:
            return None
        rate = max(1, self.mining_rate(rover))

        # Keep existing assignment if still strong and uncontested
        cur = self.assignments.get(rover.id)
        if cur is not None:
            cur_ore = self.ore.get(cur, 0)
            if (
                cur_ore > 0
                and self._effective_tile(cur) not in ("#", "H")
                and cur not in self._enemy_cells
                and (cur == rover.pos or cur not in claimed)
                and (rover.cls == "STANDARD" or cur not in enemy_threat)
            ):
                return cur

        r_home = self._home_dist.get(rover.pos, float(self.manhattan(rover.pos, self.home)))
        best: Optional[Coord] = None
        best_score = -1.0
        for pos, amount, direct in ore_items:
            if pos in self._turret_danger or pos in self._enemy_cells:
                continue
            if pos in claimed and pos != rover.pos:
                continue
            age = self.turn - self.seen.get(pos, self.turn) if direct else 10
            if age > 140:
                continue
            hd = self._home_dist.get(pos, INF)
            if hd >= INF:
                continue
            amt = float(min(amount, room))
            if not direct:
                amt *= 0.65
            if amt <= 0:
                continue
            man_d = float(self.manhattan(rover.pos, pos))
            travel = max(man_d, abs(hd - r_home)) if not self.portals else min(man_d, hd + r_home)
            if self._effective_tile(pos) == "~":
                travel += 1.0
            mt = math.ceil(amt / rate)
            # If a carrier is likely assisting far mines, amortize return distance
            ret_factor = 0.65 if (hd > 8 and self._carrier_count > 0) else 1.0
            trip = travel + mt + hd * ret_factor + 1.0
            freshness = max(0.25, 1.0 - age / 160.0)
            score = (rover.cargo + amt) * freshness / trip
            if pos == cur:
                score *= 1.15
            if rover.cls != "STANDARD" and pos in enemy_threat:
                score *= 0.25 if (self.enemy_aggressive or self.recent_losses(35) >= 2) else 0.45
            if score > best_score:
                best_score = score
                best = pos
        return best

    def _pick_coin_target(self, rover: Rover, enemy_threat: Set[Coord]) -> Optional[Coord]:
        room = self.capacity(rover) - rover.cargo
        if room < 12 or rover.stuck:
            return None
        best: Optional[Coord] = None
        best_score = 0.0
        for pos, amount in self.coins.items():
            if amount <= 0 or pos == rover.pos or pos in self._turret_danger or pos in self._enemy_cells:
                continue
            age = self.turn - self.seen.get(pos, self.turn)
            if age > 25:
                continue
            if any(c == pos and rid != rover.id for rid, c in self.coin_claims.items()):
                continue
            d = self.manhattan(rover.pos, pos)
            if d > 6:
                continue
            if rover.cls != "STANDARD" and pos in enemy_threat:
                continue
            val = min(amount, room)
            if val < 15:
                continue
            sc = val / (d + 2.0)
            if sc > best_score:
                best_score = sc
                best = pos
        return best

    def explore_target(self, distances: Dict[Coord, int], claimed: Set[Coord]) -> Optional[Coord]:
        unknown = [
            pos for pos in distances
            if pos not in self.tile and pos not in claimed
        ]
        if not unknown:
            unknown = [pos for pos in distances if pos not in self.tile]
        if not unknown:
            return None
        return min(unknown, key=lambda pos: (distances[pos], pos[1], pos[0]))

    def _pick_explore_target(self, rover: Rover, claimed: Set[Coord]) -> Optional[Coord]:
        # Opportunistically probe nearby undiscovered portals with Scouts or empty workers
        if rover.cargo < 20:
            best_p: Optional[Coord] = None
            best_pd = 99
            for pos, t in self.tile.items():
                if t == "P" and pos not in self.portals and pos not in claimed and pos not in self._turret_danger:
                    d = self.manhattan(rover.pos, pos)
                    if d <= (10 if rover.cls == "SCOUT" else 5) and d < best_pd:
                        best_pd = d
                        best_p = pos
            if best_p is not None:
                return best_p

        cx, cy = self.width // 2, self.height // 2
        best: Optional[Coord] = None
        best_val = 1e18
        step = 2 if (self.width * self.height >= 1400) else 1
        if step == 2:
            # Rotate the sampled parity so large-map frontiers on odd/even
            # coordinate classes are eventually considered without scanning
            # four times as many cells on every turn.
            phase = (self.turn + rover.id) % 4
            x_start = phase & 1
            y_start = (phase >> 1) & 1
        else:
            x_start = y_start = 0
        rx, ry = rover.pos
        for y in range(y_start, self.height, step):
            for x in range(x_start, self.width, step):
                p = (x, y)
                if p in self.tile or p in claimed or p in self._turret_danger or p in self.suspected_mines:
                    continue
                if self._effective_tile(p) == "#":
                    continue
                d = abs(x - rx) + abs(y - ry)
                center_bias = 0.25 * (abs(x - cx) + abs(y - cy))
                # Spread units slightly by rover id
                spread = ((x * 7 + y * 13 + rover.id * 5) % 5) * 0.4
                val = d + center_bias + spread
                if val < best_val:
                    best_val = val
                    best = p
        return best

    # ------------------------------------------------------------------ team decisions
    def team_commands(self, planned_rover_commands: Optional[List[str]] = None) -> List[str]:
        # Engine executes U (step 1) -> R (step 6) -> S (step 10), so reserve scan cost up front.
        bank = max(0, self.bank() - self._scan_spent_this_turn)
        reserve = self.cfg.get("spawn_cost", 100)
        min_cost = min(self.cost(c) for c in CLASSES)
        turns_left = self.max_turns - self.turn
        commands: List[str] = []

        alive = len(self.rovers)
        counts = {c: 0 for c in CLASSES}
        for r in self.rovers:
            counts[r.cls] += 1
        miners = counts["MINER"]
        workers = [r for r in self.rovers if r.cls in ("MINER", "STANDARD")]

        def_rad = max(8, (self.width + self.height) // 6)
        enemies_near_home = any(self.manhattan(e.pos, self.home) <= def_rad for e in self.enemies)
        d_avg = self._avg_ore_dist() if self._home_dist else max(5.0, (self.width + self.height) * 0.14)

        # Keep emergency reserve only when fleet is at 1 rover (about to be eliminated)
        emergency_reserve = min_cost if (alive <= 1 and turns_left > 15) else 0

        # 1. Evaluate best economic or combat upgrade with payback horizon check
        upgrade: Optional[str] = None
        max_level = self.cfg.get("max_level", 3)

        # Evaluate economic ROI of CARGO vs DRILL
        best_eco_up: Optional[str] = None
        best_eco_roi = 0.0
        best_eco_cost = 0
        want_save_eco_cost = 0
        if len(workers) >= 2 and turns_left > 25:
            for nm, stat_key, up_key in (("CARGO", "cargo", "up_cargo"), ("DRILL", "mine", "up_mine")):
                lv = self.level(nm)
                if lv >= max_level:
                    continue
                ucost = self.upgrade_cost(lv + 1)
                gain = 0.0
                for w in workers:
                    pct = self.stat_percent(w.cls, stat_key) / 100.0
                    dlt = self.cfg.get(up_key, 30 if nm == "CARGO" else 5) * pct
                    cw = self.class_capacity(w.cls)
                    rw = max(1, self.class_mining_rate(w.cls))
                    g0 = cw / self._cycle_turns(cw, rw, d_avg)
                    if nm == "DRILL":
                        g1 = cw / self._cycle_turns(cw, rw + int(dlt), d_avg)
                    else:
                        g1 = (cw + int(dlt)) / self._cycle_turns(cw + int(dlt), rw, d_avg)
                    gain += max(0.0, g1 - g0)
                if nm == "CARGO":
                    c_bonus = self.cfg.get("up_cargo", 30) * self.stat_percent("CARRIER", "cargo") / 100.0
                    gain += counts["CARRIER"] * 0.90 * c_bonus / max(8.0, 2.0 * d_avg)
                if gain * max(0, turns_left - 6) < 1.35 * ucost:
                    continue
                roi = gain / max(1, ucost)
                if bank - emergency_reserve < ucost:
                    if roi > 0.002 and ucost - bank <= 180:
                        want_save_eco_cost = max(want_save_eco_cost, ucost)
                    continue
                if roi > best_eco_roi:
                    best_eco_roi = roi
                    best_eco_up = nm
                    best_eco_cost = ucost

        # Combat parity upgrade check (ARMOR / WEAPON)
        combat_up: Optional[str] = None
        combat_up_cost = 0
        want_save_combat_cost = 0
        ew = self.enemy_max_level("WEAPON")
        ea = self.enemy_max_level("ARMOR")
        a_lv = self.level("ARMOR")
        w_lv = self.level("WEAPON")
        target_w = min(max_level, ew + (1 if (self.enemy_std_peak(40) >= 4 and counts["STANDARD"] >= 3) else 0))
        target_a = min(max_level, ea + (1 if (self.enemy_std_peak(40) >= 4 and counts["STANDARD"] >= 3) else 0))
        if (enemies_near_home or self.recent_losses(40) >= 3) and counts["STANDARD"] >= 2:
            target_a = min(max_level, max(target_a, a_lv + 1 if a_lv < 2 else a_lv))
            target_w = min(max_level, max(target_w, w_lv + 1 if w_lv < 2 else w_lv))

        urgent_combat = (
            (ew > w_lv or ea > a_lv) and counts["STANDARD"] >= 3
        ) or enemies_near_home or (self.recent_losses(40) >= 3 and counts["STANDARD"] >= 3)
        if turns_left > 45 and (counts["STANDARD"] >= 2 or enemies_near_home):
            cand_c = None
            if target_w > w_lv and (w_lv <= a_lv):
                cand_c = ("WEAPON", w_lv)
            elif target_a > a_lv:
                cand_c = ("ARMOR", a_lv)
            elif target_w > w_lv:
                cand_c = ("WEAPON", w_lv)
            if cand_c is not None:
                ucost = self.upgrade_cost(cand_c[1] + 1)
                if bank - emergency_reserve >= ucost:
                    combat_up = cand_c[0]
                    combat_up_cost = ucost
                elif (ew > w_lv or ea > a_lv) and ucost - bank <= 240:
                    want_save_combat_cost = ucost

        if combat_up is not None and (urgent_combat or best_eco_up is None):
            upgrade = combat_up
            bank -= combat_up_cost
            commands.append("U " + upgrade)
        elif best_eco_up is not None:
            cap_m = self.class_capacity("MINER")
            rate_m = max(1, self.class_mining_rate("MINER"))
            gain_m = cap_m / self._cycle_turns(cap_m, rate_m, d_avg)
            spawn_roi = gain_m / max(1, self.cost("MINER"))
            if miners < 2 and best_eco_roi < spawn_roi * 1.35:
                upgrade = None
            else:
                upgrade = best_eco_up
                bank -= best_eco_cost
                commands.append("U " + upgrade)
        elif combat_up is not None and turns_left > 55 and counts["STANDARD"] >= 3:
            upgrade = combat_up
            bank -= combat_up_cost
            commands.append("U " + upgrade)

        # 2. Spawn decision
        if alive >= self.cfg.get("max_rovers", 40):
            return commands
        if self._home_occupied_after_moves(planned_rover_commands):
            return commands
        if turns_left <= 10:
            return commands

        if alive == 0:
            for cls in ("SCOUT", "CARRIER", "STANDARD", "MINER"):
                if bank >= self.cost(cls):
                    commands.append("S " + cls)
                    return commands
            return commands

        late_cutoff = max(14, int(d_avg * 2.0 + 8))
        if turns_left <= late_cutoff and not enemies_near_home:
            return commands

        # Pause non-emergency spawning briefly when saving for a high-value upgrade
        saving_for_up = (
            upgrade is None
            and not enemies_near_home
            and miners >= 6
            and (want_save_combat_cost > 0 or (want_save_eco_cost > 0 and self.level("CARGO") < 3))
        )
        if saving_for_up:
            return commands

        want_std = self._want_standards(alive, def_rad)
        far_workers = self._far_workers(max(7.0, min(13.0, (self.width + self.height) / 6.0)))
        max_car = 5 if (self.width * self.height >= 1400) else 4
        want_carriers = min(max_car, max(1, len(far_workers) // 3)) if (len(far_workers) >= 3 and miners >= 4 and turns_left > 55) else 0
        max_total_scouts = 2 if (self.width * self.height >= 1400) else 1
        want_scouts = 1 if (self.width * self.height >= 576 and turns_left > 75 and miners >= 2 and self.scouts_spawned < max_total_scouts) else 0

        cls: Optional[str] = None
        if enemies_near_home and counts["STANDARD"] < want_std:
            cls = "STANDARD"
        elif self.turn <= 4 and alive <= self.cfg.get("start_rovers", 2) + 1:
            cls = "MINER" if bank >= self.cost("MINER") + emergency_reserve else None
        elif counts["SCOUT"] < want_scouts:
            cls = "SCOUT"
        elif counts["CARRIER"] < want_carriers:
            cls = "CARRIER"
        elif counts["STANDARD"] < want_std and (self.turn >= 12 or self.enemy_aggressive or self.recent_losses(40) >= 1):
            cls = "STANDARD"
        else:
            cap_m = self.class_capacity("MINER")
            rate_m = max(1, self.class_mining_rate("MINER"))
            gain_m = cap_m / self._cycle_turns(cap_m, rate_m, d_avg)
            m_cost = self.cost("MINER")
            max_miners = 18 if (self.width * self.height >= 1400) else 16
            if miners < max_miners and gain_m * max(0, turns_left - 8) >= 1.35 * m_cost:
                cls = "MINER"

        if cls is not None:
            price = self.cost(cls)
            if bank >= price + emergency_reserve or (enemies_near_home and cls == "STANDARD" and bank >= price + min_cost):
                commands.append("S " + cls)
        return commands

    def _home_occupied_after_moves(self, planned_rover_commands: Optional[List[str]]) -> bool:
        if any(e.pos == self.home for e in self.enemies):
            return True
        if planned_rover_commands is None:
            return any(r.pos == self.home for r in self.rovers)
        moving_ids: Set[int] = set()
        rovers_by_id = {r.id: r for r in self.rovers}
        for cmd in planned_rover_commands:
            parts = cmd.split()
            if len(parts) != 3 or parts[0] != "M":
                continue
            rid = int(parts[1])
            rover = rovers_by_id.get(rid)
            delta = DIR_DELTA.get(parts[2])
            if rover is None or delta is None:
                continue
            if not rover.stuck:
                moving_ids.add(rid)
            dest = (rover.x + delta[0], rover.y + delta[1])
            dest = self.portals.get(dest, dest)
            if dest == self.home:
                return True
        # Stationary friendly rover on home blocks spawn
        return any(r.pos == self.home and r.id not in moving_ids for r in self.rovers)

    def _planned_move_occupies_home(self, commands: List[str]) -> bool:
        rovers = {rover.id: rover for rover in self.rovers}
        for command in commands:
            parts = command.split()
            if len(parts) != 3 or parts[0] != "M":
                continue
            rover = rovers.get(int(parts[1]))
            direction = DIR_DELTA.get(parts[2])
            if rover is None or direction is None:
                continue
            destination = (rover.x + direction[0], rover.y + direction[1])
            destination = self.portals.get(destination, destination)
            if destination == self.home:
                return True
        return False

    # ------------------------------------------------------------------ combat & rover actions
    def choose_attack(self, rover: Rover, damage_assigned: Dict[int, int]) -> Optional[Rover]:
        attack_range = self.cfg.get("attack_range", 1)
        candidates = [
            enemy for enemy in self.enemies
            if self.manhattan(rover.pos, enemy.pos) <= attack_range
            and enemy.hp - damage_assigned.get(enemy.id, 0) > 0
        ]
        if not candidates:
            return None
        my_atk = self.attack_power(rover)
        turret_zone = self.cfg.get("turret_range", 2) + attack_range

        def key(enemy: Rover) -> Tuple[int, int, int, int, int]:
            rem_hp = enemy.hp - damage_assigned.get(enemy.id, 0)
            lethal = 0 if rem_hp <= my_atk else 1
            near_home = 0 if self.manhattan(enemy.pos, self.home) <= turret_zone else 1
            return (lethal, near_home, rem_hp, -enemy.cargo, enemy.id)

        target = min(candidates, key=key)
        rem_hp = target.hp - damage_assigned.get(target.id, 0)
        threatened = self.manhattan(target.pos, self.home) <= turret_zone
        lethal = my_atk >= rem_hp
        return target if rover.cls == "STANDARD" or threatened or lethal or rover.hp <= 25 else None

    def _assign_attacks(self) -> Dict[int, int]:
        atk_map: Dict[int, int] = {}
        if not self.enemies or not self.rovers:
            return atk_map
        attack_range = self.cfg.get("attack_range", 1)
        def_rad = max(8, (self.width + self.height) // 6)
        bounty_pct = self.cfg.get("bounty_pct", 60) / 100.0

        def enemy_key(e: Rover) -> Tuple[int, int, float, int, int]:
            adj_dmg = sum(
                self.attack_power(r) for r in self.rovers
                if r.id not in atk_map and self.manhattan(r.pos, e.pos) <= attack_range
            )
            can_kill = 0 if adj_dmg >= e.hp else 1
            near_home = 0 if self.manhattan(e.pos, self.home) <= def_rad else 1
            val = float(e.cargo) + bounty_pct * self.cost(e.cls)
            return (can_kill, near_home, -val, e.hp, e.id)

        for e in sorted(self.enemies, key=enemy_key):
            attackers = [
                r for r in self.rovers
                if r.id not in atk_map and self.manhattan(r.pos, e.pos) <= attack_range
            ]
            if not attackers:
                continue
            total_dmg = sum(self.attack_power(r) for r in attackers)
            near_home = self.manhattan(e.pos, self.home) <= def_rad
            if total_dmg >= e.hp:
                attackers.sort(
                    key=lambda r: (
                        0 if r.cls == "STANDARD" else (2 if r.cls == "CARRIER" else 1),
                        -self.attack_power(r),
                        r.cargo,
                        r.id,
                    )
                )
                acc = 0
                for r in attackers:
                    if acc >= e.hp:
                        break
                    atk_map[r.id] = e.id
                    acc += self.attack_power(r)
            else:
                for r in attackers:
                    if r.cls == "STANDARD" or near_home or e.cargo >= 40 or r.hp <= 30:
                        atk_map[r.id] = e.id
        return atk_map

    def _assign_carriers(self, far_thresh: float) -> Tuple[Dict[int, int], Set[int]]:
        carriers = sorted((r for r in self.rovers if r.cls == "CARRIER"), key=lambda r: r.id)
        if not carriers:
            return {}, set()
        candidates = [
            r for r in self.rovers
            if r.cls in ("MINER", "STANDARD")
            and (r.cargo >= 20 or self._home_dist.get(r.pos, 0.0) > far_thresh)
        ]
        if not candidates:
            return {}, set()
        car_target: Dict[int, int] = {}
        claimed_miners: Set[int] = set()
        for c in carriers:
            cap_c = self.capacity(c)
            if c.cargo >= cap_c * 0.72:
                continue
            best_m: Optional[Rover] = None
            best_sc = -1e9
            for m in candidates:
                if m.id in claimed_miners:
                    continue
                d = self.manhattan(c.pos, m.pos)
                sc = (m.cargo + 15.0) / (d + 4.0)
                if sc > best_sc:
                    best_sc = sc
                    best_m = m
            if best_m is not None:
                car_target[c.id] = best_m.id
                claimed_miners.add(best_m.id)
        return car_target, claimed_miners

    def _build_enemy_threat_set(self) -> Set[Coord]:
        threat: Set[Coord] = set()
        for e in self.enemies:
            rad = 3 if e.cls == "STANDARD" else 1
            ex, ey = e.pos
            for dy in range(-rad, rad + 1):
                rem = rad - abs(dy)
                ny = ey + dy
                if not (0 <= ny < self.height):
                    continue
                for dx in range(-rem, rem + 1):
                    nx = ex + dx
                    if 0 <= nx < self.width:
                        threat.add((nx, ny))
        return threat

    def _commit_move(
        self,
        rover: Rover,
        direction: str,
        occupied_now: Set[Coord],
        reserved: Set[Coord],
        planned_from: Dict[Coord, Coord],
    ) -> bool:
        if rover.stuck:
            return False
        dx, dy = DIR_DELTA[direction]
        entry = (rover.x + dx, rover.y + dy)
        if not self.in_bounds(entry):
            return False
        if self._effective_tile(entry) in ("#", "H"):
            return False
        landing = self.portals.get(entry, entry)
        if landing != entry and self._effective_tile(landing) in ("#", "H"):
            return False
        if entry in occupied_now or entry in reserved:
            return False
        if landing in occupied_now or landing in reserved:
            return False
        if planned_from.get(entry) == rover.pos or planned_from.get(landing) == rover.pos:
            return False

        occupied_now.discard(rover.pos)
        reserved.add(entry)
        reserved.add(landing)
        planned_from[landing] = rover.pos
        self.last_moves[rover.id] = (rover.pos, entry)
        return True

    def _step_toward_home(
        self,
        rover: Rover,
        occupied_now: Set[Coord],
        reserved: Set[Coord],
        planned_from: Dict[Coord, Coord],
        allow_vault: bool = True,
        allow_danger: bool = False,
    ) -> Optional[str]:
        if rover.stuck:
            return None
        cur_d = self._home_dist.get(rover.pos, INF)
        cands: List[Tuple[float, str]] = []
        for d_name, dx, dy in DIRS:
            entry = (rover.x + dx, rover.y + dy)
            if not self.in_bounds(entry):
                continue
            sc = self._tile_step_cost(entry, allow_danger=allow_danger)
            if sc >= INF:
                continue
            landing = self.portals.get(entry, entry)
            if not allow_vault and landing == self.home:
                continue
            hd = self._home_dist.get(landing, INF)
            if hd >= INF:
                continue
            cands.append((sc + hd, d_name))
        cands.sort()
        for val, d_name in cands:
            if val > cur_d + 2.5 and cur_d < INF:
                break
            if self._commit_move(rover, d_name, occupied_now, reserved, planned_from):
                return d_name
        # Fallback: direct A* to deposit zone
        dep_cells = self.deposit_cells(reserved | (occupied_now - {rover.pos}))
        if not dep_cells:
            dep_cells = self.deposit_cells(set())
        if dep_cells:
            target = min(dep_cells, key=lambda c: self._home_dist.get(c, self.manhattan(rover.pos, c)))
            d_name = self._astar_dir(rover.pos, target, (occupied_now - {rover.pos}) | reserved, allow_danger=allow_danger)
            if d_name is not None and self._commit_move(rover, d_name, occupied_now, reserved, planned_from):
                return d_name
        return None

    def _move_to(
        self,
        rover: Rover,
        goal: Coord,
        occupied_now: Set[Coord],
        reserved: Set[Coord],
        planned_from: Dict[Coord, Coord],
        allow_danger: bool = False,
    ) -> Optional[str]:
        if rover.stuck or rover.pos == goal:
            return None
        step_blocked = (occupied_now - {rover.pos}) | reserved
        d_name = self._astar_dir(rover.pos, goal, step_blocked, allow_danger=allow_danger)
        if d_name is not None and self._commit_move(rover, d_name, occupied_now, reserved, planned_from):
            return d_name
        # Greedy fallback if A* ran out of budget or path was temporarily blocked
        cur_m = self.manhattan(rover.pos, goal)
        cands: List[Tuple[float, str]] = []
        prev_p = self.prev_pos.get(rover.id)
        for dn, dx, dy in DIRS:
            entry = (rover.x + dx, rover.y + dy)
            if not self.in_bounds(entry):
                continue
            sc = self._tile_step_cost(entry, allow_danger=allow_danger)
            if sc >= INF:
                continue
            landing = self.portals.get(entry, entry)
            d = self.manhattan(landing, goal)
            osc = 1.2 if landing == prev_p else 0.0
            cands.append((d + sc * 0.05 + osc, dn))
        cands.sort()
        for d, dn in cands:
            if d > cur_m + 1.5:
                break
            if self._commit_move(rover, dn, occupied_now, reserved, planned_from):
                return dn
        return None

    def _want_scan(self, rover: Rover, target: Optional[Coord] = None) -> bool:
        scan_cost = self.cfg.get("scan_cost", 25)
        scan_rad = self.cfg.get("scan_radius", 6)
        if scan_rad <= 0:
            return False
        turns_left = self.max_turns - self.turn
        early = self.turn <= 45 and self.scans_done < 2
        if turns_left < (30 if early else 40):
            return False
        cooldown = 4 if rover.cls == "SCOUT" else 8
        if self.turn - self.last_scan_turn < cooldown:
            return False
        if self.scans_done >= 14:
            return False
        reserve = 25 if early else 75
        if self.bank() - self._scan_spent_this_turn < scan_cost + reserve:
            return False
        if self.manhattan(rover.pos, self.home) <= max(4, scan_rad - 1):
            return False
        if rover.cls != "SCOUT" and target is None:
            return False
        check_pos = target if target is not None else rover.pos
        if check_pos in self.scanned_cells:
            return False
        if rover.cls != "SCOUT" and check_pos in self.safe_cells:
            return False
        return True

    def _mark_scanned(self, center: Coord) -> None:
        sr = self.cfg.get("scan_radius", 6)
        lim = sr * sr + sr
        cx, cy = center
        for dy in range(-sr, sr + 1):
            ny = cy + dy
            if not (0 <= ny < self.height):
                continue
            for dx in range(-sr, sr + 1):
                if dx * dx + dy * dy <= lim:
                    nx = cx + dx
                    if 0 <= nx < self.width:
                        p = (nx, ny)
                        self.scanned_cells.add(p)
                        self.safe_cells.add(p)
                        if self.tile.get(p) != "H":
                            self.suspected_mines.discard(p)

    def _standard_combat_move(
        self,
        rover: Rover,
        occupied_now: Set[Coord],
        reserved: Set[Coord],
        planned_from: Dict[Coord, Coord],
    ) -> Optional[str]:
        if rover.stuck or not self.enemies:
            return None
        def_rad = max(8, (self.width + self.height) // 6)
        # 1. Intercept enemies threatening home vault
        threats = [e for e in self.enemies if self.manhattan(e.pos, self.home) <= def_rad]
        if threats:
            target_e = min(threats, key=lambda e: (self.manhattan(rover.pos, e.pos), e.hp))
            if target_e.pos not in self._turret_danger:
                return self._move_to(rover, target_e.pos, occupied_now, reserved, planned_from)

        # 2. Local squad engagement when locally competitive
        sq_rad = 9
        nearby = [
            e for e in self.enemies
            if self.manhattan(rover.pos, e.pos) <= sq_rad and e.pos not in self._turret_danger
        ]
        if nearby:
            target_e = min(nearby, key=lambda e: (self.manhattan(rover.pos, e.pos), e.hp))
            allies_pow = sum(
                self.attack_power(a) * a.hp
                for a in self.rovers
                if a.cls == "STANDARD" and self.manhattan(a.pos, target_e.pos) <= 5
            )
            foes_pow = sum(
                self.class_attack_power(e.cls, self.players.get(e.owner, PlayerState(0, 1, {})).levels.get("WEAPON", 0)) * e.hp
                for e in self.enemies
                if self.manhattan(e.pos, target_e.pos) <= 6
            )
            if allies_pow >= 1.02 * foes_pow or self.manhattan(target_e.pos, self.home) <= def_rad // 2 + 2:
                return self._move_to(rover, target_e.pos, occupied_now, reserved, planned_from)
            if self.manhattan(rover.pos, target_e.pos) <= 3:
                return self._step_toward_home(rover, occupied_now, reserved, planned_from)

        # 3. Opportunistic raid on undefended enemy vault
        turns_left = self.max_turns - self.turn
        raid_rate = self.cfg.get("raid_rate", 25)
        turret_dmg = self.cfg.get("turret_damage", 10)
        if turns_left >= 25 and self.capacity(rover) - rover.cargo >= raid_rate and rover.hp > turret_dmg * 5:
            for pid, ev in self.vaults.items():
                if pid == self.me:
                    continue
                ps = self.players.get(pid)
                if ps is not None and ps.bank < 120:
                    continue
                if self.manhattan(rover.pos, ev) <= 4 and not any(self.manhattan(e.pos, ev) <= 3 for e in self.enemies):
                    if rover.pos == ev:
                        return None
                    return self._move_to(rover, ev, occupied_now, reserved, planned_from, allow_danger=True)
        return None

    def rover_commands(self) -> List[str]:
        self._turn_start = time.perf_counter()
        turn_ms = self.cfg.get("turn_ms", 250)
        self._turn_deadline = self._turn_start + max(0.04, (turn_ms / 1000.0) * 0.55)

        self._enemy_cells = {e.pos for e in self.enemies}
        self._compute_turret_danger()
        self._compute_home_field()

        commands: List[str] = []
        occupied_now: Set[Coord] = {r.pos for r in self.rovers + self.enemies}
        reserved: Set[Coord] = set()
        planned_from: Dict[Coord, Coord] = {}
        claimed: Set[Coord] = set()
        damage_assigned: Dict[int, int] = {}

        # Track moves for next turn's bounce/warning checks
        prev_positions = {r.id: r.pos for r in self.rovers}
        self.last_moves = {}
        self._scan_spent_this_turn = 0
        self._carrier_count = sum(1 for r in self.rovers if r.cls == "CARRIER")
        far_thresh = max(7.0, min(13.0, (self.width + self.height) / 6.0))
        car_target, claimed_miners = self._assign_carriers(far_thresh)
        atk_map = self._assign_attacks()
        ore_items = self._known_ore_items()
        enemy_threat = self._build_enemy_threat_set()
        attack_range = self.cfg.get("attack_range", 1)
        deposit_range = self.cfg.get("deposit_range", 1)
        transfer_range = self.cfg.get("transfer_range", 1)
        remaining = self.max_turns - self.turn

        # Priority order: clear vault tile first, then Carriers (so miners know stationary carriers), then combat, scouts, loaded workers
        ordered = sorted(
            self.rovers,
            key=lambda r: (
                0 if r.pos == self.home else 1,
                0 if r.cls == "CARRIER" else 1,
                0 if any(self.manhattan(r.pos, e.pos) <= attack_range for e in self.enemies) else 1,
                0 if r.cls == "SCOUT" else 1,
                -r.cargo / max(1, self.capacity(r)),
                r.id,
            ),
        )

        # Track processed stationary carriers so miners never transfer to a carrier that moves out of range
        processed_carriers: Set[int] = set()
        carrier_moves: Set[int] = set()
        carrier_incoming: Dict[int, int] = {}
        rovers_by_id = {r.id: r for r in self.rovers}

        for rover in ordered:
            pos = rover.pos
            # 1. Immediate coordinated focus-fire attack
            target_eid = atk_map.get(rover.id)
            if target_eid is not None:
                commands.append(f"A {rover.id} {target_eid}")
                if rover.cls == "CARRIER":
                    processed_carriers.add(rover.id)
                continue

            capacity = self.capacity(rover)
            room = capacity - rover.cargo
            rate = self.mining_rate(rover)
            in_deposit_range = self.manhattan(pos, self.home) <= deposit_range
            home_d = self._home_dist.get(pos, float(self.manhattan(pos, self.home)))

            # 2. Endgame cargo flush
            should_flush = rover.cargo > 0 and not in_deposit_range and remaining <= home_d * 1.15 + 4
            if should_flush:
                d_name = self._step_toward_home(rover, occupied_now, reserved, planned_from, allow_vault=True)
                if d_name is not None:
                    commands.append(f"M {rover.id} {d_name}")
                    if rover.cls == "CARRIER":
                        carrier_moves.add(rover.id)
                        processed_carriers.add(rover.id)
                    continue

            # 3. Carrier logic
            if rover.cls == "CARRIER":
                processed_carriers.add(rover.id)
                mid = car_target.get(rover.id)
                target_miner = rovers_by_id.get(mid) if mid is not None else None
                ret_ratio = 0.65 if self.enemy_aggressive else 0.72
                should_ret_c = (
                    rover.cargo >= capacity * ret_ratio
                    or (rover.cargo >= capacity * 0.35 and (target_miner is None or target_miner.cargo < 15))
                    or (rover.cargo > 0 and target_miner is None)
                )
                if should_ret_c and not in_deposit_range:
                    d_name = self._step_toward_home(rover, occupied_now, reserved, planned_from, allow_vault=True)
                    if d_name is not None:
                        commands.append(f"M {rover.id} {d_name}")
                        carrier_moves.add(rover.id)
                        continue
                coin_t = self._pick_coin_target(rover, enemy_threat)
                if coin_t is not None and room >= 15:
                    d_name = self._move_to(rover, coin_t, occupied_now, reserved, planned_from)
                    if d_name is not None:
                        self.coin_claims[rover.id] = coin_t
                        commands.append(f"M {rover.id} {d_name}")
                        carrier_moves.add(rover.id)
                        continue
                if target_miner is not None:
                    if self.manhattan(pos, target_miner.pos) <= transfer_range:
                        continue
                    adj_cands = [
                        (target_miner.x + dx, target_miner.y + dy)
                        for _, dx, dy in DIRS
                        if self.in_bounds((target_miner.x + dx, target_miner.y + dy))
                        and self._effective_tile((target_miner.x + dx, target_miner.y + dy)) not in ("#", "H")
                        and (target_miner.x + dx, target_miner.y + dy) not in self._turret_danger
                    ]
                    goal_c = min(adj_cands, key=lambda p: self.manhattan(pos, p), default=target_miner.pos)
                    d_name = self._move_to(rover, goal_c, occupied_now, reserved, planned_from)
                    if d_name is not None:
                        commands.append(f"M {rover.id} {d_name}")
                        carrier_moves.add(rover.id)
                    continue
                if pos == self.home or home_d > 6:
                    d_name = self._step_toward_home(rover, occupied_now, reserved, planned_from, allow_vault=False)
                    if d_name is not None:
                        commands.append(f"M {rover.id} {d_name}")
                        carrier_moves.add(rover.id)
                continue

            # 4. Evade immediate Standard threat for non-combat units
            if rover.cls in ("MINER", "SCOUT") and pos in enemy_threat and not in_deposit_range:
                foes_near = sum(1 for e in self.enemies if self.manhattan(e.pos, pos) <= 2 and e.cls == "STANDARD")
                allies_near = sum(1 for a in self.rovers if a.cls == "STANDARD" and self.manhattan(a.pos, pos) <= 2)
                if foes_near > allies_near and (rover.cargo >= 25 or rover.hp <= 70):
                    d_name = self._step_toward_home(rover, occupied_now, reserved, planned_from)
                    if d_name is not None:
                        commands.append(f"M {rover.id} {d_name}")
                        continue

            # 5. Scout logic: scan + explore
            if rover.cls == "SCOUT":
                if self._want_scan(rover):
                    commands.append(f"R {rover.id}")
                    self._mark_scanned(pos)
                    self.scans_done += 1
                    self.last_scan_turn = self.turn
                    self._scan_spent_this_turn += self.cfg.get("scan_cost", 25)
                    continue
                coin_t = self._pick_coin_target(rover, enemy_threat)
                if coin_t is not None:
                    d_name = self._move_to(rover, coin_t, occupied_now, reserved, planned_from)
                    if d_name is not None:
                        self.coin_claims[rover.id] = coin_t
                        commands.append(f"M {rover.id} {d_name}")
                        continue
                exp_t = self._pick_explore_target(rover, claimed)
                if exp_t is not None:
                    claimed.add(exp_t)
                    d_name = self._move_to(rover, exp_t, occupied_now, reserved, planned_from)
                    if d_name is not None:
                        commands.append(f"M {rover.id} {d_name}")
                        continue

            # 6. Miner -> Carrier cargo transfer (only to already-processed stationary carriers)
            if rover.cargo >= max(20, int(capacity * 0.40)):
                buddy = None
                for c in self.rovers:
                    if c.cls != "CARRIER" or c.id == rover.id or c.id not in processed_carriers or c.id in carrier_moves:
                        continue
                    if self.manhattan(pos, c.pos) <= transfer_range:
                        inc = carrier_incoming.get(c.id, 0)
                        if self.capacity(c) - (c.cargo + inc) >= min(rover.cargo, 20):
                            buddy = c
                            break
                if buddy is not None:
                    amt = min(rover.cargo, self.capacity(buddy) - (buddy.cargo + carrier_incoming.get(buddy.id, 0)))
                    commands.append(f"T {rover.id} {buddy.id} {amt}")
                    carrier_incoming[buddy.id] = carrier_incoming.get(buddy.id, 0) + amt
                    continue

            # 7. Standard combat / patrol / raid before mining
            if rover.cls == "STANDARD":
                d_name = self._standard_combat_move(rover, occupied_now, reserved, planned_from)
                if d_name is not None:
                    commands.append(f"M {rover.id} {d_name}")
                    continue

            # 8. Return full cargo (only wait for carrier if carrier is actually close)
            current_ore = self.ore.get(pos, 0)
            nearly_full = room <= 0 or (rover.cargo * 100 >= capacity * 84 and (current_ore <= 0 or room > rate))
            if rover.cargo > 0 and not in_deposit_range and nearly_full:
                if rover.id in claimed_miners and home_d > far_thresh and room <= 0:
                    carrier_close = any(
                        cid for cid, mid in car_target.items()
                        if mid == rover.id and cid in rovers_by_id and self.manhattan(pos, rovers_by_id[cid].pos) <= 5
                    )
                    if carrier_close:
                        continue
                d_name = self._step_toward_home(rover, occupied_now, reserved, planned_from, allow_vault=True)
                if d_name is not None:
                    commands.append(f"M {rover.id} {d_name}")
                    continue

            # 9. Mine current tile if profitable (accounting for step-5 coin pickup)
            room_after_coins = room - min(room, self.coins.get(pos, 0))
            if current_ore > 0 and room_after_coins > 0 and rate > 0:
                commands.append(f"X {rover.id}")
                claimed.add(pos)
                continue

            # 10. Coin pickup nearby
            coin_t = self._pick_coin_target(rover, enemy_threat)
            if coin_t is not None:
                d_name = self._move_to(rover, coin_t, occupied_now, reserved, planned_from)
                if d_name is not None:
                    self.coin_claims[rover.id] = coin_t
                    commands.append(f"M {rover.id} {d_name}")
                    continue

            # 11. Route to best ore target or explore
            target = self._pick_ore_target(rover, claimed, ore_items, enemy_threat)
            if target is not None:
                claimed.add(target)
                self.assignments[rover.id] = target
            else:
                target = self._pick_explore_target(rover, claimed)
                if target is not None:
                    claimed.add(target)
                    self.assignments.pop(rover.id, None)

            if target is not None:
                if (
                    rover.cls in ("MINER", "STANDARD")
                    and self.manhattan(pos, target) <= 5
                    and self._want_scan(rover, target)
                ):
                    commands.append(f"R {rover.id}")
                    self._mark_scanned(pos)
                    self.scans_done += 1
                    self.last_scan_turn = self.turn
                    self._scan_spent_this_turn += self.cfg.get("scan_cost", 25)
                    continue
                d_name = self._move_to(rover, target, occupied_now, reserved, planned_from)
                if d_name is not None:
                    commands.append(f"M {rover.id} {d_name}")
                    continue

            # Clear home tile if idle on vault
            if pos == self.home and not rover.stuck:
                for dn, dx, dy in DIRS:
                    if self._commit_move(rover, dn, occupied_now, reserved, planned_from):
                        commands.append(f"M {rover.id} {dn}")
                        break

        self.prev_pos = prev_positions
        return commands

    def decide(self) -> List[str]:
        rover_cmds = self.rover_commands()
        team_cmds = self.team_commands(rover_cmds)
        spent = 0
        for cmd in team_cmds:
            parts = cmd.split()
            if parts[0] == "U" and len(parts) == 2:
                spent += self.upgrade_cost(self.level(parts[1]) + 1)
            elif parts[0] == "S":
                cls = parts[1] if len(parts) > 1 else "STANDARD"
                spent += self.cost(cls)
                if cls == "SCOUT":
                    self.scouts_spawned += 1
        self.spent_last = spent
        return team_cmds + rover_cmds


def read_block(stream: TextIO) -> Optional[List[str]]:
    lines: List[str] = []
    for raw in stream:
        line = raw.strip()
        if line == "END":
            return lines
        if line:
            lines.append(line)
    return None


def main() -> None:
    init_lines = read_block(sys.stdin)
    if init_lines is None:
        return
    try:
        bot = Bot(init_lines)
    except Exception as exc:
        log(f"FATAL INIT: {exc!r}")
        return
    print("READY", flush=True)
    while True:
        turn_lines = read_block(sys.stdin)
        if turn_lines is None:
            return
        try:
            bot.read_turn(turn_lines)
            cmds = bot.decide()
            out = f"{bot.turn};{';'.join(cmds)}" if cmds else str(bot.turn)
        except Exception as exc:
            log(f"FATAL turn={bot.turn}: {exc!r}")
            out = str(bot.turn)
        print(out, flush=True)


if __name__ == "__main__":
    main()
