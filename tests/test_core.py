"""Tests for NLWeb Schema.org Query Planner."""
import unittest
from nlweb_schemaorg_query_planner.core import NLWebQueryPlanner, parse_iso8601_minutes


class TestNLWebPlanner(unittest.TestCase):
    def test_recipe_plan_and_jsonld_match(self):
        planner = NLWebQueryPlanner()
        plan = planner.plan("vegan pasta recipes under 30 minutes rated 4.5+")
        self.assertEqual(plan.schema_type, "Recipe")
        items = [
            {"@type": "Recipe", "name": "Vegan Tomato Pasta", "suitableForDiet": ["VeganDiet"], "totalTime": "PT20M", "aggregateRating": {"ratingValue": 4.7}},
            {"@type": "Recipe", "name": "Slow Pasta Bake", "suitableForDiet": ["VeganDiet"], "totalTime": "PT1H15M", "aggregateRating": {"ratingValue": 4.9}},
            {"@type": "Product", "name": "Pasta Maker", "offers": {"price": 40}},
        ]
        hits = planner.match(plan, items)
        self.assertEqual(len(hits), 1)
        self.assertEqual(hits[0].item["name"], "Vegan Tomato Pasta")

    def test_product_price_stock_and_cheapest_sort(self):
        planner = NLWebQueryPlanner()
        plan = planner.plan("cheapest wireless headphones under $150 in stock")
        self.assertEqual(plan.schema_type, "Product")
        self.assertEqual(plan.sort_by, "price_asc")
        items = [
            {"@type": "Product", "name": "Wireless Headphones Pro", "offers": {"price": 140, "availability": "https://schema.org/InStock"}},
            {"@type": "Product", "name": "Wireless Headphones Lite", "offers": {"price": 75, "availability": "https://schema.org/InStock"}},
            {"@type": "Product", "name": "Wireless Headphones Out", "offers": {"price": 50, "availability": "https://schema.org/OutOfStock"}},
        ]
        hits = planner.match(plan, items)
        self.assertEqual([h.item["name"] for h in hits], ["Wireless Headphones Lite", "Wireless Headphones Pro"])

    def test_iso8601_duration_parsing_and_empty_query(self):
        self.assertEqual(parse_iso8601_minutes("PT1H30M"), 90.0)
        self.assertIsNone(parse_iso8601_minutes("invalid"))
        planner = NLWebQueryPlanner()
        with self.assertRaises(ValueError):
            planner.plan("   ")

    def test_rating_desc_sorting(self):
        planner = NLWebQueryPlanner()
        plan = planner.plan("best rated espresso guide")
        self.assertEqual(plan.schema_type, "Article")
        self.assertEqual(plan.sort_by, "rating_desc")
        items = [
            {"@type": "Article", "name": "Espresso Guide A", "aggregateRating": {"ratingValue": 4.1}},
            {"@type": "Article", "name": "Espresso Guide B", "aggregateRating": {"ratingValue": 4.9}},
        ]
        hits = planner.match(plan, items)
        self.assertEqual(hits[0].item["name"], "Espresso Guide B")
