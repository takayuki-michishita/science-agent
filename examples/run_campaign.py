"""研究開発を回すエージェントを動かし、効いているかを測る。

    python examples/run_campaign.py

**エージェントを回したこと自体は成果ではありません。**
無作為に条件を選んだ場合と比べて、はじめて良し悪しが言えます。
"""

from __future__ import annotations

import math
import random
import statistics
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from science_agent import Note, Space, build, latin_hypercube

NL = "\n"

SPACE = Space({"温度": (60.0, 220.0), "時間": (0.5, 8.0), "濃度": (0.01, 0.5)})

NOTES = [
    Note("特許A", "高温短時間での合成。温度180度、時間1時間で収率が低かった",
         {"温度": 180.0, "時間": 1.0, "濃度": 0.1}, 0.31),
    Note("論文B", "低温長時間の条件を検討。温度80度、時間6時間。収率は中程度",
         {"温度": 80.0, "時間": 6.0, "濃度": 0.2}, 0.52),
    Note("論文C", "濃度を上げると副反応が増える。濃度0.45では収率が落ちた",
         {"温度": 140.0, "時間": 3.0, "濃度": 0.45}, 0.28),
    Note("論文D", "撹拌速度の影響を調べた報告。収率との関係は弱い", {}, None),
]


def experiment(conditions: dict[str, float]) -> float:
    """実験の代わり。真の最適は 温度130度・時間4時間・濃度0.18。

    **エージェントはこの式を知りません。**条件を渡すと数字が返るだけです。
    """
    t = (conditions["温度"] - 130) / 60
    h = (conditions["時間"] - 4) / 3
    x = (conditions["濃度"] - 0.18) / 0.15
    return math.exp(-(t * t + h * h + x * x) / 2) * 0.9 + 0.05


_FLAKY = random.Random(11)


def flaky_experiment(conditions: dict[str, float]) -> float:
    """たまに装置が応答しない実験。一時的な失敗と構造的な失敗の両方が起きる。"""
    if conditions["温度"] > 190:
        raise ValueError("温度が装置の上限を超えている")     # 構造的。待っても直らない
    if _FLAKY.random() < 0.35:
        raise TimeoutError("装置が応答しない")               # 一時的。待てば直る
    return experiment(conditions)


print("# 1. 4段のループ" + NL)
print("文献から引く → 次の条件を決める → 実験する → 効いているか測る" + NL)
agent = build(SPACE, NOTES, max_runs=20, seed=0)
camp = agent.run("収率を上げる条件", experiment, rounds=18)

print(f"引用した文献: {', '.join(camp.citations)}")
print(f"先行研究が試した条件を {len(camp.avoided)} 件、探索から外しました" + NL)
print("**同じ条件を踏み直すのが、いちばん高い無駄です。**" + NL)

print("| 回 | 決め方 | 温度 | 時間 | 濃度 | 収率 |")
print("|---|---|---|---|---|---|")
for i, r in enumerate(camp.records[:8], 1):
    c = r.conditions
    v = f"{r.value:.4f}" if r.value is not None else "失敗"
    print(f"| {i} | {r.source} | {c['温度']:.0f} | {c['時間']:.1f} | {c['濃度']:.3f} | {v} |")
print("| … | | | | | |")
best = max((r.value for r in camp.records if r.value is not None), default=0.0)
print(NL + f"最良の収率: **{best:.4f}**（真の最適は 0.9500）" + NL)

print("# 2. 効いているかを測る" + NL)
audit = agent.audit(camp, experiment)
print("| 観点 | 判定 | 中身 |")
print("|---|---|---|")
for c in audit.checks:
    mark = "**見ていない**" if c.silent else ("OK" if c.passed else "**NG**")
    print(f"| {c.name} | {mark} | {c.detail} |")
if audit.silent_checks:
    print(NL + "⚠ 「見ていない」は「問題なし」ではありません。測れていないだけです。")
print()

print("# 3. 実験回数によって結論が変わる" + NL)
print("シードを12通り変えて、無作為探索と比べます。" + NL)
print("| 実験回数 | エージェントの勝ち | 差の中央値 |")
print("|---|---|---|")
for rounds in (8, 12, 16, 24):
    wins, diffs = 0, []
    for s in range(12):
        ag = build(SPACE, NOTES, max_runs=rounds + 2, seed=s)
        c = ag.run("収率を上げる条件", experiment, rounds=rounds)
        b = max((r.value for r in c.records if r.value is not None), default=0.0)
        rng = random.Random(s + 5000)
        rb = max(experiment(p) for p in latin_hypercube(SPACE, rounds, rng))
        diffs.append(b - rb)
        wins += b > rb
    tag = (" ← **無作為に負ける**" if wins < 6
           else (" ← 互角。差が無い" if wins <= 6 else ""))
    print(f"| {rounds}回 | {wins}/12 | {statistics.median(diffs):+.4f}{tag} |")

print(NL + "**8回では無作為と互角です。**最初の4回を空間を張るのに使うので、")
print("ベイズ最適化が働くのが実質4回しかなく、差が出ません。")
print("12回を超えると差がはっきりします。" + NL)
print("⚠ 8回だけ試して「効かない」と判断すると、ここで誤ります。")
print("**手法の良し悪しは、条件を変えて測らないと言えません。**")
print("逆に、24回の結果だけを見せて「よく効く」と言うのも同じ誤りです。" + NL)

print("# 4. 実験が落ちても止まらない" + NL)
agent2 = build(SPACE, NOTES, max_runs=20, seed=1)
camp2 = agent2.run("収率を上げる条件", flaky_experiment, rounds=18)
failed = [r for r in camp2.records if not r.ok]
print(f"実験 {len(camp2.records)} 回のうち {len(failed)} 回が失敗。**ループは止まりません。**" + NL)
if failed:
    print("| 理由 | 再試行 |")
    print("|---|---|")
    for r in failed[:4]:
        print(f"| {r.reason[:44]} | {r.tries}回 |")
    print(NL + "**構造的な失敗（温度が装置の上限超え）は1回で諦めます。**")
    print("待っても直らないものに再試行を使いません。")
print(NL + f"停止した理由: {camp2.stopped or '（最後まで回った）'}")
