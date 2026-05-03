# 🎮 MOBA - Seu Jogo Estilo League of Legends

Um MOBA multiplayer online feito em Python/Pygame, pronto para jogar com seus amigos!

---

## 📋 Requisitos

```bash
pip install pygame
```

Python 3.10+ recomendado.

---

## 🚀 Como Jogar

### 1. Quem vai hospedar roda o servidor

```bash
cd moba
python iniciar_servidor.py
```

O servidor fica ouvindo na porta **5555**.  
Para jogar via internet, o host precisa abrir a porta 5555 no roteador (port forwarding).

### 2. Cada jogador roda o cliente

```bash
# Jogar local (mesmo computador)
python iniciar_cliente.py localhost warrior

# Jogar na rede local
python iniciar_cliente.py 192.168.0.10 warrior

# Jogar via internet (IP externo do host)
python iniciar_cliente.py 123.45.67.89 mage
```

**Times:** Os jogadores são distribuídos automaticamente:
- Jogador 1, 3, 5... → **Time Azul** (canto inferior esquerdo)
- Jogador 2, 4, 6... → **Time Vermelho** (canto superior direito)

---

## 🧙 Campeões Disponíveis

| Campeão | Tipo | HP | Dano | Alcance | Velocidade |
|---------|------|----|------|---------|------------|
| `warrior` | Guerreiro | 600 | 60 | 130 (melee) | 340 |
| `mage` | Mago | 450 | 45 | 550 (ranged) | 310 |

### Habilidades do Guerreiro (warrior)
| Tecla | Habilidade | Descrição |
|-------|-----------|-----------|
| Q | Corte | Dano em área ao redor |
| W | Escudo | Absorve 100 de dano |
| E | Dash | Avança causando dano |
| R | Redemoinho | Grande dano em área |

### Habilidades do Mago (mage)
| Tecla | Habilidade | Descrição |
|-------|-----------|-----------|
| Q | Bola de Fogo | Projétil de longo alcance |
| W | Nova Lenta | Dano + lentidão em área |
| E | Blink | Teleporte instantâneo |
| R | Meteoro | Dano massivo em área |

---

## 🎮 Controles

| Tecla / Botão | Ação |
|--------------|------|
| **Botão Direito** | Mover para posição |
| **Botão Esquerdo** | Selecionar / Atacar inimigo |
| **Q / W / E / R** | Usar habilidades |
| **S** | Parar movimento |
| **P** | Abrir/fechar loja |
| **Tab** | Ver placar |
| **Y** | Travar/destravar câmera |
| **Scroll / +/-** | Zoom |
| **Botão do meio** | Arrastar câmera |
| **Minimapa** | Clicar para mover câmera |

---

## 🗺️ Mapa

- **3 Lanes:** Top, Mid, Bot
- **Jungle** com camps entre as lanes
- **6 Torres por time** (2 por lane + nexus towers)
- **Nexus** no canto de cada time
- **Ondas de minions** a cada 30 segundos (começa aos 90s)

---

## 🛒 Itens da Loja (tecla P)

| Item | Custo | Bônus |
|------|-------|-------|
| Long Sword | 350g | +10 Ataque |
| Boots | 300g | +45 Velocidade |
| Ruby Crystal | 400g | +150 HP |
| Sapphire Crystal | 400g | +200 Mana |
| BF Sword | 1300g | +40 Ataque |
| Chain Vest | 800g | +40 Armadura |
| Needlessly Large Rod | 1250g | +40 Poder Mágico |
| Health Potion | 50g | Restaura 150 HP |

---

## 🏗️ Estrutura do Projeto

```
moba/
├── iniciar_servidor.py   ← Roda o servidor
├── iniciar_cliente.py    ← Roda o cliente
├── shared/
│   ├── constants.py      ← Stats, cores, constantes
│   └── entities.py       ← Classes: Champion, Minion, Tower, Nexus...
├── server/
│   └── server.py         ← Lógica do jogo + rede
└── client/
    └── client.py         ← Pygame: render + input
```

---

## 🔧 Próximas Melhorias Planejadas

- [ ] Mais campeões
- [ ] Sistema de itens mais rico
- [ ] Jungle monsters (Dragon, Baron)
- [ ] Chat no jogo
- [ ] Lobby / seleção de campeões
- [ ] Efeitos sonoros
- [ ] Animações de habilidades
- [ ] Sistema de inibidores
- [ ] Mapa personalizado
- [ ] Bots de IA

---

## 🌐 Jogar via Internet

1. O **host** precisa descobrir seu **IP externo** (google "meu ip")
2. Configurar **port forwarding** da porta **5555 TCP** no roteador
3. Compartilhar o IP externo com os amigos
4. Amigos conectam: `python iniciar_cliente.py SEU_IP_EXTERNO warrior`

---

## ⚙️ Configurações

Em `shared/constants.py` você pode ajustar:
- `TICK_RATE` — velocidade do servidor (padrão: 20/s)
- `MINION_WAVE_INTERVAL` — tempo entre ondas (padrão: 30s)
- `CHAMPIONS` — stats dos campeões
- `ITEMS` — itens da loja
- `MAP_W / MAP_H` — tamanho do mapa

---

Feito com ❤️ para jogar com os amigos. Bom jogo!
