#!/usr/bin/env python3
# ============================================================
#  MOBA - Cliente WebSocket
#  Uso:
#    python iniciar_cliente.py localhost warrior
#    python iniciar_cliente.py meu-app.onrender.com warrior
# ============================================================
import pygame, sys, os, asyncio, threading, json, math, time
import websockets
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

from shared.constants import *
from shared.entities  import dist

# ── WebSocket network layer ──────────────────────────────────
class NetworkClient:
    def __init__(self, host, champion):
        self.host      = host
        self.champion  = champion
        self.pid       = None
        self.team      = None
        self.state     = {}
        self.lock      = threading.Lock()
        self.connected = False
        self._ws       = None
        self._loop     = asyncio.new_event_loop()
        self._send_queue = asyncio.Queue()

        t = threading.Thread(target=self._run_loop, daemon=True)
        t.start()

        # Wait for connection
        for _ in range(50):
            if self.connected:
                break
            time.sleep(0.1)
        if not self.connected:
            print(f"[ERRO] Não foi possível conectar em {host}")
            sys.exit(1)

    def _run_loop(self):
        asyncio.set_event_loop(self._loop)
        self._loop.run_until_complete(self._connect())

    async def _connect(self):
        # Build URI — local uses ws://, Render uses wss://
        if self.host in ("localhost", "127.0.0.1") or self.host.startswith("192.168"):
            uri = f"ws://{self.host}:{SERVER_PORT}"
        else:
            uri = f"wss://{self.host}"

        print(f"[CLIENT] Conectando em {uri} ...")
        async with websockets.connect(uri, ping_interval=20, ping_timeout=30) as ws:
            self._ws = ws

            # Send join
            await ws.send(json.dumps({"type": "join", "champion": self.champion}))

            # Receive welcome
            raw = await ws.recv()
            msg = json.loads(raw)
            if msg["type"] == "welcome":
                self.pid  = msg["pid"]
                self.team = msg["team"]
                self.connected = True
                print(f"[CLIENT] Conectado! PID={self.pid} Time={'Azul' if self.team==TEAM_BLUE else 'Vermelho'}")

            # Concurrent recv + send
            await asyncio.gather(
                self._recv_loop(ws),
                self._send_loop(ws),
            )

    async def _recv_loop(self, ws):
        async for raw in ws:
            try:
                msg = json.loads(raw)
                if msg["type"] == "state":
                    with self.lock:
                        self.state = msg["data"]
            except:
                pass

    async def _send_loop(self, ws):
        while True:
            cmd = await self._send_queue.get()
            try:
                await ws.send(json.dumps(cmd))
            except:
                break

    def send_cmd(self, cmd):
        asyncio.run_coroutine_threadsafe(
            self._send_queue.put(cmd), self._loop
        )


# ═══════════════════════════════════════════════════════════
class Camera:
    def __init__(self):
        self.x    = MAP_W // 2
        self.y    = MAP_H // 2
        self.zoom = 0.35
        self.locked = True

    def world_to_screen(self, wx, wy, sw, sh):
        return (int((wx - self.x) * self.zoom + sw // 2),
                int((wy - self.y) * self.zoom + sh // 2))

    def screen_to_world(self, sx, sy, sw, sh):
        return ((sx - sw // 2) / self.zoom + self.x,
                (sy - sh // 2) / self.zoom + self.y)

    def scale(self, v):
        return max(1, int(v * self.zoom))


# ═══════════════════════════════════════════════════════════
class GameClient:
    def __init__(self, host, champion):
        pygame.init()
        self.W, self.H = 1280, 720
        self.screen = pygame.display.set_mode((self.W, self.H), pygame.RESIZABLE)
        pygame.display.set_caption("MOBA")

        self.font_sm = pygame.font.SysFont("Arial", 12, bold=True)
        self.font_md = pygame.font.SysFont("Arial", 16, bold=True)
        self.font_lg = pygame.font.SysFont("Arial", 28, bold=True)
        self.font_xl = pygame.font.SysFont("Arial", 48, bold=True)

        self.net   = NetworkClient(host, champion)
        self.cam   = Camera()
        self.clock = pygame.time.Clock()
        self.state = {}

        self.minimap_rect    = None
        self.shop_open       = False
        self.score_open      = False
        self.selected_id     = None
        self.ping_pos        = None
        self._shop_item_rects= {}

    def run(self):
        while True:
            self.W, self.H = self.screen.get_size()
            self.clock.tick(60)
            with self.net.lock:
                self.state = dict(self.net.state)
            self._handle_events()
            self._update_camera()
            self._draw()
            pygame.display.flip()

    # ── Events ───────────────────────────────────────────────
    def _handle_events(self):
        for ev in pygame.event.get():
            if ev.type == pygame.QUIT:
                pygame.quit(); sys.exit()

            elif ev.type == pygame.KEYDOWN:
                k = ev.key
                if   k == pygame.K_ESCAPE: self.shop_open = False
                elif k == pygame.K_TAB:    self.score_open = not self.score_open
                elif k == pygame.K_p:      self.shop_open  = not self.shop_open
                elif k == pygame.K_y:      self.cam.locked = not self.cam.locked
                elif k == pygame.K_s:      self.net.send_cmd({"type":"stop"})
                elif k == pygame.K_q:      self._cast(0)
                elif k == pygame.K_w:      self._cast(1)
                elif k == pygame.K_e:      self._cast(2)
                elif k == pygame.K_r:      self._cast(3)
                elif k in (pygame.K_PLUS, pygame.K_EQUALS):
                    self.cam.zoom = min(1.0, self.cam.zoom + 0.05)
                elif k == pygame.K_MINUS:
                    self.cam.zoom = max(0.15, self.cam.zoom - 0.05)

            elif ev.type == pygame.MOUSEBUTTONDOWN:
                mx, my = ev.pos
                if self.minimap_rect and self.minimap_rect.collidepoint(mx, my):
                    self._minimap_click(mx, my); continue
                if self.shop_open:
                    self._shop_click(mx, my); continue
                wx, wy = self.cam.screen_to_world(mx, my, self.W, self.H)
                if ev.button == 3:
                    self.net.send_cmd({"type":"move","x":wx,"y":wy})
                    self.ping_pos = (wx, wy, time.time())
                elif ev.button == 1:
                    eid = self._pick_entity(wx, wy)
                    if eid:
                        self.selected_id = eid
                        e = self._get_entity(eid)
                        if e and e.get("team") != self.net.team:
                            self.net.send_cmd({"type":"attack","target_id":eid})

            elif ev.type == pygame.MOUSEWHEEL:
                self.cam.zoom = max(0.15, min(1.0, self.cam.zoom + ev.y * 0.03))

            elif ev.type == pygame.MOUSEMOTION and pygame.mouse.get_pressed()[1]:
                self.cam.locked = False
                self.cam.x -= ev.rel[0] / self.cam.zoom
                self.cam.y -= ev.rel[1] / self.cam.zoom

    def _cast(self, idx):
        me = self._get_my_champ()
        if not me: return
        abs_ = CHAMPIONS.get(me.get("champ_key","warrior"),{}).get("abilities",[])
        if idx >= len(abs_): return
        mx, my = pygame.mouse.get_pos()
        tx, ty = self.cam.screen_to_world(mx, my, self.W, self.H)
        self.net.send_cmd({"type":"ability","ability":abs_[idx],"tx":tx,"ty":ty})

    def _pick_entity(self, wx, wy):
        best, best_d = None, float("inf")
        for col in ("champions","minions","towers","nexuses"):
            for e in self.state.get(col,{}).values():
                if not e.get("alive",True): continue
                d = dist((wx,wy),(e["x"],e["y"]))
                if d < e.get("radius",20)/self.cam.zoom*2 and d < best_d:
                    best, best_d = e["id"], d
        return best

    def _get_entity(self, eid):
        for col in ("champions","minions","towers","nexuses"):
            for e in self.state.get(col,{}).values():
                if e.get("id") == eid: return e
        return None

    def _get_my_champ(self):
        return self.state.get("champions",{}).get(str(self.net.pid))

    # ── Camera ───────────────────────────────────────────────
    def _update_camera(self):
        if self.cam.locked:
            me = self._get_my_champ()
            if me and me.get("alive",True):
                self.cam.x, self.cam.y = me["x"], me["y"]
        else:
            mx, my = pygame.mouse.get_pos()
            spd = 400 / self.cam.zoom / 60
            if mx < 20:            self.cam.x -= spd
            elif mx > self.W - 20: self.cam.x += spd
            if my < 20:            self.cam.y -= spd
            elif my > self.H - 20: self.cam.y += spd
        self.cam.x = max(0, min(MAP_W, self.cam.x))
        self.cam.y = max(0, min(MAP_H, self.cam.y))

    # ═══════════════ DRAWING ═════════════════════════════════
    def _draw(self):
        self.screen.fill(COL_JUNGLE)
        self._draw_map()
        self._draw_entities()
        self._draw_ping()
        self._draw_ui()
        if self.shop_open:   self._draw_shop()
        if self.score_open:  self._draw_scoreboard()
        if self.state.get("game_over") is not None:
            self._draw_game_over()

    def _draw_map(self):
        z = self.cam.zoom
        river = [(1150,100),(1250,450),(1200,1200),(1250,1950),(1100,2300)]
        sp = [self.cam.world_to_screen(x,y,self.W,self.H) for x,y in river]
        if len(sp)>=2: pygame.draw.lines(self.screen,COL_RIVER,False,sp,max(2,int(80*z)))
        for pts in [[(200,2200),(200,400),(2200,200)],
                    [(200,2200),(1200,1200),(2200,200)],
                    [(200,2200),(2200,2200),(2200,200)]]:
            sp2=[self.cam.world_to_screen(x,y,self.W,self.H) for x,y in pts]
            pygame.draw.lines(self.screen,COL_LANE,False,sp2,max(2,int(120*z)))
        for team,(bx,by) in [(TEAM_BLUE,(220,2180)),(TEAM_RED,(MAP_W-220,MAP_H-2180))]:
            sx,sy=self.cam.world_to_screen(bx,by,self.W,self.H)
            pygame.draw.circle(self.screen,(40,60,160) if team==TEAM_BLUE else (160,40,40),(sx,sy),max(3,int(90*z)))
        for cx,cy in [(600,1600),(600,800),(1600,600),(1600,1800),(1200,1200)]:
            sx,sy=self.cam.world_to_screen(cx,cy,self.W,self.H)
            pygame.draw.circle(self.screen,(20,70,20),(sx,sy),max(2,int(40*z)))
            pygame.draw.circle(self.screen,(60,120,60),(sx,sy),max(2,int(38*z)),max(1,int(2*z)))

    def _draw_entities(self):
        for e in self.state.get("towers",{}).values():
            if e.get("alive",True): self._draw_tower(e)
        for e in self.state.get("nexuses",{}).values():
            if e.get("alive",True): self._draw_nexus(e)
        for e in self.state.get("minions",{}).values():
            if e.get("alive",True): self._draw_minion(e)
        for e in self.state.get("projectiles",{}).values():
            if not e.get("alive",True): continue
            sx,sy=self.cam.world_to_screen(e["x"],e["y"],self.W,self.H)
            col=(255,200,50) if e["team"]==TEAM_BLUE else (255,100,50)
            pygame.draw.circle(self.screen,col,(sx,sy),max(3,int(e["radius"]*self.cam.zoom)))
        for pid_str,e in self.state.get("champions",{}).items():
            self._draw_champion(e, int(pid_str)==self.net.pid)

    def _draw_champion(self, e, is_me):
        sx,sy=self.cam.world_to_screen(e["x"],e["y"],self.W,self.H)
        r=max(4,int(e["radius"]*self.cam.zoom))
        if not e.get("alive",True):
            pygame.draw.circle(self.screen,(80,80,80),(sx,sy),r)
            pygame.draw.line(self.screen,(200,50,50),(sx-r,sy-r),(sx+r,sy+r),2)
            return
        ckey=e.get("champ_key","warrior")
        col=CHAMPIONS.get(ckey,{}).get("color_blue" if e["team"]==TEAM_BLUE else "color_red",(100,100,200))
        pygame.draw.circle(self.screen,(0,0,0),(sx+2,sy+2),r)
        pygame.draw.circle(self.screen,col,(sx,sy),r)
        if is_me: pygame.draw.circle(self.screen,COL_WHITE,(sx,sy),r+2,2)
        elif e.get("id")==self.selected_id: pygame.draw.circle(self.screen,COL_UI_ACCENT,(sx,sy),r+2,2)
        self._draw_bar(sx,sy-r-8,r*2,4,e["hp"]/e["max_hp"],COL_HP_BAR if e["hp"]/e["max_hp"]>0.35 else COL_HP_BAR_LOW)
        if e.get("max_mana",0)>0:
            self._draw_bar(sx,sy-r-3,r*2,3,e.get("mana",0)/e.get("max_mana",1),COL_MANA_BAR)
        lbl=self.font_sm.render(f"{e.get('name','?')} {e.get('level',1)}",True,COL_WHITE)
        self.screen.blit(lbl,(sx-lbl.get_width()//2,sy-r-18))
        if e.get("shield",0)>0: pygame.draw.circle(self.screen,(220,220,100),(sx,sy),r+4,2)
        if is_me and e.get("move_target"):
            tx,ty=e["move_target"]
            tsx,tsy=self.cam.world_to_screen(tx,ty,self.W,self.H)
            pygame.draw.line(self.screen,(100,200,100),(sx,sy),(tsx,tsy),1)
            pygame.draw.circle(self.screen,(100,200,100),(tsx,tsy),4,1)

    def _draw_minion(self,e):
        sx,sy=self.cam.world_to_screen(e["x"],e["y"],self.W,self.H)
        r=max(3,int(e["radius"]*self.cam.zoom))
        col=COL_MINION_BLUE if e["team"]==TEAM_BLUE else COL_MINION_RED
        mt=e.get("mtype","melee")
        if mt=="cannon": pygame.draw.rect(self.screen,col,(sx-r,sy-r,r*2,r*2))
        elif mt=="ranged": pygame.draw.polygon(self.screen,col,[(sx,sy-r),(sx+r,sy+r),(sx-r,sy+r)])
        else: pygame.draw.circle(self.screen,col,(sx,sy),r)
        self._draw_bar(sx,sy-r-5,r*2,3,e["hp"]/e["max_hp"],COL_HP_BAR)

    def _draw_tower(self,e):
        sx,sy=self.cam.world_to_screen(e["x"],e["y"],self.W,self.H)
        r=max(4,int(e["radius"]*self.cam.zoom))
        col=COL_TOWER_BLUE if e["team"]==TEAM_BLUE else COL_TOWER_RED
        pygame.draw.rect(self.screen,(60,50,40),(sx-r-2,sy-r-2,(r+2)*2,(r+2)*2))
        pygame.draw.rect(self.screen,col,(sx-r,sy-r,r*2,r*2))
        pygame.draw.rect(self.screen,(200,180,100),(sx-r//2,sy-r*2,r,r))
        hp_pct=e["hp"]/e["max_hp"]
        self._draw_bar(sx,sy-r*2-8,r*2+4,5,hp_pct,COL_HP_BAR if hp_pct>0.35 else COL_HP_BAR_LOW)

    def _draw_nexus(self,e):
        sx,sy=self.cam.world_to_screen(e["x"],e["y"],self.W,self.H)
        r=max(5,int(e["radius"]*self.cam.zoom))
        col=COL_NEXUS_BLUE if e["team"]==TEAM_BLUE else COL_NEXUS_RED
        glow=pygame.Surface((r*4,r*4),pygame.SRCALPHA)
        pygame.draw.circle(glow,(*col,60),(r*2,r*2),r*2)
        self.screen.blit(glow,(sx-r*2,sy-r*2))
        pygame.draw.circle(self.screen,col,(sx,sy),r)
        pygame.draw.circle(self.screen,COL_WHITE,(sx,sy),r,2)
        pygame.draw.circle(self.screen,(220,220,255),(sx,sy),r//2)
        hp_pct=e["hp"]/e["max_hp"]
        self._draw_bar(sx,sy-r-10,r*3,6,hp_pct,COL_HP_BAR if hp_pct>0.35 else COL_HP_BAR_LOW)
        lbl=self.font_md.render("NEXUS",True,col)
        self.screen.blit(lbl,(sx-lbl.get_width()//2,sy-r-22))

    def _draw_bar(self,cx,cy,width,height,pct,col):
        pct=max(0,min(1,pct)); x=cx-width//2
        pygame.draw.rect(self.screen,(40,40,40),(x,cy,width,height))
        pygame.draw.rect(self.screen,col,(x,cy,int(width*pct),height))
        pygame.draw.rect(self.screen,(0,0,0),(x,cy,width,height),1)

    def _draw_ping(self):
        if not self.ping_pos: return
        wx,wy,t=self.ping_pos
        age=time.time()-t
        if age>1.2: self.ping_pos=None; return
        sx,sy=self.cam.world_to_screen(wx,wy,self.W,self.H)
        alpha=int(255*(1-age/1.2)); r=int(10+age*20)
        s=pygame.Surface((r*2,r*2),pygame.SRCALPHA)
        pygame.draw.circle(s,(100,255,100,alpha),(r,r),r,2)
        self.screen.blit(s,(sx-r,sy-r))

    def _draw_ui(self):
        me=self._get_my_champ()
        self._draw_hud(me)
        self._draw_abilities(me)
        self._draw_minimap()
        self._draw_wave_timer()

    def _draw_hud(self,me):
        bar_h=80
        pygame.draw.rect(self.screen,COL_UI_BG,(0,self.H-bar_h,self.W,bar_h))
        pygame.draw.line(self.screen,COL_UI_ACCENT,(0,self.H-bar_h),(self.W,self.H-bar_h),1)
        if not me:
            msg=self.font_lg.render("Conectando...",True,COL_WHITE)
            self.screen.blit(msg,(self.W//2-msg.get_width()//2,self.H-bar_h+25)); return
        if not me.get("alive",True):
            resp=me.get("respawn_at")
            if resp:
                left=max(0,resp-time.time())
                msg=self.font_lg.render(f"Renascendo em {left:.1f}s",True,(255,80,80))
                self.screen.blit(msg,(self.W//2-msg.get_width()//2,self.H-bar_h+25))
            return
        col=CHAMPIONS.get(me.get("champ_key","warrior"),{}).get(
            "color_blue" if me["team"]==TEAM_BLUE else "color_red",(100,100,200))
        pygame.draw.rect(self.screen,col,(10,self.H-bar_h+8,64,64),border_radius=4)
        pygame.draw.rect(self.screen,COL_UI_ACCENT,(10,self.H-bar_h+8,64,64),2,border_radius=4)
        bx=80
        self._draw_bar(bx+80,self.H-bar_h+20,160,14,me["hp"]/me["max_hp"],COL_HP_BAR if me["hp"]/me["max_hp"]>0.35 else COL_HP_BAR_LOW)
        self.screen.blit(self.font_sm.render(f"{int(me['hp'])}/{int(me['max_hp'])}",True,COL_WHITE),(bx+2,self.H-bar_h+20))
        if me.get("max_mana",0)>0:
            self._draw_bar(bx+80,self.H-bar_h+38,160,10,me.get("mana",0)/me.get("max_mana",1),COL_MANA_BAR)
        lvl=me.get("level",1); xp=me.get("xp",0)
        xp_lo=XP_PER_LEVEL[lvl-1] if lvl-1<len(XP_PER_LEVEL) else 0
        xp_hi=XP_PER_LEVEL[lvl]   if lvl<len(XP_PER_LEVEL) else xp_lo+1
        self._draw_bar(bx+80,self.H-bar_h+52,160,5,(xp-xp_lo)/max(1,xp_hi-xp_lo),COL_XP_BAR)
        self.screen.blit(self.font_md.render(f"Nv {lvl}",True,COL_UI_ACCENT),(bx+2,self.H-bar_h+52))
        self.screen.blit(self.font_md.render(f"⬛ {me.get('gold',0)}",True,(220,180,0)),(bx+170,self.H-bar_h+20))
        sc=me.get("score",{})
        self.screen.blit(self.font_sm.render(f"K:{sc.get('kills',0)} D:{sc.get('deaths',0)} A:{sc.get('assists',0)}",True,COL_WHITE),(bx+170,self.H-bar_h+38))
        hint=self.font_sm.render("[P]Loja [Tab]Placar [Y]Câmera [Q/W/E/R]Habilidades",True,(120,120,140))
        self.screen.blit(hint,(self.W//2-hint.get_width()//2,self.H-bar_h+8))

    def _draw_abilities(self,me):
        if not me or not me.get("alive",True): return
        abilities=CHAMPIONS.get(me.get("champ_key","warrior"),{}).get("abilities",[])
        ab_cds=me.get("ability_cds",{}); keys_lbl=["Q","W","E","R"]
        x0=self.W//2-(len(abilities)*52)//2
        for i,ab in enumerate(abilities):
            ab_data=ABILITIES.get(ab,{}); cd=ab_cds.get(ab,0); ready=cd<=0
            bx=x0+i*54; by=self.H-75; rect=pygame.Rect(bx,by,50,50)
            col=(60,90,160) if me["team"]==TEAM_BLUE else (160,60,60)
            pygame.draw.rect(self.screen,col,rect,border_radius=4)
            if not ready:
                ov=pygame.Surface((50,50),pygame.SRCALPHA); ov.fill((0,0,0,160))
                self.screen.blit(ov,(bx,by))
                self.screen.blit(self.font_md.render(f"{cd:.1f}",True,COL_WHITE),(bx+25-self.font_md.size(f"{cd:.1f}")[0]//2,by+15))
            pygame.draw.rect(self.screen,COL_UI_ACCENT if ready else (80,80,80),rect,2,border_radius=4)
            self.screen.blit(self.font_sm.render(keys_lbl[i],True,COL_WHITE),(bx+3,by+3))
            mc=ab_data.get("mana",0)
            self.screen.blit(self.font_sm.render(str(mc),True,COL_MANA_BAR),(bx+25-self.font_sm.size(str(mc))[0]//2,by+38))

    def _draw_minimap(self):
        mm_w,mm_h=180,180
        mm_x=self.W-mm_w-5; mm_y=self.H-mm_h-85
        self.minimap_rect=pygame.Rect(mm_x,mm_y,mm_w,mm_h)
        pygame.draw.rect(self.screen,(15,25,15),self.minimap_rect)
        pygame.draw.rect(self.screen,COL_UI_ACCENT,self.minimap_rect,1)
        def wts(wx,wy): return (mm_x+int(wx/MAP_W*mm_w),mm_y+int(wy/MAP_H*mm_h))
        pygame.draw.line(self.screen,(30,50,120),wts(1200,0),wts(1200,MAP_H),3)
        for pts in [[(200,2200),(200,400),(2200,200)],[(200,2200),(1200,1200),(2200,200)],[(200,2200),(2200,2200),(2200,200)]]:
            pygame.draw.lines(self.screen,(100,90,60),False,[wts(x,y) for x,y in pts],1)
        for e in self.state.get("towers",{}).values():
            if not e.get("alive",True): continue
            col=COL_TOWER_BLUE if e["team"]==TEAM_BLUE else COL_TOWER_RED
            sx,sy=wts(e["x"],e["y"]); pygame.draw.rect(self.screen,col,(sx-2,sy-2,4,4))
        for e in self.state.get("nexuses",{}).values():
            if not e.get("alive",True): continue
            col=COL_NEXUS_BLUE if e["team"]==TEAM_BLUE else COL_NEXUS_RED
            sx,sy=wts(e["x"],e["y"]); pygame.draw.circle(self.screen,col,(sx,sy),4)
        for e in self.state.get("minions",{}).values():
            if not e.get("alive",True): continue
            col=COL_MINION_BLUE if e["team"]==TEAM_BLUE else COL_MINION_RED
            sx,sy=wts(e["x"],e["y"]); pygame.draw.circle(self.screen,col,(sx,sy),1)
        for pid_str,e in self.state.get("champions",{}).items():
            if not e.get("alive",True): continue
            col=(255,255,255) if int(pid_str)==self.net.pid else ((100,200,255) if e["team"]==TEAM_BLUE else (255,100,100))
            sx,sy=wts(e["x"],e["y"]); pygame.draw.circle(self.screen,col,(sx,sy),3)
        half_w=(self.W/2)/self.cam.zoom; half_h=(self.H/2)/self.cam.zoom
        cx1,cy1=wts(self.cam.x-half_w,self.cam.y-half_h); cx2,cy2=wts(self.cam.x+half_w,self.cam.y+half_h)
        pygame.draw.rect(self.screen,(200,200,200),(cx1,cy1,cx2-cx1,cy2-cy1),1)
        self.screen.blit(self.font_sm.render("MINIMAPA",True,COL_UI_ACCENT),(mm_x+3,mm_y+2))

    def _minimap_click(self,mx,my):
        mm_x,mm_y=self.minimap_rect.x,self.minimap_rect.y
        self.cam.locked=False
        self.cam.x=((mx-mm_x)/180)*MAP_W
        self.cam.y=((my-mm_y)/180)*MAP_H

    def _draw_wave_timer(self):
        nw=self.state.get("next_wave",0); wave=self.state.get("wave",0)
        m,s=divmod(int(self.state.get("time",0)),60)
        self.screen.blit(self.font_md.render(f"{m:02d}:{s:02d}",True,COL_WHITE),(self.W//2-30,5))
        self.screen.blit(self.font_sm.render(f"Onda {wave} | próxima: {nw:.0f}s",True,(180,180,180)),(self.W//2-60,26))

    def _draw_shop(self):
        pw,ph=480,400; px,py=self.W//2-pw//2,self.H//2-ph//2
        s=pygame.Surface((pw,ph),pygame.SRCALPHA); s.fill((10,10,20,230))
        self.screen.blit(s,(px,py))
        pygame.draw.rect(self.screen,COL_UI_ACCENT,(px,py,pw,ph),2,border_radius=6)
        self.screen.blit(self.font_lg.render("LOJA",True,COL_UI_ACCENT),(px+pw//2-30,py+10))
        me=self._get_my_champ(); gold=me.get("gold",0) if me else 0
        self.screen.blit(self.font_md.render(f"Ouro: {gold}",True,(220,180,0)),(px+10,py+45))
        self.screen.blit(self.font_sm.render("[ESC] Fechar",True,(180,100,100)),(px+pw-110,py+10))
        cols=3; self._shop_item_rects={}
        for i,(key,item) in enumerate(ITEMS.items()):
            col_i=i%cols; row_i=i//cols
            ix=px+10+col_i*(pw//cols); iy=py+75+row_i*75
            r=pygame.Rect(ix,iy,pw//cols-8,68)
            can=gold>=item["cost"]
            pygame.draw.rect(self.screen,(20,50,20) if can else (50,20,20),r,border_radius=4)
            pygame.draw.rect(self.screen,COL_UI_ACCENT if can else (80,80,80),r,1,border_radius=4)
            self.screen.blit(self.font_sm.render(key.replace("_"," ").title(),True,COL_WHITE),(ix+4,iy+4))
            self.screen.blit(self.font_sm.render(f"{item['cost']}g",True,(220,180,0)),(ix+4,iy+20))
            stats=" ".join([f"+{v}{k[:2]}" for k,v in item.items() if k not in ("cost","duration")][:3])
            self.screen.blit(self.font_sm.render(stats,True,(160,200,160)),(ix+4,iy+36))
            self._shop_item_rects[key]=r

    def _shop_click(self,mx,my):
        for key,r in self._shop_item_rects.items():
            if r.collidepoint(mx,my):
                self.net.send_cmd({"type":"buy","item":key}); break

    def _draw_scoreboard(self):
        pw,ph=600,320; px,py=self.W//2-pw//2,self.H//2-ph//2
        s=pygame.Surface((pw,ph),pygame.SRCALPHA); s.fill((5,5,15,230))
        self.screen.blit(s,(px,py))
        pygame.draw.rect(self.screen,COL_UI_ACCENT,(px,py,pw,ph),2,border_radius=6)
        self.screen.blit(self.font_lg.render("PLACAR",True,COL_UI_ACCENT),(px+pw//2-40,py+10))
        headers=["Jogador","Campeão","Nv","K/D/A","Ouro","Time"]
        cols_x=[px+10,px+90,px+220,px+280,px+400,px+490]
        for i,h in enumerate(headers):
            self.screen.blit(self.font_sm.render(h,True,COL_UI_ACCENT),(cols_x[i],py+45))
        for row,(pid_str,e) in enumerate(sorted(self.state.get("champions",{}).items(),key=lambda x:x[1].get("score",{}).get("kills",0),reverse=True)):
            ry=py+65+row*28
            if ry+20>py+ph: break
            sc=e.get("score",{}); is_me=int(pid_str)==self.net.pid
            team_col=(100,160,255) if e["team"]==TEAM_BLUE else (255,100,100)
            if is_me: pygame.draw.rect(self.screen,(30,40,60),(px+5,ry-2,pw-10,24),border_radius=3)
            vals=[f"P{pid_str}"+("(eu)" if is_me else ""),e.get("name","?"),str(e.get("level",1)),
                  f"{sc.get('kills',0)}/{sc.get('deaths',0)}/{sc.get('assists',0)}",
                  str(e.get("gold",0)),"Azul" if e["team"]==TEAM_BLUE else "Verm"]
            for i,v in enumerate(vals):
                self.screen.blit(self.font_sm.render(v,True,team_col if i==5 else COL_WHITE),(cols_x[i],ry))

    def _draw_game_over(self):
        winner=self.state.get("game_over")
        ov=pygame.Surface((self.W,self.H),pygame.SRCALPHA); ov.fill((0,0,0,160))
        self.screen.blit(ov,(0,0))
        txt="VITÓRIA!" if winner==self.net.team else "DERROTA"
        col=(100,255,120) if winner==self.net.team else (255,80,80)
        big=self.font_xl.render(txt,True,col)
        self.screen.blit(big,(self.W//2-big.get_width()//2,self.H//2-40))
        sub=self.font_lg.render(f"{'Time Azul' if winner==TEAM_BLUE else 'Time Vermelho'} venceu!",True,COL_WHITE)
        self.screen.blit(sub,(self.W//2-sub.get_width()//2,self.H//2+30))


# ── Entry point ──────────────────────────────────────────────
if __name__ == "__main__":
    host     = sys.argv[1] if len(sys.argv)>1 else "localhost"
    champion = sys.argv[2] if len(sys.argv)>2 else "warrior"
    if champion not in CHAMPIONS:
        champion = "warrior"
    GameClient(host, champion).run()
