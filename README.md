# science-agent

**研究開発を回すエージェント。文献・計画・実験・点検の4段。依存パッケージはゼロです。**
An agent that runs an R&D loop: cite, design, execute, audit. Zero dependencies.

```bash
git clone https://github.com/takayuki-michishita/science-agent
cd science-agent
python examples/run_campaign.py     # pip install は要りません
```

---

## 4段のループ

```
文献から引く  →  次の条件を決める  →  実験する  →  効いているか測る
 knowledge        design             runtime      audit
```

**エージェントの価値は、この順番を守ることにあります。**賢く条件を選ぶことではありません。

- 文献を見ずに始めれば、**先行研究と同じ条件を踏み直します**。いちばん高い無駄です
- 点が無いうちにベイズ最適化を使っても、予測する材料がありません
- 予算を見ずに回せば、途中で止まります
- 基準線を置かなければ、**良くなったのかどうかを言えません**

---

## 動かすとこうなります

```
引用した文献: 論文C, 論文B, 論文D
先行研究が試した条件を 3 件、探索から外しました

| 回 | 決め方 | 温度 | 時間 | 濃度 | 収率 |
|---|---|---|---|---|---|
| 1 | 実験計画（空間を張る） | 150 | 1.6 | 0.498 | 0.1147 |
| 4 | 実験計画（空間を張る） | 123 | 4.7 | 0.120 | 0.8507 |
| 5 | ベイズ最適化（逐次） | ... |
```

点が4つ集まるまでは空間を張り、そこから逐次に切り替わります。

---

## 効いているかを測る

**エージェントを回したこと自体は成果ではありません。**

| 観点 | 判定 |
|---|---|
| 基準線との比較 | エージェント 0.8606 / 無作為 0.8265 |
| 試行回数 | 18 回 |
| 失敗率 | 0% |
| 結果のばらつき | 中央値 0.3058 / 最良 0.8606 / 最悪 0.0824 |

基準線を回していなければ、その欄は **「見ていない」** と出ます。合格にはしません。
無作為が3点しか成功していなければ、それも「見ていない」に落とします。
**0件は「問題なし」ではありません。**

---

## 実験回数によって結論が変わる

シードを12通り変えて、無作為探索と比べました。

| 実験回数 | エージェントの勝ち | 差の中央値 |
|---|---|---|
| 8回 | 6/12 | −0.0052 ← 互角。差が無い |
| 12回 | 10/12 | **+0.1273** |
| 16回 | 11/12 | +0.0710 |
| 24回 | 12/12 | +0.0701 |

**8回では互角です。**最初の4回を空間を張るのに使うので、逐次が働くのが実質4回しかありません。

⚠ 8回だけ試して「効かない」と判断すると、ここで誤ります。
**逆に、24回の結果だけを見せて「よく効く」と言うのも同じ誤りです。**

---

## 実験が落ちても止まらない

実験は落ちます。装置が応答しない、値が範囲外、単位が違う。

```
実験 18 回のうち 6 回が失敗。ループは止まりません。

| 理由 | 再試行 |
|---|---|
| 構造的な失敗: ValueError: 温度が装置の上限を超えている | 1回 |
| 再試行しても直らず: TimeoutError | 3回 |
```

**構造的な失敗は1回で諦めます。**待っても直らないものに再試行を使いません。
予算は**使う前に**判定します。事後だと、上限0でも1回は実験が走ってしまいます。
材料を消費する実験では、その1回が取り返しのつかない損になります。

---

## 作って分かったこと

### ガウス過程の相関距離を決め打ちにすると、探索に振れすぎる

0.35 に固定していたとき、良い点を2つ見つけた後でも、
**まだ見ていない中間点の「自信の無さ」が 0.6 残り、そこばかり選んでいました。**
見つけた山を詰めずに、いつまでも遠くを見に行く挙動です。

1点抜き交差検証で相関距離を選ぶようにしたところ、
12回での勝率が 9/12 から 10/12、差の中央値が +0.038 から **+0.127** になりました。

**探索と活用の釣り合いは、獲得関数だけで決まりません。**
その手前の、当てはめの設定で決まっている部分があります。

### 基準線の失敗を黙って捨てていた

無作為探索を回すとき、失敗した点を `continue` で飛ばしていました。
**何回落ちたか分からないと、基準線が実は数点だけで作られていたことに気づけません。**
いまは回数を記録し、成功が3点未満なら「基準線の点数」を「見ていない」に落とします。

---

## この4段は、別々のリポジトリで作った部品です

| 段 | 元になった考え方 |
|---|---|
| 文献から引く | [rag-lab](https://github.com/takayuki-michishita/rag-lab) — 語彙一致と意味、出どころを示せないものは「不明」のまま残す |
| 次の条件を決める | [opt-playbook](https://github.com/takayuki-michishita/opt-playbook) — 実験計画とベイズ最適化の使い分け |
| 実験する | [agent-runtime](https://github.com/takayuki-michishita/agent-runtime) — 一時的な失敗と構造的な失敗を分ける、予算は使う前に判定 |
| 効いているか測る | [agent-eval-harness](https://github.com/takayuki-michishita/agent-eval-harness) — 判定できなかった観点は「見ていない」として残す |

**部品を作ってから組んでいます。**逆順ではありません。

---

## English

An agent that runs an R&D loop — **cite, design, execute, audit** — assembled from components
built in four earlier repositories. Zero dependencies.

The value is in the ordering, not in clever search. Skip the literature and you repeat
experiments that have already been run. Run Bayesian optimisation with no observations and
there is nothing to predict from. Skip the budget and the campaign stops halfway. Skip the
baseline and you cannot say whether anything improved.

Two findings from building it:

- **A fixed GP length scale pushed the search toward exploration forever.** With two good
  points found, an unexplored midpoint still carried 0.6 uncertainty and kept winning the
  acquisition. Choosing the length scale by leave-one-out CV moved the median gain over random
  search from +0.038 to **+0.127**. Exploration/exploitation balance is not decided by the
  acquisition function alone.
- **Baseline failures were being silently skipped.** Without counting them you cannot notice
  that your "baseline" was built from three points.

And the headline caveat: at 8 experiments the agent ties random search (6/12); at 24 it wins
12/12. **Showing only the 24-run result would be as misleading as concluding from the 8-run
one.**

---

## Author

道下 孝之 / Takayuki Michishita — Tokyo, Japan

製造業を中心に、AIの実装から運用まで。現役でコードを書いています。
関連: [agent-eval-harness](https://github.com/takayuki-michishita/agent-eval-harness) ／ [rag-lab](https://github.com/takayuki-michishita/rag-lab) ／ [agent-runtime](https://github.com/takayuki-michishita/agent-runtime) ／ [opt-playbook](https://github.com/takayuki-michishita/opt-playbook) ／ [gnn-molecules](https://github.com/takayuki-michishita/gnn-molecules) ／ [tabular-baseline](https://github.com/takayuki-michishita/tabular-baseline) ／ [vit-inspection](https://github.com/takayuki-michishita/vit-inspection) ／ [drl-market-sim](https://github.com/takayuki-michishita/drl-market-sim) ／ [neural-operator-lab](https://github.com/takayuki-michishita/neural-operator-lab)

MIT License.
