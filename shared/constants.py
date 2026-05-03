# ============================================================
#  MOBA - Shared Constants
# ============================================================

# Network
SERVER_HOST = "0.0.0.0"
SERVER_PORT = 5555
TICK_RATE   = 20          # server updates per second

# Map
MAP_W = 2400
MAP_H = 2400
TILE  = 64

# Teams
TEAM_BLUE = 0
TEAM_RED  = 1

# Entity types
TYPE_CHAMPION = "champion"
TYPE_MINION   = "minion"
TYPE_TOWER    = "tower"
TYPE_NEXUS    = "nexus"
TYPE_PROJECTILE = "projectile"

# Champion stats (base)
CHAMPIONS = {
    "warrior": {
        "name": "Guerreiro",
        "hp": 600,
        "hp_regen": 1.5,
        "mana": 300,
        "mana_regen": 0.8,
        "atk": 60,
        "atk_speed": 0.9,   # attacks per second
        "atk_range": 130,
        "move_speed": 340,
        "armor": 30,
        "color_blue": (70, 130, 200),
        "color_red":  (200, 70, 70),
        "radius": 22,
        "abilities": ["Q_slash", "W_shield", "E_dash", "R_whirlwind"],
    },
    "mage": {
        "name": "Mago",
        "hp": 450,
        "hp_regen": 0.9,
        "mana": 500,
        "mana_regen": 1.8,
        "atk": 45,
        "atk_speed": 0.65,
        "atk_range": 550,
        "move_speed": 310,
        "armor": 18,
        "color_blue": (100, 80, 220),
        "color_red":  (220, 80, 100),
        "radius": 20,
        "abilities": ["Q_fireball", "W_slow_nova", "E_blink", "R_meteor"],
    },
}

# Minion stats
MINION_STATS = {
    "melee": {
        "hp": 475, "atk": 22, "atk_speed": 0.9,
        "atk_range": 110, "move_speed": 310,
        "armor": 0, "radius": 16, "xp": 58, "gold": 21,
    },
    "ranged": {
        "hp": 290, "atk": 14, "atk_speed": 0.65,
        "atk_range": 600, "move_speed": 310,
        "armor": 0, "radius": 14, "xp": 29, "gold": 14,
    },
    "cannon": {
        "hp": 1300, "atk": 85, "atk_speed": 0.33,
        "atk_range": 550, "move_speed": 275,
        "armor": 30, "radius": 20, "xp": 90, "gold": 60,
        "period": 3,   # spawn every N waves
    },
}

MINION_WAVE_INTERVAL = 30.0   # seconds between waves
MINION_WAVE_SIZE     = 3      # melee per wave
MINION_RANGED_COUNT  = 3

# Tower stats
TOWER_STATS = {
    "outer": {"hp": 1500, "atk": 162, "atk_speed": 0.8,
              "atk_range": 900, "armor": 100, "radius": 28},
    "inner": {"hp": 1250, "atk": 185, "atk_speed": 0.8,
              "atk_range": 900, "armor": 100, "radius": 28},
    "nexus_tower": {"hp": 1000, "atk": 210, "atk_speed": 0.8,
                    "atk_range": 900, "armor": 100, "radius": 28},
}

NEXUS_STATS = {"hp": 5000, "armor": 60, "radius": 42}

# Ability data
ABILITIES = {
    "Q_slash":    {"damage": 80,  "mana": 40,  "cooldown": 8,  "range": 200, "type": "melee_aoe"},
    "W_shield":   {"shield": 100, "mana": 60,  "cooldown": 14, "duration": 4, "type": "self_buff"},
    "E_dash":     {"damage": 50,  "mana": 50,  "cooldown": 12, "range": 400, "type": "dash"},
    "R_whirlwind":{"damage": 200, "mana": 100, "cooldown": 90, "range": 350, "type": "aoe"},

    "Q_fireball": {"damage": 95,  "mana": 50,  "cooldown": 10, "range": 800, "speed": 900, "radius": 60, "type": "projectile"},
    "W_slow_nova":{"damage": 60,  "mana": 70,  "cooldown": 15, "range": 600, "slow": 0.4, "duration": 2, "type": "aoe"},
    "E_blink":    {"damage": 0,   "mana": 60,  "cooldown": 16, "range": 700, "type": "blink"},
    "R_meteor":   {"damage": 350, "mana": 120, "cooldown": 100,"range": 1000,"radius": 200, "delay": 1.0, "type": "delayed_aoe"},
}

# Item shop (basic)
ITEMS = {
    "long_sword":     {"cost": 350,  "atk": 10},
    "boots":          {"cost": 300,  "move_speed": 45},
    "ruby_crystal":   {"cost": 400,  "hp": 150},
    "sapphire_crystal":{"cost":400,  "mana": 200},
    "bf_sword":       {"cost": 1300, "atk": 40},
    "chain_vest":     {"cost": 800,  "armor": 40},
    "needlessly_large_rod": {"cost": 1250, "ability_power": 40},
    "health_potion":  {"cost": 50,   "restore_hp": 150, "duration": 15},
}

# XP thresholds per level (1→18)
XP_PER_LEVEL = [0,280,660,1140,1720,2400,3180,4060,5040,6120,7300,8580,9960,
                11440,13020,14700,16480,18360]

# Colors
COL_HP_BAR     = (0, 200, 80)
COL_HP_BAR_LOW = (200, 50, 50)
COL_MANA_BAR   = (60, 120, 240)
COL_XP_BAR     = (200, 180, 0)
COL_TOWER_BLUE = (80, 160, 255)
COL_TOWER_RED  = (255, 80, 80)
COL_MINION_BLUE= (120, 180, 255)
COL_MINION_RED = (255, 120, 120)
COL_NEXUS_BLUE = (0,  120, 255)
COL_NEXUS_RED  = (255, 60,  60)
COL_GRASS      = (34, 85, 34)
COL_LANE       = (180, 160, 120)
COL_JUNGLE     = (20, 55, 20)
COL_RIVER      = (40, 80, 160)
COL_UI_BG      = (15, 15, 25)
COL_UI_ACCENT  = (200, 160, 60)
COL_WHITE      = (255, 255, 255)
COL_BLACK      = (0, 0, 0)
