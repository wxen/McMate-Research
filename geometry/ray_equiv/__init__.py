"""ray-pairs/1 的单题等价变换验收。"""

from ._geometry import VIEWS
from ._schedule import iter_observations
from .scoring import score, score_ordered

__all__ = ["VIEWS", "iter_observations", "score", "score_ordered"]
