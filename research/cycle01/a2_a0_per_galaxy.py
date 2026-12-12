"""解析2: a0 は銀河ごとに同じか。違うなら何と相関するか。

仮説の区別:
  H_univ : a0 は自然定数（または宇宙論的に一つの値）。銀河ごとの a0 は誤差の範囲で一致し、
           銀河の性質と相関しない。
  H_emer : a0 は銀河形成（フィードバック等）から創発した平均的な尺度。銀河ごとの a0 は
           表面輝度・ガス比・質量などと系統的に相関しうる。

方法: 銀河ごとに (log a0, log Υ_disk, log Υ_bul, 距離 D, 傾斜角 i) を当てはめる。
  事前分布: Υ_disk ~ 0.5 (0.1 dex), Υ_bul ~ 0.7 (0.1 dex), D ~ N(D0, eD), i ~ N(i0, ei)
  （Li, McGaugh, Lelli & Schombert 2018 と同型の設定。結果の再現性も確認する）
  誤差は事後最頻値まわりのヘッセ行列から（ラプラス近似）。
注意: e_Vobs は傾斜角の系統誤差を含まない、と SPARC の注記にある。
"""
from __future__ import annotations

import json
import os

import numpy as np
from scipy.optimize import minimize
from scipy.stats import spearmanr

from sparc_lib import HERE, KMS2_PER_KPC, load_curves, load_galaxies

FLOOR = float(os.environ.get("VFLOOR", "0"))  # 速度誤差に足す系統誤差（比率）
gal = load_galaxies()
cur = load_curves()


def model_logg(theta, c, g0):
    la0, lud, lub, D, inc = theta
    D0, R0, V, eV, Vg, Vd, Vb, _ = c.T
    s = D / D0[0]
    Rr = R0 * s
    vb2 = (np.abs(Vg) * Vg + 10**lud * Vd**2 + 10**lub * Vb**2) * s
    gbar = vb2 / Rr * KMS2_PER_KPC
    vobs = V * np.sin(np.radians(g0["Inc"])) / np.sin(np.radians(inc))
    evobs = eV * np.sin(np.radians(g0["Inc"])) / np.sin(np.radians(inc))
    gobs = vobs**2 / Rr * KMS2_PER_KPC
    return gbar, gobs, evobs, vobs


def negpost(theta, c, g0):
    la0, lud, lub, D, inc = theta
    if D <= 0 or not (5 < inc < 90):
        return 1e12
    gbar, gobs, ev, v = model_logg(theta, c, g0)
    if np.any(gbar <= 0):
        return 1e12
    a0 = 10**la0
    x = np.sqrt(gbar / a0)
    gpred = gbar / (-np.expm1(-x))
    # 速度空間の誤差を加速度空間へ: d log g = 2 dV/V
    ev = np.sqrt(ev**2 + (FLOOR * v) ** 2)
    sig = 2 * ev / v / np.log(10)
    chi2 = np.sum(((np.log10(gobs) - np.log10(gpred)) / sig) ** 2)
    pri = ((lud - np.log10(0.5)) / 0.1) ** 2 + ((D - g0["D"]) / g0["eD"]) ** 2 \
        + ((inc - g0["Inc"]) / g0["eInc"]) ** 2
    if np.any(c[:, 6] > 0):
        pri += ((lub - np.log10(0.7)) / 0.1) ** 2
    else:
        pri += (lub / 0.1) ** 2  # バルジなし: 効かないので弱く固定
    return 0.5 * (chi2 + pri)


def hess(f, x, h):
    n = len(x)
    H = np.zeros((n, n))
    for i in range(n):
        for j in range(i, n):
            e_i, e_j = np.eye(n)[i] * h[i], np.eye(n)[j] * h[j]
            H[i, j] = H[j, i] = (f(x + e_i + e_j) - f(x + e_i - e_j) - f(x - e_i + e_j)
                                 + f(x - e_i - e_j)) / (4 * h[i] * h[j])
    return H


rows = []
for nm, c in sorted(cur.items()):
    g0 = gal[nm]
    if g0["Q"] > 2 or g0["Inc"] < 30:
        continue
    m = (c[:, 1] > 0) & (c[:, 2] > 0) & (c[:, 3] / c[:, 2] < 0.1)
    c = c[m]
    if len(c) < 5:
        continue
    f = lambda t: negpost(t, c, g0)  # noqa: E731
    best = None
    for la in (-10.4, -9.9, -9.4):
        x0 = np.array([la, np.log10(0.5), np.log10(0.7) if np.any(c[:, 6] > 0) else 0.0,
                       g0["D"], g0["Inc"]])
        r = minimize(f, x0, method="Nelder-Mead",
                     options=dict(maxiter=8000, xatol=1e-5, fatol=1e-6))
        if best is None or r.fun < best.fun:
            best = r
    t = best.x
    H = hess(f, t, np.array([1e-3, 1e-3, 1e-3, 1e-3 * t[3], 1e-2]))
    try:
        C = np.linalg.inv(H)
        e = float(np.sqrt(C[0, 0])) if C[0, 0] > 0 else np.nan
    except np.linalg.LinAlgError:
        e = np.nan
    gbar, gobs, ev, v = model_logg(t, c, g0)
    rows.append(dict(name=nm, la0=float(t[0]), e_la0=e, chi2=float(2 * best.fun), n=len(c),
                     min_lgbar=float(np.log10(gbar.min())), max_lgbar=float(np.log10(gbar.max())),
                     Vflat=g0["Vflat"], SBdisk=g0["SBdisk"], SBeff=g0["SBeff"],
                     L36=g0["L36"], MHI=g0["MHI"], Rdisk=g0["Rdisk"], T=g0["T"], fD=g0["fD"]))

for r in rows:  # 当てはめの悪い銀河は誤差を sqrt(chi2_nu) 倍に膨らませる（保守的）
    nu = max(r["n"] - 3, 1)
    r["e_la0_infl"] = r["e_la0"] * np.sqrt(max(1.0, r["chi2"] / nu))
if os.environ.get("INFLATE") == "1":
    for r in rows:
        r["e_la0"] = r["e_la0_infl"]
ok = [r for r in rows if np.isfinite(r["e_la0"]) and r["e_la0"] < 0.5]
la0 = np.array([r["la0"] for r in ok])
e = np.array([r["e_la0"] for r in ok])
w = 1 / e**2
mu = np.sum(w * la0) / np.sum(w)
chi2 = np.sum(((la0 - mu) / e) ** 2)
dof = len(ok) - 1
# 固有分散 tau を最尤で
from scipy.optimize import minimize_scalar  # noqa: E402

nll = lambda tau: 0.5 * np.sum((la0 - mu) ** 2 / (e**2 + tau**2) + np.log(e**2 + tau**2))  # noqa: E731
tau = minimize_scalar(nll, bounds=(0, 1), method="bounded").x
print(f"当てはめた銀河 {len(rows)}, 誤差が有限で <0.5 dex のもの {len(ok)}")
print(f"加重平均 log a0 = {mu:.3f}  (a0 = {10**mu:.3e} m/s^2)")
print(f"中央値 {np.median(la0):.3f},  16-84%: {np.percentile(la0,16):.3f} .. {np.percentile(la0,84):.3f}")
print(f"誤差の中央値 {np.median(e):.3f} dex")
print(f"普遍値との chi2/dof = {chi2:.1f}/{dof} = {chi2/dof:.2f}")
print(f"固有の散らばり tau (最尤) = {tau:.3f} dex")

# 何と相関するか
props = {
    "log Vflat": [np.log10(r["Vflat"]) if r["Vflat"] > 0 else np.nan for r in ok],
    "log SBdisk（中心面輝度）": [np.log10(r["SBdisk"]) for r in ok],
    "log L[3.6]": [np.log10(r["L36"]) for r in ok],
    "ガス比 MHI*1.33/(MHI*1.33+0.5L)": [1.33 * r["MHI"] / (1.33 * r["MHI"] + 0.5 * r["L36"]) for r in ok],
    "log Rdisk": [np.log10(r["Rdisk"]) for r in ok],
    "Hubble type": [r["T"] for r in ok],
    "データの最小 log g_bar": [r["min_lgbar"] for r in ok],
    "データの最大 log g_bar": [r["max_lgbar"] for r in ok],
    "距離法 (1=ハッブル流)": [float(r["fD"] == 1) for r in ok],
}
print("\n銀河ごとの log a0 と性質のスピアマン相関")
corr = {}
for k, v in props.items():
    v = np.array(v, float)
    mm = np.isfinite(v)
    rho, p = spearmanr(la0[mm], v[mm])
    corr[k] = [float(rho), float(p), int(mm.sum())]
    print(f"  {k:34s} rho={rho:+.3f}  p={p:.2g}  (n={mm.sum()})")

json.dump(dict(rows=rows, mean_la0=float(mu), chi2=float(chi2), dof=dof, tau=float(tau),
               corr=corr), open(os.path.join(HERE, f"results_a2_floor{FLOOR}_infl{os.environ.get('INFLATE','0')}.json"), "w"),
          ensure_ascii=False, indent=1)
