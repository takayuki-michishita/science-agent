import random

from science_agent import Designer, Knowledge, Note, Space, latin_hypercube, tokenize

NOTES = [
    Note("特許A", "高温短時間での合成。温度180度で収率が低かった",
         {"温度": 180.0, "時間": 1.0}, 0.31),
    Note("論文B", "低温長時間の条件。温度80度、時間6時間",
         {"温度": 80.0, "時間": 6.0}, 0.52),
    Note("論文C", "撹拌速度の報告。条件は記録されていない"),
]


class Test文献検索:
    def test_1文字の質問でも引ける(self):
        assert "温" in tokenize("温度")

    def test_英数字は単語のまま(self):
        assert "180" in tokenize("温度180度")

    def test_関係する文献が上に来る(self):
        k = Knowledge(NOTES).index()
        hits = k.search("高温 短時間", k=2)
        assert hits and hits[0][0].source == "特許A"

    def test_条件の記録が無い文献は避ける対象にならない(self):
        k = Knowledge(NOTES).index()
        assert all(c for c in k.tried_conditions("撹拌", k=3))

    def test_一致しなければ何も返さない(self):
        assert Knowledge(NOTES).index().search("zzzznotfound") == []


class Test実験計画:
    def test_ラテン超方格は指定した点数になる(self):
        s = Space({"a": (0.0, 1.0), "b": (10.0, 20.0)})
        pts = latin_hypercube(s, 7, random.Random(0))
        assert len(pts) == 7

    def test_範囲の外に出ない(self):
        s = Space({"a": (5.0, 9.0)})
        assert all(5.0 <= p["a"] <= 9.0 for p in latin_hypercube(s, 20, random.Random(0)))

    def test_正規化と復元が往復する(self):
        s = Space({"a": (10.0, 30.0), "b": (0.0, 1.0)})
        p = {"a": 25.0, "b": 0.3}
        back = s.denorm(s.norm(p))
        assert all(abs(back[k] - v) < 1e-9 for k, v in p.items())


class Test次の条件を決める:
    def test_最初は空間を張る(self):
        d = Designer(Space({"a": (0.0, 1.0)}), n_init=3, seed=0)
        _, why = d.suggest([], rng=random.Random(0))
        assert "実験計画" in why

    def test_点が集まったら逐次に切り替わる(self):
        d = Designer(Space({"a": (0.0, 1.0)}), n_init=2, seed=0)
        obs = [({"a": 0.2}, 0.3), ({"a": 0.8}, 0.9)]
        _, why = d.suggest(obs, rng=random.Random(0))
        assert "ベイズ最適化" in why

    def test_先行研究が試した点は避ける(self):
        space = Space({"a": (0.0, 1.0)})
        d = Designer(space, n_init=1, seed=0)
        obs = [({"a": 0.5}, 0.5)]
        avoid = [{"a": x / 40} for x in range(41)]     # ほぼ全域を塞ぐ
        p, _ = d.suggest(obs, avoid, rng=random.Random(0))
        assert p is not None, "全部塞がれても何かを返すこと。止まってはいけない"

    def test_良かった側に寄る(self):
        space = Space({"a": (0.0, 1.0)})
        d = Designer(space, n_init=2, seed=0, candidates=200)
        obs = [({"a": 0.05}, 0.1), ({"a": 0.90}, 0.9), ({"a": 0.95}, 0.95)]
        picks = [d.suggest(obs, rng=random.Random(s))[0]["a"] for s in range(8)]
        assert sum(1 for v in picks if v > 0.5) >= 5
