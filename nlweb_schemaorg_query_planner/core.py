"""Core NLWeb natural-language to Schema.org query planner and JSON-LD ranker."""
import re
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional


_STOPWORDS = {
    "a", "an", "the", "for", "with", "and", "or", "in", "on", "of", "to",
    "under", "below", "less", "than", "over", "above", "at", "least",
    "rated", "rating", "stars", "star", "minutes", "minute", "mins", "min",
    "hours", "hour", "stock", "cheapest", "best", "top",
}
_ISO_DUR_RE = re.compile(r"^PT(?:(\d+)H)?(?:(\d+)M)?$", re.IGNORECASE)
_PRICE_MAX_RE = re.compile(r"(?:under|below|less than|<=?)\s*\$?\s*(\d+(?:\.\d+)?)", re.IGNORECASE)
_PRICE_MIN_RE = re.compile(r"(?:over|above|at least|>=?)\s*\$\s*(\d+(?:\.\d+)?)", re.IGNORECASE)
_TIME_MAX_RE = re.compile(r"(?:under|within|in|<=?)\s*(\d+)\s*(?:minutes?|mins?)\b", re.IGNORECASE)
_RATING_MIN_RE = re.compile(r"(?:rated|rating|above|>=?)\s*(\d(?:\.\d)?)\s*(?:\+|stars?|or higher)?", re.IGNORECASE)


def parse_iso8601_minutes(value: Any) -> Optional[float]:
    if isinstance(value, (int, float)):
        return float(value)
    if not isinstance(value, str):
        return None
    m = _ISO_DUR_RE.match(value.strip())
    if not m:
        return None
    hours = int(m.group(1) or 0)
    mins = int(m.group(2) or 0)
    return float(hours * 60 + mins)


def _get_nested(obj: Dict[str, Any], dotted_path: str) -> Any:
    cur: Any = obj
    for part in dotted_path.split("."):
        if isinstance(cur, list) and cur:
            cur = cur[0]
        if not isinstance(cur, dict) or part not in cur:
            return None
        cur = cur[part]
    return cur


@dataclass
class SchemaFilter:
    field_path: str
    op: str  # "lte", "gte", "eq", "contains"
    value: Any


@dataclass
class NLWebQueryPlan:
    raw_query: str
    schema_type: Optional[str]
    keywords: List[str]
    filters: List[SchemaFilter] = field(default_factory=list)
    sort_by: str = "relevance"


@dataclass
class RankedJSONLDHit:
    item: Dict[str, Any]
    score: float
    reasons: List[str]


class NLWebQueryPlanner:
    """Plans Schema.org typed queries from natural language and scores JSON-LD records."""

    def plan(self, query: str) -> NLWebQueryPlan:
        if not query or not query.strip():
            raise ValueError("NLWeb query cannot be empty")
        q_low = query.lower()

        schema_type: Optional[str] = None
        if any(w in q_low for w in ("recipe", "recipes", "cook", "pasta", "vegan", "bake")):
            schema_type = "Recipe"
        elif any(w in q_low for w in ("event", "concert", "conference", "workshop", "meetup")):
            schema_type = "Event"
        elif any(w in q_low for w in ("article", "guide", "tutorial", "blog", "post")):
            schema_type = "Article"
        elif any(w in q_low for w in ("product", "buy", "headphones", "laptop", "shoes", "in stock", "$")):
            schema_type = "Product"

        filters: List[SchemaFilter] = []
        consumed_spans: List[str] = []

        if schema_type == "Recipe":
            m_time = _TIME_MAX_RE.search(query)
            if m_time:
                filters.append(SchemaFilter("totalTime", "lte_minutes", float(m_time.group(1))))
                consumed_spans.append(m_time.group(0))
            if "vegan" in q_low:
                filters.append(SchemaFilter("suitableForDiet", "contains", "VeganDiet"))
                consumed_spans.append("vegan")
            if "vegetarian" in q_low:
                filters.append(SchemaFilter("suitableForDiet", "contains", "VegetarianDiet"))
                consumed_spans.append("vegetarian")
        else:
            m_pmax = _PRICE_MAX_RE.search(query)
            if m_pmax and "minute" not in m_pmax.group(0).lower():
                filters.append(SchemaFilter("offers.price", "lte", float(m_pmax.group(1))))
                consumed_spans.append(m_pmax.group(0))
            m_pmin = _PRICE_MIN_RE.search(query)
            if m_pmin:
                filters.append(SchemaFilter("offers.price", "gte", float(m_pmin.group(1))))
                consumed_spans.append(m_pmin.group(0))

        m_rat = _RATING_MIN_RE.search(query)
        if m_rat:
            filters.append(SchemaFilter("aggregateRating.ratingValue", "gte", float(m_rat.group(1))))
            consumed_spans.append(m_rat.group(0))

        if "in stock" in q_low:
            filters.append(SchemaFilter("offers.availability", "contains", "InStock"))
            consumed_spans.append("in stock")

        sort_by = "relevance"
        if any(w in q_low for w in ("cheapest", "lowest price")):
            sort_by = "price_asc"
        elif any(w in q_low for w in ("best rated", "top rated", "highest rated")):
            sort_by = "rating_desc"

        residual = q_low
        for span in consumed_spans:
            residual = residual.replace(span.lower(), " ")
        tokens = [t for t in re.findall(r"[a-z0-9]+", residual) if t not in _STOPWORDS and len(t) > 1]
        # Singularize trivial trailing s for recipe/product matching
        keywords = list(dict.fromkeys(tokens))
        return NLWebQueryPlan(
            raw_query=query,
            schema_type=schema_type,
            keywords=keywords,
            filters=filters,
            sort_by=sort_by,
        )

    def _satisfies_filter(self, item: Dict[str, Any], flt: SchemaFilter) -> bool:
        val = _get_nested(item, flt.field_path)
        if val is None:
            return False
        if flt.op == "lte":
            return float(val) <= float(flt.value)
        if flt.op == "gte":
            return float(val) >= float(flt.value)
        if flt.op == "lte_minutes":
            mins = parse_iso8601_minutes(val)
            return mins is not None and mins <= float(flt.value)
        if flt.op == "contains":
            if isinstance(val, list):
                return any(str(flt.value).lower() in str(v).lower() for v in val)
            return str(flt.value).lower() in str(val).lower()
        if flt.op == "eq":
            return str(val).lower() == str(flt.value).lower()
        return False

    def match(self, plan: NLWebQueryPlan, items: List[Dict[str, Any]]) -> List[RankedJSONLDHit]:
        hits: List[RankedJSONLDHit] = []
        for item in items:
            item_type = item.get("@type")
            if plan.schema_type and item_type and item_type != plan.schema_type:
                continue
            if not all(self._satisfies_filter(item, f) for f in plan.filters):
                continue

            haystack = (str(item.get("name", "")) + " " + str(item.get("description", ""))).lower()
            matched_kw = [kw for kw in plan.keywords if kw in haystack or kw.rstrip("s") in haystack]
            kw_score = (len(matched_kw) / len(plan.keywords)) if plan.keywords else 1.0
            if plan.keywords and kw_score == 0.0:
                continue

            rating = _get_nested(item, "aggregateRating.ratingValue")
            rating_bonus = (float(rating) / 5.0) * 0.25 if rating is not None else 0.0
            score = round(kw_score * 0.75 + rating_bonus, 4)
            reasons = [f"type={item_type or 'Any'}"]
            if matched_kw:
                reasons.append(f"keywords={','.join(matched_kw)}")
            for f in plan.filters:
                reasons.append(f"filter:{f.field_path}:{f.op}={f.value}")
            hits.append(RankedJSONLDHit(item=item, score=score, reasons=reasons))

        if plan.sort_by == "price_asc":
            hits.sort(key=lambda h: (float(_get_nested(h.item, "offers.price") or 1e12), -h.score))
        elif plan.sort_by == "rating_desc":
            hits.sort(key=lambda h: (-float(_get_nested(h.item, "aggregateRating.ratingValue") or 0.0), -h.score))
        else:
            hits.sort(key=lambda h: -h.score)
        return hits
