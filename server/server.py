#!/usr/bin/env python3
# ============================================================
#  MOBA - Game Server
#  Run: python server.py
# ============================================================
import socket, threading, json, time, math, random, sys, os
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

from shared.constants import *
from shared.entities  import (Entity, Champion, Minion, Tower, Nexus,
                               Projectile, LANE_PATHS, TOWER_POSITIONS,
                               NEXUS_POSITIONS, dist, normalize, clamp)

# ── Helpers ─────────────────────────────────────────────────
def now():
    return time.time()


# ═══════════════════════════════════════════════════════════
class GameState:
    def __init__(self):
        self.lock       = threading.Lock()
        self.champions  = {}   # pid → Champion
        self.minions    = {}   # id  → Minion
        self.towers     = {}   # id  → Tower
        self.nexuses    = {}   # team → Nexus
        self.projectiles= {}   # id  → Projectile
        self.wave_num   = 0
        self.next_wave  = now() + 90   # first wave delay
        self.game_over  = None         # None | TEAM_BLUE | TEAM_RED
        self.start_time = now()
        self._build_map()

    # ── Map setup ───────────────────────────────────────────
    def _build_map(self):
        # Towers
        for team, positions in TOWER_POSITIONS.items():
            for tname, pos in positions.items():
                if "nexus" in tname:
                    t = Tower("nexus_tower", team, *pos)
                elif "inner" in tname:
                    t = Tower("inner", team, *pos)
                else:
                    t = Tower("outer", team, *pos)
                self.towers[t.id] = t

        # Nexuses
        for team, pos in NEXUS_POSITIONS.items():
            n = Nexus(team, *pos)
            self.nexuses[team] = n

    # ── Spawn helpers ────────────────────────────────────────
    def add_champion(self, pid, champ_key, team):
        spawn = (300, 2100) if team == TEAM_BLUE else (MAP_W-300, MAP_H-2100)
        c = Champion(pid, champ_key, team, *spawn)
        self.champions[pid] = c
        return c

    def spawn_wave(self):
        self.wave_num += 1
        lanes = ["top", "mid", "bot"]
        for lane in lanes:
            for team in [TEAM_BLUE, TEAM_RED]:
                path   = LANE_PATHS[team][lane]
                # melee
                for i in range(MINION_WAVE_SIZE):
                    m = Minion("melee", team, path, self.wave_num * 100 + i)
                    self.minions[m.id] = m
                # ranged
                for i in range(MINION_RANGED_COUNT):
                    m = Minion("ranged", team, path, self.wave_num * 100 + 50 + i)
                    self.minions[m.id] = m
                # cannon every 3 waves
                if self.wave_num % 3 == 0:
                    m = Minion("cannon", team, path, self.wave_num * 100 + 99)
                    self.minions[m.id] = m

    # ── Targeting ────────────────────────────────────────────
    def nearest_enemy(self, entity, max_range=None):
        best, best_d = None, float("inf")
        enemies = self._get_enemy_entities(entity.team)
        for e in enemies:
            if not e.alive: continue
            d = dist((entity.x, entity.y), (e.x, e.y))
            if (max_range is None or d <= max_range) and d < best_d:
                best, best_d = e, d
        return best

    def _get_enemy_entities(self, team):
        enemy = TEAM_RED if team == TEAM_BLUE else TEAM_BLUE
        result = []
        result += [c for c in self.champions.values()  if c.team == enemy and c.alive]
        result += [m for m in self.minions.values()    if m.team == enemy and m.alive]
        result += [t for t in self.towers.values()     if t.team == enemy and t.alive]
        result += [n for n in self.nexuses.values()    if n.team == enemy and n.alive]
        return result

    def get_entity_by_id(self, eid):
        for d in (self.champions, self.minions, self.towers, self.nexuses):
            for e in d.values():
                if hasattr(e, "id") and e.id == eid:
                    return e
        return None

    # ── Update loop ──────────────────────────────────────────
    def update(self, dt):
        t = now()

        # Spawn wave?
        if t >= self.next_wave and self.game_over is None:
            self.spawn_wave()
            self.next_wave = t + MINION_WAVE_INTERVAL

        self._update_champions(dt, t)
        self._update_minions(dt, t)
        self._update_towers(dt, t)
        self._update_projectiles(dt)
        self._regen(dt)
        self._check_game_over()

        # Cleanup dead entities
        self.minions    = {k: v for k, v in self.minions.items()    if v.alive}
        self.projectiles= {k: v for k, v in self.projectiles.items() if v.alive}

    # ── Champions ────────────────────────────────────────────
    def _update_champions(self, dt, t):
        for c in self.champions.values():
            if not c.alive:
                if c.respawn_at and t >= c.respawn_at:
                    self._respawn(c)
                continue

            # cooldowns
            for ab in list(c.ability_cds):
                if c.ability_cds[ab] > 0:
                    c.ability_cds[ab] = max(0, c.ability_cds[ab] - dt)
            if c.atk_cooldown > 0:
                c.atk_cooldown = max(0, c.atk_cooldown - dt)

            # move toward target
            if c.move_target:
                tx, ty = c.move_target
                dx, dy = tx - c.x, ty - c.y
                d = math.hypot(dx, dy)
                spd = c.effective_speed(t)
                if d < 5:
                    c.move_target = None
                else:
                    step = min(spd * dt, d)
                    nx, ny = normalize(dx, dy)
                    c.x = clamp(c.x + nx*step, 0, MAP_W)
                    c.y = clamp(c.y + ny*step, 0, MAP_H)

            # auto-attack
            if c.target:
                tgt = self.get_entity_by_id(c.target)
                if tgt is None or not tgt.alive:
                    c.target = None
                else:
                    d = dist((c.x, c.y), (tgt.x, tgt.y))
                    if d <= c.atk_range + tgt.radius:
                        if c.atk_cooldown <= 0:
                            self._do_attack(c, tgt)
                            c.atk_cooldown = 1.0 / c.atk_speed
                    else:
                        # walk toward target
                        step = c.effective_speed(t) * dt
                        nx, ny = normalize(tgt.x-c.x, tgt.y-c.y)
                        c.x = clamp(c.x + nx*step, 0, MAP_W)
                        c.y = clamp(c.y + ny*step, 0, MAP_H)

    def _respawn(self, c):
        spawn = (300, 2100) if c.team == TEAM_BLUE else (MAP_W-300, MAP_H-2100)
        c.x, c.y = spawn
        c.hp = c.max_hp
        c.mana = c.max_mana
        c.alive = True
        c.respawn_at = None
        c.target = None
        c.move_target = None

    # ── Minions ──────────────────────────────────────────────
    def _update_minions(self, dt, t):
        for m in self.minions.values():
            if not m.alive: continue
            if m.atk_cd > 0:
                m.atk_cd = max(0, m.atk_cd - dt)

            # Find closest enemy
            if m.target is None or not self._entity_alive(m.target):
                tgt = self.nearest_enemy(m, max_range=m.atk_range * 2.5)
                m.target = tgt.id if tgt else None

            # Attack or move
            tgt = self.get_entity_by_id(m.target) if m.target else None
            if tgt and tgt.alive:
                d = dist((m.x, m.y), (tgt.x, tgt.y))
                if d <= m.atk_range + tgt.radius:
                    if m.atk_cd <= 0:
                        self._do_attack(m, tgt)
                        m.atk_cd = 1.0 / m.atk_speed
                else:
                    # Move toward target
                    step = m.move_speed * dt
                    nx, ny = normalize(tgt.x-m.x, tgt.y-m.y)
                    m.x = clamp(m.x + nx*step, 0, MAP_W)
                    m.y = clamp(m.y + ny*step, 0, MAP_H)
            else:
                # Follow lane path
                if m.wp_idx < len(m.path):
                    wx, wy = m.path[m.wp_idx]
                    d = dist((m.x, m.y), (wx, wy))
                    if d < 30:
                        m.wp_idx = min(m.wp_idx + 1, len(m.path)-1)
                    else:
                        step = m.move_speed * dt
                        nx, ny = normalize(wx-m.x, wy-m.y)
                        m.x = clamp(m.x + nx*step, 0, MAP_W)
                        m.y = clamp(m.y + ny*step, 0, MAP_H)

    # ── Towers ───────────────────────────────────────────────
    def _update_towers(self, dt, t):
        for tw in self.towers.values():
            if not tw.alive: continue
            if tw.atk_cd > 0:
                tw.atk_cd = max(0, tw.atk_cd - dt)
            if tw.atk_cd > 0: continue

            # Priority: champions > minions
            tgt = None
            best_d = float("inf")
            enemy_team = TEAM_RED if tw.team == TEAM_BLUE else TEAM_BLUE

            for c in self.champions.values():
                if c.team == enemy_team and c.alive:
                    d = dist((tw.x, tw.y), (c.x, c.y))
                    if d <= tw.atk_range and d < best_d:
                        tgt, best_d = c, d

            if tgt is None:
                for m in self.minions.values():
                    if m.team == enemy_team and m.alive:
                        d = dist((tw.x, tw.y), (m.x, m.y))
                        if d <= tw.atk_range and d < best_d:
                            tgt, best_d = m, d

            if tgt:
                self._do_attack(tw, tgt)
                tw.atk_cd = 1.0 / tw.atk_speed
                tw.target = tgt.id
            else:
                tw.target = None

    # ── Projectiles ──────────────────────────────────────────
    def _update_projectiles(self, dt):
        for p in self.projectiles.values():
            if not p.alive: continue
            p.x += p.vx * dt
            p.y += p.vy * dt
            p.traveled += math.hypot(p.vx*dt, p.vy*dt)

            if p.traveled > p.max_dist or not (0 <= p.x <= MAP_W and 0 <= p.y <= MAP_H):
                p.alive = False
                continue

            # Check hits
            enemies = self._get_enemy_entities(p.team)
            for e in enemies:
                if not e.alive: continue
                if dist((p.x, p.y), (e.x, e.y)) <= p.radius + e.radius:
                    armor = getattr(e, "armor", 0)
                    e.take_damage(p.damage, armor)
                    self._on_kill(p.owner_id, e)
                    p.alive = False
                    break

    # ── Regen ────────────────────────────────────────────────
    def _regen(self, dt):
        for c in self.champions.values():
            if not c.alive: continue
            c.hp   = min(c.max_hp,   c.hp   + c.stats["hp_regen"]   * dt)
            c.mana = min(c.max_mana, c.mana + c.stats["mana_regen"] * dt)

    # ── Combat helpers ───────────────────────────────────────
    def _do_attack(self, attacker, target):
        atk = getattr(attacker, "atk", 0)
        arm = getattr(target,   "armor", 0)

        # Apply shield first
        if hasattr(target, "shield") and target.shield > 0:
            absorbed = min(target.shield, atk)
            target.shield -= absorbed
            atk -= absorbed

        if atk <= 0:
            return

        target.take_damage(atk, arm)
        self._on_kill(getattr(attacker, "id", None) or getattr(attacker, "pid", None), target)

    def _on_kill(self, killer_id, target):
        if target.alive: return
        # Award XP and gold to nearby champions
        for c in self.champions.values():
            if not c.alive: continue
            if c.team == target.team: continue
            d = dist((c.x, c.y), (target.x, target.y))
            if d <= 1200:
                if hasattr(target, "xp_value"):
                    c.xp += target.xp_value
                elif target.etype == TYPE_CHAMPION:
                    c.xp += 300
                    c.score["kills"] += 1
                    c.gold += 300
                elif target.etype == TYPE_TOWER:
                    c.gold += 150
                    c.xp += 100
                elif target.etype == TYPE_NEXUS:
                    pass  # game over
                if hasattr(target, "gold_value"):
                    c.gold += target.gold_value
                c.update_level()

        if target.etype == TYPE_CHAMPION:
            target.respawn_at = now() + (5 + target.level * 2)

    def _entity_alive(self, eid):
        e = self.get_entity_by_id(eid)
        return e is not None and e.alive

    def _check_game_over(self):
        for team, nex in self.nexuses.items():
            if not nex.alive:
                winner = TEAM_RED if team == TEAM_BLUE else TEAM_BLUE
                self.game_over = winner

    # ── Serialize for clients ────────────────────────────────
    def snapshot(self):
        return {
            "champions":   {str(k): v.to_dict() for k, v in self.champions.items()},
            "minions":     {str(k): v.to_dict() for k, v in self.minions.items()},
            "towers":      {str(k): v.to_dict() for k, v in self.towers.items()},
            "nexuses":     {str(k): v.to_dict() for k, v in self.nexuses.items()},
            "projectiles": {str(k): v.to_dict() for k, v in self.projectiles.items()},
            "wave":        self.wave_num,
            "next_wave":   max(0, self.next_wave - now()),
            "game_over":   self.game_over,
            "time":        now() - self.start_time,
        }

    # ── Handle client commands ───────────────────────────────
    def handle_command(self, pid, cmd):
        if pid not in self.champions:
            return
        c = self.champions[pid]
        ctype = cmd.get("type")

        if ctype == "move":
            c.move_target = (cmd["x"], cmd["y"])
            c.target = None

        elif ctype == "attack":
            c.target = cmd.get("target_id")
            c.move_target = None

        elif ctype == "ability":
            ab = cmd.get("ability")
            if ab not in c.ability_cds: return
            if c.ability_cds[ab] > 0: return
            ab_data = ABILITIES.get(ab)
            if not ab_data: return
            if c.mana < ab_data["mana"]: return

            c.mana -= ab_data["mana"]
            c.ability_cds[ab] = ab_data["cooldown"]
            self._cast_ability(c, ab, ab_data, cmd)

        elif ctype == "buy":
            item_key = cmd.get("item")
            if item_key not in ITEMS: return
            item = ITEMS[item_key]
            if c.gold < item["cost"]: return
            c.gold -= item["cost"]
            c.items.append(item_key)
            for stat, val in item.items():
                if stat == "cost": continue
                if stat == "atk":             c.atk += val
                elif stat == "move_speed":    c.move_speed += val
                elif stat == "hp":            c.max_hp += val; c.hp += val
                elif stat == "mana":          c.max_mana += val; c.mana += val
                elif stat == "armor":         c.armor += val
                elif stat == "ability_power": c.ability_power += val

        elif ctype == "stop":
            c.target = None
            c.move_target = None

    def _cast_ability(self, caster, ab, ab_data, cmd):
        atype = ab_data["type"]
        tx = cmd.get("tx", caster.x)
        ty = cmd.get("ty", caster.y)

        if atype == "projectile":
            p = Projectile(
                caster.id, caster.team,
                caster.x, caster.y, tx, ty,
                ab_data.get("speed", 900),
                ab_data["damage"] + caster.ability_power * 0.6,
                ab_data.get("radius", 50),
                ab,
            )
            p.max_dist = ab_data.get("range", 800)
            self.projectiles[p.id] = p

        elif atype == "melee_aoe":
            dmg = ab_data["damage"] + caster.atk * 0.5
            for e in self._get_enemy_entities(caster.team):
                if dist((caster.x, caster.y), (e.x, e.y)) <= ab_data["range"]:
                    e.take_damage(dmg, getattr(e, "armor", 0))
                    self._on_kill(caster.id, e)

        elif atype == "self_buff":
            caster.shield = ab_data["shield"]

        elif atype == "dash":
            dx, dy = tx - caster.x, ty - caster.y
            d = math.hypot(dx, dy) or 1
            step = min(ab_data["range"], d)
            nx, ny = dx/d, dy/d
            caster.x = clamp(caster.x + nx*step, 0, MAP_W)
            caster.y = clamp(caster.y + ny*step, 0, MAP_H)
            # deal damage at destination
            for e in self._get_enemy_entities(caster.team):
                if dist((caster.x, caster.y), (e.x, e.y)) <= 180:
                    e.take_damage(ab_data["damage"], getattr(e, "armor", 0))
                    self._on_kill(caster.id, e)

        elif atype == "blink":
            dx, dy = tx - caster.x, ty - caster.y
            d = math.hypot(dx, dy) or 1
            step = min(ab_data["range"], d)
            nx, ny = dx/d, dy/d
            caster.x = clamp(caster.x + nx*step, 0, MAP_W)
            caster.y = clamp(caster.y + ny*step, 0, MAP_H)

        elif atype == "aoe":
            dmg = ab_data["damage"] + caster.ability_power * 0.8
            for e in self._get_enemy_entities(caster.team):
                if dist((caster.x, caster.y), (e.x, e.y)) <= ab_data["range"]:
                    e.take_damage(dmg, getattr(e, "armor", 0))
                    if hasattr(e, "slow_until"):
                        e.slow_until = now() + ab_data.get("duration", 2)
                    self._on_kill(caster.id, e)

        elif atype == "delayed_aoe":
            # Schedule - simple immediate for now (can add timer later)
            dmg = ab_data["damage"] + caster.ability_power
            r   = ab_data.get("radius", 200)
            for e in self._get_enemy_entities(caster.team):
                if dist((tx, ty), (e.x, e.y)) <= r:
                    e.take_damage(dmg, getattr(e, "armor", 0))
                    self._on_kill(caster.id, e)


# ═══════════════════════════════════════════════════════════
class Server:
    def __init__(self):
        self.state    = GameState()
        self.clients  = {}   # pid → (conn, addr, team, champ_key)
        self.lock     = threading.Lock()
        self.next_pid = 1
        self.running  = True

    def start(self):
        sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        sock.bind((SERVER_HOST, SERVER_PORT))
        sock.listen(10)
        print(f"[SERVER] Listening on {SERVER_HOST}:{SERVER_PORT}")
        print(f"[SERVER] Aguardando jogadores... (max 10)")

        threading.Thread(target=self._game_loop, daemon=True).start()

        try:
            while self.running:
                conn, addr = sock.accept()
                threading.Thread(target=self._handle_client,
                                 args=(conn, addr), daemon=True).start()
        except KeyboardInterrupt:
            print("[SERVER] Encerrando...")
        finally:
            sock.close()

    def _handle_client(self, conn, addr):
        print(f"[SERVER] Nova conexão: {addr}")
        try:
            # Receive join packet
            raw = self._recv(conn)
            if not raw: return
            msg = json.loads(raw)

            with self.lock:
                pid = self.next_pid
                self.next_pid += 1
                champ_key = msg.get("champion", "warrior")
                # Alternate teams: odd=blue, even=red
                team = TEAM_BLUE if pid % 2 == 1 else TEAM_RED
                self.clients[pid] = (conn, addr, team, champ_key)
                with self.state.lock:
                    self.state.add_champion(pid, champ_key, team)

            # Send welcome
            welcome = {"type": "welcome", "pid": pid, "team": team}
            self._send(conn, json.dumps(welcome))
            print(f"[SERVER] Jogador {pid} entrou | time={'Azul' if team==TEAM_BLUE else 'Vermelho'} | campeão={champ_key}")

            # Main receive loop
            while self.running:
                raw = self._recv(conn)
                if not raw: break
                try:
                    cmd = json.loads(raw)
                    with self.state.lock:
                        self.state.handle_command(pid, cmd)
                except Exception as e:
                    pass

        except Exception as e:
            pass
        finally:
            print(f"[SERVER] Jogador desconectado: {addr}")
            with self.lock:
                if pid in self.clients:
                    del self.clients[pid]
            with self.state.lock:
                if pid in self.state.champions:
                    self.state.champions[pid].alive = False

    def _game_loop(self):
        dt = 1.0 / TICK_RATE
        while self.running:
            t0 = time.time()

            with self.state.lock:
                self.state.update(dt)
                snap = self.state.snapshot()

            payload = json.dumps({"type": "state", "data": snap})
            dead_pids = []
            with self.lock:
                pids = list(self.clients.keys())

            for pid in pids:
                with self.lock:
                    if pid not in self.clients: continue
                    conn = self.clients[pid][0]
                try:
                    self._send(conn, payload)
                except:
                    dead_pids.append(pid)

            with self.lock:
                for pid in dead_pids:
                    self.clients.pop(pid, None)

            elapsed = time.time() - t0
            sleep_t = max(0, dt - elapsed)
            time.sleep(sleep_t)

    # ── Socket framing: length-prefixed ──────────────────────
    def _send(self, conn, data: str):
        b = data.encode("utf-8")
        header = len(b).to_bytes(4, "big")
        conn.sendall(header + b)

    def _recv(self, conn) -> str | None:
        header = self._recvall(conn, 4)
        if not header: return None
        length = int.from_bytes(header, "big")
        body   = self._recvall(conn, length)
        if not body: return None
        return body.decode("utf-8")

    def _recvall(self, conn, n) -> bytes | None:
        data = b""
        while len(data) < n:
            chunk = conn.recv(n - len(data))
            if not chunk: return None
            data += chunk
        return data


# ── Entry point ──────────────────────────────────────────────
if __name__ == "__main__":
    Server().start()
