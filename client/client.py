#!/usr/bin/env python3
# ============================================================
#  MOBA - Game Client
#  Run: python client.py [host] [champion]
#  Examples:
#    python client.py localhost warrior
#    python client.py 192.168.0.10 mage
# ============================================================
import pygame, sys, os, socket, threading, json, math, time
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

from shared.constants import *
from shared.entities  import dist

# ── Connection helper ────────────────────────────────────────
class NetworkClient:
    def __init__(self, host, champion):
        self.host      = host
        self.champion  = champion
        self.conn      = None
        self.pid       = None
        self.team      = None
        self.state     = {}
        self.lock      = threading.Lock()
        self.connected = False
        self._connect()

    def _connect(self):
        self.conn = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self.conn.connect((self.host, SERVER_PORT))
        join = json.dumps({"type": "join", "champion": self.champion})
        self._send(join)
        raw = self._recv()
        if raw:
            msg = json.loads(raw)
            if msg["type"] == "welcome":
                self.pid  = msg["pid"]
                self.team = msg["team"]
                self.connected = True
                print(f"[CLIENT] Conectado! PID={self.pid} Time={'Azul' if self.team==TEAM_BLUE else 'Vermelho'}")
        threading.Thread(target=self._recv_loop, daemon=True).start()

    def _recv_loop(self):
        while True:
            raw = self._recv()
            if not raw: break
            try:
                msg = json.loads(raw)
                if msg["type"] == "state":
                    with self.lock:
                        self.state = msg["data"]
            except:
                pass

    def send_cmd(self, cmd):
        try:
            self._send(json.dumps(cmd))
        except:
            pass

    def _send(self, data: str):
        b = data.encode("utf-8")
        self.conn.sendall(len(b).to_bytes(4, "big") + b)

    def _recv(self) -> str | None:
        h = self._recvall(4)
        if not h: return None
        n = int.from_bytes(h, "big")
        b = self._recvall(n)
        return b.decode("utf-8") if b else None

    def _recvall(self, n) -> bytes | None:
        data = b""
        while len(data) < n:
            chunk = self.conn.recv(n - len(data))
            if not chunk: return None
            data += chunk
        return data


# ═══════════════════════════════════════════════════════════
class Camera:
    def __init__(self):
        self.x = MAP_W // 2
        self.y = MAP_H // 2
        self.zoom = 0.35
        self.locked = True   # follows own champion

    def world_to_screen(self, wx, wy, sw, sh):
        sx = (wx - self.x) * self.zoom + sw // 2
        sy = (wy - self.y) * self.zoom + sh // 2
        return int(sx), int(sy)

    def screen_to_world(self, sx, sy, sw, sh):
        wx = (sx - sw // 2) / self.zoom + self.x
        wy = (sy - sh // 2) / self.zoom + self.y
        return wx, wy

    def scale(self, v):
        return max(1, int(v * self.zoom))


# ═══════════════════════════════════════════════════════════
class GameClient:
    def __init__(self, host, champion):
        pygame.init()
        self.W, self.H = 1280, 720
        self.screen = pygame.display.set_mode((self.W, self.H), pygame.RESIZABLE)
        pygame.display.set_caption("MOBA - Conectando...")

        self.font_sm  = pygame.font.SysFont("Arial", 12, bold=True)
        self.font_md  = pygame.font.SysFont("Arial", 16, bold=True)
        self.font_lg  = pygame.font.SysFont("Arial", 28, bold=True)
        self.font_xl  = pygame.font.SysFont("Arial", 48, bold=True)

        self.net     = NetworkClient(host, champion)
        self.cam     = Camera()
        self.clock   = pygame.time.Clock()
        self.state   = {}

        # UI state
        self.minimap_rect = None
        self.shop_open    = False
        self.score_open   = False
        self.selected_id  = None
        self.chat_msgs    = []
        self.ping_pos     = None     # (wx,wy, timer)

        # Pre-build map surface (static)
        self.map_surf    = None
        self.map_built   = False

    # ── Main loop ─────────────────────────────────────────────
    def run(self):
        while True:
            self.W, self.H = self.screen.get_size()
            dt = self.clock.tick(60) / 1000.0

            with self.net.lock:
                self.state = dict(self.net.state)

            self._handle_events()
            self._update_camera()
            self._draw()
            pygame.display.flip()

    # ── Events ────────────────────────────────────────────────
    def _handle_events(self):
        for ev in pygame.event.get():
            if ev.type == pygame.QUIT:
                pygame.quit(); sys.exit()

            elif ev.type == pygame.KEYDOWN:
                if ev.key == pygame.K_ESCAPE:
                    self.shop_open = False
                elif ev.key == pygame.K_TAB:
                    self.score_open = not self.score_open
                elif ev.key == pygame.K_p:
                    self.shop_open = not self.shop_open
                elif ev.key == pygame.K_y:
                    self.cam.locked = not self.cam.locked
                elif ev.key == pygame.K_q:
                    self._cast_ability(0, *self._get_mouse_world())
                elif ev.key == pygame.K_w:
                    self._cast_ability(1, *self._get_mouse_world())
                elif ev.key == pygame.K_e:
                    self._cast_ability(2, *self._get_mouse_world())
                elif ev.key == pygame.K_r:
                    self._cast_ability(3, *self._get_mouse_world())
                elif ev.key == pygame.K_s:
                    self.net.send_cmd({"type": "stop"})
                elif ev.key == pygame.K_PLUS or ev.key == pygame.K_EQUALS:
                    self.cam.zoom = min(1.0, self.cam.zoom + 0.05)
                elif ev.key == pygame.K_MINUS:
                    self.cam.zoom = max(0.15, self.cam.zoom - 0.05)

            elif ev.type == pygame.MOUSEBUTTONDOWN:
                mx, my = pygame.mouse.get_pos()

                # Minimap click
                if self.minimap_rect and self.minimap_rect.collidepoint(mx, my):
                    self._minimap_click(mx, my)
                    continue

                # Shop click
                if self.shop_open:
                    self._shop_click(mx, my)
                    continue

                wx, wy = self.cam.screen_to_world(mx, my, self.W, self.H)

                if ev.button == 3:   # right click → move
                    self.net.send_cmd({"type": "move", "x": wx, "y": wy})
                    self.ping_pos = (wx, wy, time.time())

                elif ev.button == 1:  # left click → select / attack
                    clicked = self._pick_entity(wx, wy)
                    if clicked:
                        self.selected_id = clicked
                        # If enemy, issue attack
                        ent = self._get_entity(clicked)
                        if ent and ent.get("team") != self.net.team:
                            self.net.send_cmd({"type": "attack", "target_id": clicked})

            elif ev.type == pygame.MOUSEBUTTONDOWN and ev.button == 4:
                self.cam.zoom = min(1.0, self.cam.zoom + 0.05)
            elif ev.type == pygame.MOUSEBUTTONDOWN and ev.button == 5:
                self.cam.zoom = max(0.15, self.cam.zoom - 0.05)

            # Scroll zoom
            elif ev.type == pygame.MOUSEWHEEL:
                self.cam.zoom = max(0.15, min(1.0, self.cam.zoom + ev.y * 0.03))

            # Camera drag (middle mouse)
            elif ev.type == pygame.MOUSEMOTION and pygame.mouse.get_pressed()[1]:
                self.cam.locked = False
                self.cam.x -= ev.rel[0] / self.cam.zoom
                self.cam.y -= ev.rel[1] / self.cam.zoom

    def _get_mouse_world(self):
        mx, my = pygame.mouse.get_pos()
        return self.cam.screen_to_world(mx, my, self.W, self.H)

    def _cast_ability(self, idx, tx, ty):
        me = self._get_my_champ()
        if not me: return
        abilities = CHAMPIONS.get(me.get("champ_key","warrior"),{}).get("abilities",[])
        if idx >= len(abilities): return
        ab = abilities[idx]
        self.net.send_cmd({"type": "ability", "ability": ab, "tx": tx, "ty": ty})

    def _pick_entity(self, wx, wy):
        best, best_d = None, float("inf")
        for col in ("champions", "minions", "towers", "nexuses"):
            for k, e in self.state.get(col, {}).items():
                if not e.get("alive", True): continue
                d = dist((wx, wy), (e["x"], e["y"]))
                r = e.get("radius", 20) / self.cam.zoom * 2
                if d < r and d < best_d:
                    best, best_d = e["id"], d
        return best

    def _get_entity(self, eid):
        for col in ("champions", "minions", "towers", "nexuses"):
            for e in self.state.get(col, {}).values():
                if e.get("id") == eid:
                    return e
        return None

    def _get_my_champ(self):
        return self.state.get("champions", {}).get(str(self.net.pid))

    # ── Camera ────────────────────────────────────────────────
    def _update_camera(self):
        if self.cam.locked:
            me = self._get_my_champ()
            if me and me.get("alive", True):
                self.cam.x = me["x"]
                self.cam.y = me["y"]
        # Edge scroll
        else:
            mx, my = pygame.mouse.get_pos()
            spd = 400 / self.cam.zoom * (1/60)
            if mx < 20:             self.cam.x -= spd
            elif mx > self.W - 20:  self.cam.x += spd
            if my < 20:             self.cam.y -= spd
            elif my > self.H - 20:  self.cam.y += spd
        self.cam.x = max(0, min(MAP_W, self.cam.x))
        self.cam.y = max(0, min(MAP_H, self.cam.y))

    # ═══════════════════ DRAWING ═════════════════════════════
    def _draw(self):
        self.screen.fill(COL_JUNGLE)
        self._draw_map()
        self._draw_entities()
        self._draw_ping()
        self._draw_ui()
        if self.shop_open:
            self._draw_shop()
        if self.score_open:
            self._draw_scoreboard()
        if self.state.get("game_over") is not None:
            self._draw_game_over()

    # ── Map ───────────────────────────────────────────────────
    def _draw_map(self):
        surf = self.screen
        z    = self.cam.zoom

        # River (diagonal)
        river_pts = [(1150, 100), (1250, 450), (1200, 1200),
                     (1250, 1950), (1100, 2300)]
        sp = [self.cam.world_to_screen(x, y, self.W, self.H) for x, y in river_pts]
        if len(sp) >= 2:
            pygame.draw.lines(surf, COL_RIVER, False, sp, max(2, int(80*z)))

        # Lanes
        for name, pts in [
            ("top", [(200,2200),(200,400),(2200,200)]),
            ("mid", [(200,2200),(1200,1200),(2200,200)]),
            ("bot", [(200,2200),(2200,2200),(2200,200)]),
        ]:
            sp2 = [self.cam.world_to_screen(x, y, self.W, self.H) for x, y in pts]
            pygame.draw.lines(surf, COL_LANE, False, sp2, max(2, int(120*z)))

        # Spawn pads
        for team, (bx, by) in [(TEAM_BLUE, (220,2180)), (TEAM_RED, (MAP_W-220, MAP_H-2180))]:
            sx, sy = self.cam.world_to_screen(bx, by, self.W, self.H)
            col = (40,60,160) if team == TEAM_BLUE else (160,40,40)
            pygame.draw.circle(surf, col, (sx,sy), max(3, int(90*z)))

        # Jungle camps (simple circles)
        camps = [(600,1600),(600,800),(1600,600),(1600,1800),(1200,1200)]
        for cx,cy in camps:
            sx,sy = self.cam.world_to_screen(cx,cy,self.W,self.H)
            pygame.draw.circle(surf,(20,70,20),(sx,sy),max(2,int(40*z)))
            pygame.draw.circle(surf,(60,120,60),(sx,sy),max(2,int(38*z)),max(1,int(2*z)))

    # ── Entities ──────────────────────────────────────────────
    def _draw_entities(self):
        z = self.cam.zoom

        # Towers
        for e in self.state.get("towers", {}).values():
            if not e.get("alive", True): continue
            self._draw_tower(e)

        # Nexuses
        for e in self.state.get("nexuses", {}).values():
            if not e.get("alive", True): continue
            self._draw_nexus(e)

        # Minions
        for e in self.state.get("minions", {}).values():
            if not e.get("alive", True): continue
            self._draw_minion(e)

        # Projectiles
        for e in self.state.get("projectiles", {}).values():
            if not e.get("alive", True): continue
            sx, sy = self.cam.world_to_screen(e["x"], e["y"], self.W, self.H)
            col = (255,200,50) if e["team"] == TEAM_BLUE else (255,100,50)
            pygame.draw.circle(self.screen, col, (sx,sy), max(3, int(e["radius"]*z)))

        # Champions
        for pid_str, e in self.state.get("champions", {}).items():
            self._draw_champion(e, int(pid_str) == self.net.pid)

    def _draw_champion(self, e, is_me):
        sx, sy = self.cam.world_to_screen(e["x"], e["y"], self.W, self.H)
        r = max(4, int(e["radius"] * self.cam.zoom))
        alive = e.get("alive", True)
        if not alive:
            pygame.draw.circle(self.screen, (80,80,80), (sx,sy), r)
            pygame.draw.line(self.screen, (200,50,50), (sx-r, sy-r), (sx+r, sy+r), 2)
            return

        team = e.get("team", 0)
        ckey = e.get("champ_key", "warrior")
        col  = CHAMPIONS.get(ckey, {}).get(
            "color_blue" if team == TEAM_BLUE else "color_red",
            (100,100,200) if team == TEAM_BLUE else (200,100,100)
        )

        # Shadow
        pygame.draw.circle(self.screen, (0,0,0,100), (sx+2, sy+2), r)
        # Body
        pygame.draw.circle(self.screen, col, (sx, sy), r)
        # Outline (selection or self)
        if is_me:
            pygame.draw.circle(self.screen, COL_WHITE, (sx, sy), r+2, 2)
        elif e.get("id") == self.selected_id:
            pygame.draw.circle(self.screen, COL_UI_ACCENT, (sx, sy), r+2, 2)

        # HP bar
        self._draw_bar(sx, sy-r-8, r*2, 4, e["hp"]/e["max_hp"],
                       COL_HP_BAR if e["hp"]/e["max_hp"] > 0.35 else COL_HP_BAR_LOW)
        # Mana bar
        if e.get("max_mana",0) > 0:
            self._draw_bar(sx, sy-r-3, r*2, 3,
                           e.get("mana",0)/e.get("max_mana",1), COL_MANA_BAR)

        # Name + level
        lbl = f"{e.get('name','?')} {e.get('level',1)}"
        txt = self.font_sm.render(lbl, True, COL_WHITE)
        self.screen.blit(txt, (sx - txt.get_width()//2, sy - r - 18))

        # Shield indicator
        if e.get("shield",0) > 0:
            pygame.draw.circle(self.screen, (220,220,100), (sx,sy), r+4, 2)

        # Move target line (only for self)
        if is_me and e.get("move_target"):
            tx, ty = e["move_target"]
            tsx, tsy = self.cam.world_to_screen(tx, ty, self.W, self.H)
            pygame.draw.line(self.screen, (100,200,100), (sx,sy), (tsx,tsy), 1)
            pygame.draw.circle(self.screen, (100,200,100), (tsx,tsy), 4, 1)

    def _draw_minion(self, e):
        sx, sy = self.cam.world_to_screen(e["x"], e["y"], self.W, self.H)
        r  = max(3, int(e["radius"] * self.cam.zoom))
        col = COL_MINION_BLUE if e["team"] == TEAM_BLUE else COL_MINION_RED
        mtype = e.get("mtype", "melee")
        if mtype == "cannon":
            pygame.draw.rect(self.screen, col,
                             (sx-r, sy-r, r*2, r*2))
        elif mtype == "ranged":
            pts = [(sx, sy-r), (sx+r, sy+r), (sx-r, sy+r)]
            pygame.draw.polygon(self.screen, col, pts)
        else:
            pygame.draw.circle(self.screen, col, (sx,sy), r)
        self._draw_bar(sx, sy-r-5, r*2, 3, e["hp"]/e["max_hp"], COL_HP_BAR)

    def _draw_tower(self, e):
        sx, sy = self.cam.world_to_screen(e["x"], e["y"], self.W, self.H)
        r  = max(4, int(e["radius"] * self.cam.zoom))
        col = COL_TOWER_BLUE if e["team"] == TEAM_BLUE else COL_TOWER_RED
        # Base
        pygame.draw.rect(self.screen, (60,50,40),
                         (sx-r-2, sy-r-2, (r+2)*2, (r+2)*2))
        # Tower body
        pygame.draw.rect(self.screen, col,
                         (sx-r, sy-r, r*2, r*2))
        # Top
        pygame.draw.rect(self.screen, (200,180,100),
                         (sx-r//2, sy-r*2, r, r))
        # HP bar
        hp_pct = e["hp"] / e["max_hp"]
        self._draw_bar(sx, sy-r*2-8, r*2+4, 5, hp_pct,
                       COL_HP_BAR if hp_pct>0.35 else COL_HP_BAR_LOW)
        lbl = self.font_sm.render(f"{int(e['hp'])}", True, COL_WHITE)
        self.screen.blit(lbl, (sx - lbl.get_width()//2, sy - r*2 - 18))

        # Attack range (when selected)
        if e.get("id") == self.selected_id:
            rng = max(1, int(e.get("atk_range", 900) * self.cam.zoom))
            s = pygame.Surface((rng*2, rng*2), pygame.SRCALPHA)
            pygame.draw.circle(s, (*col, 40), (rng,rng), rng)
            pygame.draw.circle(s, (*col, 100), (rng,rng), rng, 1)
            self.screen.blit(s, (sx-rng, sy-rng))

    def _draw_nexus(self, e):
        sx, sy = self.cam.world_to_screen(e["x"], e["y"], self.W, self.H)
        r  = max(5, int(e["radius"] * self.cam.zoom))
        col = COL_NEXUS_BLUE if e["team"] == TEAM_BLUE else COL_NEXUS_RED
        # Glow
        glow = pygame.Surface((r*4, r*4), pygame.SRCALPHA)
        pygame.draw.circle(glow, (*col, 60), (r*2,r*2), r*2)
        self.screen.blit(glow, (sx-r*2, sy-r*2))
        # Body
        pygame.draw.circle(self.screen, col, (sx,sy), r)
        pygame.draw.circle(self.screen, COL_WHITE, (sx,sy), r, 2)
        # Crystal
        pygame.draw.circle(self.screen, (220,220,255), (sx,sy), r//2)
        # HP bar
        hp_pct = e["hp"] / e["max_hp"]
        self._draw_bar(sx, sy-r-10, r*3, 6, hp_pct,
                       COL_HP_BAR if hp_pct>0.35 else COL_HP_BAR_LOW)
        lbl = self.font_md.render("NEXUS", True, col)
        self.screen.blit(lbl, (sx - lbl.get_width()//2, sy - r - 22))

    def _draw_bar(self, cx, cy, width, height, pct, col):
        pct = max(0, min(1, pct))
        x   = cx - width//2
        bg  = pygame.Rect(x, cy, width, height)
        fg  = pygame.Rect(x, cy, int(width * pct), height)
        pygame.draw.rect(self.screen, (40,40,40), bg)
        pygame.draw.rect(self.screen, col, fg)
        pygame.draw.rect(self.screen, (0,0,0), bg, 1)

    def _draw_ping(self):
        if not self.ping_pos: return
        wx, wy, t = self.ping_pos
        age = time.time() - t
        if age > 1.2:
            self.ping_pos = None
            return
        sx, sy = self.cam.world_to_screen(wx, wy, self.W, self.H)
        alpha = int(255 * (1 - age/1.2))
        r = int(10 + age*20)
        s = pygame.Surface((r*2,r*2), pygame.SRCALPHA)
        pygame.draw.circle(s, (100,255,100,alpha), (r,r), r, 2)
        self.screen.blit(s, (sx-r, sy-r))

    # ── UI ────────────────────────────────────────────────────
    def _draw_ui(self):
        me = self._get_my_champ()
        self._draw_hud(me)
        self._draw_abilities(me)
        self._draw_minimap()
        self._draw_wave_timer()

    def _draw_hud(self, me):
        # Bottom bar
        bar_h = 80
        bar_rect = pygame.Rect(0, self.H - bar_h, self.W, bar_h)
        pygame.draw.rect(self.screen, COL_UI_BG, bar_rect)
        pygame.draw.line(self.screen, COL_UI_ACCENT,
                         (0, self.H-bar_h), (self.W, self.H-bar_h), 1)

        if not me:
            msg = self.font_lg.render("Conectando...", True, COL_WHITE)
            self.screen.blit(msg, (self.W//2 - msg.get_width()//2, self.H-bar_h+25))
            return

        alive = me.get("alive", True)

        # Champion portrait area
        prt_rect = pygame.Rect(10, self.H-bar_h+8, 64, 64)
        col = CHAMPIONS.get(me.get("champ_key","warrior"),{}).get(
            "color_blue" if me["team"]==TEAM_BLUE else "color_red", (100,100,200))
        pygame.draw.rect(self.screen, col, prt_rect, border_radius=4)
        pygame.draw.rect(self.screen, COL_UI_ACCENT, prt_rect, 2, border_radius=4)
        lname = self.font_sm.render(me.get("name","?"), True, COL_WHITE)
        self.screen.blit(lname, (10 + 32 - lname.get_width()//2, self.H-14))

        if not alive:
            resp = me.get("respawn_at")
            if resp:
                left = max(0, resp - time.time())
                msg  = self.font_lg.render(f"Renascendo em {left:.1f}s", True, (255,80,80))
                self.screen.blit(msg, (self.W//2 - msg.get_width()//2, self.H-bar_h+25))
            return

        # HP / Mana bars
        bx = 80
        # HP
        self._draw_bar(bx+80, self.H-bar_h+20, 160, 14,
                       me["hp"]/me["max_hp"], COL_HP_BAR)
        hp_txt = self.font_sm.render(
            f"{int(me['hp'])} / {int(me['max_hp'])}", True, COL_WHITE)
        self.screen.blit(hp_txt, (bx+2, self.H-bar_h+20))

        # Mana
        if me.get("max_mana",0)>0:
            self._draw_bar(bx+80, self.H-bar_h+38, 160, 10,
                           me.get("mana",0)/me.get("max_mana",1), COL_MANA_BAR)
            mp_txt = self.font_sm.render(
                f"{int(me.get('mana',0))} / {int(me.get('max_mana',1))}", True, COL_WHITE)
            self.screen.blit(mp_txt, (bx+2, self.H-bar_h+36))

        # XP bar
        lvl   = me.get("level",1)
        xp    = me.get("xp", 0)
        xp_lo = XP_PER_LEVEL[lvl-1] if lvl-1 < len(XP_PER_LEVEL) else 0
        xp_hi = XP_PER_LEVEL[lvl]   if lvl < len(XP_PER_LEVEL) else xp_lo+1
        xp_pct= (xp - xp_lo) / max(1, xp_hi - xp_lo)
        self._draw_bar(bx+80, self.H-bar_h+52, 160, 5, xp_pct, COL_XP_BAR)

        # Stats text
        lv_txt = self.font_md.render(f"Nv {lvl}", True, COL_UI_ACCENT)
        self.screen.blit(lv_txt, (bx+2, self.H-bar_h+52))

        gld_txt = self.font_md.render(f"⬛ {me.get('gold',0)}", True, (220,180,0))
        self.screen.blit(gld_txt, (bx+170, self.H-bar_h+20))

        # KDA
        sc  = me.get("score", {})
        kda = self.font_sm.render(
            f"K:{sc.get('kills',0)} D:{sc.get('deaths',0)} A:{sc.get('assists',0)}",
            True, COL_WHITE)
        self.screen.blit(kda, (bx+170, self.H-bar_h+38))

        # Controls hint
        hint = self.font_sm.render("[P]Loja  [Tab]Placar  [Y]Câmera  [Q/W/E/R]Habilidades",
                                   True, (120,120,140))
        self.screen.blit(hint, (self.W//2 - hint.get_width()//2, self.H-bar_h+8))

    def _draw_abilities(self, me):
        if not me or not me.get("alive", True): return
        ckey = me.get("champ_key","warrior")
        abilities = CHAMPIONS.get(ckey,{}).get("abilities",[])
        ab_cds = me.get("ability_cds", {})
        keys_lbl = ["Q","W","E","R"]
        x0 = self.W//2 - (len(abilities)*52)//2

        for i, ab in enumerate(abilities):
            ab_data = ABILITIES.get(ab, {})
            cd      = ab_cds.get(ab, 0)
            ready   = cd <= 0
            bx      = x0 + i*54
            by      = self.H - 75
            rect    = pygame.Rect(bx, by, 50, 50)

            col = (60,90,160) if me["team"]==TEAM_BLUE else (160,60,60)
            pygame.draw.rect(self.screen, col, rect, border_radius=4)
            if not ready:
                ov = pygame.Surface((50,50), pygame.SRCALPHA)
                ov.fill((0,0,0,160))
                self.screen.blit(ov, (bx,by))
                cd_txt = self.font_md.render(f"{cd:.1f}", True, COL_WHITE)
                self.screen.blit(cd_txt, (bx+25-cd_txt.get_width()//2, by+15))

            pygame.draw.rect(self.screen,
                             COL_UI_ACCENT if ready else (80,80,80),
                             rect, 2, border_radius=4)

            key_txt = self.font_sm.render(keys_lbl[i], True, COL_WHITE)
            self.screen.blit(key_txt, (bx+3, by+3))

            # Mana cost
            mc = ab_data.get("mana", 0)
            mc_txt = self.font_sm.render(str(mc), True, COL_MANA_BAR)
            self.screen.blit(mc_txt, (bx+25-mc_txt.get_width()//2, by+38))

    def _draw_minimap(self):
        mm_w, mm_h = 180, 180
        mm_x = self.W - mm_w - 5
        mm_y = self.H - mm_h - 85
        mm_rect = pygame.Rect(mm_x, mm_y, mm_w, mm_h)
        self.minimap_rect = mm_rect

        pygame.draw.rect(self.screen, (15,25,15), mm_rect)
        pygame.draw.rect(self.screen, COL_UI_ACCENT, mm_rect, 1)

        def wts(wx, wy):
            return (mm_x + int(wx/MAP_W*mm_w),
                    mm_y + int(wy/MAP_H*mm_h))

        # River
        pygame.draw.line(self.screen, (30,50,120),
                         wts(1200, 0), wts(1200, MAP_H), 3)

        # Lanes
        for pts in [
            [(200,2200),(200,400),(2200,200)],
            [(200,2200),(1200,1200),(2200,200)],
            [(200,2200),(2200,2200),(2200,200)],
        ]:
            pygame.draw.lines(self.screen, (100,90,60), False,
                              [wts(x,y) for x,y in pts], 1)

        # Towers
        for e in self.state.get("towers",{}).values():
            if not e.get("alive",True): continue
            col = COL_TOWER_BLUE if e["team"]==TEAM_BLUE else COL_TOWER_RED
            sx, sy = wts(e["x"], e["y"])
            pygame.draw.rect(self.screen, col, (sx-2,sy-2,4,4))

        # Nexuses
        for team_str, e in self.state.get("nexuses",{}).items():
            if not e.get("alive",True): continue
            col = COL_NEXUS_BLUE if e["team"]==TEAM_BLUE else COL_NEXUS_RED
            sx, sy = wts(e["x"], e["y"])
            pygame.draw.circle(self.screen, col, (sx,sy), 4)

        # Minions
        for e in self.state.get("minions",{}).values():
            if not e.get("alive",True): continue
            col = COL_MINION_BLUE if e["team"]==TEAM_BLUE else COL_MINION_RED
            sx, sy = wts(e["x"], e["y"])
            pygame.draw.circle(self.screen, col, (sx,sy), 1)

        # Champions
        for pid_str, e in self.state.get("champions",{}).items():
            if not e.get("alive",True): continue
            col = (100,200,255) if e["team"]==TEAM_BLUE else (255,100,100)
            if int(pid_str) == self.net.pid:
                col = COL_WHITE
            sx, sy = wts(e["x"], e["y"])
            pygame.draw.circle(self.screen, col, (sx,sy), 3)

        # Camera view rect
        half_w = (self.W/2) / self.cam.zoom
        half_h = (self.H/2) / self.cam.zoom
        cx1, cy1 = wts(self.cam.x - half_w, self.cam.y - half_h)
        cx2, cy2 = wts(self.cam.x + half_w, self.cam.y + half_h)
        pygame.draw.rect(self.screen, (200,200,200),
                         (cx1, cy1, cx2-cx1, cy2-cy1), 1)

        # Title
        mm_lbl = self.font_sm.render("MINIMAPA", True, COL_UI_ACCENT)
        self.screen.blit(mm_lbl, (mm_x+3, mm_y+2))

    def _minimap_click(self, mx, my):
        mm_w, mm_h = 180, 180
        mm_x = self.minimap_rect.x
        mm_y = self.minimap_rect.y
        wx = ((mx - mm_x) / mm_w) * MAP_W
        wy = ((my - mm_y) / mm_h) * MAP_H
        self.cam.locked = False
        self.cam.x = wx
        self.cam.y = wy

    def _draw_wave_timer(self):
        nw = self.state.get("next_wave", 0)
        wave = self.state.get("wave", 0)
        elapsed = self.state.get("time", 0)
        m, s = divmod(int(elapsed), 60)
        timer_txt = self.font_md.render(f"{m:02d}:{s:02d}", True, COL_WHITE)
        wave_txt  = self.font_sm.render(
            f"Onda {wave} | próxima: {nw:.0f}s", True, (180,180,180))
        self.screen.blit(timer_txt, (self.W//2 - timer_txt.get_width()//2, 5))
        self.screen.blit(wave_txt,  (self.W//2 - wave_txt.get_width()//2, 26))

    def _draw_shop(self):
        pw, ph = 480, 400
        px, py = self.W//2 - pw//2, self.H//2 - ph//2
        s = pygame.Surface((pw, ph), pygame.SRCALPHA)
        s.fill((10,10,20,230))
        self.screen.blit(s, (px, py))
        pygame.draw.rect(self.screen, COL_UI_ACCENT,
                         (px, py, pw, ph), 2, border_radius=6)

        title = self.font_lg.render("LOJA", True, COL_UI_ACCENT)
        self.screen.blit(title, (px+pw//2-title.get_width()//2, py+10))

        me = self._get_my_champ()
        gold = me.get("gold",0) if me else 0
        gold_txt = self.font_md.render(f"Ouro: {gold}", True, (220,180,0))
        self.screen.blit(gold_txt, (px+10, py+45))

        close = self.font_sm.render("[ESC] Fechar", True, (180,100,100))
        self.screen.blit(close, (px+pw-close.get_width()-10, py+10))

        cols = 3
        item_keys = list(ITEMS.keys())
        self._shop_item_rects = {}
        for i, (key, item) in enumerate(ITEMS.items()):
            col_i = i % cols
            row_i = i // cols
            ix = px + 10 + col_i * (pw//cols)
            iy = py + 75 + row_i * 75
            r  = pygame.Rect(ix, iy, pw//cols-8, 68)
            can_afford = gold >= item["cost"]
            bg_col = (20,50,20) if can_afford else (50,20,20)
            pygame.draw.rect(self.screen, bg_col, r, border_radius=4)
            pygame.draw.rect(self.screen,
                             COL_UI_ACCENT if can_afford else (80,80,80),
                             r, 1, border_radius=4)
            name_txt = self.font_sm.render(key.replace("_"," ").title(), True, COL_WHITE)
            cost_txt = self.font_sm.render(f"{item['cost']}g", True, (220,180,0))
            stats_parts = [f"+{v}{k[:2]}" for k,v in item.items()
                           if k not in ("cost","duration")]
            stats_txt = self.font_sm.render(" ".join(stats_parts[:3]), True, (160,200,160))
            self.screen.blit(name_txt, (ix+4, iy+4))
            self.screen.blit(cost_txt, (ix+4, iy+20))
            self.screen.blit(stats_txt,(ix+4, iy+36))
            self._shop_item_rects[key] = r

    def _shop_click(self, mx, my):
        if hasattr(self, "_shop_item_rects"):
            for key, r in self._shop_item_rects.items():
                if r.collidepoint(mx, my):
                    self.net.send_cmd({"type": "buy", "item": key})
                    break

    def _draw_scoreboard(self):
        pw, ph = 600, 320
        px, py = self.W//2-pw//2, self.H//2-ph//2
        s = pygame.Surface((pw, ph), pygame.SRCALPHA)
        s.fill((5,5,15,230))
        self.screen.blit(s, (px, py))
        pygame.draw.rect(self.screen, COL_UI_ACCENT,
                         (px, py, pw, ph), 2, border_radius=6)

        title = self.font_lg.render("PLACAR", True, COL_UI_ACCENT)
        self.screen.blit(title, (px+pw//2-title.get_width()//2, py+10))

        headers = ["Jogador","Campeão","Nv","K/D/A","Ouro","Time"]
        cols_x = [px+10, px+90, px+220, px+280, px+400, px+490]
        for i, h in enumerate(headers):
            ht = self.font_sm.render(h, True, COL_UI_ACCENT)
            self.screen.blit(ht, (cols_x[i], py+45))

        for row, (pid_str, e) in enumerate(
            sorted(self.state.get("champions",{}).items(),
                   key=lambda x: x[1].get("score",{}).get("kills",0), reverse=True)
        ):
            ry = py + 65 + row*28
            if ry + 20 > py+ph: break
            sc = e.get("score",{})
            team_col = (100,160,255) if e["team"]==TEAM_BLUE else (255,100,100)
            is_me = int(pid_str)==self.net.pid

            bg = pygame.Rect(px+5, ry-2, pw-10, 24)
            if is_me:
                pygame.draw.rect(self.screen, (30,40,60), bg, border_radius=3)

            vals = [
                f"P{pid_str}" + ("(eu)" if is_me else ""),
                e.get("name","?"),
                str(e.get("level",1)),
                f"{sc.get('kills',0)}/{sc.get('deaths',0)}/{sc.get('assists',0)}",
                str(e.get("gold",0)),
                "Azul" if e["team"]==TEAM_BLUE else "Verm",
            ]
            for i, v in enumerate(vals):
                col = team_col if i==5 else COL_WHITE
                vt = self.font_sm.render(v, True, col)
                self.screen.blit(vt, (cols_x[i], ry))

    def _draw_game_over(self):
        winner = self.state.get("game_over")
        overlay = pygame.Surface((self.W, self.H), pygame.SRCALPHA)
        overlay.fill((0,0,0,160))
        self.screen.blit(overlay, (0,0))

        if winner == self.net.team:
            txt = "VITÓRIA!"
            col = (100, 255, 120)
        else:
            txt = "DERROTA"
            col = (255, 80, 80)

        big = self.font_xl.render(txt, True, col)
        self.screen.blit(big, (self.W//2 - big.get_width()//2, self.H//2 - 40))

        sub = self.font_lg.render(
            f"{'Time Azul' if winner==TEAM_BLUE else 'Time Vermelho'} venceu!",
            True, COL_WHITE)
        self.screen.blit(sub, (self.W//2 - sub.get_width()//2, self.H//2 + 30))


# ── Entry point ──────────────────────────────────────────────
if __name__ == "__main__":
    host     = sys.argv[1] if len(sys.argv) > 1 else "localhost"
    champion = sys.argv[2] if len(sys.argv) > 2 else "warrior"
    if champion not in CHAMPIONS:
        print(f"Campeões disponíveis: {list(CHAMPIONS.keys())}")
        print(f"Usando 'warrior'")
        champion = "warrior"
    GameClient(host, champion).run()
