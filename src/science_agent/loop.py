"""研究開発を回すループ。4つの部品を1本につなぐ。

    文献から引く → 次の条件を決める → 実験する → 効いているか測る
      knowledge      design          runtime      audit

**エージェントの価値は、この順番を守ることにある。**
賢く条件を選ぶことではない。文献を見ずに始めれば同じ実験を踏み直し、
予算を見ずに回せば途中で止まり、基準線を置かなければ良し悪しを言えない。
"""

from __future__ import annotations

import random
from collections.abc import Callable
from dataclasses import dataclass, field

from .audit import Audit
from .design import Designer, Space, latin_hypercube
from .knowledge import Knowledge
from .runtime import Budget, BudgetExceeded, Runner, RunRecord


@dataclass
class Campaign:
    """1回の探索の全記録。"""

    records: list[RunRecord] = field(default_factory=list)
    avoided: list[dict[str, float]] = field(default_factory=list)
    citations: list[str] = field(default_factory=list)
    stopped: str = ""

    @property
    def observed(self) -> list[tuple[dict[str, float], float]]:
        return [(r.conditions, r.value) for r in self.records
                if r.ok and r.value is not None]


@dataclass
class ScienceAgent:
    """文献 → 計画 → 実験 → 点検 のループ。"""

    space: Space
    knowledge: Knowledge
    designer: Designer
    runner: Runner
    seed: int = 0

    def run(self, question: str, experiment: Callable[[dict[str, float]], float],
            rounds: int = 12) -> Campaign:
        rng = random.Random(self.seed)
        camp = Campaign()

        hits = self.knowledge.search(question, k=3)
        camp.citations = [n.source for n, _ in hits]
        camp.avoided = self.knowledge.tried_conditions(question, k=5)

        for _ in range(rounds):
            try:
                point, why = self.designer.suggest(camp.observed, camp.avoided, rng)
                rec = self.runner.run(experiment, point, source=why)
            except BudgetExceeded as exc:
                camp.stopped = str(exc)
                break
            camp.records.append(rec)
        return camp

    def audit(self, camp: Campaign, experiment: Callable[[dict[str, float]], float],
              baseline_runs: int | None = None) -> Audit:
        """無作為探索を同じ回数だけ回して、基準線にする。

        **これを省くと「良くなった」と言えない。**
        エージェントが動いたことと、成果が出たことは別。
        """
        n = baseline_runs or len(camp.records)
        rng = random.Random(self.seed + 7919)
        base: list[float] = []
        skipped: list[str] = []
        for point in latin_hypercube(self.space, max(1, n), rng):
            try:
                base.append(experiment(point))
            except BaseException as exc:  # noqa: BLE001 -- 基準線の失敗で本体を止めない
                # **黙って捨てない。**何回落ちたか分からないと、
                # 基準線が実は数点だけで作られていたことに気づけない。
                skipped.append(f"{type(exc).__name__}: {exc}")
        a = Audit(records=camp.records, baseline=base, baseline_skipped=skipped)
        a.run_checks()
        return a


def build(space: Space, notes, max_runs: int = 20, seed: int = 0,
          n_init: int = 4) -> ScienceAgent:
    """よく使う組み合わせを1行で作る。"""
    return ScienceAgent(
        space=space,
        knowledge=Knowledge(list(notes)).index(),
        designer=Designer(space, n_init=n_init, seed=seed),
        runner=Runner(budget=Budget(max_runs=max_runs)),
        seed=seed,
    )
