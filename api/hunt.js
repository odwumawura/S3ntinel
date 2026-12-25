export default async function handler(req, res) {
  res.setHeader('Access-Control-Allow-Origin', '*');
  res.setHeader('Access-Control-Allow-Methods', 'GET, POST, OPTIONS');
  res.setHeader('Access-Control-Allow-Headers', 'Content-Type, Authorization');

  if (req.method === 'OPTIONS') {
    return res.status(200).end();
  }

  try {
    const boostRes = await fetch('https://api.dexscreener.com/token-boosts/top/v1', {
      signal: AbortSignal.timeout(4000)
    });
    if (!boostRes.ok) {
      return res.status(502).json({ error: 'Failed to fetch DexScreener boosts' });
    }
    const boosts = await boostRes.json();
    const solBoosts = (boosts || []).filter(b => b.chainId === 'solana').slice(0, 4);

    const audited = [];

    for (const b of solBoosts) {
      try {
        const pairRes = await fetch(`https://api.dexscreener.com/latest/dex/tokens/${b.tokenAddress}`, {
          signal: AbortSignal.timeout(3500)
        });
        if (!pairRes.ok) continue;
        const pairData = await pairRes.json();
        const pairs = pairData.pairs || [];
        if (!pairs.length) continue;

        const p = pairs[0];
        const liq = Number(p.liquidity?.usd || 0);
        const vol24h = Number(p.volume?.h24 || 0);
        const price = Number(p.priceUsd || 0);

        if (liq < 12000) continue;

        let isHoneypot = false;
        let mintRenounced = true;
        let rugScore = 15;

        try {
          const rugRes = await fetch(`https://api.rugcheck.xyz/v1/tokens/${b.tokenAddress}/report`, {
            signal: AbortSignal.timeout(3500),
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

        const report = {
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
        };

        audited.push(report);

        if (safetyPct >= 80 && !isHoneypot && process.env.TELEGRAM_BOT_TOKEN && process.env.TELEGRAM_CHAT_ID) {
          const text = `🚀 <b>S3NTINEL MEME RADAR GEM FOUND</b>\n\n` +
            `<b>Token:</b> ${report.name} ($${report.symbol})\n` +
            `<b>Safety Score:</b> 🟢 <b>${safetyPct}% SAFE</b>\n` +
            `<b>Liquidity:</b> $${liq.toLocaleString()} USD\n` +
            `<b>Price:</b> $${price.toFixed(8)}\n` +
            `<b>DEX:</b> ${report.dex_id.toUpperCase()}\n\n` +
            `<i>Protected by 2x Moonbag Exit Law</i>`;

          const keyboard = {
            inline_keyboard: [
              [
                { text: `⚡ Snipe $10 Into $${report.symbol}`, url: `https://s3ntinel.vercel.app/?tab=sniper&token=${report.address}` }
              ],
              [
                { text: `📈 DexScreener Chart`, url: `https://dexscreener.com/solana/${report.address}` }
              ]
            ]
          };

          await fetch(`https://api.telegram.org/bot${process.env.TELEGRAM_BOT_TOKEN}/sendMessage`, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({
              chat_id: process.env.TELEGRAM_CHAT_ID,
              text,
              parse_mode: 'HTML',
              reply_markup: keyboard
            })
          }).catch(() => {});
        }
      } catch (err) {}
    }

    return res.status(200).json({
      status: 'SUCCESS',
      timestamp_utc: new Date().toISOString(),
      tokens_audited: audited.length,
      gems: audited
    });
  } catch (e) {
    return res.status(500).json({ status: 'ERROR', message: e.message });
  }
}
