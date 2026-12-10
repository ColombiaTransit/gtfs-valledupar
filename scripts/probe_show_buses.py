"""One bounded read-only public show-buses schema/fleet probe.

No login/token extraction; no vehicle identifiers, positions, plates or raw
response content retained. A snapshot is not a departure interval. Never
automatically update static GTFS headways from this report.
"""
import json
import time
from datetime import datetime, timezone
from pathlib import Path
from zoneinfo import ZoneInfo
import requests

URL="https://android.valliu.co/api/show-buses"
ROUTES=["R100","R101","R214","R313","R316","R412","R513","R515","R561","R562"]
OUT=Path("build/vehicle-observation.json")


def describe(value, depth=0):
    """Schema keys and collection lengths only, never raw values."""
    if depth>=3:
        return type(value).__name__
    if isinstance(value,list):
        return {"type":"list","length":len(value),
                "item_schema":describe(value[0],depth+1) if value else None}
    if isinstance(value,dict):
        return {"type":"object","fields":{k:describe(v,depth+1) for k,v in sorted(value.items())[:35]
                if isinstance(k,str) and k.replace("_","").isalnum() and len(k)<45}}
    return type(value).__name__


def run():
    session=requests.Session()
    session.headers.update({"Accept":"application/json","User-Agent":"ColombiaTransit public transport research"})
    records=[]
    for route in ROUTES:
        row={"route":route,"observed_at":datetime.now(timezone.utc).isoformat()}
        try:
            r=session.post(URL,json={"latitud":"","longitud":"","stop_name":"","routes":[route]},
                           timeout=(8,15),allow_redirects=False)
            row["http_status"]=r.status_code
            if r.status_code==200:
                data=r.json()
                row["schema"]=describe(data)
                # A nonempty array is evidence of a response, not necessarily
                # a count of unique vehicles or a verified service direction.
                if isinstance(data,dict):
                    row["api_code"]=data.get("code") if isinstance(data.get("code"),int) else None
                row["interpretation"]="schema_only_not_a_headway"
            else:
                row["interpretation"]="unavailable"
            records.append(row)
            if r.status_code in (401,403,429) or 300<=r.status_code<400:
                break
        except (requests.RequestException,ValueError):
            records.append({**row,"interpretation":"request_or_json_failure"})
            break
        time.sleep(2)
    report={"source":URL,"local_time":datetime.now(ZoneInfo("America/Bogota")).isoformat(),
            "observations":records,"headways_verified":False}
    OUT.parent.mkdir(parents=True,exist_ok=True)
    OUT.write_text(json.dumps(report,indent=2)+"\n")
    print(json.dumps(report,ensure_ascii=False))


if __name__=="__main__":
    run()
