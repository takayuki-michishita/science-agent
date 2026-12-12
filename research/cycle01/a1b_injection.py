"""解析1の検定力の確認（注入・回収試験）。
真の支配変数が g_bar*R^alpha_true のとき、同じ手続きで alpha_true が戻るか。
雑音は観測の RAR 残差と同じ 0.13 dex（銀河ごとの共通ずれ 0.07 dex を含む）。
"""
import numpy as np
from sparc_lib import points, rar

rng = np.random.default_rng(1)
P = points()
gb, R, name = P["gbar"], P["R"], P["name"]
lg, lR = np.log10(gb), np.log10(R)
gals = np.unique(name)
off = dict(zip(gals, rng.normal(0, 0.07, len(gals))))
goff = np.array([off[n] for n in name])


def best_alpha(y):
    fine = np.arange(-1.2, 1.201, 0.02)
    ss = []
    for a in fine:
        x = lg + a * lR
        x = (x - x.mean()) / x.std()
        X = np.vstack([x**d for d in range(5)]).T
        beta, *_ = np.linalg.lstsq(X, y, rcond=None)
        ss.append(np.mean((y - X @ beta) ** 2))
    return fine[int(np.argmin(ss))]


for at in (-1.0, -0.5, -0.2, 0.0, 0.2, 0.5):
    rec = []
    for _ in range(20):
        x = gb * R**at
        a0x = np.median(x) * 0.3
        y = np.log10(rar(x, a0x) / x) + goff + rng.normal(0, 0.11, len(gb))
        rec.append(best_alpha(y))
    print(f"alpha_true={at:+.1f}  回収 {np.mean(rec):+.3f} ± {np.std(rec):.3f}")
