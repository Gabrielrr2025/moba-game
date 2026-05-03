#!/usr/bin/env python3
"""
MOBA - Servidor
Execute este arquivo para iniciar o servidor:
    python iniciar_servidor.py
"""
import sys, os
sys.path.insert(0, os.path.dirname(__file__))
from server.server import Server
Server().start()
