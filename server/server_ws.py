#!/usr/bin/env python3
# ============================================================
#  MOBA - Servidor WebSocket (compatível com Render)
#  Run local:  python iniciar_servidor.py
#  Render usa: python server/server_ws.py
# ============================================================
import asyncio, json, time, sys, os
import websockets
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

from shared.constants import *
from shared.entities  import (Champion, Minion, Tower, Nexus,
                               Projectile, LANE_PATHS, TOWER_POSITIONS,
                               NEXUS_POSITIONS, dist, normalize, clamp)

# reutiliza toda a lógica do GameState original
from server.server import GameState

# ── Globals ──────────────────────────────────────────────────
clients   = {}   # pid → websocket
state     = GameState()
next_pid  = 1
lock      = asyncio.Lock()

def now():
    return time.time()

# ── Game loop (roda em background) ───────────────────────────
async def game_loop():
    dt = 1.0 / TICK_RATE
    while True:
        t0 = time.time()

        async with lock:
            state.update(dt)
            snap = state.snapshot()

        payload = json.dumps({"type": "state", "data": snap})

        dead = []
        for pid, ws in list(clients.items()):
            try:
                await ws.send(payload)
            except:
                dead.append(pid)

        async with lock:
            for pid in dead:
                clients.pop(pid, None)
                if pid in state.champions:
                    state.champions[pid].alive = False

        elapsed = time.time() - t0
        await asyncio.sleep(max(0, dt - elapsed))

# ── Client handler ───────────────────────────────────────────
async def handler(ws):
    global next_pid
    pid = None
    try:
        # Receive join
        raw = await ws.recv()
        msg = json.loads(raw)

        async with lock:
            pid  = next_pid
            next_pid += 1
            champ = msg.get("champion", "warrior")
            team  = TEAM_BLUE if pid % 2 == 1 else TEAM_RED
            state.add_champion(pid, champ, team)
            clients[pid] = ws

        await ws.send(json.dumps({"type": "welcome", "pid": pid, "team": team}))
        print(f"[WS] Jogador {pid} conectou | time={'Azul' if team==TEAM_BLUE else 'Vermelho'} | {champ}")

        # Receive commands
        async for raw in ws:
            try:
                cmd = json.loads(raw)
                async with lock:
                    state.handle_command(pid, cmd)
            except:
                pass

    except websockets.exceptions.ConnectionClosed:
        pass
    except Exception as e:
        print(f"[WS] Erro: {e}")
    finally:
        if pid:
            clients.pop(pid, None)
            async with lock:
                if pid in state.champions:
                    state.champions[pid].alive = False
            print(f"[WS] Jogador {pid} desconectou")

# ── Entry point ───────────────────────────────────────────────
async def main():
    port = int(os.environ.get("PORT", SERVER_PORT))
    print(f"[WS SERVER] Ouvindo em 0.0.0.0:{port}")
    asyncio.create_task(game_loop())
    async with websockets.serve(handler, "0.0.0.0", port):
        await asyncio.Future()   # roda para sempre

if __name__ == "__main__":
    asyncio.run(main())
