#!/usr/bin/env python3
"""Refresh data.json: NSE bhavcopy (SGB series 'GB') plus MCX gold spot."""
import csv, io, json, datetime as dt
from pathlib import Path
import requests

ROOT = Path(__file__).parent
URL = "https://nsearchives.nseindia.com/products/content/sec_bhavdata_full_{}.csv"
HEADERS = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/124 Safari/537.36",
           "Referer": "https://www.nseindia.com/", "Accept": "*/*"}

def fetch(day):
    r = requests.get(URL.format(day.strftime("%d%m%Y")), headers=HEADERS, timeout=60)
    if r.status_code == 404:      # not published yet, or a holiday
        return None
    r.raise_for_status()          # 403 etc. means NSE blocked us: fail loudly
    return r.text

def mcx_gold():
    from mcxdata import mcx
    row = mcx.get_spot_recent(commodity="GOLD").iloc[0]
    price = float(str(row["Spot Price (Rs.)"]).replace(",", ""))
    per_g = price / 10 if "10" in str(row["Unit"]).lower() else price
    if not 3000 < per_g < 50000:
        raise ValueError(f"implausible gold rate {per_g}")
    return round(per_g), str(row["Date"])

def main():
    prev = json.loads((ROOT / "data.json").read_text())
    series = json.loads((ROOT / "series.json").read_text())
    today = dt.datetime.utcnow() + dt.timedelta(hours=5, minutes=30)
    text = day = None
    for back in range(6):
        d = (today - dt.timedelta(days=back)).date()
        if d.weekday() >= 5:
            continue
        text = fetch(d)
        if text:
            day = d
            break
    if not text:
        print("No bhavcopy found in the last 6 days")
        return
    quotes = {}
    for r in csv.DictReader(io.StringIO(text)):
        r = {k.strip(): (v or "").strip() for k, v in r.items()}
        if r.get("SERIES") == "GB":
            quotes[r["SYMBOL"]] = (float(r["CLOSE_PRICE"]), int(float(r["TTL_TRD_QNTY"])))
    print("GB symbols not in series.json:", sorted(set(quotes) - set(series)) or "none")
    old = {r[0]: r for r in prev["rows"]}
    rows = []
    for sym, (issued, price) in sorted(series.items(), key=lambda kv: kv[1][0]):
        if sym in quotes:
            rows.append([sym, issued, price, quotes[sym][0], quotes[sym][1]])
        elif sym in old:          # no trade that day: carry the last price
            o = old[sym]
            note = o[5] if len(o) > 5 else dt.date.fromisoformat(prev["asof"]).strftime("%-d %b")
            rows.append(o[:5] + [note])
    try:
        gold, gdate = mcx_gold()
        note = f"MCX spot, ₹{gold:,} per gram (MCX date {gdate}). You can type in a different rate."
    except Exception as e:
        print("MCX gold failed:", e)
        gold = prev["gold"]
        note = f"MCX spot rate could not be refreshed; last known ₹{gold:,} per gram. Please type in the current rate."
    out = {"asof": day.isoformat(), "gold": gold, "gold_note": note, "rows": rows}
    if out == prev:
        print("No change")
        return
    body = ",\n".join(json.dumps(r) for r in rows)
    (ROOT / "data.json").write_text('{"asof":%s,"gold":%s,"gold_note":%s,\n"rows":[\n%s\n]}\n' % (
        json.dumps(out["asof"]), gold, json.dumps(note, ensure_ascii=False), body))
    print("Updated", out["asof"], len(rows), "series, gold", gold)

if __name__ == "__main__":
    main()
