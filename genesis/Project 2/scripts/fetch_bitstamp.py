import json, time, urllib.request, datetime

end = int(time.time())
all_rows = {}
for i in range(8):
    url = f"https://www.bitstamp.net/api/v2/ohlc/btcusd/?step=86400&limit=1000&end={end}"
    req = urllib.request.Request(url, headers={"User-Agent":"Mozilla/5.0"})
    try:
        d = json.load(urllib.request.urlopen(req, timeout=30))
    except Exception as e:
        print("err", e); break
    rows = d["data"]["ohlc"]
    if not rows: break
    for r in rows:
        all_rows[int(r["timestamp"])] = r
    oldest = min(int(r["timestamp"]) for r in rows)
    print(i, "got", len(rows), "oldest", datetime.datetime.utcfromtimestamp(oldest).date())
    if oldest <= 1312416000:  # ~2011-08-04
        break
    end = oldest - 1
    time.sleep(1)

ts = sorted(all_rows)
with open("data/btc_bitstamp_daily.csv","w") as f:
    f.write("date,open,high,low,close,volume\n")
    for t in ts:
        r = all_rows[t]
        f.write(f"{datetime.datetime.utcfromtimestamp(t).date()},{r['open']},{r['high']},{r['low']},{r['close']},{r['volume']}\n")
print("total rows", len(ts), "from", datetime.datetime.utcfromtimestamp(ts[0]).date(), "to", datetime.datetime.utcfromtimestamp(ts[-1]).date())
