"""効いているかを測る。**エージェントを回したこと自体は成果ではない。**

比べる相手を必ず置く。無作為に条件を選んだ場合と比べて、
本当に少ない回数で良い結果に届いたかを見る。

agent-eval-harness と同じ姿勢。判定できなかった観点は
「問題なし」ではなく「見ていない」として残す。
"""

from __future__ import annotations

import statistics
from dataclasses import dataclass, field

from .runtime import RunRecord


@dataclass
class Check:
    name: str
    passed: bool
    covered: bool = True
    detail: str = ""

    @property
    def silent(self) -> bool:
        return not self.covered


@dataclass
class Audit:
    """1回の探索についての点検。"""

    records: list[RunRecord] = field(default_factory=list)
    baseline: list[float] = field(default_factory=list)
    baseline_skipped: list[str] = field(default_factory=list)
    checks: list[Check] = field(default_factory=list)

    @property
    def successes(self) -> list[RunRecord]:
        return [r for r in self.records if r.ok and r.value is not None]

    @property
    def best(self) -> float | None:
        vals = [r.value for r in self.successes]
        return max(vals) if vals else None

    @property
    def failure_rate(self) -> float:
        if not self.records:
            return 0.0
        return sum(1 for r in self.records if not r.ok) / len(self.records)

    def history(self) -> list[float]:
        """その時点までの最良値。収束の速さを見る。"""
        out, cur = [], float("-inf")
        for r in self.records:
            if r.ok and r.value is not None:
                cur = max(cur, r.value)
            out.append(cur)
        return out

    def run_checks(self) -> list[Check]:
        c: list[Check] = []

        if not self.baseline:
            c.append(Check("基準線との比較", False, covered=False,
                           detail="無作為探索を回していない。良し悪しを言えない"))
        else:
            mine = self.best
            base = max(self.baseline)
            skipped = (f"（無作為も {len(self.baseline_skipped)} 回落ちた）"
                       if self.baseline_skipped else "")
            c.append(Check("基準線との比較", mine is not None and mine > base,
                           detail=(f"エージェント {mine:.4f} / 無作為 {base:.4f}{skipped}"
                                   if mine is not None else "成功した実験が無い")))
            if len(self.baseline) < 3:
                c.append(Check("基準線の点数", False, covered=False,
                               detail=f"無作為が {len(self.baseline)} 点しか成功していない"))

        if len(self.records) < 5:
            c.append(Check("試行回数", False, covered=False,
                           detail=f"{len(self.records)} 回では傾向を言えない"))
        else:
            c.append(Check("試行回数", True, detail=f"{len(self.records)} 回"))

        c.append(Check("失敗率", self.failure_rate < 0.5,
                       detail=f"{self.failure_rate:.0%} が失敗"))

        vals = [r.value for r in self.successes]
        if len(vals) < 3:
            c.append(Check("結果のばらつき", False, covered=False,
                           detail="成功が3回未満で、ばらつきを測れない"))
        else:
            c.append(Check("結果のばらつき", True,
                           detail=f"中央値 {statistics.median(vals):.4f} / "
                                  f"最良 {max(vals):.4f} / 最悪 {min(vals):.4f}"))
        self.checks = c
        return c

    @property
    def silent_checks(self) -> list[Check]:
        """判定できなかった観点。**0件は「問題なし」ではない。**"""
        return [c for c in self.checks if c.silent]
