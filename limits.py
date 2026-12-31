import os
import time
import threading
from collections import defaultdict, deque

GLOBAL_RPM = int(os.getenv("GLOBAL_RPM", "12"))        # poora bot, per minute
GLOBAL_RPD = int(os.getenv("GLOBAL_RPD", "450"))       # poora bot, 24 ghante
USER_RPM = int(os.getenv("USER_RPM", "5"))             # ek user, per minute
USER_RPD = int(os.getenv("USER_RPD", "50"))            # ek user, 24 ghante
USER_GAP = float(os.getenv("USER_GAP", "3"))           # do message ke beech seconds
COOLDOWN = int(os.getenv("COOLDOWN", "60"))            # spam par rok, seconds

lock = threading.Lock()
all_min, all_day = deque(), deque()
u_min, u_day = defaultdict(deque), defaultdict(deque)
blocked = {}


def trim(q, window, now):
    while q and now - q[0] >= window:
        q.popleft()


def check(user):
    """None = allowed. Warna user ko dikhane wala message ("" = chup raho)."""
    now = time.time()
    with lock:
        if now < blocked.get(user, 0):
            return ""
        um, ud = u_min[user], u_day[user]
        trim(um, 60, now); trim(ud, 86400, now)
        trim(all_min, 60, now); trim(all_day, 86400, now)
        if len(um) >= USER_RPM:
            blocked[user] = now + COOLDOWN
            return f"Arre dheere boss! 😅 {COOLDOWN} second ka break, phir baat karte hain."
        if um and now - um[-1] < USER_GAP:
            return f"Ek sec! ⏳ {int(USER_GAP)} second ruk kar bhejo."
        if len(ud) >= USER_RPD:
            blocked[user] = now + 3600
            return "Aaj ka chat quota poora! Kal phir milte hain 🎬"
        if len(all_min) >= GLOBAL_RPM:
            return "Abhi bheed zyada hai 🍿 1 minute baad try karo."
        if len(all_day) >= GLOBAL_RPD:
            return "Tonny aaj thak gaya 😴 Kal try karna."
        for q in (um, ud, all_min, all_day):
            q.append(now)
    return None
