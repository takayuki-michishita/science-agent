"""実行制御。1回の実験が失敗しても、全体を止めない。

実験は落ちる。装置が応答しない、値が範囲外で返る、単位が違う。
**そのたびに最初からやり直すのは、実験そのものより高くつく。**

agent-runtime と同じ考え方。失敗を一時的と構造的に分け、
待っても直らないものにはリトライを使わない。予算は使う前に判定する。
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from enum import Enum
from typing import Any


class Kind(Enum):
    TRANSIENT = "transient"
    STRUCTURAL = "structural"


class BudgetExceeded(RuntimeError):
    """実験の回数か費用の上限に達した。失敗ではなく、設計どおりの停止。"""


_TRANSIENT = (TimeoutError, ConnectionError, BlockingIOError)
_STRUCTURAL = (FileNotFoundError, PermissionError, TypeError, KeyError, ValueError)


def classify(exc: BaseException) -> Kind:
    if isinstance(exc, _TRANSIENT):
        return Kind.TRANSIENT
    if isinstance(exc, _STRUCTURAL):
        return Kind.STRUCTURAL
    return Kind.STRUCTURAL      # 分からないものは止める側に倒す


@dataclass
class Budget:
    """実験の回数と費用の上限。**使う前に判定する。**

    事後に判定すると、上限0でも1回は実験が走ってしまう。
    材料を消費する実験では、その1回が取り返しのつかない損になる。
    """

    max_runs: int | None = None
    max_cost: float | None = None
    runs: int = 0
    cost: float = 0.0

    def would_exceed(self, cost: float = 0.0) -> str | None:
        if self.max_runs is not None and self.runs + 1 > self.max_runs:
            return f"実験回数の上限 {self.max_runs} に達した"
        if self.max_cost is not None and self.cost + cost > self.max_cost:
            return f"費用の上限 {self.max_cost} を超える（{self.cost} + {cost}）"
        return None

    def spend(self, cost: float = 0.0) -> None:
        self.runs += 1
        self.cost += cost


@dataclass
class RunRecord:
    """1回の実験の記録。効いているかを後で測るために残す。"""

    conditions: dict[str, float]
    value: float | None = None
    ok: bool = True
    tries: int = 1
    reason: str = ""
    source: str = ""


@dataclass
class Runner:
    """実験を実行する。一時的な失敗だけ待って再試行する。"""

    budget: Budget = field(default_factory=Budget)
    max_attempts: int = 3
    cost_per_run: float = 1.0
    sleep: Callable[[float], None] | None = None

    def run(self, experiment: Callable[[dict[str, float]], float],
            conditions: dict[str, float], source: str = "") -> RunRecord:
        over = self.budget.would_exceed(self.cost_per_run)
        if over:
            raise BudgetExceeded(over)

        last: BaseException | None = None
        for attempt in range(1, self.max_attempts + 1):
            try:
                value = experiment(conditions)
            except BaseException as exc:  # noqa: BLE001 -- 分類して判断する
                last = exc
                if classify(exc) is Kind.STRUCTURAL:
                    self.budget.spend(self.cost_per_run)
                    return RunRecord(conditions, None, False, attempt,
                                     f"構造的な失敗: {type(exc).__name__}: {exc}", source)
                if attempt == self.max_attempts:
                    break
                if self.sleep:
                    self.sleep(0.5 * attempt)
                continue
            self.budget.spend(self.cost_per_run)
            return RunRecord(conditions, value, True, attempt, "", source)

        self.budget.spend(self.cost_per_run)
        return RunRecord(conditions, None, False, self.max_attempts,
                         f"再試行しても直らず: {type(last).__name__}", source)


def _unused(x: Any) -> Any:
    return x
