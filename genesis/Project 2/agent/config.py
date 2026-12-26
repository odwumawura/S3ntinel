"""
YOUR SETTINGS. This is the only file you should need to edit.
Accra is UTC+0 year-round, so all times below are both UTC and your local time.
"""

# ---- what gets pushed, and how fast -------------------------------------
# You chose "everything, immediately". Options:
#   "info"  -> push all 13 rules the moment they cross   <- YOU ARE HERE
#   "watch" -> push act + watch, hold info for the digest
#   "act"   -> only the 3 high-consequence rules interrupt you
MIN_SEVERITY = "info"

# ---- runs at full volume first, on purpose ------------------------------
# Sound plan: run loud for 2-3 weeks to see which rules actually mean
# something to YOU, then raise MIN_SEVERITY and let the noise drop away.
# Each rule's cooldown (24h-168h) already caps how often any one can repeat.

# ---- daily digest ------------------------------------------------------
SEND_DAILY_DIGEST = True
DIGEST_HOUR_UTC   = 8      # 08:00 in Accra

# ---- quiet hours (off by default, since you asked for everything) ------
# Set QUIET_HOURS = (22, 7) to suppress "info"/"watch" overnight.
# "act" severity always breaks through regardless.
QUIET_HOURS = None

# ---- your personal levels ---------------------------------------------
# Add or change price levels you care about. These become watch alerts.
CUSTOM_LEVELS = [
    (80000, "below"),
    (85000, "below"),
    (95000, "above"),
    (100000, "above"),
]

# ---- venue -------------------------------------------------------------
# Which channel(s) to deliver through. "console" always prints locally.
CHANNELS = ["telegram"]
