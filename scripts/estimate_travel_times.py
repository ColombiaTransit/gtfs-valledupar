"""Conservative GraphHopper travel-time estimates constrained to SIVA API geometry.

The router does not establish passenger boarding or observed schedules. Every
chunk must match the archived line. If any chunk fails, the entire pattern
falls back to the existing commercial-speed assumption.
"""
import math
import os
from bisect import bisect_right
from collections import Counter
from urllib.parse import urlsplit, urlunsplit

import requests
from shapely.geometry import LineString
from shapely.ops import substring

from validate_geometry import xy

LON_SCALE, LAT_SCALE = 109400, 110600
VIA_STEP = 150
CHUNK = 1500
TOLERANCE = 50
DWELL_SECONDS = 15


def route_url(raw):
    u = urlsplit(raw)
    if u.scheme not in ("http", "https") or not u.netloc or u.username or u.password:
        raise ValueError("Invalid GraphHopper URL")
    path = u.path.rstrip("/")
    if path.endswith(("/route", "/info")):
        path = path.rsplit("/", 1)[0]
    return urlunsplit((u.scheme, u.netloc, path + "/route", u.query, ""))


def sample(line, step):
    count = max(1, math.ceil(line.length / step))
    return [line.interpolate(line.length * i / count) for i in range(count + 1)]


def directional_vias(line, step):
    """Use the archived travel direction, not nearest-road direction alone."""
    count=max(1,math.ceil(line.length/step))
    points=[]; headings=[]
    for i in range(count+1):
        d=line.length*i/count
        p=line.interpolate(d)
        a=line.interpolate(max(0,d-12))
        b=line.interpolate(min(line.length,d+12))
        dx,dy=b.x-a.x,b.y-a.y
        points.append([p.x/LON_SCALE,p.y/LAT_SCALE])
        headings.append(round(math.degrees(math.atan2(dx,dy))%360,1)%360)
    return points,headings


def alignment_metrics(reference, actual):
    if reference.length <= 0 or actual.length <= 0:
        return {"accepted": False, "reason": "empty_geometry"}
    ratio = actual.length / reference.length
    first = reference.interpolate(0).distance(actual.interpolate(0))
    last = reference.interpolate(reference.length).distance(actual.interpolate(actual.length))
    forward = max(p.distance(actual) for p in sample(reference, 20))
    reverse = max(p.distance(reference) for p in sample(actual, 20))
    return {"accepted": .85 <= ratio <= 1.15 and max(first,last)<=25 and max(forward,reverse)<=TOLERANCE,
            "reference_m": round(reference.length,1),"routed_m":round(actual.length,1),
            "length_ratio":round(ratio,4),"start_snap_m":round(first,1),"end_snap_m":round(last,1),
            "reference_to_routed_max_m":round(forward,1),"routed_to_reference_max_m":round(reverse,1)}


def alignment(reference, actual):
    return alignment_metrics(reference,actual)["accepted"]


def stop_offsets(along, boundaries, seconds, dwell=DWELL_SECONDS):
    """Interpolate routed chunk running times along reference chainage."""
    if len(boundaries) != len(seconds) + 1 or len(along) < 2:
        raise ValueError("Invalid timing intervals")
    if any(b <= a for a, b in zip(boundaries, boundaries[1:])) or any(s <= 0 for s in seconds):
        raise ValueError("Invalid chunk duration/length")
    if along[0] < boundaries[0] - .01 or along[-1] > boundaries[-1] + .01:
        raise ValueError("Stop outside timing coverage")
    if any(b <= a for a,b in zip(along, along[1:])):
        raise ValueError("Stop chainage not strictly increasing")
    cumulative = [0.0]
    for sec in seconds:
        cumulative.append(cumulative[-1] + sec)
    rows = []
    previous_departure = 0
    for i, pos in enumerate(along):
        pos = min(boundaries[-1], max(boundaries[0], pos))
        j = min(len(seconds)-1, bisect_right(boundaries, pos) - 1)
        elapsed = cumulative[j] + seconds[j] * (pos-boundaries[j])/(boundaries[j+1]-boundaries[j])
        arr = 0 if i == 0 else max(previous_departure + 1, round(elapsed + max(0, i-1) * dwell))
        dep = arr + (dwell if 0 < i < len(along)-1 else 0)
        rows.append((arr, dep))
        previous_departure = dep
    return rows


class TimingModel:
    def __init__(self, url, profile, headers):
        self.url = route_url(url) if url else None
        self.profile = profile
        self.session = requests.Session()
        self.session.headers.update(headers)

    @classmethod
    def from_environment(cls):
        cid = os.getenv("CF_ACCESS_CLIENT_ID", "")
        secret = os.getenv("CF_ACCESS_CLIENT_SECRET", "")
        if bool(cid) != bool(secret):
            raise ValueError("Incomplete GraphHopper access configuration")
        headers = {"Accept":"application/json","User-Agent":"ColombiaTransit bus timing research"}
        if cid:
            headers.update({"CF-Access-Client-Id":cid,"CF-Access-Client-Secret":secret})
        return cls(os.getenv("GRAPHHOPPER_URL", ""), os.getenv("GRAPHHOPPER_PROFILE", "bus"), headers)

    def chunk(self, reference, via_step=VIA_STEP, directed=True):
        if not self.url:
            return None, "router_not_configured"
        pts, headings = directional_vias(reference, via_step)
        payload={"profile":self.profile,"points":pts,"points_encoded":False,"instructions":False,"calc_points":True}
        if directed:
            payload.update({"ch.disable":True,"pass_through":True,"headings":headings,"heading_penalty":300})
        try:
            response = self.session.post(self.url, json=payload,
                timeout=(10,60), allow_redirects=False)
            if response.status_code != 200:
                # Some deployments do not expose flexible routing. Retry the
                # standard profile only on a parameter-related HTTP 400.
                if directed and response.status_code==400:
                    return self.chunk(reference,via_step,directed=False)
                return None, "HTTP_" + str(response.status_code)
            path = response.json()["paths"][0]
            actual = LineString([(float(p[0])*LON_SCALE,float(p[1])*LAT_SCALE)
                                 for p in path["points"]["coordinates"]])
            seconds = float(path["time"])/1000
            if not math.isfinite(seconds) or not 1 <= seconds <= 1800:
                return None, "invalid_route_duration"
            qa = alignment_metrics(reference, actual)
            if not qa["accepted"]:
                return None, {"reason":"route_geometry_mismatch", **qa}
            kmh = reference.length / seconds * 3.6
            if not 3 <= kmh <= 80:
                return None, "implausible_running_speed"
            return seconds, {"geometry":qa,"via_points":len(pts),"directed":directed}
        except (requests.RequestException, ValueError, KeyError, IndexError, TypeError):
            return None, "routing_or_response_failure"

    def estimate(self, points, along):
        if not self.url:
            return None, "router_not_configured"
        reference = LineString([xy(p) for p in points])
        lo, hi = along[0], min(along[-1], reference.length)
        if hi <= lo:
            return None, "invalid_chainage"
        # Cover first boarding to final alighting; keep archived chainages.
        n = max(1, math.ceil((hi-lo)/CHUNK))
        boundaries = [lo+(hi-lo)*i/n for i in range(n+1)]
        times = []
        final_boundaries = [lo]
        retries = []
        # At most two smaller segments after a mismatch. Do not retry
        # connectivity/auth errors, or relax geometric thresholds.
        for i, (a,b) in enumerate(zip(boundaries,boundaries[1:])):
            sec, reason = self.chunk(substring(reference,a,b))
            if sec is not None:
                times.append(sec)
                final_boundaries.append(b)
                continue
            if not isinstance(reason,dict) or reason.get("reason")!="route_geometry_mismatch":
                return None, {"chunk":i+1, "chunks":n, "reason":reason}
            middle=(a+b)/2
            retry=[self.chunk(substring(reference,x,y),via_step=75) for x,y in ((a,middle),(middle,b))]
            if any(sec is None for sec,_ in retry):
                return None, {"chunk":i+1,"chunks":n,"reason":"route_geometry_mismatch",
                              "first_attempt":reason,"split_attempts":[q for _,q in retry]}
            retries.append(i+1)
            times.extend(sec for sec,_ in retry)
            final_boundaries.extend((middle,b))
        try:
            offsets = stop_offsets([min(hi,s) for s in along], final_boundaries, times)
        except ValueError:
            return None, "invalid_stop_chainage"
        return offsets, {"method":"graphhopper_bus_estimate","chunks":len(times),
                         "split_chunks":retries,"dwell_seconds":DWELL_SECONDS,
                         "running_seconds":round(sum(times)),"total_seconds":offsets[-1][0],"observed":False}
