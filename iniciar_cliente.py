#!/usr/bin/env python3
"""
MOBA - Cliente
Execute este arquivo para entrar no jogo:
    python iniciar_cliente.py [IP_DO_SERVIDOR] [campeão]

Exemplos:
    python iniciar_cliente.py localhost warrior
    python iniciar_cliente.py localhost mage
    python iniciar_cliente.py 192.168.0.10 warrior

Campeões: warrior, mage
"""
import sys, os
sys.path.insert(0, os.path.dirname(__file__))
from client.client_ws import GameClient

host     = sys.argv[1] if len(sys.argv) > 1 else "localhost"
champion = sys.argv[2] if len(sys.argv) > 2 else "warrior"
GameClient(host, champion).run()
