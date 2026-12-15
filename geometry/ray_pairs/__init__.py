"""ray_pairs · 可重新生成的整数透视几何配对。"""
from .bundle import audit_all, get_shard, verify_bundle
from .design import VERSION
from .faces import trace
from .projection import project
from .schema import Decision, Observation
from .scoring import score_shard

__all__ = ["VERSION", "Decision", "Observation", "audit_all", "get_shard",
           "project", "trace", "verify_bundle", "score_shard"]
