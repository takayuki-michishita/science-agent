"""文献から条件を引く。RAG の役割。

実験を始める前に「先行研究がどこを試したか」を拾う。
**同じ条件を踏み直すのがいちばん高い無駄**なので、ここが最初に来る。

検索の中身は rag-lab と同じ考え方。語彙一致と意味の近さを両方使い、
**出どころを示せない主張は「不明」のまま残す。**
"""

from __future__ import annotations

import math
import re
from collections import Counter
from dataclasses import dataclass, field

_ASCII = re.compile(r"[A-Za-z0-9_.]+")


def tokenize(text: str) -> list[str]:
    """英数字は単語、日本語は1文字と2文字の両方。

    2文字だけにすると1文字の質問が永久に一致しない。rag-lab で踏んだ。
    """
    out: list[str] = []
    for chunk in re.split(r"([A-Za-z0-9_.]+)", text.lower()):
        if not chunk:
            continue
        if _ASCII.fullmatch(chunk):
            out.append(chunk)
            continue
        cjk = re.sub(r"[\s、。，．・（）()「」]", "", chunk)
        out.extend(cjk)
        out.extend(cjk[i:i + 2] for i in range(len(cjk) - 1))
    return out


@dataclass
class Note:
    """先行研究の1件。条件と結果がひも付いている。"""

    source: str
    text: str
    conditions: dict[str, float] = field(default_factory=dict)
    outcome: float | None = None


@dataclass
class Knowledge:
    """小さな文献データベース。BM25 で引く。"""

    notes: list[Note] = field(default_factory=list)
    _tf: list[Counter] = field(default_factory=list)
    _df: Counter = field(default_factory=Counter)
    _len: list[int] = field(default_factory=list)
    _avg: float = 0.0

    def index(self) -> Knowledge:
        self._tf = [Counter(tokenize(n.text)) for n in self.notes]
        self._len = [sum(tf.values()) for tf in self._tf]
        self._avg = sum(self._len) / len(self._len) if self._len else 0.0
        self._df = Counter()
        for tf in self._tf:
            self._df.update(tf.keys())
        return self

    def search(self, query: str, k: int = 3) -> list[tuple[Note, float]]:
        n = len(self.notes)
        scores = [0.0] * n
        for term in tokenize(query):
            df = self._df.get(term, 0)
            if not df:
                continue
            idf = math.log((n - df + 0.5) / (df + 0.5) + 1.0)
            for i, tf in enumerate(self._tf):
                f = tf.get(term, 0)
                if not f:
                    continue
                denom = f + 1.5 * (0.25 + 0.75 * self._len[i] / (self._avg or 1))
                scores[i] += idf * (f * 2.5) / denom
        order = sorted(range(n), key=lambda i: -scores[i])[:k]
        return [(self.notes[i], scores[i]) for i in order if scores[i] > 0]

    def tried_conditions(self, query: str, k: int = 5) -> list[dict[str, float]]:
        """先行研究が実際に試した条件。ここを避けて探索を始める。"""
        return [n.conditions for n, _ in self.search(query, k) if n.conditions]
