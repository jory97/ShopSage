import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[1]))

from shopsage.tools.order_tool import lookup_order, search_products


class OrderToolTests(unittest.TestCase):
    def test_lookup_order_found(self) -> None:
        result = lookup_order("ord-001")  # case-insensitive
        self.assertTrue(result["found"])
        self.assertEqual(result["status"], "shipped")

    def test_lookup_order_not_found(self) -> None:
        result = lookup_order("ORD-999")
        self.assertFalse(result["found"])

    def test_search_products_chinese_category_query(self) -> None:
        # 「手機」must map to the English "smartphones" category
        results = search_products("推薦手機", max_price=30000)
        self.assertTrue(results)
        self.assertTrue(all(p["price"] <= 30000 for p in results))
        self.assertTrue(any(p["category"] == "smartphones" for p in results))

    def test_search_products_english_query(self) -> None:
        results = search_products("macbook")
        self.assertTrue(any("MacBook" in p["name"] for p in results))

    def test_search_products_no_match_returns_empty(self) -> None:
        # Unrelated query without a budget must NOT fall back to random products
        self.assertEqual(search_products("洗衣機"), [])

    def test_search_products_budget_only_fallback(self) -> None:
        # Budget-only query: suggest highest-rated in-budget items
        results = search_products("有什麼推薦", max_price=5000)
        self.assertTrue(results)
        self.assertTrue(all(p["price"] <= 5000 for p in results))


if __name__ == "__main__":
    unittest.main()
