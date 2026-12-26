"""Minimal, honest vectorised backtester for daily crypto bars.
No look-ahead: every signal is shifted one bar before being applied.
Costs are charged on turnover, both sides."""
import pandas as pd, numpy as np

TRADING_DAYS = 365

class Backtest:
    def __init__(self, px: pd.Series, cost_per_side=0.0008, slippage=0.0002, label=""):
        self.px = px.astype(float)
        self.cost = cost_per_side + slippage
        self.label = label

    def run(self, target_pos: pd.Series):
        """target_pos: desired exposure in [-1,1] decided at close of bar t,
        applied to the return of bar t+1. Returns a results dict."""
        px, c = self.px, self.cost
        pos = target_pos.reindex(px.index).fillna(0.0)
        pos = pos.shift(1).fillna(0.0)              # decide on t, hold over t+1
        ret = px.pct_change().fillna(0.0)
        gross = pos * ret
        trades = pos.diff().abs().fillna(pos.abs())
        net = gross - trades * c
        eq = (1 + net).cumprod()
        return self._stats(eq, net, pos, trades, gross)

    def _stats(self, eq, net, pos, trades, gross):
        n = len(eq)
        yrs = n / TRADING_DAYS
        total = eq.iloc[-1] - 1
        cagr = eq.iloc[-1] ** (1 / yrs) - 1 if yrs > 0 else np.nan
        dd = (eq / eq.cummax() - 1)
        maxdd = dd.min()
        vol = net.std() * np.sqrt(TRADING_DAYS)
        sharpe = (net.mean() * TRADING_DAYS) / vol if vol > 0 else np.nan
        downside = net[net < 0].std() * np.sqrt(TRADING_DAYS)
        sortino = (net.mean() * TRADING_DAYS) / downside if downside and downside > 0 else np.nan
        calmar = cagr / abs(maxdd) if maxdd != 0 else np.nan
        # trade-level stats: a "trade" = a completed round trip (flat -> non-flat -> flat)
        state = (pos.abs() > 1e-9).astype(int)
        grp = (state.diff() != 0).cumsum()
        tr = net.groupby(grp).apply(lambda s: (1 + s).prod() - 1)
        tr = tr[state.groupby(grp).first() == 1]
        wins, losses = tr[tr > 0], tr[tr <= 0]
        wr = len(wins) / len(tr) if len(tr) else np.nan
        pf = wins.sum() / abs(losses.sum()) if len(losses) and losses.sum() != 0 else np.nan
        exp_ = tr.mean() if len(tr) else np.nan
        return dict(label=self.label, total_return=total, cagr=cagr, vol=vol, sharpe=sharpe,
                    sortino=sortino, maxdd=maxdd, calmar=calmar, n_trades=len(tr),
                    win_rate=wr, profit_factor=pf, expectancy=exp_,
                    avg_win=wins.mean() if len(wins) else np.nan,
                    avg_loss=losses.mean() if len(losses) else np.nan,
                    exposure=(pos.abs() > 1e-9).mean(),
                    cost_drag=(gross - net).sum(),
                    equity=eq, daily=net, positions=pos)

def fmt(res, key=None):
    r = res
    return (f"{r['label']:<34} ret {r['total_return']*100:>12,.0f}%  CAGR {r['cagr']*100:>7.1f}%  "
            f"Sharpe {r['sharpe']:>5.2f}  maxDD {r['maxdd']*100:>6.1f}%  "
            f"trades {r['n_trades']:>4}  win% {r['win_rate']*100 if not np.isnan(r['win_rate']) else float('nan'):>5.1f}  "
            f"PF {r['profit_factor'] if not np.isnan(r['profit_factor']) else float('nan'):>5.2f}")
