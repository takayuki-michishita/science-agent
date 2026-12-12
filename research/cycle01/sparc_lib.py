"""SPARC 読み込みと共通量の計算（研究サイクル1）。

データ: Lelli, McGaugh & Schombert (2016, AJ 152, 157) の公開表
  data/SPARC_Lelli2016c.mrt, data/MassModels_Lelli2016c.mrt
単位換算: (km/s)^2/kpc -> m/s^2 は 1e6 / 3.0857e19
"""
from __future__ import annotations

import os

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
KMS2_PER_KPC = 1e6 / 3.0857e19  # m/s^2
KPC = 3.0857e19  # m
UPS_DISK, UPS_BUL = 0.5, 0.7  # Lelli+2017 の標準値 [3.6] M/L


def _f(s):
    s = s.strip()
    return float(s) if s else np.nan


def load_galaxies():
    rows = {}
    with open(os.path.join(HERE, "data", "SPARC_Lelli2016c.mrt")) as fh:
        lines = fh.read().splitlines()
    # データ行: 先頭11文字が名前、末尾に参照。区切り線の後から
    start = max(i for i, l in enumerate(lines) if l.startswith("-----")) + 1
    keys = ["T", "D", "eD", "fD", "Inc", "eInc", "L36", "eL36", "Reff", "SBeff",
            "Rdisk", "SBdisk", "MHI", "RHI", "Vflat", "eVflat", "Q"]
    for l in lines[start:]:
        p = l.split()
        if len(p) < 18:
            continue
        d = dict(zip(keys, map(float, p[1:18])))
        d["T"], d["fD"], d["Q"] = int(d["T"]), int(d["fD"]), int(d["Q"])
        rows[p[0]] = d
    return rows


def load_curves():
    cur = {}
    with open(os.path.join(HERE, "data", "MassModels_Lelli2016c.mrt")) as fh:
        lines = fh.read().splitlines()
    start = max(i for i, l in enumerate(lines) if l.startswith("-----")) + 1
    for l in lines[start:]:
        p = l.split()
        if len(p) < 9:
            continue
        name = p[0]
        vals = list(map(float, p[1:9]))
        cur.setdefault(name, []).append(vals)
    return {k: np.array(v) for k, v in cur.items()}  # D R Vobs eV Vgas Vdisk Vbul SBdisk


def points(min_inc=30.0, max_q=2, max_rel_err=0.1, ups_d=UPS_DISK, ups_b=UPS_BUL):
    """Lelli+2017 と同じ品質カットで RAR の点を返す。"""
    gal = load_galaxies()
    cur = load_curves()
    out = []
    for gi, (name, c) in enumerate(sorted(cur.items())):
        g = gal[name]
        if g["Q"] > max_q or g["Inc"] < min_inc:
            continue
        D, R, V, eV, Vg, Vd, Vb, SBd = c.T
        m = (R > 0) & (V > 0) & (eV / V < max_rel_err)
        if m.sum() == 0:
            continue
        Vbar2 = np.abs(Vg) * Vg + ups_d * Vd**2 + ups_b * Vb**2
        mm = m & (Vbar2 > 0)
        for j in np.where(mm)[0]:
            out.append((name, R[j], V[j], eV[j], Vg[j], Vd[j], Vb[j], Vbar2[j], SBd[j]))
    names = np.array([o[0] for o in out])
    a = np.array([o[1:] for o in out], dtype=float)
    R, V, eV, Vg, Vd, Vb, Vbar2, SBd = a.T
    gobs = V**2 / R * KMS2_PER_KPC
    gbar = Vbar2 / R * KMS2_PER_KPC
    return dict(name=names, R=R, V=V, eV=eV, Vg=Vg, Vd=Vd, Vb=Vb, Vbar2=Vbar2,
                SBd=SBd, gobs=gobs, gbar=gbar, gal=gal, curves=cur)


def rar(gbar, a0):
    """McGaugh+2016 の当てはめ関数 g_obs = g_bar / (1 - exp(-sqrt(g_bar/a0)))."""
    x = np.sqrt(gbar / a0)
    return gbar / (-np.expm1(-x))
