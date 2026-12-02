#!/usr/bin/env python3
"""
સ્કૂલ બસ એલર્ટ — બસ તમારા સ્ટોપ પાસે આવે ત્યારે ફોન પર નોટિફિકેશન.

ફક્ત Python standard library વાપરે છે (કોઈ pip install નહીં).
નોટિફિકેશન ntfy (https://ntfy.sh, open source) દ્વારા જાય છે.

ઉદાહરણ:
  python3 bus_alert.py \
      --link "https://gpsv1.msbtrack.com/LiveTrack/Index?TD=XXXX" \
      --lat 22.4700 --lon 70.0600 \
      --topic my-secret-bus-topic-8392

બધા વિકલ્પો environment variable થી પણ આપી શકાય (GitHub Actions માટે):
  BUS_LINK, STOP_LAT, STOP_LON, NTFY_TOPIC, NTFY_SERVER,
  ARRIVE_RADIUS_M, NEAR_RADIUS_M, POLL_SECONDS, DURATION_MIN, ACTIVE_HOURS,
  QUIET_LOG, EXIT_AFTER_ARRIVE
"""

import argparse
import datetime as dt
import json
import math
import os
import re
import sys
import time
import urllib.parse
import urllib.request

IST = dt.timezone(dt.timedelta(hours=5, minutes=30))
UA = "Mozilla/5.0 (bus-alert; personal use)"


def log(msg):
    now = dt.datetime.now(IST).strftime("%H:%M:%S")
    print(f"[{now}] {msg}", flush=True)


def http(url, method="GET", data=None, headers=None, timeout=20):
    h = {"User-Agent": UA}
    h.update(headers or {})
    req = urllib.request.Request(url, data=data, headers=h, method=method)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read().decode("utf-8", errors="replace")


# ---------------------------------------------------------------- tracker
class Tracker:
    """msbtrack.com નું live-track પેજ વાંચીને બસનું લોકેશન લાવે છે."""

    def __init__(self, link):
        self.link = link
        u = urllib.parse.urlparse(link)
        self.base = f"{u.scheme}://{u.netloc}"
        self.org_id = None
        self.traccar_id = None

    def resolve(self):
        html = http(self.link)
        org = re.search(r"ORG_ID\s*=\s*'(\d+)'", html)
        tid = re.search(r"TRACCAR_ID\s*=\s*'(\d+)'", html)
        if not org or not tid:
            raise RuntimeError("લિંકમાંથી બસની માહિતી ન મળી — લિંક ખોટી કે expire થઈ ગઈ હશે.")
        self.org_id, self.traccar_id = org.group(1), tid.group(1)
        log(f"બસ મળી ગઈ (ORG_ID={self.org_id}, TRACCAR_ID={self.traccar_id})")

    def position(self):
        if not self.traccar_id:
            self.resolve()
        q = urllib.parse.urlencode({"TRACCARID": self.traccar_id, "ORG_ID": self.org_id})
        body = http(f"{self.base}/LiveTrack/GetLatestDeviceData?{q}", method="POST",
                    data=b"", headers={"X-Requested-With": "XMLHttpRequest"})
        rows = json.loads(body)
        if not rows:
            raise RuntimeError("સર્વરે ખાલી જવાબ આપ્યો")
        d = rows[0]
        # નોંધ: આ સાઇટ પોતે જ "Longitude" ફિલ્ડને latitude તરીકે વાપરે છે (ફિલ્ડ ઉલટા છે).
        a, b = float(d["Longitude"]), float(d["Latitude"])
        lat, lon = (a, b) if abs(a) <= abs(b) else (b, a)  # ભારતમાં lat < lon, સુરક્ષિત રીતે ગોઠવો
        when = None
        try:
            when = dt.datetime.strptime(d.get("ReachTime", ""), "%d/%m/%Y %I:%M:%S %p").replace(tzinfo=IST)
        except ValueError:
            pass
        return {
            "lat": lat, "lon": lon, "time": when,
            "status": d.get("deviceStatus"), "moving": d.get("Motion") == "True",
            "speed": d.get("VehicleSpeed", ""),
        }


# ---------------------------------------------------------------- helpers
def distance_m(lat1, lon1, lat2, lon2):
    r = 6371000.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = p2 - p1, math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(math.sqrt(a))


def segment_distance_m(lat, lon, lat1, lon1, lat2, lon2):
    """સ્ટોપથી બસના બે લોકેશન વચ્ચેની સીધી લીટી સુધીનું સૌથી ઓછું અંતર.
    બે GPS અપડેટ વચ્ચે બસ સ્ટોપ પાસેથી પસાર થઈ જાય તો પણ પકડાય."""
    k = math.cos(math.radians(lat)) * 111320.0
    ax, ay = (lon1 - lon) * k, (lat1 - lat) * 110540.0
    bx, by = (lon2 - lon) * k, (lat2 - lat) * 110540.0
    dx, dy = bx - ax, by - ay
    L2 = dx * dx + dy * dy
    t = 0.0 if L2 == 0 else max(0.0, min(1.0, -(ax * dx + ay * dy) / L2))
    return math.hypot(ax + t * dx, ay + t * dy)


def fmt_dist(m):
    return f"{m/1000:.1f} કિમી" if m >= 1000 else f"{int(round(m, -1))} મીટર"


def in_active_hours(spec, now):
    """spec ઉદા. "06:30-09:00,12:00-15:00" (IST). ખાલી હોય તો હંમેશા active."""
    if not spec:
        return True
    t = now.strftime("%H:%M")
    for part in spec.split(","):
        a, b = [x.strip() for x in part.split("-")]
        if a <= t <= b:
            return True
    return False


def window_end(spec, now, early_min=90):
    """હાલ ચાલુ (કે આવતી early_min મિનિટમાં શરૂ થતા) સમય-ગાળાનો અંત (IST datetime).
    એવો કોઈ ગાળો ન હોય તો None — જેથી મોડું શરૂ થયેલું job આગલા ગાળા સુધી નકામું ન ચાલે."""
    for part in spec.split(","):
        a, b = [x.strip() for x in part.split("-")]
        ah, am = map(int, a.split(":"))
        bh, bm = map(int, b.split(":"))
        start = now.replace(hour=ah, minute=am, second=0, microsecond=0)
        end = now.replace(hour=bh, minute=bm, second=0, microsecond=0)
        if start - dt.timedelta(minutes=early_min) <= now <= end:
            return end
    return None


def notify(server, topic, title, message, priority=4, tags=None, click=None, dry_run=False):
    if dry_run or not topic:
        log(f"[નોટિફિકેશન] {title} — {message}")
        return
    payload = {"topic": topic, "title": title, "message": message,
               "priority": priority, "tags": tags or []}
    if click:
        payload["click"] = click
    for attempt in range(3):
        try:
            http(server.rstrip("/") + "/", method="POST",
                 data=json.dumps(payload).encode("utf-8"),
                 headers={"Content-Type": "application/json"})
            log(f"નોટિફિકેશન મોકલ્યું: {title}")
            return
        except Exception as e:  # noqa: BLE001
            log(f"નોટિફિકેશન મોકલવામાં ભૂલ ({e}), ફરી પ્રયાસ…")
            time.sleep(3 * (attempt + 1))


# ---------------------------------------------------------------- main loop
def main():
    env = os.environ.get
    p = argparse.ArgumentParser(description="સ્કૂલ બસ નજીક આવે ત્યારે ntfy નોટિફિકેશન")
    p.add_argument("--link", default=env("BUS_LINK"), help="msbtrack live-track લિંક")
    p.add_argument("--lat", type=float, default=env("STOP_LAT"), help="તમારા સ્ટોપનું latitude")
    p.add_argument("--lon", type=float, default=env("STOP_LON"), help="તમારા સ્ટોપનું longitude")
    p.add_argument("--topic", default=env("NTFY_TOPIC"), help="ntfy topic (ગુપ્ત, લાંબું નામ રાખો)")
    p.add_argument("--server", default=env("NTFY_SERVER", "https://ntfy.sh"))
    p.add_argument("--arrive", type=float, default=float(env("ARRIVE_RADIUS_M", 200)),
                   help="આટલા મીટરમાં આવે એટલે 'બસ આવી ગઈ' (default 200)")
    p.add_argument("--near", type=float, default=float(env("NEAR_RADIUS_M", 1500)),
                   help="આટલા મીટરમાં આવે એટલે 'બસ નજીક છે' પહેલી ચેતવણી (default 1500, 0=બંધ)")
    p.add_argument("--interval", type=int, default=int(env("POLL_SECONDS", 15)),
                   help="કેટલી સેકન્ડે ચેક કરવું (default 15)")
    p.add_argument("--duration", type=float, default=float(env("DURATION_MIN", 0)),
                   help="આટલી મિનિટ પછી બંધ થવું (0 = ક્યારેય નહીં)")
    p.add_argument("--hours", default=env("ACTIVE_HOURS", ""),
                   help='ફક્ત આ સમયે ચેક કરો (IST), ઉદા. "06:30-09:00,12:00-15:00"')
    p.add_argument("--quiet-log", action="store_true", default=bool(env("QUIET_LOG")),
                   help="લોગમાં લોકેશન ન છાપો (GitHub Actions જેવી public જગ્યા માટે)")
    p.add_argument("--exit-after-arrive", action="store_true", default=bool(env("EXIT_AFTER_ARRIVE")),
                   help="'બસ આવી ગઈ' નોટિફિકેશન મોકલ્યા પછી બંધ થઈ જાઓ")
    p.add_argument("--dry-run", action="store_true", help="નોટિફિકેશન ન મોકલો, ફક્ત સ્ક્રીન પર બતાવો")
    p.add_argument("--test", action="store_true", help="એક ટેસ્ટ નોટિફિકેશન મોકલી બંધ થાઓ")
    a = p.parse_args()

    if a.test:
        # priority 5 (max) — જેથી ફોનમાં "બસ આવી ગઈ" જેવો જ અલાર્મ અવાજ ટેસ્ટ થાય
        notify(a.server, a.topic, "🚌 ટેસ્ટ નોટિફિકેશન", "બસ એલર્ટ બરાબર કામ કરે છે!",
               priority=5, tags=["white_check_mark"], dry_run=a.dry_run)
        return
    if not a.link or a.lat is None or a.lon is None:
        p.error("--link, --lat, --lon જરૂરી છે")
    if not a.topic and not a.dry_run:
        p.error("--topic જરૂરી છે (અથવા --dry-run વાપરો)")

    tracker = Tracker(a.link)
    stage = None          # None → 'near' → 'arrived'
    rearm_at = max(a.near, a.arrive) + 1000   # બસ આટલી દૂર જાય પછી જ ફરી એલર્ટ થાય
    deadline = time.time() + a.duration * 60 if a.duration else None
    if a.hours:
        # ફક્ત હાલના (કે આજના આવનારા) સમય-ગાળા સુધી ચાલો, પછી બંધ
        end = window_end(a.hours, dt.datetime.now(IST))
        if end is None:
            log(f"અત્યારે કે નજીકમાં કોઈ સમય-ગાળો ({a.hours}) નથી — બંધ થઈ રહ્યું છે.")
            return
        deadline = min(deadline, end.timestamp()) if deadline else end.timestamp()
        log(f"સમય-ગાળો: {a.hours} — આજે {end:%H:%M} સુધી ચાલશે")
    errors = 0
    last_log_t, last_bucket = 0.0, None
    prev = None            # છેલ્લું તાજું લોકેશન (lat, lon)
    skip_first = True      # શરૂઆતનું પહેલું લોકેશન છોડી દેવું
    closest = None         # આ run દરમિયાન બસ સ્ટોપની સૌથી નજીક ક્યારે અને કેટલી આવી
    log(f"શરૂ થયું: 'નજીક' = {fmt_dist(a.near)}, 'પહોંચી' = {fmt_dist(a.arrive)}, દર {a.interval} સેકન્ડે ચેક")

    while deadline is None or time.time() < deadline:
        now = dt.datetime.now(IST)
        if not in_active_hours(a.hours, now):
            stage = None
            time.sleep(max(1, min(20, deadline - time.time())) if deadline else 20)
            continue
        try:
            pos = tracker.position()
            errors = 0
        except Exception as e:  # noqa: BLE001
            errors += 1
            log(f"લોકેશન મેળવવામાં ભૂલ: {e}")
            if errors % 5 == 0:
                tracker.traccar_id = None  # લિંક ફરી વાંચો
            time.sleep(min(a.interval * errors, 120))
            continue

        age_min = (now - pos["time"]).total_seconds() / 60 if pos["time"] else 0
        dist = distance_m(a.lat, a.lon, pos["lat"], pos["lon"])
        # log ત્યારે જ છાપો જ્યારે અંતર બદલાય અથવા 60 સેકન્ડ થાય
        bucket = int(dist // 50)
        if bucket != last_bucket or time.time() - last_log_t >= 60:
            last_bucket, last_log_t = bucket, time.time()
            where = "" if a.quiet_log else f" @ {pos['lat']:.5f},{pos['lon']:.5f}"
            log(f"અંતર {fmt_dist(dist)}, {pos['speed']}, {pos['status']}{where}"
                + (f" (ડેટા {age_min:.0f} મિનિટ જૂનો)" if age_min > 2 else ""))

        if age_min > 10:
            # GPS ડેટા જૂનો છે — એના પરથી ખોટી ચેતવણી ન આપો
            prev = None
            time.sleep(a.interval)
            continue

        # મેચ કરવાની રીત:
        #   1) શરૂઆતનું પહેલું લોકેશન છોડી દો (તેનો કોઈ ઉપયોગ નહીં).
        #   2) પછી દર interval (ઉદા. 10 સેકન્ડ) એ લોકેશન લો.
        #   3) છેલ્લાં બે લોકેશન વચ્ચેની લીટી પર ક્યાંય પણ સ્ટોપ (ARRIVE_RADIUS_M ની અંદર)
        #      આવતો હોય, તો નોટિફિકેશન મોકલો.
        cur = (pos["lat"], pos["lon"])
        if skip_first:
            skip_first = False
            log("પહેલું (શરૂઆતનું) લોકેશન છોડી દીધું.")
            time.sleep(a.interval)
            continue
        if prev is None:
            prev = cur
            log("લોકેશન મળ્યું — હવે પછીના લોકેશન સાથે સરખાવીશું.")
            time.sleep(a.interval)
            continue
        between = segment_distance_m(a.lat, a.lon, prev[0], prev[1], cur[0], cur[1])
        prev = cur
        if closest is None or between < closest[0]:
            closest = (between, now)

        maps = f"https://www.openstreetmap.org/?mlat={pos['lat']}&mlon={pos['lon']}#map=17/{pos['lat']}/{pos['lon']}"
        if between <= a.arrive and stage != "arrived":
            notify(a.server, a.topic, "🚌 બસ આવી ગઈ!",
                   f"બસ તમારા સ્ટોપ પાસેથી પસાર થઈ રહી છે (હાલ {fmt_dist(dist)} દૂર).",
                   priority=5, tags=["bus", "rotating_light"], click=maps, dry_run=a.dry_run)
            stage = "arrived"
            if a.exit_after_arrive:
                log("કામ પૂરું — બંધ થઈ રહ્યું છે.")
                return
        elif a.near and a.arrive < dist <= a.near and stage is None:
            notify(a.server, a.topic, "🚌 બસ નજીક છે",
                   f"બસ {fmt_dist(dist)} દૂર છે — તૈયાર થઈ જાઓ.",
                   priority=4, tags=["bus"], click=maps, dry_run=a.dry_run)
            stage = "near"
        elif dist > rearm_at and stage is not None:
            log("બસ દૂર ગઈ — આગલી ટ્રિપ માટે એલર્ટ ફરી ચાલુ.")
            stage = None

        time.sleep(a.interval)
    if closest:
        log(f"આ સમય દરમિયાન બસ સ્ટોપથી સૌથી નજીક {fmt_dist(closest[0])} આવી ({closest[1]:%H:%M:%S} વાગ્યે).")
    log("સમય પૂરો — બંધ થઈ રહ્યું છે.")


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        sys.exit(0)
