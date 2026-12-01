"""Robust statistics for irregularly sampled, heavy-tailed vibration series."""

import math

__all__ = ["median", "quantile", "mad", "theil_sen", "Prefix"]


def median(xs):
    """Median of a sequence (0.0 when empty)."""
    s = sorted(xs)
    n = len(s)
    if n == 0:
        return 0.0
    h = n // 2
    return s[h] if n & 1 else 0.5 * (s[h - 1] + s[h])


def quantile(xs, q):
    """Linearly interpolated quantile of an unsorted sequence."""
    s = sorted(xs)
    n = len(s)
    if n == 0:
        return 0.0
    if n == 1:
        return s[0]
    p = q * (n - 1)
    i = int(p)
    if i >= n - 1:
        return s[-1]
    return s[i] + (p - i) * (s[i + 1] - s[i])


def mad(xs, center=None):
    """Median absolute deviation, scaled to a Gaussian standard deviation."""
    if not xs:
        return 0.0
    c = median(xs) if center is None else center
    return 1.4826 * median([abs(x - c) for x in xs])


def theil_sen(ts, ys, cap=90):
    """Theil-Sen slope of ys against ts, subsampled so the cost stays bounded."""
    n = len(ts)
    if n < 3:
        return 0.0
    step = 1 + (n - 1) // cap
    slopes = []
    idx = range(0, n, step)
    pts = [(ts[i], ys[i]) for i in idx]
    k = len(pts)
    for a in range(k - 1):
        ta, ya = pts[a]
        for b in range(a + 1, k):
            dt = pts[b][0] - ta
            if dt > 1e-9:
                slopes.append((pts[b][1] - ya) / dt)
    return median(slopes) if slopes else 0.0


class Prefix:
    """Prefix sums giving O(1) means, residual sums of squares and OLS slopes."""

    __slots__ = ("n", "t", "z", "_z1", "_z2", "_t1", "_t2", "_tz")

    def __init__(self, t, z):
        n = len(z)
        self.n = n
        self.t = t
        self.z = z
        z1 = [0.0] * (n + 1)
        z2 = [0.0] * (n + 1)
        t1 = [0.0] * (n + 1)
        t2 = [0.0] * (n + 1)
        tz = [0.0] * (n + 1)
        for i in range(n):
            ti = t[i]
            zi = z[i]
            z1[i + 1] = z1[i] + zi
            z2[i + 1] = z2[i] + zi * zi
            t1[i + 1] = t1[i] + ti
            t2[i + 1] = t2[i] + ti * ti
            tz[i + 1] = tz[i] + ti * zi
        self._z1, self._z2, self._t1, self._t2, self._tz = z1, z2, t1, t2, tz

    def count(self, a, b):
        return b - a

    def total(self, a, b):
        return self._z1[b] - self._z1[a]

    def mean(self, a, b):
        k = b - a
        return 0.0 if k <= 0 else (self._z1[b] - self._z1[a]) / k

    def sse(self, a, b):
        """Residual sum of squares of z[a:b] about its own mean."""
        k = b - a
        if k <= 1:
            return 0.0
        s = self._z1[b] - self._z1[a]
        return max(0.0, (self._z2[b] - self._z2[a]) - s * s / k)

    def mean2(self, a, b, c, d):
        """Pooled mean of z[a:b] + z[c:d]."""
        k = (b - a) + (d - c)
        if k <= 0:
            return 0.0
        return ((self._z1[b] - self._z1[a]) + (self._z1[d] - self._z1[c])) / k

    def sse_pair(self, a, b, c, d):
        """RSS of z[a:b] + z[c:d] about their single pooled mean."""
        k = (b - a) + (d - c)
        if k <= 1:
            return 0.0
        s = (self._z1[b] - self._z1[a]) + (self._z1[d] - self._z1[c])
        q = (self._z2[b] - self._z2[a]) + (self._z2[d] - self._z2[c])
        return max(0.0, q - s * s / k)

    def fit_line(self, a, b):
        """(slope, RSS) of an ordinary least squares line over z[a:b] against t."""
        k = b - a
        if k <= 2:
            return 0.0, 0.0
        t1 = self._t1[b] - self._t1[a]
        t2 = self._t2[b] - self._t2[a]
        z1 = self._z1[b] - self._z1[a]
        z2 = self._z2[b] - self._z2[a]
        tz = self._tz[b] - self._tz[a]
        den = k * t2 - t1 * t1
        if den <= 1e-12:
            return 0.0, self.sse(a, b)
        slope = (k * tz - t1 * z1) / den
        rss = z2 - z1 * z1 / k - slope * slope * den / k
        return slope, max(0.0, rss)
