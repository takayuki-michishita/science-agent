import pytest

from science_agent import Audit, Budget, BudgetExceeded, Kind, Runner, RunRecord, classify


class Test失敗の分類:
    def test_待てば直るもの(self):
        assert classify(TimeoutError()) is Kind.TRANSIENT

    def test_待っても直らないもの(self):
        assert classify(ValueError()) is Kind.STRUCTURAL
        assert classify(FileNotFoundError()) is Kind.STRUCTURAL

    def test_分からないものは止める側に倒す(self):
        assert classify(Exception("謎")) is Kind.STRUCTURAL


class Test予算:
    def test_使う前に判定する(self):
        b = Budget(max_runs=0)
        assert b.would_exceed() is not None, "事後判定だと上限0でも1回動いてしまう"

    def test_上限を超えたら実験しない(self):
        calls = {"n": 0}

        def exp(c):
            calls["n"] += 1
            return 1.0

        r = Runner(budget=Budget(max_runs=0))
        with pytest.raises(BudgetExceeded):
            r.run(exp, {"a": 1.0})
        assert calls["n"] == 0

    def test_上限が無ければ止まらない(self):
        Runner(budget=Budget()).run(lambda c: 1.0, {"a": 1.0})


class Test実行:
    def test_一時的な失敗は再試行して成功する(self):
        n = {"i": 0}

        def flaky(c):
            n["i"] += 1
            if n["i"] < 3:
                raise TimeoutError("応答なし")
            return 0.7

        rec = Runner(max_attempts=4).run(flaky, {"a": 1.0})
        assert rec.ok and rec.tries == 3

    def test_構造的な失敗は1回で諦める(self):
        n = {"i": 0}

        def broken(c):
            n["i"] += 1
            raise ValueError("装置の上限超え")

        rec = Runner(max_attempts=5).run(broken, {"a": 1.0})
        assert not rec.ok and n["i"] == 1

    def test_失敗しても記録は残る(self):
        rec = Runner(max_attempts=2).run(
            lambda c: (_ for _ in ()).throw(TimeoutError("x")), {"a": 1.0})
        assert not rec.ok and rec.conditions == {"a": 1.0}


class Test点検:
    def test_基準線が無ければ判定できない(self):
        a = Audit(records=[RunRecord({"a": 1.0}, 0.5)])
        a.run_checks()
        names = [c.name for c in a.silent_checks]
        assert "基準線との比較" in names, "比べる相手が無いのに合格にしてはいけない"

    def test_基準線があれば比較できる(self):
        a = Audit(records=[RunRecord({"a": 1.0}, 0.9)], baseline=[0.5, 0.6])
        a.run_checks()
        cmp = next(c for c in a.checks if c.name == "基準線との比較")
        assert cmp.covered and cmp.passed

    def test_試行が少なければ傾向を言わない(self):
        a = Audit(records=[RunRecord({"a": 1.0}, 0.5)], baseline=[0.1])
        a.run_checks()
        assert any(c.name == "試行回数" and c.silent for c in a.checks)

    def test_失敗率を数える(self):
        a = Audit(records=[RunRecord({}, 1.0), RunRecord({}, None, ok=False)])
        assert a.failure_rate == 0.5

    def test_最良値の推移は下がらない(self):
        a = Audit(records=[RunRecord({}, 0.2), RunRecord({}, 0.8), RunRecord({}, 0.5)])
        h = a.history()
        assert h == sorted(h)
