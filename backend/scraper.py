import requests
import os
from typing import List, Dict, Optional
import time
from urllib.parse import quote_plus

class UnifiedScraper:
    def __init__(self):
        self.serper_api_key = os.getenv('SERPER_API_KEY')
        self.base_url = "https://google.serper.dev"
        self.session = requests.Session()
        self.preferences_lookup = lambda user_id: {}  # app.py wires in the Mongo lookup
        if self.serper_api_key:
            self.session.headers.update({
                'X-API-KEY': self.serper_api_key,
                'Content-Type': 'application/json'
            })

    def _clean_price(self, price_str: str) -> float:
        if not price_str:
            return 0.0
        cleaned = str(price_str).replace('₹', '').replace(',', '').replace('Rs.', '').replace('$', '').replace('€', '').replace('£', '').strip()
        try:
            return float(cleaned.split()[0])
        except (ValueError, IndexError):
            return 0.0

    def _make_request(self, endpoint: str, params: Dict) -> Optional[Dict]:
        if not self.serper_api_key:
            return None
            
        try:
            url = f"{self.base_url}/{endpoint}"
            response = self.session.post(url, json=params, timeout=30)
            
            if response.status_code == 200:
                data = response.json()
                return data if 'error' not in data else None
            return None
            
        except Exception as e:
            return None

    def _get_user_preferences(self, user_id: str) -> Dict:
        if not user_id:
            return {}
        
        try:
            return self.preferences_lookup(user_id) or {}
        except Exception:
            return {}

    def _get_budget_limit(self, budget_range: str) -> Optional[float]:
        budget_limits = {
            'budget': 2000, 'low': 2000, 'low-range': 2000,
            'mid': 5000, 'mid-range': 5000, 'medium': 5000,
            'premium': 15000, 'high': 15000, 'high-range': 15000,
        }
        # 'luxury' and anything unknown mean no ceiling
        return budget_limits.get((budget_range or '').lower())

    def scrape_shopping_items(self, query: str, page: int = 1, user_id: str = None, limit: int = 20) -> List[Dict]:
        if not query.strip():
            query = "trending fashion clothes"
        
        preferences = self._get_user_preferences(user_id)
        
        params = {
            'q': query.strip(),
            'gl': 'in',
            'hl': 'en',
            'num': limit
        }

        data = self._make_request('shopping', params)
        if not data:
            return []

        shopping_results = data.get('shopping', [])
        items = []
        seen = set()

        budget_limit = None
        if preferences.get('budgetRange'):
            budget_limit = self._get_budget_limit(preferences['budgetRange'])

        for result in shopping_results:
            try:
                price_str = result.get('price', '0')
                price = self._clean_price(price_str)
                
                if budget_limit and price > budget_limit:
                    continue

                source = result.get('source', 'Unknown')
                title = result.get('title', '')
                # Colour/size variants come back as separate results with the same title.
                dedupe_key = (title.lower().strip(), source)
                if not title or dedupe_key in seen:
                    continue
                seen.add(dedupe_key)
                # Serper's shopping results dropped 'link' in 2026; fall back to a Google Shopping
                # search for this exact title at this store, which lands on the listing.
                link = result.get('link') or (
                    'https://www.google.com/search?tbm=shop&gl=in&q=' + quote_plus(f'{title} {source}')
                )

                item = {
                    'id': f"item_{len(items)}_{int(time.time())}",
                    'name': title,
                    'price': price,
                    'original_price': price_str,
                    'image': result.get('imageUrl', ''),
                    'source': source,
                    'brand': source,
                    'link': link,
                    'category': 'clothing',
                    'rating': result.get('rating', 0),
                    'reviews': result.get('reviews', 0)
                }
                items.append(item)

            except Exception as e:
                continue

        sort_by = preferences.get('sortBy', '')
        if sort_by == 'price_low_to_high':
            items.sort(key=lambda x: x['price'])
        elif sort_by == 'price_high_to_low':
            items.sort(key=lambda x: x['price'], reverse=True)

        return items

    def scrape_articles(self, query: str, limit: int = 10) -> List[Dict]:
        params = {
            'q': f'{query} fashion trends 2025',
            'gl': 'us',
            'hl': 'en',
            'num': limit
        }

        data = self._make_request('search', params)
        if not data:
            return []

        organic_results = data.get('organic', [])
        articles = []
        
        for result in organic_results:
            article = {
                'title': result.get('title', ''),
                'description': result.get('snippet', ''),
                'source': result.get('source', ''),
                'url': result.get('link', ''),
                'date': result.get('date', '')
            }
            articles.append(article)

        return articles

    def search_multiple_queries(self, queries: List[str], user_id: str = None) -> List[Dict]:
        all_items = []
        
        for query in queries[:3]:
            items = self.scrape_shopping_items(query, user_id=user_id, limit=8)
            all_items.extend(items)
            time.sleep(0.5)

        seen_names = set()
        unique_items = []
        for item in all_items:
            name_key = item['name'].lower().strip()
            if name_key not in seen_names and name_key:
                unique_items.append(item)
                seen_names.add(name_key)
        
        return unique_items[:30]

scraper = UnifiedScraper()