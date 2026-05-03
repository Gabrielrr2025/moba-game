# ============================================================
#  MOBA - Shared Game State (used by both server and client)
# ============================================================
import math, time
from shared.constants import *


def dist(a, b):
    return math.hypot(a[0] - b[0], a[1] - b[1])

def normalize(dx, dy):
    d = math.hypot(dx, dy)
    return (dx/d, dy/d) if d > 0 else (0, 0)

def clamp(val, lo, hi):
    return max(lo, min(hi, val))


# ── Lane waypoints (Blue side → Red side) ──────────────────
#   Top lane:    left side of map going up-right
#   Mid lane:    diagonal
#   Bot lane:    bottom side going right-up

def _mirror(pts):
    """Mirror a list of (x,y) for the red team."""
    return [(MAP_W - x, MAP_H - y) for x in [p[0] for p in pts]
            for y in [p[1] for p in pts]
            if True]

TOP_LANE_BLUE = [
    (200, 2200), (200, 1200), (200, 400), (1200, 200), (2200, 200),
]
MID_LANE_BLUE = [
    (200, 2200), (600, 1800), (1200, 1200), (1800, 600), (2200, 200),
]
BOT_LANE_BLUE = [
    (200, 2200), (1200, 2200), (2200, 2200), (2200, 1200), (2200, 200),
]

def mirror_pts(pts):
    return [(MAP_W - x, MAP_H - y) for x, y in pts]

TOP_LANE_RED = mirror_pts(BOT_LANE_BLUE)
MID_LANE_RED = mirror_pts(MID_LANE_BLUE)
BOT_LANE_RED = mirror_pts(TOP_LANE_BLUE)

LANE_PATHS = {
    TEAM_BLUE: {"top": TOP_LANE_BLUE, "mid": MID_LANE_BLUE, "bot": BOT_LANE_BLUE},
    TEAM_RED:  {"top": TOP_LANE_RED,  "mid": MID_LANE_RED,  "bot": BOT_LANE_RED},
}

# Tower positions
TOWER_POSITIONS = {
    TEAM_BLUE: {
        "top_outer":   (220,  1050), "top_inner":   (220,  500),
        "top_nexus":   (360,  220),
        "mid_outer":   (900,  900),  "mid_inner":   (540,  540),
        "mid_nexus":   (350,  350),
        "bot_outer":   (1050, 2180), "bot_inner":   (500,  2180),
        "bot_nexus":   (220,  2040),
    },
    TEAM_RED: {
        "top_outer":   (MAP_W-220,  MAP_H-1050), "top_inner":  (MAP_W-220,  MAP_H-500),
        "top_nexus":   (MAP_W-360,  MAP_H-220),
        "mid_outer":   (MAP_W-900,  MAP_H-900),  "mid_inner":  (MAP_W-540,  MAP_H-540),
        "mid_nexus":   (MAP_W-350,  MAP_H-350),
        "bot_outer":   (MAP_W-1050, MAP_H-2180), "bot_inner":  (MAP_W-500,  MAP_H-2180),
        "bot_nexus":   (MAP_W-220,  MAP_H-2040),
    },
}

NEXUS_POSITIONS = {
    TEAM_BLUE: (220, 2180),
    TEAM_RED:  (MAP_W-220, MAP_H-2180),
}


# ── Entity base ─────────────────────────────────────────────
class Entity:
    _id_counter = 0

    def __init__(self, etype, team, x, y, hp, radius=20):
        Entity._id_counter += 1
        self.id      = Entity._id_counter
        self.etype   = etype
        self.team    = team
        self.x       = float(x)
        self.y       = float(y)
        self.hp      = float(hp)
        self.max_hp  = float(hp)
        self.radius  = radius
        self.alive   = True

    def take_damage(self, dmg, armor=0):
        reduction = armor / (armor + 100)
        actual    = dmg * (1 - reduction)
        self.hp   = max(0, self.hp - actual)
        if self.hp <= 0:
            self.alive = False
        return actual

    def to_dict(self):
        return {
            "id": self.id, "etype": self.etype, "team": self.team,
            "x": self.x, "y": self.y, "hp": self.hp, "max_hp": self.max_hp,
            "radius": self.radius, "alive": self.alive,
        }


# ── Champion ─────────────────────────────────────────────────
class Champion(Entity):
    def __init__(self, pid, champ_key, team, x, y):
        stats = CHAMPIONS[champ_key]
        super().__init__(TYPE_CHAMPION, team, x, y, stats["hp"], stats["radius"])
        self.pid        = pid
        self.champ_key  = champ_key
        self.stats      = stats
        self.mana       = float(stats["mana"])
        self.max_mana   = float(stats["mana"])
        self.level      = 1
        self.xp         = 0
        self.gold       = 500
        self.atk        = float(stats["atk"])
        self.atk_speed  = float(stats["atk_speed"])
        self.atk_range  = float(stats["atk_range"])
        self.move_speed = float(stats["move_speed"])
        self.armor      = float(stats["armor"])
        self.target     = None          # entity id to auto-attack
        self.move_target= None          # (x,y) click-to-move
        self.atk_cooldown=0.0
        self.ability_cds= {ab: 0.0 for ab in stats["abilities"]}
        self.items      = []
        self.shield     = 0.0
        self.slow_until = 0.0
        self.ability_power = 0.0
        self.respawn_at = None          # timestamp
        self.score      = {"kills":0,"deaths":0,"assists":0}
        self.name       = stats["name"]

    def effective_speed(self, now):
        s = self.move_speed
        if self.slow_until > now:
            s *= 0.6
        return s

    def update_level(self):
        while (self.level < 18 and
               self.xp >= XP_PER_LEVEL[self.level]):
            self.level += 1
            self.max_hp  += 80
            self.hp       = min(self.hp + 80, self.max_hp)
            self.max_mana += 40
            self.atk      += 3

    def to_dict(self):
        d = super().to_dict()
        d.update({
            "pid": self.pid, "champ_key": self.champ_key,
            "mana": self.mana, "max_mana": self.max_mana,
            "level": self.level, "xp": self.xp, "gold": self.gold,
            "atk": self.atk, "atk_range": self.atk_range,
            "move_speed": self.move_speed, "armor": self.armor,
            "shield": self.shield,
            "ability_cds": self.ability_cds,
            "score": self.score,
            "move_target": self.move_target,
            "respawn_at": self.respawn_at,
            "name": self.name,
        })
        return d


# ── Minion ────────────────────────────────────────────────────
class Minion(Entity):
    def __init__(self, mtype, team, path, wave_num):
        st = MINION_STATS[mtype]
        # stagger spawn positions along path start
        sx, sy = path[0]
        sx += (hash((team, wave_num, mtype)) % 60) - 30
        sy += (hash((team, wave_num, mtype+str(wave_num))) % 60) - 30
        super().__init__(TYPE_MINION, team, sx, sy, st["hp"], st["radius"])
        self.mtype      = mtype
        self.stats      = st
        self.atk        = float(st["atk"])
        self.atk_speed  = float(st["atk_speed"])
        self.atk_range  = float(st["atk_range"])
        self.move_speed = float(st["move_speed"])
        self.armor      = float(st["armor"])
        self.path       = path
        self.wp_idx     = 1      # current waypoint index
        self.target     = None
        self.atk_cd     = 0.0
        self.xp_value   = st["xp"]
        self.gold_value = st["gold"]

    def to_dict(self):
        d = super().to_dict()
        d.update({
            "mtype": self.mtype, "atk_range": self.atk_range,
        })
        return d


# ── Tower ─────────────────────────────────────────────────────
class Tower(Entity):
    def __init__(self, ttype, team, x, y):
        st = TOWER_STATS[ttype]
        super().__init__(TYPE_TOWER, team, x, y, st["hp"], st["radius"])
        self.ttype    = ttype
        self.stats    = st
        self.atk      = float(st["atk"])
        self.atk_speed= float(st["atk_speed"])
        self.atk_range= float(st["atk_range"])
        self.armor    = float(st["armor"])
        self.atk_cd   = 0.0
        self.target   = None

    def to_dict(self):
        d = super().to_dict()
        d.update({"ttype": self.ttype})
        return d


# ── Nexus ─────────────────────────────────────────────────────
class Nexus(Entity):
    def __init__(self, team, x, y):
        st = NEXUS_STATS
        super().__init__(TYPE_NEXUS, team, x, y, st["hp"], st["radius"])
        self.armor = float(st["armor"])

    def to_dict(self):
        d = super().to_dict()
        return d


# ── Projectile ────────────────────────────────────────────────
class Projectile:
    _id_counter = 0

    def __init__(self, owner_id, team, x, y, tx, ty, speed, damage, radius, ability=None):
        Projectile._id_counter += 1
        self.id       = f"p{Projectile._id_counter}"
        self.owner_id = owner_id
        self.team     = team
        self.x        = float(x)
        self.y        = float(y)
        dx, dy        = tx - x, ty - y
        d             = math.hypot(dx, dy) or 1
        self.vx       = dx/d * speed
        self.vy       = dy/d * speed
        self.damage   = damage
        self.radius   = radius
        self.ability  = ability
        self.alive    = True
        self.max_dist = 1000
        self.traveled = 0.0

    def to_dict(self):
        return {
            "id": self.id, "x": self.x, "y": self.y,
            "radius": self.radius, "team": self.team, "alive": self.alive,
        }
