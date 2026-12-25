import http from 'http';

async function huntTokens() {
  try {
    const boostRes = await fetch('https://api.dexscreener.com/token-boosts/top/v1', {
      signal: AbortSignal.timeout(4000),
      headers: { 'User-Agent': 's3ntinel/1.0' }
    });
    if (!boostRes.ok) {
      return { status: 'PARTIAL', error: 'Failed to fetch DexScreener boosts', gems: [] };
    }
    const boosts = await boostRes.json();
    const solBoosts = (boosts || []).filter(b => b.chainId === 'solana').slice(0, 4);

    const audited = [];

    for (const b of solBoosts) {
      try {
        const pairRes = await fetch(`https://api.dexscreener.com/latest/dex/tokens/${b.tokenAddress}`, {
          signal: AbortSignal.timeout(3500),
          headers: { 'User-Agent': 's3ntinel/1.0' }
        });
        if (!pairRes.ok) continue;
        const pairData = await pairRes.json();
        const pairs = pairData.pairs || [];
        if (!pairs.length) continue;

        const p = pairs[0];
        const liq = Number(p.liquidity?.usd || 0);
        const vol24h = Number(p.volume?.h24 || 0);
        const price = Number(p.priceUsd || 0);

        if (liq < 10000) continue;

        let isHoneypot = false;
        let mintRenounced = true;
        let rugScore = 15;

        try {
          const rugRes = await fetch(`https://api.rugcheck.xyz/v1/tokens/${b.tokenAddress}/report`, {
            signal: AbortSignal.timeout(3000),
            headers: { 'User-Agent': 's3ntinel/1.0' }
          });
          if (rugRes.ok) {
            const rug = await rugRes.json();
            if (rug.token?.freezeAuthority) {
              isHoneypot = true;
              rugScore += 50;
            }
            if (rug.token?.mintAuthority) {
              mintRenounced = false;
              rugScore += 25;
            }
          }
        } catch (e) {}

        const safetyPct = Math.max(0, Math.min(100, 100 - rugScore));

        audited.push({
          address: b.tokenAddress,
          name: p.baseToken?.name || 'Meme Coin',
          symbol: p.baseToken?.symbol || 'MEME',
          price_usd: price,
          liquidity_usd: liq,
          volume_24h_usd: vol24h,
          safety_percentage: safetyPct,
          is_honeypot: isHoneypot,
          mint_renounced: mintRenounced,
          dex_id: p.dexId || 'pumpswap',
          timestamp_utc: new Date().toISOString()
        });
      } catch (err) {}
    }

    return {
      status: 'SUCCESS',
      timestamp_utc: new Date().toISOString(),
      tokens_audited: audited.length,
      gems: audited
    };
  } catch (e) {
    return { status: 'ERROR', message: e.message, gems: [] };
  }
}

// 1. Standalone Vercel Service HTTP Server Mode (Binds to process.env.PORT)
if (process.env.PORT) {
  const server = http.createServer(async (req, res) => {
    res.setHeader('Access-Control-Allow-Origin', '*');
    res.setHeader('Access-Control-Allow-Methods', 'GET, POST, OPTIONS');
    res.setHeader('Content-Type', 'application/json');

    if (req.method === 'OPTIONS') {
      res.writeHead(200);
      res.end();
      return;
    }

    const data = await huntTokens();
    res.writeHead(200);
    res.end(JSON.stringify(data));
  });

  const port = parseInt(process.env.PORT, 10) || 3000;
  server.listen(port, () => {
    console.log(`S3ntinel API service listening on port ${port}`);
  });
}

// 2. Serverless Function Handler (Node.js & Web Standards)
export default async function handler(req, res) {
  if (!res || typeof res.status !== 'function') {
    const data = await huntTokens();
    return new Response(JSON.stringify(data), {
      status: 200,
      headers: {
        'Content-Type': 'application/json',
        'Access-Control-Allow-Origin': '*',
      }
    });
  }

  res.setHeader('Access-Control-Allow-Origin', '*');
  res.setHeader('Access-Control-Allow-Methods', 'GET, POST, OPTIONS');
  res.setHeader('Content-Type', 'application/json');

  if (req.method === 'OPTIONS') {
    return res.status(200).end();
  }

  const data = await huntTokens();
  return res.status(200).json(data);
}

// 3. Web Standards Edge / Fluid GET export
export async function GET(request) {
  const data = await huntTokens();
  return new Response(JSON.stringify(data), {
    status: 200,
    headers: {
      'Content-Type': 'application/json',
      'Access-Control-Allow-Origin': '*',
    }
  });
}
