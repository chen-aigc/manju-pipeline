# -*- coding: utf-8 -*-
"""SimHash 文本指纹：做近似去重。

问题：
    rolling_summary 只保留最近 N 条，但同一个事件会被反复记录。
    「林越受伤」「林越又被砍了一刀」「林越身上有新的伤」——
    三条摘要在语义上高度重叠，全塞进上下文纯属浪费预算。

方案：
    SimHash 把任意长度文本压成 64 位指纹，
    两个指纹的汉明距离 <= 3 就认为内容近似重复。

为什么不用完全相等的字符串比对：
    摘要每次由模型重新生成，措辞不会一模一样，
    但表达的是同一件事。逐字比对一个也去不掉。

为什么自己写而不是装 datasketch：
    这个算法 60 行就能写完，零依赖。
    而且去重只是预处理，不需要它精确到把近义句也合并。
"""
import hashlib
import re

# 汉明距离阈值：<= 这个值视为重复
# 3 是 SimHash 的经典取值。放宽到 5 会误伤（把不同事件当重复），
# 收紧到 1 又几乎只有逐字相同才判定重复。
DEFAULT_THRESHOLD = 3

_BITS = 64
_MASK = (1 << _BITS) - 1


def _tokens(text):
    """切词。

    中文没有空格，用二元组（bigram）代替分词：
        「林越受伤」→ 林越 / 越受 / 受伤
    这是 SimHash 处理中文的常规做法，不需要词典，
    也不会因为分词错误导致整句指纹跑偏。
    """
    text = re.sub(r"\s+", "", str(text or ""))
    if not text:
        return []

    # 中文字符和字母数字都保留
    text = re.sub(r"[^\u4e00-\u9fffA-Za-z0-9]", "", text)
    if len(text) <= 1:
        return [text] if text else []

    grams = [text[i:i + 2] for i in range(len(text) - 1)]
    # 单字也加进去：短文本（比如两三个字的摘要）只有 bigram 会丢信息
    grams.extend(list(text))
    return grams


def _hash64(token):
    h = hashlib.md5(token.encode("utf-8")).digest()
    return int.from_bytes(h[:8], "little") & _MASK


def simhash(text):
    """把文本压成 64 位整数指纹。

    空文本返回 0。
    """
    grams = _tokens(text)
    if not grams:
        return 0

    # 每一位累计权重
    weights = [0] * _BITS
    for g in grams:
        h = _hash64(g)
        for b in range(_BITS):
            weights[b] += 1 if (h >> b) & 1 else -1

    out = 0
    for b in range(_BITS):
        if weights[b] > 0:
            out |= (1 << b)
    return out


def hamming(a, b):
    """两个指纹的汉明距离。"""
    return bin((a ^ b) & _MASK).count("1")


def is_duplicate(a, b, threshold=DEFAULT_THRESHOLD):
    """两个 SimHash 指纹是不是「几乎一样」。

    Args:
        a:      指纹 1（int）
        b:      指纹 2（int）
        threshold: 允许不同的位数，默认 3（越小越严格）

    Returns:
        True 表示判为重复。
    """
    return hamming(a, b) <= int(threshold)


class SimHashDeduper:
    """带指纹缓存的去重器。

    用法：
        d = SimHashDeduper(threshold=3)
        if d.add(text):        # True = 新的，可以收下
            summary_list.append(text)
    """

    def __init__(self, threshold=DEFAULT_THRESHOLD):
        self.threshold = int(threshold)
        self._hashes = []

    def add(self, text):
        """是新的就收下并返回 True，是重复就返回 False。"""
        h = simhash(text)
        if h == 0:
            return False
        for old in self._hashes:
            if is_duplicate(h, old, self.threshold):
                return False
        self._hashes.append(h)
        return True

    def filter(self, texts):
        """批量去重，保持原顺序。"""
        out = []
        for t in texts or []:
            if self.add(t):
                out.append(t)
        return out

    def __len__(self):
        return len(self._hashes)
