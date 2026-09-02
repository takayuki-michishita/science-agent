"""次にどの実験をするかを決める。実験計画とベイズ最適化の役割。

**最初はベイズ最適化を使わない。**手元に点が無いのに予測しても意味がない。
まず空間を張る点を置き、集まってから逐次に切り替える。

opt-playbook で測ったとおり、評価が安いなら無作為に多く打つほうが速い。
ここは「実験1回が高い」場面を想定しているので、逐次が効く。
"""

from __future__ import annotations

import math
import random
from dataclasses import dataclass, field


@dataclass
class Space:
    """探索する条件の範囲。名前つき。"""

    bounds: dict[str, tuple[float, float]]

    @property
    def names(self) -> list[str]:
        return list(self.bounds)

    def denorm(self, unit: list[float]) -> dict[str, float]:
        return {k: lo + u * (hi - lo)
                for u, (k, (lo, hi)) in zip(unit, self.bounds.items())}

    def norm(self, point: dict[str, float]) -> list[float]:
        return [(point[k] - lo) / (hi - lo) for k, (lo, hi) in self.bounds.items()]


def latin_hypercube(space: Space, n: int, rng: random.Random) -> list[dict[str, float]]:
    """各軸をn等分し、どの区間にも必ず1点入れる。無作為の偏りを構造的に消す。"""
    cols = []
    for _ in space.names:
        idx = list(range(n))
        rng.shuffle(idx)
        cols.append([(i + rng.random()) / n for i in idx])
    return [space.denorm([cols[d][i] for d in range(len(space.names))]) for i in range(n)]


@dataclass
class GP:
    """ガウス過程。予測と、その自信の無さを返す。"""

    length_scale: float = 0.35
    noise: float = 1e-4
    xs: list[list[float]] = field(default_factory=list)
    ys: list[float] = field(default_factory=list)
    _lo: list[list[float]] = field(default_factory=list)
    _alpha: list[float] = field(default_factory=list)
    _mean: float = 0.0

    def _k(self, a, b):
        d2 = sum((x - y) ** 2 for x, y in zip(a, b))
        return math.exp(-0.5 * d2 / self.length_scale ** 2)

    def fit(self, xs, ys):
        self.xs, self.ys = list(xs), list(ys)
        n = len(xs)
        self._mean = sum(ys) / n if n else 0.0
        k = [[self._k(xs[i], xs[j]) + (self.noise if i == j else 0.0) for j in range(n)]
             for i in range(n)]
        self._lo = _chol(k)
        self._alpha = _solve(self._lo, [y - self._mean for y in ys])
        return self

    def predict(self, x):
        if not self.xs:
            return 0.0, 1.0
        ks = [self._k(x, xi) for xi in self.xs]
        mu = self._mean + sum(a * b for a, b in zip(ks, self._alpha))
        v = _solve(self._lo, ks)
        var = max(1e-12, 1.0 - sum(a * b for a, b in zip(ks, v)))
        return mu, math.sqrt(var)


def _chol(a):
    n = len(a)
    lo = [[0.0] * n for _ in range(n)]
    for i in range(n):
        for j in range(i + 1):
            s = sum(lo[i][k] * lo[j][k] for k in range(j))
            lo[i][j] = math.sqrt(max(1e-12, a[i][i] - s)) if i == j else (a[i][j] - s) / lo[j][j]
    return lo


def _solve(lo, b):
    n = len(b)
    y = [0.0] * n
    for i in range(n):
        y[i] = (b[i] - sum(lo[i][k] * y[k] for k in range(i))) / lo[i][i]
    x = [0.0] * n
    for i in reversed(range(n)):
        x[i] = (y[i] - sum(lo[k][i] * x[k] for k in range(i + 1, n))) / lo[i][i]
    return x


def expected_improvement(mu: float, sd: float, best: float, xi: float = 0.01) -> float:
    """期待改善量。最大化。良さそうな所と、まだ見ていない所を釣り合わせる。"""
    if sd <= 1e-9:
        return 0.0
    z = (mu - best - xi) / sd
    cdf = 0.5 * (1.0 + math.erf(z / math.sqrt(2)))
    pdf = math.exp(-0.5 * z * z) / math.sqrt(2 * math.pi)
    return (mu - best - xi) * cdf + sd * pdf


def fit_gp(xs: list[list[float]], ys: list[float],
           scales=(0.12, 0.2, 0.3, 0.45)) -> GP:
    """相関距離をデータから選ぶ。1点抜き交差検証でいちばん当たるものを取る。

    **決め打ちにすると、探索と活用の釣り合いが崩れる。**
    実際、0.35 に固定していたとき、良い点を2つ見つけた後でも
    まだ見ていない中間点の「自信の無さ」が 0.6 残り、そこばかり選んでいた。
    見つけた山を詰めずに、いつまでも遠くを見に行く挙動になる。
    """
    if len(xs) < 3:
        return GP(length_scale=scales[len(scales) // 2]).fit(xs, ys)
    best, best_err = None, float("inf")
    for s in scales:
        err = 0.0
        for i in range(len(xs)):
            rest_x = xs[:i] + xs[i + 1:]
            rest_y = ys[:i] + ys[i + 1:]
            mu, _ = GP(length_scale=s).fit(rest_x, rest_y).predict(xs[i])
            err += (mu - ys[i]) ** 2
        if err < best_err:
            best, best_err = s, err
    return GP(length_scale=best).fit(xs, ys)


@dataclass
class Designer:
    """次の1点を決める。点が少ないうちは空間を張り、集まったら逐次に切り替える。"""

    space: Space
    n_init: int = 4
    candidates: int = 120
    seed: int = 0

    def suggest(self, observed: list[tuple[dict[str, float], float]],
                avoid: list[dict[str, float]] | None = None,
                rng: random.Random | None = None) -> tuple[dict[str, float], str]:
        rng = rng or random.Random(self.seed)
        if len(observed) < self.n_init:
            pool = latin_hypercube(self.space, self.n_init, rng)
            picked = pool[len(observed)]
            return picked, "実験計画（空間を張る）"

        xs = [self.space.norm(p) for p, _ in observed]
        ys = [v for _, v in observed]
        gp = fit_gp(xs, ys)
        best = max(ys)
        avoid_norm = [self.space.norm(a) for a in (avoid or [])]
        top, top_score = None, -math.inf
        for cand in latin_hypercube(self.space, self.candidates, rng):
            u = self.space.norm(cand)
            if any(math.dist(u, a) < 0.05 for a in avoid_norm):
                continue                       # 先行研究が試した点は踏まない
            mu, sd = gp.predict(u)
            score = expected_improvement(mu, sd, best)
            if score > top_score:
                top, top_score = cand, score
        return (top or latin_hypercube(self.space, 1, rng)[0]), "ベイズ最適化（逐次）"
