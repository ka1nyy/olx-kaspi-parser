"""Bayesian linear regression for small, noisy samples, in plain Python.

* Every coefficient starts from a prior and leaves it only as far as the sample insists, so there
  may be more columns than observations.
* Observations come in groups (all offers of one seller). A group weighs as much as a single
  observation, and it is predicted from the other groups only.
* Outliers lose their weight: errors follow Student's distribution, not the normal one.
* How noisy the sample is cannot be known beforehand, so several settings are fitted. Each is
  trusted as far as it predicts the groups it has not seen.

The equations are solved for observations, not for coefficients (the "dual" form, as in Gaussian
processes): a search has fewer ads than words, and leaving a group out is a small correction.
"""

from __future__ import annotations

import math
from collections import Counter, defaultdict
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from math import sumprod
from statistics import fmean

Row = Mapping[str, float]  # column: value; zeros are left out
Matrix = list[list[float]]

_FREEDOM = 2.5  # degrees of freedom of the Student weights
_DOUBT = 8.0  # how many observations the expected noise is worth
_ROUNDS = 5
_JUDGE_FREEDOM = 4.0  # degrees of freedom when a setting is judged by its misses


@dataclass(frozen=True, slots=True)
class Prior:
    mean: float
    sd: float


@dataclass(frozen=True, slots=True)
class Setting:
    noise: float  # expected scatter of the target
    slack: float  # how much wider than stated the priors are


@dataclass(frozen=True, slots=True)
class Prediction:
    level: float
    spread: float  # standard deviation of a new observation
    effects: dict[str, float]  # what each column of the row adds; together they make the level


class Regression:
    """Several fits with different settings, averaged."""

    def __init__(
        self,
        rows: Sequence[Row],
        targets: Sequence[float],
        groups: Sequence[int],
        priors: Mapping[str, Prior],
        settings: Sequence[Setting],
    ) -> None:
        self._groups = groups
        sample = _Sample(rows, targets, groups, priors)
        self._fits = [_Fit(sample, setting) for setting in settings]
        self._evidence = [fit.evidence() for fit in self._fits]

    def predict(self, row: Row) -> Prediction:
        return _average([fit.predict(row) for fit in self._fits], self._trust())

    def without_own_group(self, position: int) -> Prediction:
        """Predict an observation of the sample from the other groups only."""
        unseen = [fit.unseen[position] for fit in self._fits]
        return _average(unseen, self._trust(self._groups[position]))

    def _trust(self, without: int | None = None) -> list[float]:
        """Weights of the settings by the predictions they made for all groups but one."""
        totals = [
            sum(value for group, value in evidence.items() if group != without)
            for evidence in self._evidence
        ]
        best = max(totals)
        weights = [math.exp(total - best) for total in totals]
        return [weight / sum(weights) for weight in weights]


class _Sample:
    """What all settings share: the data and how alike its rows are under the priors."""

    def __init__(
        self,
        rows: Sequence[Row],
        targets: Sequence[float],
        groups: Sequence[int],
        priors: Mapping[str, Prior],
    ) -> None:
        self.rows, self.targets, self.priors = rows, targets, priors
        size = Counter(groups)
        self.share = [1 / size[group] for group in groups]
        self.members: dict[int, list[int]] = defaultdict(list)
        for position, group in enumerate(groups):
            self.members[group].append(position)
        names = dict.fromkeys(name for row in rows for name in row)
        self.columns = {name: [row.get(name, 0.0) for row in rows] for name in names}
        # The prior mean is subtracted, so that coefficients shrink towards zero.
        self.rests = [
            y - sum(v * priors[name].mean for name, v in row.items())
            for row, y in zip(rows, targets, strict=True)
        ]
        self.likeness = [self.compare(row) for row in rows]

    def compare(self, row: Row) -> list[float]:
        """Covariance of a row with every row of the sample, as the priors see it."""
        result = [0.0] * len(self.rows)
        for name, value in row.items():
            scale = value * self.priors[name].sd ** 2
            for i, other in enumerate(self.columns.get(name, ())):
                if other:
                    result[i] += scale * other
        return result


class _Fit:
    def __init__(self, sample: _Sample, setting: Setting) -> None:
        self._sample = sample
        self._slack = setting.slack**2
        noise = setting.noise**2
        weights = sample.share
        for _ in range(_ROUNDS):
            scatter = [noise / weight for weight in weights]
            self._inverse = _inverse(
                [
                    [
                        self._slack * value + (scatter[i] if i == j else 0.0)
                        for j, value in enumerate(line)
                    ]
                    for i, line in enumerate(sample.likeness)
                ]
            )
            self._pull = [sumprod(line, sample.rests) for line in self._inverse]
            errors = [s * pull for s, pull in zip(scatter, self._pull, strict=True)]
            student = [(_FREEDOM + 1) / (_FREEDOM + e * e / noise) for e in errors]
            weights = [s * share for s, share in zip(student, sample.share, strict=True)]
            total = sum(w * e * e for w, e in zip(weights, errors, strict=True))
            # Effects fitted to the sample make its errors look small, so they are not counted
            # as observations. A few pseudo-observations keep the noise sensible.
            free = sum(
                share * s * line[i]
                for i, (share, s, line) in enumerate(
                    zip(sample.share, scatter, self._inverse, strict=True)
                )
            )
            noise = (total + _DOUBT * setting.noise**2) / (max(free, 1.0) + _DOUBT)
        self._noise = noise
        self.unseen: dict[int, Prediction] = {}
        for positions in sample.members.values():
            self._leave_out(positions, scatter)

    def predict(self, row: Row) -> Prediction:
        near = [self._slack * value for value in self._sample.compare(row)]
        alone = self._slack * sum(v**2 * self._sample.priors[k].sd ** 2 for k, v in row.items())
        learned = sumprod(near, [sumprod(line, near) for line in self._inverse])
        return self._prediction(row, self._pull, alone - learned)

    def evidence(self) -> dict[int, float]:
        """For each group, how likely its targets were in the eyes of a fit without it."""
        targets = self._sample.targets
        return {
            group: fmean(_log_density(targets[i], self.unseen[i]) for i in positions)
            for group, positions in self._sample.members.items()
        }

    def _leave_out(self, positions: Sequence[int], scatter: Sequence[float]) -> None:
        """Predict a group from the full fit corrected for having seen the group."""
        block = _inverse([[self._inverse[i][j] for j in positions] for i in positions])
        misses = [sumprod(line, [self._pull[i] for i in positions]) for line in block]
        pull = [
            own - sum(line[i] * miss for i, miss in zip(positions, misses, strict=True))
            for own, line in zip(self._pull, self._inverse, strict=True)
        ]
        for n, i in enumerate(positions):
            row = self._sample.rows[i]
            self.unseen[i] = self._prediction(row, pull, block[n][n] - scatter[i])

    def _prediction(self, row: Row, pull: Sequence[float], uncertainty: float) -> Prediction:
        sample = self._sample
        effects = {}
        for name, value in row.items():
            coefficient = sample.priors[name].mean
            if column := sample.columns.get(name):
                variance = self._slack * sample.priors[name].sd ** 2
                coefficient += variance * sumprod(column, pull)
            effects[name] = coefficient * value
        spread = math.sqrt(self._noise + max(uncertainty, 0.0))
        return Prediction(sum(effects.values()), spread, effects)


def _average(predictions: Sequence[Prediction], weights: Sequence[float]) -> Prediction:
    level = sumprod(weights, [p.level for p in predictions])
    variance = sumprod(weights, [p.spread**2 + (p.level - level) ** 2 for p in predictions])
    effects = {
        name: sumprod(weights, [p.effects[name] for p in predictions])
        for name in predictions[0].effects
    }
    return Prediction(level, math.sqrt(variance), effects)


def _log_density(value: float, prediction: Prediction) -> float:
    """Student's density without the constant part."""
    miss = (value - prediction.level) / prediction.spread
    return -math.log(prediction.spread) - (_JUDGE_FREEDOM + 1) / 2 * math.log1p(
        miss * miss / _JUDGE_FREEDOM
    )


def _inverse(matrix: Matrix) -> Matrix:
    """The inverse of a symmetric positive definite matrix by Cholesky decomposition.

    `sumprod` does the inner loops in C.
    """
    size = range(len(matrix))
    lower: Matrix = []
    for line in matrix:
        row: list[float] = []
        for value, other in zip(line, lower, strict=False):
            row.append((value - sumprod(row, other[:-1])) / other[-1])
        row.append(math.sqrt(line[len(row)] - sumprod(row, row)))
        lower.append(row)
    # Columns of the inverse of `lower`, each from its diagonal down.
    columns: Matrix = []
    for j in size:
        column = [1 / lower[j][j]]
        for row in lower[j + 1 :]:
            column.append(-sumprod(row[j:-1], column) / row[-1])
        columns.append(column)
    result = [[0.0] * len(matrix) for _ in size]
    for i in size:
        for j in range(i + 1):
            result[i][j] = result[j][i] = sumprod(columns[i], columns[j][i - j :])
    return result
