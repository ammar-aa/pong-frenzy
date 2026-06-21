# -*- coding: utf-8 -*-
"""
NEON PONG  v6.0  —  1920x1080  |  Random Buffs  |  LAN Multiplayer
Install : pip install pygame
Run     : python neon_pong.py
"""

import pygame, sys, math, random, socket, threading, json, ctypes, struct

# ── DPI fix (Windows) ─────────────────────────────────────────────────────────
try:    ctypes.windll.shcore.SetProcessDpiAwareness(2)
except Exception:
    try: ctypes.windll.user32.SetProcessDPIAware()
    except Exception: pass

# ── Resolution ────────────────────────────────────────────────────────────────
WIDTH, HEIGHT   = 1920, 1080
FPS             = 60

# ── Base object sizes ─────────────────────────────────────────────────────────
PAD_W           = 14
PAD_H           = 120          # base height — modified per-paddle by buffs
PAD_RADIUS      = 7
BALL_R          = 11
PAD_SPEED       = 9
BALL_INIT_SPEED = 7.0
WIN_SCORE       = 7
LAN_PORT        = 5555
LAN_BUFSIZE     = 256

# ── Palette ───────────────────────────────────────────────────────────────────
DARK_BG     = (  6,   6,  16)
NEON_CYAN   = (  0, 235, 255)
NEON_PINK   = (255,  20, 175)
NEON_GREEN  = ( 50, 255,  80)
NEON_ORANGE = (255, 145,   0)
NEON_BLUE   = ( 40, 160, 255)
NEON_YELLOW = (255, 230,   0)
NEON_WHITE  = (215, 215, 255)
DIM         = ( 65,  65,  90)
NEON_RED    = (255,  50,  50)
NEON_PURPLE = (180,   0, 255)

COLOR_MAP = {
    "Cyan":NEON_CYAN,"Pink":NEON_PINK,"Green":NEON_GREEN,
    "Orange":NEON_ORANGE,"Blue":NEON_BLUE,"Yellow":NEON_YELLOW,
}
CNAMES = list(COLOR_MAP.keys())

# ─────────────────────────────────────────────────────────────────────────────
#  DRAW HELPERS
# ─────────────────────────────────────────────────────────────────────────────
def draw_text(dest, text, font, color, cx, cy):
    dim  = tuple(min(255, int(c*0.65)) for c in color)
    glow = font.render(text, True, dim); glow.set_alpha(72)
    for dx,dy in ((-1,0),(1,0),(0,-1),(0,1),(-1,-1),(-1,1),(1,-1),(1,1)):
        dest.blit(glow, glow.get_rect(center=(cx+dx, cy+dy)))
    core = font.render(text, True, color)
    dest.blit(core, core.get_rect(center=(cx, cy)))

def _shape_glow_rect(dest, color, x, y, w, h, radius):
    dim = tuple(min(255, int(c*0.65)) for c in color)
    g   = pygame.Surface((w+8, h+8), pygame.SRCALPHA)
    for r,a in ((2,40),(1,75)):
        for dx,dy in ((-r,0),(r,0),(0,-r),(0,r),(-r,-r),(-r,r),(r,-r),(r,r)):
            pygame.draw.rect(g, dim+(a,), (4+dx,4+dy,w,h), border_radius=radius)
    dest.blit(g, (x-4,y-4), special_flags=pygame.BLEND_RGBA_ADD)
    pygame.draw.rect(dest, color, (x,y,w,h), border_radius=radius)

def _shape_glow_circle(dest, color, cx, cy, r):
    dim  = tuple(min(255, int(c*0.65)) for c in color)
    size = (r+4)*2; g = pygame.Surface((size,size), pygame.SRCALPHA); c2=size//2
    for off,a in ((2,40),(1,75)):
        for dx,dy in ((-off,0),(off,0),(0,-off),(0,off),(-off,-off),(-off,off),(off,-off),(off,off)):
            pygame.draw.circle(g, dim+(a,), (c2+dx,c2+dy), r)
    dest.blit(g, (cx-c2,cy-c2), special_flags=pygame.BLEND_RGBA_ADD)
    pygame.draw.circle(dest, color, (cx,cy), r)

def get_local_ip():
    try:
        s=socket.socket(socket.AF_INET,socket.SOCK_DGRAM); s.connect(("8.8.8.8",80))
        ip=s.getsockname()[0]; s.close(); return ip
    except Exception: return "127.0.0.1"

# ─────────────────────────────────────────────────────────────────────────────
#  SOUND SYNTHESIS  — numpy-powered, no audio files required
# ─────────────────────────────────────────────────────────────────────────────
import numpy as np
_SR = 44100   # full CD-quality sample rate

# ── Waveform primitives ───────────────────────────────────────────────────────
def _t(n):       return np.arange(n, dtype=np.float32) / _SR
def _sine(f, n): return np.sin(2*np.pi*f*_t(n))
def _sqr(f, n):  return np.sign(np.sin(2*np.pi*f*_t(n))).astype(np.float32)
def _noise(n):   return np.random.uniform(-1.0, 1.0, n).astype(np.float32)

def _sweep(f0, f1, n):
    """Sine with linearly interpolated frequency (proper phase accumulation)."""
    freqs = np.linspace(f0, f1, n, dtype=np.float32)
    return np.sin(np.cumsum(2*np.pi*freqs/_SR)).astype(np.float32)

def _env(n, atk=0.006, rel=0.08, sus=1.0):
    """Attack-sustain-release envelope."""
    e = np.full(n, sus, dtype=np.float32)
    a = max(1, int(_SR*atk))
    e[:a]  = np.linspace(0, 1, a)
    r = max(1, int(_SR*rel))
    rs = max(a, n-r)
    e[rs:] = np.linspace(sus, 0, n-rs)
    return e

def _exp_decay(n, rate=30.0, atk=0.003):
    """Exponential decay with short attack."""
    e = np.exp(-_t(n)*rate).astype(np.float32)
    a = max(1, int(_SR*atk)); e[:a] = np.linspace(0, 1, a)
    return e

def _to_sound(samples, vol=0.5):
    s = np.clip(samples*vol, -1.0, 1.0)
    return pygame.mixer.Sound(buffer=(s*32767).astype(np.int16).tobytes())

# ── Individual sounds ─────────────────────────────────────────────────────────
def _make_pad_hit():
    """Punchy thwack — descending sine punch + square body + noise transient."""
    n = int(_SR*0.09)
    punch = _sweep(200, 75, n)                     # descending pitch = impact
    body  = _sqr(220, n) * 0.28
    trans = _noise(n) * np.exp(-_t(n)*80)          # ultra-short noise crack
    e     = _exp_decay(n, rate=28, atk=0.002)
    return _to_sound((punch*0.58 + body + trans*0.22)*e, vol=0.60)

def _make_wall_hit():
    """Light high tick — softer than pad hit."""
    n = int(_SR*0.055)
    tone = _sine(440, n)*0.75 + _sine(880, n)*0.25
    return _to_sound(tone * _exp_decay(n, rate=55, atk=0.001), vol=0.34)

def _make_score():
    """Descending sweep with octave harmonic — point scored."""
    n = int(_SR*0.46)
    s = _sweep(600, 110, n)*0.75 + _sweep(1200, 220, n)*0.25
    e = _env(n, atk=0.004, rel=0.20)
    return _to_sound(s*e, vol=0.50)

def _make_buff():
    """Rising multi-harmonic power-up chime with AM shimmer."""
    n = int(_SR*0.44)
    t = _t(n)
    fund  = _sweep(150, 900, n)
    h2    = _sweep(300, 1800, n) * 0.40
    h3    = _sweep(450, 2700, n) * 0.15
    shimmer = (1.0 + 0.18*np.sin(2*np.pi*9*t)).astype(np.float32)
    e     = _env(n, atk=0.008, rel=0.14)
    return _to_sound((fund+h2+h3)*shimmer*e, vol=0.46)

def _make_expire():
    """Fizzle-down — buff wears off."""
    n = int(_SR*0.28)
    s = _sweep(520, 160, n)*0.80 + _noise(n)*0.12
    e = _exp_decay(n, rate=9, atk=0.004)
    return _to_sound(s*e, vol=0.38)

def _make_countdown():
    """Clean double-harmonic beep — countdown tick."""
    n = int(_SR*0.13)
    s = _sine(880, n)*0.78 + _sine(1760, n)*0.22
    return _to_sound(s * _exp_decay(n, rate=22, atk=0.003), vol=0.38)

def _make_win():
    """Ascending 5-note arpeggio with harmonics — game won."""
    notes = [330, 415, 494, 622, 880]
    step  = int(_SR*0.105)
    out   = np.zeros(step*len(notes), dtype=np.float32)
    for i, f in enumerate(notes):
        tone = _sine(f, step)*0.70 + _sine(f*2, step)*0.30
        e    = _exp_decay(step, rate=14, atk=0.003)
        out[i*step:(i+1)*step] = tone*e
    return _to_sound(out, vol=0.50)

# ── Manager ───────────────────────────────────────────────────────────────────
class SoundManager:
    def __init__(self):
        self.on = True
        try:
            pygame.mixer.pre_init(_SR, -16, 1, 1024)
            pygame.mixer.init()
            self.sounds = {
                'pad':       _make_pad_hit(),
                'wall':      _make_wall_hit(),
                'score':     _make_score(),
                'buff':      _make_buff(),
                'expire':    _make_expire(),
                'countdown': _make_countdown(),
                'win':       _make_win(),
            }
        except Exception:
            self.on = False; self.sounds = {}

    def play(self, name):
        if self.on and name in self.sounds:
            self.sounds[name].play()

# ─────────────────────────────────────────────────────────────────────────────
#  ANNOUNCE  — floating buff label with glow + fade
# ─────────────────────────────────────────────────────────────────────────────
class Announce:
    def __init__(self, text, color, cx, cy):
        self.text=text; self.color=color
        self.cx=float(cx); self.cy=float(cy)
        self.life=200; self.max_life=200

    def update(self): self.cy -= 0.5; self.life -= 1

    @property
    def alive(self): return self.life > 0

    def draw(self, dest, font):
        ratio = self.life / self.max_life
        # pulse-in during first 0.25, then fade out last 0.35
        if ratio > 0.75:
            scale = 1.0 + 0.35*(1-(ratio-0.75)/0.25)  # grow in
        elif ratio < 0.35:
            alpha = int(255 * (ratio/0.35))             # fade out
            scale = 1.0
        else:
            alpha = 255; scale = 1.0
        if ratio >= 0.35: alpha = 255

        dim = tuple(min(255, int(c*0.55)) for c in self.color)
        base = font.render(self.text, True, self.color)
        if abs(scale-1.0) > 0.01:
            w,h = base.get_size()
            base = pygame.transform.smoothscale(base, (int(w*scale), int(h*scale)))
        glow = font.render(self.text, True, dim)
        if abs(scale-1.0) > 0.01:
            w,h = glow.get_size()
            glow = pygame.transform.smoothscale(glow, (int(w*scale), int(h*scale)))
        glow.set_alpha(min(255, alpha//2))
        for dx,dy in ((-2,0),(2,0),(0,-2),(0,2)):
            dest.blit(glow, glow.get_rect(center=(self.cx+dx, self.cy+dy)))
        base.set_alpha(alpha)
        dest.blit(base, base.get_rect(center=(self.cx, self.cy)))

# ─────────────────────────────────────────────────────────────────────────────
#  BUFF MANAGER
# ─────────────────────────────────────────────────────────────────────────────
#  Each entry: (id, display label, color, duration_frames)
BUFF_ROSTER = [
    ("speed_surge",  "SPEED SURGE!",   NEON_ORANGE, 300),
    ("slow_motion",  "SLOW MOTION!",   NEON_BLUE,   360),
    ("mega_pad_p1",  "P1  MEGA PAD!",  NEON_GREEN,  480),
    ("mega_pad_p2",  "P2  MEGA PAD!",  NEON_GREEN,  480),
    ("tiny_pad_p1",  "P1  TINY PAD!",  NEON_RED,    360),
    ("tiny_pad_p2",  "P2  TINY PAD!",  NEON_RED,    360),
    ("freeze_p1",    "P1  FROZEN!",    NEON_CYAN,   150),
    ("freeze_p2",    "P2  FROZEN!",    NEON_CYAN,   150),
    ("curve_ball",   "CURVE BALL!",    NEON_PURPLE, 300),
    ("ghost_ball",   "GHOST BALL!",    NEON_PINK,   240),
]

class BuffManager:
    SPAWN_MIN = 9 * FPS
    SPAWN_MAX = 18 * FPS

    def __init__(self, game):
        self.game       = game
        self.active     = None      # current buff id
        self.remaining  = 0
        self.cooldown   = random.randint(self.SPAWN_MIN, self.SPAWN_MAX)

    def reset(self):
        if self.active: self._deactivate(force=True)
        self.active    = None
        self.remaining = 0
        self.cooldown  = random.randint(self.SPAWN_MIN, self.SPAWN_MAX)

    def update(self):
        g = self.game
        if self.active:
            self.remaining -= 1
            # freeze sparkle particles
            if "freeze" in self.active:
                pad = g.p1 if "p1" in self.active else g.p2
                if random.random() < 0.25:
                    g._burst(pad.x + random.randint(0,PAD_W),
                             pad.y + random.randint(0,int(pad.h)),
                             NEON_CYAN, 1)
            if self.remaining <= 0:
                self._deactivate()
        else:
            self.cooldown -= 1
            if self.cooldown <= 0:
                self._activate()
                self.cooldown = random.randint(self.SPAWN_MIN, self.SPAWN_MAX)

    def _pick_buff(self):
        """Avoid re-applying same buff twice in a row."""
        choices = [b for b in BUFF_ROSTER if b[0] != self.active]
        return random.choice(choices)

    def _activate(self):
        btype, label, color, dur = self._pick_buff()
        self.active    = btype
        self.remaining = dur
        g = self.game

        if btype == "speed_surge":
            factor = 1.55
            g.ball.vx *= factor; g.ball.vy *= factor
            g.ball.speed = min(g.ball.speed*factor, 26.0)
            g.ball.buff_color = NEON_ORANGE; g.ball.trail_len = 28
        elif btype == "slow_motion":
            factor = 0.42
            g.ball.vx *= factor; g.ball.vy *= factor
            g.ball.speed = max(g.ball.speed*factor, 2.5)
            g.ball.buff_color = NEON_BLUE; g.ball.trail_len = 8
        elif btype == "mega_pad_p1":
            g.p1.target_h = PAD_H * 1.85; g.p1.buff_glow = NEON_GREEN
        elif btype == "mega_pad_p2":
            g.p2.target_h = PAD_H * 1.85; g.p2.buff_glow = NEON_GREEN
        elif btype == "tiny_pad_p1":
            g.p1.target_h = PAD_H * 0.42; g.p1.buff_glow = NEON_RED
        elif btype == "tiny_pad_p2":
            g.p2.target_h = PAD_H * 0.42; g.p2.buff_glow = NEON_RED
        elif btype == "freeze_p1":
            g.p1.frozen = True; g.p1.buff_glow = NEON_CYAN
        elif btype == "freeze_p2":
            g.p2.frozen = True; g.p2.buff_glow = NEON_CYAN
        elif btype == "curve_ball":
            # Random frequency → each activation curves differently
            g.ball.curve      = 0.13          # mild amplitude (not 0.20)
            g.ball.curve_freq = random.uniform(0.030, 0.065)
            g.ball.curve_t    = 0
            g.ball.buff_color = NEON_PURPLE
        elif btype == "ghost_ball":
            g.ball.ghost = True; g.ball.buff_color = NEON_PINK

        # Announce + flash + burst
        g.announces.append(Announce(label, color, WIDTH//2, HEIGHT//2 - 140))
        g.flash_t = 14; g.flash_c = color
        g._burst(WIDTH//2, HEIGHT//2, color, 55)
        g.sfx.play('buff')

    def _deactivate(self, force=False):
        g = self.game; btype = self.active
        if btype in ("speed_surge","slow_motion"):
            # Smooth speed back toward a reasonable pace
            target = min(g.ball.speed, BALL_INIT_SPEED * 1.4)
            mag = math.hypot(g.ball.vx, g.ball.vy)
            if mag > 0:
                g.ball.vx = g.ball.vx/mag*target
                g.ball.vy = g.ball.vy/mag*target
            g.ball.speed = target
            g.ball.buff_color = None; g.ball.trail_len = Ball.TRAIL
        elif btype == "mega_pad_p1":
            g.p1.target_h = float(PAD_H); g.p1.buff_glow = None
        elif btype == "mega_pad_p2":
            g.p2.target_h = float(PAD_H); g.p2.buff_glow = None
        elif btype == "tiny_pad_p1":
            g.p1.target_h = float(PAD_H); g.p1.buff_glow = None
        elif btype == "tiny_pad_p2":
            g.p2.target_h = float(PAD_H); g.p2.buff_glow = None
        elif btype == "freeze_p1":
            g.p1.frozen = False; g.p1.buff_glow = None
        elif btype == "freeze_p2":
            g.p2.frozen = False; g.p2.buff_glow = None
        elif btype == "curve_ball":
            g.ball.curve = 0.0; g.ball.curve_t = 0; g.ball.buff_color = None
        elif btype == "ghost_ball":
            g.ball.ghost = False; g.ball.buff_color = None
        self.active = None
        g.sfx.play('expire')

# ─────────────────────────────────────────────────────────────────────────────
#  NETWORK MANAGER
# ─────────────────────────────────────────────────────────────────────────────
class NetManager:
    def __init__(self):
        self.role=None; self.sock=None; self.peer_addr=None
        self.connected=False; self._running=False
        self._lock=threading.Lock()
        self._in_state={}; self._in_input={}; self.error=None

    def start_host(self):
        self.role="host"
        try:
            self.sock=socket.socket(socket.AF_INET,socket.SOCK_DGRAM)
            self.sock.setsockopt(socket.SOL_SOCKET,socket.SO_REUSEADDR,1)
            self.sock.bind(("0.0.0.0",LAN_PORT)); self.sock.settimeout(0.3)
        except Exception as e: self.error=str(e); return
        self._running=True
        threading.Thread(target=self._host_recv,daemon=True).start()

    def start_client(self,host_ip):
        self.role="client"; self.peer_addr=(host_ip.strip(),LAN_PORT)
        try:
            self.sock=socket.socket(socket.AF_INET,socket.SOCK_DGRAM)
            self.sock.settimeout(0.3)
        except Exception as e: self.error=str(e); return
        self._running=True
        threading.Thread(target=self._client_recv,daemon=True).start()
        self._send({"hello":1})

    def _host_recv(self):
        while self._running:
            try:
                data,addr=self.sock.recvfrom(LAN_BUFSIZE); pkt=json.loads(data.decode())
                with self._lock:
                    if not self.connected: self.peer_addr=addr; self.connected=True
                    self._in_input=pkt
            except (socket.timeout,Exception): pass

    def _client_recv(self):
        while self._running:
            try:
                data,_=self.sock.recvfrom(LAN_BUFSIZE); pkt=json.loads(data.decode())
                with self._lock: self.connected=True; self._in_state=pkt
            except (socket.timeout,Exception): pass

    def send_state(self,s): self._send(s)
    def send_input(self,i): self._send(i)
    def get_input(self):
        with self._lock: return dict(self._in_input)
    def get_state(self):
        with self._lock: return dict(self._in_state)

    def stop(self):
        self._running=False
        try:
            if self.sock: self.sock.close()
        except Exception: pass
        self.sock=None; self.connected=False; self.peer_addr=None
        self._in_state={}; self._in_input={}; self.error=None

    def _send(self,data):
        if self.sock and self.peer_addr:
            try: self.sock.sendto(json.dumps(data).encode(),self.peer_addr)
            except Exception: pass

# ─────────────────────────────────────────────────────────────────────────────
#  PARTICLE
# ─────────────────────────────────────────────────────────────────────────────
class Particle:
    def __init__(self,x,y,color):
        self.x,self.y=float(x),float(y); self.color=color
        a=random.uniform(0,2*math.pi); sp=random.uniform(3,10)
        self.vx=math.cos(a)*sp; self.vy=math.sin(a)*sp
        self.life=self.max_life=random.randint(20,50); self.r=random.randint(3,7)

    def update(self):
        self.x+=self.vx; self.y+=self.vy; self.vy+=0.22; self.vx*=0.97; self.life-=1

    def draw(self,dest):
        ratio=self.life/self.max_life; r=max(1,int(self.r*ratio))
        alpha=int(255*ratio); size=(r+5)*2
        s=pygame.Surface((size,size),pygame.SRCALPHA)
        pygame.draw.circle(s,self.color+(alpha,),(size//2,size//2),r)
        dest.blit(s,(int(self.x)-size//2,int(self.y)-size//2),
                  special_flags=pygame.BLEND_RGBA_ADD)

# ─────────────────────────────────────────────────────────────────────────────
#  PADDLE  — instance-level height for buff resizing
# ─────────────────────────────────────────────────────────────────────────────
class Paddle:
    def __init__(self,x,color):
        self.x=x; self.color=color; self.score=0; self.vy=0.0
        self.h=float(PAD_H); self.target_h=float(PAD_H)
        self.y=float(HEIGHT//2-PAD_H//2)
        self.frozen=False; self.buff_glow=None; self._gt=0

    def set_color(self,c): self.color=c

    @property
    def rect(self): return pygame.Rect(self.x,int(self.y),PAD_W,int(self.h))

    def move_up(self):
        if not self.frozen: self.vy=-PAD_SPEED
    def move_down(self):
        if not self.frozen: self.vy= PAD_SPEED
    def stop(self):
        if not self.frozen: self.vy=0.0

    def update(self):
        # Smooth height morph (buff animation)
        diff=self.target_h-self.h
        self.h = self.h+diff*0.12 if abs(diff)>0.5 else self.target_h
        if not self.frozen:
            self.y=max(0.0,min(float(HEIGHT-self.h),self.y+self.vy))
        self.y=max(0.0,min(float(HEIGHT-self.h),self.y))
        self._gt+=1

    def draw(self,dest):
        col=self.color
        if self.buff_glow:
            p=0.55+0.45*math.sin(self._gt*0.20)
            col=tuple(min(255,int(self.color[i]*(1-p)+self.buff_glow[i]*p))
                      for i in range(3))
        _shape_glow_rect(dest,col,self.x,int(self.y),PAD_W,int(self.h),PAD_RADIUS)

# ─────────────────────────────────────────────────────────────────────────────
#  BALL  — buff state: buff_color, trail_len, curve, ghost
# ─────────────────────────────────────────────────────────────────────────────
class Ball:
    TRAIL=18
    def __init__(self,color):
        self.color=color; self.reset()

    def set_color(self,c): self.color=c

    def reset(self):
        self.x,self.y=float(WIDTH//2),float(HEIGHT//2)
        ang=random.uniform(-0.55,0.55); d=random.choice([-1,1])
        self.speed=BALL_INIT_SPEED
        self.vx=d*self.speed*math.cos(ang); self.vy=self.speed*math.sin(ang)
        self.trail=[]; self.trail_len=self.TRAIL
        self.buff_color=None; self.curve=0.0; self.ghost=False
        self.curve_t=0; self.curve_freq=0.05
        self.momentum_t=0; self.wall_hit=False

    @property
    def rect(self): return pygame.Rect(int(self.x)-BALL_R,int(self.y)-BALL_R,BALL_R*2,BALL_R*2)

    def update(self):
        self.trail.append((int(self.x),int(self.y)))
        while len(self.trail)>self.trail_len: self.trail.pop(0)

        # ── Momentum: nudge speed up every 2 s of continuous play ────────────
        self.momentum_t += 1
        if self.momentum_t % 120 == 0:
            cap = 20.0
            mag = math.hypot(self.vx, self.vy)
            if mag < cap:
                f = 1.033          # +3.3 % per tick
                self.vx *= f; self.vy *= f
                self.speed = min(self.speed * f, cap)

        self.x+=self.vx; self.y+=self.vy

        # ── Curve buff: sine-wave that changes direction multiple times ───────
        if self.curve:
            self.curve_t += 1
            # Amplitude stays mild (0.13) so the game stays winnable
            self.vy += self.curve * math.sin(self.curve_t * self.curve_freq)
            # Soft-cap: vy can be at most 75 % of total speed to avoid wallhugging
            limit = self.speed * 0.75
            self.vy = max(-limit, min(limit, self.vy))

        # Walls
        self.wall_hit = False
        if self.y-BALL_R<=0:
            self.y=float(BALL_R);        self.vy= abs(self.vy); self.wall_hit=True
        if self.y+BALL_R>=HEIGHT:
            self.y=float(HEIGHT-BALL_R); self.vy=-abs(self.vy); self.wall_hit=True

    def bounce_pad(self,pad):
        rel=max(-1.0,min(1.0,(self.y-(pad.y+pad.h/2))/(pad.h/2)))
        self.speed=min(self.speed*1.05,22.0); ang=rel*1.1
        d=1 if self.vx<0 else -1
        self.vx=d*self.speed*math.cos(ang); self.vy=self.speed*math.sin(ang)

    def draw(self,dest):
        draw_col=self.buff_color if self.buff_color else self.color
        n=len(self.trail)
        for i,(tx,ty) in enumerate(self.trail):
            ratio=(i+1)/n; r=max(1,int(BALL_R*0.65*ratio))
            alpha=int(160*ratio**2); size=(r+4)*2
            s=pygame.Surface((size,size),pygame.SRCALPHA)
            pygame.draw.circle(s,draw_col+(alpha,),(size//2,size//2),r)
            dest.blit(s,(tx-size//2,ty-size//2),special_flags=pygame.BLEND_RGBA_ADD)
        # Ghost: semi-transparent with flickering
        if self.ghost:
            _shape_glow_circle(dest,draw_col,int(self.x),int(self.y),BALL_R)
            s2=pygame.Surface((BALL_R*4,BALL_R*4),pygame.SRCALPHA)
            pygame.draw.circle(s2,draw_col+(60,),(BALL_R*2,BALL_R*2),BALL_R*2)
            dest.blit(s2,(int(self.x)-BALL_R*2,int(self.y)-BALL_R*2),
                      special_flags=pygame.BLEND_RGBA_ADD)
        else:
            _shape_glow_circle(dest,draw_col,int(self.x),int(self.y),BALL_R)

# ─────────────────────────────────────────────────────────────────────────────
#  CPU
# ─────────────────────────────────────────────────────────────────────────────
class CPU:
    def __init__(self,pad,diff=0.80):
        self.pad=pad; self.diff=diff

    def update(self,ball):
        ctr=self.pad.y+self.pad.h/2; err=random.uniform(-28*(1-self.diff),28*(1-self.diff))
        if   ctr<ball.y-8+err: self.pad.move_down()
        elif ctr>ball.y+8+err: self.pad.move_up()
        else:                   self.pad.stop()

# ─────────────────────────────────────────────────────────────────────────────
#  COLOR PICKER
# ─────────────────────────────────────────────────────────────────────────────
SW,GAP=52,14

class ColorPicker:
    def __init__(self,cx,cy,label,idx):
        self.cx,self.cy,self.label,self.idx=cx,cy,label,idx
        total=len(CNAMES)*(SW+GAP)-GAP; sx=cx-total//2
        self.rects=[pygame.Rect(sx+i*(SW+GAP),cy-SW//2,SW,SW) for i in range(len(CNAMES))]

    @property
    def color(self): return COLOR_MAP[CNAMES[self.idx]]

    def hit(self,pos):
        for i,r in enumerate(self.rects):
            if r.collidepoint(pos): self.idx=i; return True
        return False

    def draw(self,dest,font):
        lbl=font.render(self.label,True,NEON_WHITE)
        dest.blit(lbl,lbl.get_rect(center=(self.cx,self.cy-SW-14)))
        for i,(r,name) in enumerate(zip(self.rects,CNAMES)):
            pygame.draw.rect(dest,COLOR_MAP[name],r,border_radius=8)
            if i==self.idx:
                pygame.draw.rect(dest,NEON_WHITE,r.inflate(8,8),3,border_radius=11)

# ─────────────────────────────────────────────────────────────────────────────
#  IP INPUT
# ─────────────────────────────────────────────────────────────────────────────
class IPInput:
    ALLOWED=set("0123456789.")
    def __init__(self,cx,cy,w=460,h=72):
        self.rect=pygame.Rect(cx-w//2,cy-h//2,w,h); self.text=""; self.cursor_t=0

    def handle_key(self,ev):
        if ev.key==pygame.K_BACKSPACE: self.text=self.text[:-1]
        elif ev.unicode in self.ALLOWED and len(self.text)<15: self.text+=ev.unicode

    def draw(self,dest,font):
        pygame.draw.rect(dest,(20,20,40),self.rect,border_radius=10)
        pygame.draw.rect(dest,NEON_CYAN,self.rect,2,border_radius=10)
        self.cursor_t+=1
        txt=font.render(self.text+("|" if (self.cursor_t//18)%2==0 else " "),True,NEON_WHITE)
        dest.blit(txt,txt.get_rect(center=self.rect.center))

# ─────────────────────────────────────────────────────────────────────────────
#  MAIN GAME
# ─────────────────────────────────────────────────────────────────────────────
class NeonPong:

    def __init__(self):
        pygame.init()
        self.screen=pygame.display.set_mode((WIDTH,HEIGHT))
        pygame.display.set_caption("NEON PONG")
        self.clock=pygame.time.Clock()

        self.fnt_huge=pygame.font.SysFont("Consolas",130,bold=True)
        self.fnt_big =pygame.font.SysFont("Consolas", 64,bold=True)
        self.fnt_med =pygame.font.SysFont("Consolas", 44,bold=True)
        self.fnt_sm  =pygame.font.SysFont("Consolas", 32)
        self.fnt_xs  =pygame.font.SysFont("Consolas", 24)

        self.sfx = SoundManager()
        self.p1_ci=0; self.p2_ci=1; self.ball_ci=2
        self.mode="1p"
        self.net=None; self.lan_ip_input=None; self.lan_status=""
        self.state="menu"; self.particles=[]; self.menu_btns={}
        self.announces=[]
        self._build_game()

    # ── build ─────────────────────────────────────────────────────────────────
    def _build_game(self):
        p1c=COLOR_MAP[CNAMES[self.p1_ci]]; p2c=COLOR_MAP[CNAMES[self.p2_ci]]
        bc =COLOR_MAP[CNAMES[self.ball_ci]]
        self.p1=Paddle(55,p1c); self.p2=Paddle(WIDTH-55-PAD_W,p2c)
        self.ball=Ball(bc); self.cpu=CPU(self.p2)
        self.particles.clear(); self.announces.clear()
        self.flash_t=0; self.flash_c=NEON_WHITE; self.cd=0
        self.buff_mgr=BuffManager(self)

    # ── background ────────────────────────────────────────────────────────────
    def _bg(self):
        self.screen.fill(DARK_BG)
        for y in range(0,HEIGHT,40):
            pygame.draw.rect(self.screen,(26,26,46),(WIDTH//2-3,y,6,20),border_radius=3)

    # ═══════════════════════════════════════════════════════════════════════════
    #  MENU
    # ═══════════════════════════════════════════════════════════════════════════
    def _menu_draw(self):
        self._bg()
        t=pygame.time.get_ticks()/1000; pv=0.75+0.25*abs(math.sin(t*1.4))
        pc=lambda c: tuple(min(255,int(v*pv)) for v in c)
        draw_text(self.screen,"NEON",self.fnt_huge,pc(NEON_CYAN),WIDTH//2-204,196)
        draw_text(self.screen,"PONG",self.fnt_huge,pc(NEON_PINK),WIDTH//2+204,196)
        entries=[
            ("1 PLAYER  vs  CPU",NEON_GREEN, "1p",  420),
            ("2 PLAYERS",        NEON_ORANGE,"2p",  534),
            ("LAN MULTIPLAYER",  NEON_CYAN,  "lan", 648),
            ("CUSTOMIZE",        NEON_BLUE,  "cust",762),
            ("QUIT",             DIM,        "quit",880),
        ]
        self.menu_btns={}; mx,my=pygame.mouse.get_pos()
        for label,col,key,cy in entries:
            surf=self.fnt_big.render(label,True,col)
            r=surf.get_rect(center=(WIDTH//2,cy)); hr=r.inflate(48,20)
            if hr.collidepoint(mx,my):
                ov=pygame.Surface((hr.width,hr.height),pygame.SRCALPHA)
                ov.fill(col+(28,)); self.screen.blit(ov,hr.topleft)
                pygame.draw.rect(self.screen,col+(80,),hr,2,border_radius=8)
            self.screen.blit(surf,r); self.menu_btns[key]=hr
        hint=self.fnt_xs.render("W/S  |  Arrow Keys  |  SPACE=pause  |  ESC=menu",True,DIM)
        self.screen.blit(hint,hint.get_rect(center=(WIDTH//2,HEIGHT-32)))

    def _menu_click(self,pos):
        for key,r in self.menu_btns.items():
            if r.collidepoint(pos):
                if key=="quit":  pygame.quit(); sys.exit()
                if key=="cust":  self._cust_init(); self.state="customize"
                if key=="lan":   self.state="lan_menu"
                if key in("1p","2p"):
                    self.mode=key; self._build_game(); self.cd=80; self.state="playing"

    # ═══════════════════════════════════════════════════════════════════════════
    #  LAN
    # ═══════════════════════════════════════════════════════════════════════════
    def _lan_menu_draw(self):
        self._bg()
        draw_text(self.screen,"LAN MULTIPLAYER",self.fnt_big,NEON_CYAN,WIDTH//2,182)
        entries=[("HOST GAME",NEON_GREEN,"host",430),
                 ("JOIN GAME",NEON_ORANGE,"join",564),
                 ("< BACK",DIM,"back",714)]
        self.menu_btns={}; mx,my=pygame.mouse.get_pos()
        for label,col,key,cy in entries:
            surf=self.fnt_big.render(label,True,col)
            r=surf.get_rect(center=(WIDTH//2,cy)); hr=r.inflate(48,20)
            if hr.collidepoint(mx,my):
                ov=pygame.Surface((hr.width,hr.height),pygame.SRCALPHA)
                ov.fill(col+(28,)); self.screen.blit(ov,hr.topleft)
                pygame.draw.rect(self.screen,col+(80,),hr,2,border_radius=8)
            self.screen.blit(surf,r); self.menu_btns[key]=hr
        note=self.fnt_xs.render("Both players must be on the same network",True,DIM)
        self.screen.blit(note,note.get_rect(center=(WIDTH//2,HEIGHT-48)))

    def _lan_menu_click(self,pos):
        for key,r in self.menu_btns.items():
            if r.collidepoint(pos):
                if key=="back": self.state="menu"
                if key=="host": self._lan_start_host()
                if key=="join": self._lan_start_join_input()

    def _lan_start_host(self):
        if self.net: self.net.stop()
        self.net=NetManager(); self.net.start_host()
        self.lan_status="" if not self.net.error else "Error: "+self.net.error
        self.mode="lan_host"; self._build_game(); self.state="lan_wait"

    def _lan_start_join_input(self):
        self.lan_ip_input=IPInput(WIDTH//2,HEIGHT//2); self.state="lan_join_input"

    def _lan_do_join(self,ip):
        if self.net: self.net.stop()
        self.net=NetManager(); self.net.start_client(ip)
        self.lan_status="" if not self.net.error else "Error: "+self.net.error
        self.mode="lan_client"; self._build_game(); self.state="lan_wait"

    def _lan_join_input_draw(self):
        self._bg()
        draw_text(self.screen,"ENTER HOST IP",self.fnt_big,NEON_CYAN,WIDTH//2,332)
        self.lan_ip_input.draw(self.screen,self.fnt_med)
        draw_text(self.screen,"ENTER  to connect   |   ESC  to go back",
                  self.fnt_xs,DIM,WIDTH//2,664)

    def _lan_wait_draw(self):
        self._bg(); t=pygame.time.get_ticks()/1000; dot="."*(int(t*2)%4)
        if self.mode=="lan_host":
            draw_text(self.screen,"WAITING FOR PLAYER 2"+dot,self.fnt_med,NEON_CYAN,WIDTH//2,348)
            my_ip=get_local_ip()
            draw_text(self.screen,"Your IP:",self.fnt_sm,DIM,WIDTH//2,473)
            draw_text(self.screen,my_ip,self.fnt_big,NEON_GREEN,WIDTH//2,539)
            draw_text(self.screen,"Give this IP to your opponent",self.fnt_xs,DIM,WIDTH//2,614)
        else:
            draw_text(self.screen,"CONNECTING"+dot,self.fnt_med,NEON_ORANGE,WIDTH//2,464)
        if self.lan_status:
            draw_text(self.screen,self.lan_status,self.fnt_sm,NEON_RED,WIDTH//2,730)
        draw_text(self.screen,"ESC  to cancel",self.fnt_xs,DIM,WIDTH//2,HEIGHT-48)
        if self.net and self.net.connected:
            self.cd=80; self.state="playing"

    # ═══════════════════════════════════════════════════════════════════════════
    #  CUSTOMIZE
    # ═══════════════════════════════════════════════════════════════════════════
    def _cust_init(self):
        self.cp1=ColorPicker(WIDTH//4,  590,"PLAYER 1 PAD",self.p1_ci)
        self.cp2=ColorPicker(WIDTH*3//4,590,"PLAYER 2 PAD",self.p2_ci)
        self.cpb=ColorPicker(WIDTH//2,  814,"BALL",         self.ball_ci)
        self.back_r=None

    def _cust_draw(self):
        self._bg()
        draw_text(self.screen,"CUSTOMIZE",self.fnt_big,NEON_CYAN,WIDTH//2,108)
        self.cp1.draw(self.screen,self.fnt_sm)
        self.cp2.draw(self.screen,self.fnt_sm)
        self.cpb.draw(self.screen,self.fnt_sm)
        pw,ph=PAD_W+10,PAD_H
        _shape_glow_rect(self.screen,self.cp1.color,WIDTH//4-pw//2, 324-ph//2,pw,ph,PAD_RADIUS)
        _shape_glow_rect(self.screen,self.cp2.color,WIDTH*3//4-pw//2,324-ph//2,pw,ph,PAD_RADIUS)
        _shape_glow_circle(self.screen,self.cpb.color,WIDTH//2,324,BALL_R+6)
        back=self.fnt_med.render("< BACK TO MENU",True,NEON_PINK)
        br=back.get_rect(center=(WIDTH//2,HEIGHT-70))
        mx,my=pygame.mouse.get_pos()
        if br.inflate(24,12).collidepoint(mx,my):
            ov=pygame.Surface((br.width+24,br.height+12),pygame.SRCALPHA)
            ov.fill(NEON_PINK+(28,)); self.screen.blit(ov,(br.x-12,br.y-6))
        self.screen.blit(back,br); self.back_r=br.inflate(24,12)

    def _cust_click(self,pos):
        if self.cp1.hit(pos): self.p1_ci=self.cp1.idx
        if self.cp2.hit(pos): self.p2_ci=self.cp2.idx
        if self.cpb.hit(pos): self.ball_ci=self.cpb.idx
        if self.back_r and self.back_r.collidepoint(pos): self.state="menu"

    # ═══════════════════════════════════════════════════════════════════════════
    #  PLAYING
    # ═══════════════════════════════════════════════════════════════════════════
    def _play_input(self,keys):
        if self.mode!="lan_client":
            if   keys[pygame.K_w]: self.p1.move_up()
            elif keys[pygame.K_s]: self.p1.move_down()
            else:                  self.p1.stop()
        if self.mode in("2p","lan_client"):
            if   keys[pygame.K_UP]:   self.p2.move_up()
            elif keys[pygame.K_DOWN]: self.p2.move_down()
            else:                     self.p2.stop()

    def _play_update(self):
        # ── LAN CLIENT ────────────────────────────────────────────────────────
        if self.mode=="lan_client":
            self.p2.update()
            if self.net:
                self.net.send_input({"p2y":self.p2.y})
                st=self.net.get_state()
                if st:
                    self.p1.y=st.get("p1y",self.p1.y); self.p2.y=st.get("p2y",self.p2.y)
                    self.ball.x=st.get("bx",self.ball.x); self.ball.y=st.get("by",self.ball.y)
                    self.ball.vx=st.get("bvx",self.ball.vx)
                    self.p1.score=st.get("s1",self.p1.score); self.p2.score=st.get("s2",self.p2.score)
                    self.cd=st.get("cd",self.cd)
                    self.ball.trail.append((int(self.ball.x),int(self.ball.y)))
                    if len(self.ball.trail)>Ball.TRAIL: self.ball.trail.pop(0)
                    if st.get("scored"):
                        col=self.p2.color if st["scored"]=="p2" else self.p1.color
                        self._burst(WIDTH//2,HEIGHT//2,col,40)
                        self.flash_t=14; self.flash_c=col
                    if st.get("gameover"): self.state="gameover"
            self._tick_parts(); return

        # ── BUFFS (local modes only) ───────────────────────────────────────────
        if self.mode in("1p","2p"):
            self.buff_mgr.update()

        # ── COUNTDOWN ────────────────────────────────────────────────────────
        if self.cd>0:
            self.cd-=1; self.p1.update()
            if self.mode=="2p": self.p2.update()
            elif self.mode=="lan_host":
                if self.net:
                    inp=self.net.get_input()
                    if "p2y" in inp: self.p2.y=max(0.0,min(float(HEIGHT-self.p2.h),inp["p2y"]))
            else: self.cpu.update(self.ball); self.p2.update()
            if self.mode=="lan_host": self._lan_send(None)
            self._tick_parts(); self._tick_announces(); return

        # ── PHYSICS ──────────────────────────────────────────────────────────
        self.p1.update()
        if self.mode=="2p": self.p2.update()
        elif self.mode=="lan_host":
            if self.net:
                inp=self.net.get_input()
                if "p2y" in inp: self.p2.y=max(0.0,min(float(HEIGHT-self.p2.h),inp["p2y"]))
        else: self.cpu.update(self.ball); self.p2.update()

        self.ball.update()

        # Collisions — ghost ball passes through pads
        if not self.ball.ghost:
            if self.ball.rect.colliderect(self.p1.rect) and self.ball.vx<0:
                self.ball.x=float(self.p1.x+PAD_W+BALL_R)
                self.ball.bounce_pad(self.p1); self._burst(self.ball.x,self.ball.y,self.p1.color,18)
                self.sfx.play('pad')
            if self.ball.rect.colliderect(self.p2.rect) and self.ball.vx>0:
                self.ball.x=float(self.p2.x-BALL_R)
                self.ball.bounce_pad(self.p2); self._burst(self.ball.x,self.ball.y,self.p2.color,18)
                self.sfx.play('pad')

        if self.ball.wall_hit:
            self.sfx.play('wall')

        # Score
        scored=None
        if   self.ball.x<0:      self.p2.score+=1; scored="p2"
        elif self.ball.x>WIDTH:   self.p1.score+=1; scored="p1"
        if scored:
            col=self.p2.color if scored=="p2" else self.p1.color
            self._burst(WIDTH//2,HEIGHT//2,col,65)
            self.flash_t=18; self.flash_c=col
            if max(self.p1.score,self.p2.score)>=WIN_SCORE:
                if self.mode=="lan_host": self._lan_send(scored,gameover=True)
                self.sfx.play('win')
                self.state="gameover"; return
            self.sfx.play('score')
            self.ball.reset(); self.cd=70

        # Countdown beep on each number change
        if self.cd>0 and self.cd%24==0:
            self.sfx.play('countdown')

        if self.mode=="lan_host": self._lan_send(scored)
        self._tick_parts(); self._tick_announces()

    def _lan_send(self,scored,gameover=False):
        if not self.net: return
        self.net.send_state({
            "bx":round(self.ball.x,2),"by":round(self.ball.y,2),
            "bvx":round(self.ball.vx,2),
            "p1y":round(self.p1.y,2),"p2y":round(self.p2.y,2),
            "s1":self.p1.score,"s2":self.p2.score,"cd":self.cd,
            "scored":scored or "","gameover":gameover,
        })

    def _tick_parts(self):
        self.particles=[p for p in self.particles if p.life>0]
        for p in self.particles: p.update()

    def _tick_announces(self):
        self.announces=[a for a in self.announces if a.alive]
        for a in self.announces: a.update()

    def _play_draw(self):
        self._bg()
        if self.flash_t>0:
            ov=pygame.Surface((WIDTH,HEIGHT),pygame.SRCALPHA)
            ov.fill(self.flash_c+(int(70*self.flash_t/18),))
            self.screen.blit(ov,(0,0)); self.flash_t-=1
        for p in self.particles: p.draw(self.screen)
        self.p1.draw(self.screen); self.p2.draw(self.screen)
        if self.cd<=0: self.ball.draw(self.screen)

        # Scores
        draw_text(self.screen,str(self.p1.score),self.fnt_huge,self.p1.color,WIDTH//4,  88)
        draw_text(self.screen,str(self.p2.score),self.fnt_huge,self.p2.color,WIDTH*3//4,88)
        lbl2={"1p":"CPU","2p":"P2","lan_host":"P2","lan_client":"P2"}.get(self.mode,"P2")
        p1l=self.fnt_xs.render("P1", True,self.p1.color)
        p2l=self.fnt_xs.render(lbl2,True,self.p2.color)
        self.screen.blit(p1l,p1l.get_rect(center=(WIDTH//4,   162)))
        self.screen.blit(p2l,p2l.get_rect(center=(WIDTH*3//4,162)))

        if self.mode in("lan_host","lan_client"):
            tag=self.fnt_xs.render("LAN",True,NEON_CYAN)
            self.screen.blit(tag,tag.get_rect(center=(WIDTH//2,30)))

        # Active buff countdown bar (thin, at bottom of screen)
        if self.buff_mgr.active:
            btype=self.buff_mgr.active
            info=next(b for b in BUFF_ROSTER if b[0]==btype)
            col=info[2]; dur=info[3]
            ratio=self.buff_mgr.remaining/dur
            bar_w=int((WIDTH-200)*ratio); bar_h=8
            bx=(WIDTH-WIDTH+100); by=HEIGHT-22
            pygame.draw.rect(self.screen,(30,30,50),(bx,by,WIDTH-200,bar_h),border_radius=4)
            if bar_w>0:
                pygame.draw.rect(self.screen,col,(bx,by,bar_w,bar_h),border_radius=4)
                glow_s=pygame.Surface((bar_w,bar_h+8),pygame.SRCALPHA)
                glow_s.fill(col+(40,))
                self.screen.blit(glow_s,(bx,by-4),special_flags=pygame.BLEND_RGBA_ADD)

        # Announce texts
        for a in self.announces: a.draw(self.screen,self.fnt_big)

        if self.cd>0:
            draw_text(self.screen,str(self.cd//24+1),self.fnt_huge,NEON_WHITE,WIDTH//2,HEIGHT//2)

        hint=self.fnt_xs.render("W/S  |  Arrows  |  SPACE=pause  |  ESC=menu",True,DIM)
        self.screen.blit(hint,hint.get_rect(center=(WIDTH//2,HEIGHT-36)))

    # ═══════════════════════════════════════════════════════════════════════════
    #  PAUSED
    # ═══════════════════════════════════════════════════════════════════════════
    def _pause_draw(self):
        self._play_draw()
        ov=pygame.Surface((WIDTH,HEIGHT),pygame.SRCALPHA); ov.fill((0,0,0,150))
        self.screen.blit(ov,(0,0))
        draw_text(self.screen,"PAUSED",           self.fnt_big,NEON_CYAN, WIDTH//2,HEIGHT//2-56)
        draw_text(self.screen,"SPACE  to resume", self.fnt_med,NEON_WHITE,WIDTH//2,HEIGHT//2+34)
        draw_text(self.screen,"ESC  =  Main Menu",self.fnt_med,DIM,       WIDTH//2,HEIGHT//2+104)

    # ═══════════════════════════════════════════════════════════════════════════
    #  GAME OVER
    # ═══════════════════════════════════════════════════════════════════════════
    def _over_draw(self):
        self._bg(); self._tick_parts(); self._tick_announces()
        for p in self.particles: p.draw(self.screen)
        t=pygame.time.get_ticks()/1000; pv=0.6+0.4*abs(math.sin(t*2))
        if self.p1.score>=WIN_SCORE:
            wtxt="PLAYER 1  WINS!"; wcol=tuple(min(255,int(c*pv)) for c in self.p1.color)
        else:
            wtxt="CPU  WINS!" if self.mode=="1p" else "PLAYER 2  WINS!"
            wcol=tuple(min(255,int(c*pv)) for c in self.p2.color)
        draw_text(self.screen,wtxt,self.fnt_big,wcol,WIDTH//2,HEIGHT//2-116)
        draw_text(self.screen,f"{self.p1.score}  :  {self.p2.score}",self.fnt_huge,NEON_WHITE,WIDTH//2,HEIGHT//2+26)
        draw_text(self.screen,"SPACE = Play Again   |   ESC = Menu",self.fnt_med,DIM,WIDTH//2,HEIGHT//2+164)

    # ── helpers ───────────────────────────────────────────────────────────────
    def _burst(self,x,y,color,n):
        for _ in range(n): self.particles.append(Particle(x,y,color))

    def _stop_net(self):
        if self.net: self.net.stop(); self.net=None

    # ═══════════════════════════════════════════════════════════════════════════
    #  MAIN LOOP
    # ═══════════════════════════════════════════════════════════════════════════
    def run(self):
        while True:
            keys=pygame.key.get_pressed()
            for ev in pygame.event.get():
                if ev.type==pygame.QUIT:
                    self._stop_net(); pygame.quit(); sys.exit()

                if ev.type==pygame.KEYDOWN:
                    if self.state=="playing":
                        if ev.key==pygame.K_ESCAPE: self._stop_net(); self.state="menu"
                        if ev.key==pygame.K_SPACE:  self.state="paused"
                    elif self.state=="paused":
                        if ev.key==pygame.K_SPACE:  self.state="playing"
                        if ev.key==pygame.K_ESCAPE: self._stop_net(); self.state="menu"
                    elif self.state=="gameover":
                        if ev.key==pygame.K_SPACE:
                            if self.mode in("lan_host","lan_client"):
                                self._stop_net(); self.state="menu"
                            else:
                                self._build_game(); self.cd=70; self.state="playing"
                        if ev.key==pygame.K_ESCAPE: self._stop_net(); self.state="menu"
                    elif self.state=="customize":
                        if ev.key==pygame.K_ESCAPE: self.state="menu"
                    elif self.state=="lan_menu":
                        if ev.key==pygame.K_ESCAPE: self.state="menu"
                    elif self.state=="lan_join_input":
                        if ev.key==pygame.K_ESCAPE:  self.state="lan_menu"
                        elif ev.key==pygame.K_RETURN:
                            ip=self.lan_ip_input.text.strip()
                            if ip: self._lan_do_join(ip)
                        else: self.lan_ip_input.handle_key(ev)
                    elif self.state=="lan_wait":
                        if ev.key==pygame.K_ESCAPE: self._stop_net(); self.state="lan_menu"

                if ev.type==pygame.MOUSEBUTTONDOWN and ev.button==1:
                    if   self.state=="menu":       self._menu_click(ev.pos)
                    elif self.state=="lan_menu":   self._lan_menu_click(ev.pos)
                    elif self.state=="customize":  self._cust_click(ev.pos)

            if self.state=="playing":
                self._play_input(keys); self._play_update()

            if   self.state=="menu":           self._menu_draw()
            elif self.state=="lan_menu":       self._lan_menu_draw()
            elif self.state=="lan_join_input": self._lan_join_input_draw()
            elif self.state=="lan_wait":       self._lan_wait_draw()
            elif self.state=="customize":      self._cust_draw()
            elif self.state=="playing":        self._play_draw()
            elif self.state=="paused":         self._pause_draw()
            elif self.state=="gameover":       self._over_draw()

            pygame.display.flip()
            self.clock.tick(FPS)


if __name__=="__main__":
    NeonPong().run()