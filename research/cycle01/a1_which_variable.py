"""解析1: 質量欠損はどの「バリオン側の変数」で決まっているのか。

問い（暗黙の前提の検証）:
  MOND も ΛCDM の経験則も「加速度」を支配変数として扱う。これは観測から
  選ばれたのか、それとも最初に置かれた前提なのか。
  対立候補:
    H_acc : D = g_obs/g_bar は g_bar のみの関数（加速度しきい値）
    H_Om  : D は 軌道角振動数 Omega_bar = sqrt(g_bar/R) の関数
            （マッハ的「宇宙の時間尺度 1/H0 との比」で慣性が変わる仮説）
    H_R   : D は 半径 R の関数（湯川型など長さスケールの修正）
    H_Phi : D は V_bar^2（ポテンシャルの深さの代理）の関数
    H_Sig : D は 局所の恒星面密度の関数

方法: log D を log x の4次多項式で当てはめ、銀河単位の10分割交差検証で
      予測誤差（RMS, dex）を比べる。同じ銀河の点が訓練と試験に跨がらない。
      さらに g_bar を入れた上で2つ目の変数を足すと予測が改善するかも見る。
"""
from __future__ import annotations

import json
import os

import numpy as np
from scipy.optimize import minimize_scalar

from sparc_lib import HERE, rar, points

rng = np.random.default_rng(20261212)
P = points()
gb, go, R = P["gbar"], P["gobs"], P["R"]
name = P["name"]
logD = np.log10(go / gb)
gal_ids = np.unique(name)
fold_of_gal = {g: i % 10 for i, g in enumerate(rng.permutation(gal_ids))}
fold = np.array([fold_of_gal[n] for n in name])

print(f"点数 {len(gb)}, 銀河数 {len(gal_ids)}")

# --- 1) 全体の RAR 当てはめ（a0 を求める）
def loss(la0):
    return np.sum((np.log10(go) - np.log10(rar(gb, 10**la0))) ** 2)

r = minimize_scalar(loss, bounds=(-11, -9), method="bounded")
a0 = 10**r.x
res_rar = np.log10(go) - np.log10(rar(gb, a0))
print(f"a0 = {a0:.3e} m/s^2,  RAR 残差 RMS = {res_rar.std():.4f} dex")

# --- 2) 単変数の比較
Om = np.sqrt(gb / (R * 3.0857e19))  # s^-1
SBstar = np.clip(P["SBd"] * 0.5, 1e-3, None)  # M_sun/pc^2 (Υ=0.5)
cands = {
    "g_bar（加速度）": np.log10(gb),
    "Omega_bar（角振動数）": np.log10(Om),
    "R（半径）": np.log10(R),
    "V_bar^2（ポテンシャル代理）": np.log10(P["Vbar2"]),
    "Sigma_star（局所恒星面密度）": np.log10(SBstar),
}


def design(cols, deg=4):
    X = [np.ones_like(cols[0])]
    for c in cols:
        z = c
        for d in range(1, deg + 1):
            X.append(z**d)
    return np.vstack(X).T


def cv_rms(cols, y=logD, deg=4, extra_lin=None):
    pred = np.empty_like(y)
    for k in range(10):
        tr, te = fold != k, fold == k
        cc = [(c - c[tr].mean()) / c[tr].std() for c in cols]
        X = design(cc, deg)
        if extra_lin is not None:
            e = [(c - c[tr].mean()) / c[tr].std() for c in extra_lin]
            X = np.hstack([X, np.vstack(e).T])
        beta, *_ = np.linalg.lstsq(X[tr], y[tr], rcond=None)
        pred[te] = X[te] @ beta
    return float(np.sqrt(np.mean((y - pred) ** 2)))


out = {"n_points": int(len(gb)), "n_gal": int(len(gal_ids)), "a0": a0,
       "rar_rms": float(res_rar.std()), "single": {}, "added_to_gbar": {}}
print("\n単変数で log D を予測（交差検証 RMS, dex）")
for k, v in cands.items():
    s = cv_rms([v])
    out["single"][k] = s
    print(f"  {k:32s} {s:.4f}")
null = cv_rms([rng.normal(size=len(gb))])
out["single"]["乱数（基準線）"] = null
print(f"  {'乱数（基準線）':32s} {null:.4f}   全分散 {logD.std():.4f}")

print("\ng_bar の後に1変数を線形に足したときの交差検証 RMS")
base = cv_rms([cands["g_bar（加速度）"]])
for k, v in cands.items():
    if k.startswith("g_bar"):
        continue
    s = cv_rms([cands["g_bar（加速度）"]], extra_lin=[v])
    out["added_to_gbar"][k] = s
    print(f"  + {k:30s} {s:.4f}  (基準 {base:.4f}, 差 {s-base:+.4f})")

# --- 3) 残差と変数の相関（銀河をまとめたブートストラップで信頼区間）
print("\nRAR 残差と各変数の相関（銀河単位ブートストラップ 95%区間）")
out["resid_corr"] = {}
idx_by_gal = {g: np.where(name == g)[0] for g in gal_ids}
for k, v in cands.items():
    cs = []
    for _ in range(400):
        gs = rng.choice(gal_ids, len(gal_ids))
        ii = np.concatenate([idx_by_gal[g] for g in gs])
        cs.append(np.corrcoef(res_rar[ii], v[ii])[0, 1])
    c0 = np.corrcoef(res_rar, v)[0, 1]
    lo, hi = np.percentile(cs, [2.5, 97.5])
    out["resid_corr"][k] = [float(c0), float(lo), float(hi)]
    print(f"  {k:32s} r={c0:+.3f}  [{lo:+.3f}, {hi:+.3f}]")

# --- 4) 「固定角振動数で遷移する」マッハ型仮説の自然さ
H0 = 70e3 / 3.0857e22
trans = np.abs(np.log10(gb / a0)) < 0.15
print(f"\n遷移域 (g_bar≈a0) での Omega/H0 の分布: 中央値 {np.median(Om[trans]/H0):.0f}, "
      f"16-84% {np.percentile(Om[trans]/H0,16):.0f}-{np.percentile(Om[trans]/H0,84):.0f}")
out["Omega_over_H0_at_transition"] = [float(np.percentile(Om[trans] / H0, p)) for p in (16, 50, 84)]

json.dump(out, open(os.path.join(HERE, "results_a1.json"), "w"), ensure_ascii=False, indent=1)

# --- 5) 支配変数を g_bar * R^alpha の族で探す
#   alpha=0: 加速度, alpha=-1: Omega^2, alpha=+1: V_bar^2, 大きな|alpha|: 半径
alphas = np.round(np.arange(-1.0, 1.001, 0.05), 3)
lg, lR = np.log10(gb), np.log10(R)
scan = [cv_rms([lg + a * lR]) for a in alphas]
best = alphas[int(np.argmin(scan))]
print("\ng_bar*R^alpha 族の交差検証 RMS")
for a, s in zip(alphas[::4], scan[::4]):
    print(f"  alpha={a:+.2f}  {s:.4f}")
print(f"  最良 alpha = {best:+.2f}")


def best_alpha(ii):
    fine = np.arange(-0.4, 0.401, 0.02)
    ss = []
    for a in fine:
        X = design([(lg[ii] + a * lR[ii] - (lg[ii] + a * lR[ii]).mean())])
        beta, *_ = np.linalg.lstsq(X, logD[ii], rcond=None)
        ss.append(np.mean((logD[ii] - X @ beta) ** 2))
    return fine[int(np.argmin(ss))]


boot = []
for _ in range(300):
    gs = rng.choice(gal_ids, len(gal_ids))
    ii = np.concatenate([idx_by_gal[g] for g in gs])
    boot.append(best_alpha(ii))
lo, hi = np.percentile(boot, [2.5, 97.5])
print(f"  銀河ブートストラップ 95%区間: alpha in [{lo:+.2f}, {hi:+.2f}]")
out["alpha_scan"] = dict(alpha=alphas.tolist(), cv_rms=scan, best=float(best),
                         boot95=[float(lo), float(hi)])

# 恒星の M/L を変えても結論が保たれるか
for ud in (0.3, 0.7):
    Q = points(ups_d=ud, ups_b=ud * 1.4)
    if len(Q["gbar"]) != len(gb):
        print(f"  (Υ_d={ud}: 点数が変わるため別計算)")
    lgq, lRq = np.log10(Q["gbar"]), np.log10(Q["R"])
    yq = np.log10(Q["gobs"] / Q["gbar"])
    fq = np.array([fold_of_gal[n] for n in Q["name"]])
    ss = []
    for a in alphas:
        x = lgq + a * lRq
        pred = np.empty_like(yq)
        for k in range(10):
            tr, te = fq != k, fq == k
            X = design([(x - x[tr].mean()) / x[tr].std()])
            beta, *_ = np.linalg.lstsq(X[tr], yq[tr], rcond=None)
            pred[te] = X[te] @ beta
        ss.append(np.sqrt(np.mean((yq - pred) ** 2)))
    print(f"  Υ_d={ud}: 最良 alpha = {alphas[int(np.argmin(ss))]:+.2f}, RMS {min(ss):.4f}")
    out["alpha_scan"][f"best_ups{ud}"] = float(alphas[int(np.argmin(ss))])

json.dump(out, open(os.path.join(HERE, "results_a1.json"), "w"), ensure_ascii=False, indent=1)
