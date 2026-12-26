"""Probe every candidate data source. Report status, latency, payload shape."""
import json, time, urllib.request, urllib.error, socket
socket.setdefaulttimeout(20)
UA={"User-Agent":"Mozilla/5.0 (compatible; research-bot)"}

def probe(name, url, extract=None, headers=UA):
    t0=time.time()
    try:
        r=urllib.request.Request(url, headers=headers)
        raw=urllib.request.urlopen(r).read()
        ms=(time.time()-t0)*1000
        try:
            d=json.loads(raw)
            shape=extract(d) if extract else str(d)[:130]
        except Exception:
            shape=f"[non-JSON {len(raw)}B] "+repr(raw[:90])
        print(f"  OK   {name:<36} {ms:>6.0f}ms  {shape}")
    except urllib.error.HTTPError as e:
        print(f"  HTTP{e.code} {name:<36} {str(e.reason)[:55]}")
    except Exception as e:
        print(f"  FAIL {name:<36} {type(e).__name__}: {str(e)[:55]}")

print("="*115); print("PROBING DATA SOURCES"); print("="*115)
print("\n-- ON-CHAIN --")
probe("blockchain.info hashrate","https://api.blockchain.info/charts/hash-rate?timespan=1year&format=json",
      lambda d:f"n={len(d.get('values',[]))} last={d['values'][-1]['y']:.2e}")
probe("blockchain.info active_addr","https://api.blockchain.info/charts/n-unique-addresses?timespan=1year&format=json",
      lambda d:f"n={len(d.get('values',[]))} last={d['values'][-1]['y']:,.0f}")
probe("blockchain.info tx_vol_usd","https://api.blockchain.info/charts/estimated-transaction-volume-usd?timespan=1year&format=json",
      lambda d:f"n={len(d.get('values',[]))} last=${d['values'][-1]['y']:,.0f}")
probe("blockchain.info mempool","https://api.blockchain.info/charts/mempool-size?timespan=1year&format=json",
      lambda d:f"last={d['values'][-1]['y']:,.0f}B")
probe("blockchain.info miners_rev","https://api.blockchain.info/charts/miners-revenue?timespan=1year&format=json",
      lambda d:f"last=${d['values'][-1]['y']:,.0f}")
probe("mempool.space fees","https://mempool.space/api/v1/fees/recommended",
      lambda d:f"fastest={d.get('fastestFee')} sat/vB")
probe("mempool.space difficulty","https://mempool.space/api/v1/difficulty-adjustment",
      lambda d:f"chg={d.get('difficultyChange',0):.2f}%")
probe("mempool.space hashrate","https://mempool.space/api/v1/mining/hashrate/1m",
      lambda d:f"hr={d.get('currentHashrate',0):.2e}")

print("\n-- MARKET STRUCTURE --")
probe("Bitstamp ticker","https://www.bitstamp.net/api/v2/ticker/btcusd/",
      lambda d:f"last=${float(d['last']):,.0f} vol={float(d['volume']):,.0f}")
probe("CoinGecko price","https://api.coingecko.com/api/v3/simple/price?ids=bitcoin,ethereum&vs_currencies=usd&include_24hr_change=true",
      lambda d:", ".join(f"{k}=${v['usd']:,.0f}({v.get('usd_24h_change',0):+.1f}%)" for k,v in d.items()))
probe("CoinGecko global","https://api.coingecko.com/api/v3/global",
      lambda d:f"mcap=${d['data']['total_market_cap']['usd']/1e12:.2f}T btc_dom={d['data']['market_cap_percentage']['btc']:.1f}%")
probe("DefiLlama TVL","https://api.llama.fi/v2/historicalChainTvl",
      lambda d:f"chains={len(d)} last=${d[-1]['tvl']/1e9:.1f}B")

print("\n-- SENTIMENT / DERIVATIVES --")
probe("Fear&Greed","https://api.alternative.me/fng/?limit=30",
      lambda d:f"now={d['data'][0]['value']} ({d['data'][0]['value_classification']})")
probe("Polymarket","https://gamma-api.polymarket.com/markets?closed=false&limit=2",
      lambda d:f"n={len(d)} | {d[0]['question'][:45]}")
probe("Coinbase spot","https://api.coinbase.com/v2/prices/BTC-USD/spot",
      lambda d:f"${float(d['data']['amount']):,.0f}")
probe("Binance funding","https://fapi.binance.com/fapi/v1/premiumIndex?symbol=BTCUSDT",
      lambda d:f"funding={float(d['lastFundingRate'])*100:.4f}%")
probe("Bybit tickers","https://api.bybit.com/v5/market/tickers?category=linear&symbol=BTCUSDT",
      lambda d:f"n={len(d.get('result',{}).get('list',[]))}")
probe("OKX funding","https://www.okx.com/api/v5/public/funding-rate?instId=BTC-USD-SWAP",
      lambda d:f"funding={float(d['data'][0]['fundingRate'])*100:.4f}%")

print("\n-- NEWS --")
for nm,u in [("CoinDesk","https://www.coindesk.com/arc/outboundfeeds/rss/"),
             ("Cointelegraph","https://cointelegraph.com/rss"),
             ("The Block","https://www.theblock.co/rss.xml"),
             ("Decrypt","https://decrypt.co/feed"),
             ("Bitcoin Magazine","https://bitcoinmagazine.com/feed")]:
    probe(nm+" RSS",u)

print("\n-- MACRO --")
probe("Yahoo DXY","https://query1.finance.yahoo.com/v8/finance/chart/DX-Y.NYB?range=1mo&interval=1d",
      lambda d:f"{d['chart']['result'][0]['meta']['regularMarketPrice']:.2f}")
probe("Yahoo ^TNX","https://query1.finance.yahoo.com/v8/finance/chart/%5ETNX?range=1mo&interval=1d",
      lambda d:f"{d['chart']['result'][0]['meta']['regularMarketPrice']:.3f}%")
probe("Yahoo GLD","https://query1.finance.yahoo.com/v8/finance/chart/GLD?range=1mo&interval=1d",
      lambda d:f"{d['chart']['result'][0]['meta']['regularMarketPrice']:.2f}")
probe("Yahoo SPY","https://query1.finance.yahoo.com/v8/finance/chart/SPY?range=1mo&interval=1d",
      lambda d:f"{d['chart']['result'][0]['meta']['regularMarketPrice']:.2f}")
