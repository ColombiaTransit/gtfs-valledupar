"""Candidate-only local reconstruction for R313 return stop 21815.

Require the same source stop ID, neighboring visits, and order. The official
map names Nando Marín but does not establish exact boarding coordinates.
Never move a stop or promote a locally plausible detour without review.
"""
import json
import math
import os
from pathlib import Path
import requests
from shapely.geometry import LineString, Point
from shapely.ops import substring
from validate_geometry import xy, project
from estimate_travel_times import TimingModel, LON_SCALE, LAT_SCALE

ROOT=Path("data/sivalliu/routes/R313.json")
OUT=Path("build/route313-review.json")


def candidate(model, raw):
    d=raw["data"]
    byid={s["id"]:s for s in d["stops"]}
    ids=[21816,21815,21814]
    stops=[byid[i] for i in ids]
    if any(s["heading"]!="REGRESO" for s in stops):
        raise ValueError("Source heading changed")
    shape=d["polyline"][0]["back"]
    ref=LineString([xy(p) for p in shape])
    before,target,after=[Point(xy(s)) for s in stops]
    a,b=ref.project(before),ref.project(after)
    report={"route":"313","direction":"REGRESO","source_stop_ids":ids,
            "source_distance_m":round(ref.distance(target),1),"old_segment_m":round(b-a,1),
            "status":"blocked","ica_stop_21835":"before source turnaround; no safe return-direction splice"}
    if not model.url:
        return {**report,"reason":"router_not_configured"}
    if max(before.distance(ref),after.distance(ref))>20 or not 100<=b-a<=1500:
        return {**report,"reason":"invalid_source_neighbors"}
    lo,hi=max(0,a-40),min(ref.length,b+40)
    start,end=ref.interpolate(lo),ref.interpolate(hi)
    pts=[start,before,target,after,end]
    try:
        r=model.session.post(model.url,json={"profile":model.profile,
            "points":[[p.x/LON_SCALE,p.y/LAT_SCALE] for p in pts],
            "points_encoded":False,"instructions":False,"calc_points":True},
            timeout=(10,60),allow_redirects=False)
        if r.status_code!=200:
            return {**report,"reason":"HTTP_"+str(r.status_code)}
        path=r.json()["paths"][0]
        mid=LineString([(float(p[0])*LON_SCALE,float(p[1])*LAT_SCALE) for p in path["points"]["coordinates"]])
    except (requests.RequestException,KeyError,IndexError,ValueError,TypeError):
        return {**report,"reason":"routing_or_response_failure"}
    progress=[mid.project(p) for p in pts]
    report.update(candidate_segment_m=round(mid.length,1),
                  via_distances_m=[round(mid.distance(p),1) for p in pts],
                  via_progress_m=[round(p,1) for p in progress])
    if max(start.distance(Point(mid.coords[0])),end.distance(Point(mid.coords[-1])))>25:
        return {**report,"reason":"endpoint_snap"}
    if any(mid.distance(p)>25 for p in pts) or any(y<=x for x,y in zip(progress,progress[1:])):
        return {**report,"reason":"via_snap_or_order"}
    if mid.length>4500 or mid.length<hi-lo:
        return {**report,"reason":"implausible_detour"}
    # This return segment is much longer than the old alignment; the old
    # shape is authoritative until the operator map/stop assignment agrees.
    combined=LineString(list(substring(ref,0,lo).coords)+list(mid.coords)+list(substring(ref,hi,ref.length).coords))
    original=[s for s in d["stops"] if s["heading"]=="REGRESO" and s["id"]!=21815 and ref.distance(Point(xy(s)))<=50]
    original.sort(key=lambda s:ref.project(Point(xy(s))))
    ids0=[s["id"] for s in original]
    ids0.insert(ids0.index(21814),21815)
    chain=[combined.project(Point(xy(byid[i]))) for i in ids0]
    distances=[combined.distance(Point(xy(byid[i]))) for i in ids0]
    report.update(max_stop_distance_m=round(max(distances),1),
                  existing_visits=len(original),candidate_visits=len(ids0))
    if max(distances)>50 or any(y<=x for x,y in zip(chain,chain[1:])):
        return {**report,"reason":"full_pattern_stop_order_or_distance"}
    return {**report,"status":"candidate_passed_requires_official_shape_review",
            "stop_order":ids0,"candidate_coordinates":[[x/LON_SCALE,y/LAT_SCALE] for x,y in combined.coords]}


def main():
    report=candidate(TimingModel.from_environment(),json.loads(ROOT.read_text()))
    OUT.parent.mkdir(exist_ok=True,parents=True)
    OUT.write_text(json.dumps(report,indent=2,ensure_ascii=False)+"\n")
    print(json.dumps({k:v for k,v in report.items() if k!="candidate_coordinates"},ensure_ascii=False))
if __name__=="__main__":
    main()
