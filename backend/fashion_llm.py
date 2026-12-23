import logging
import os
import re
import requests
from typing import Dict, List, Any, Optional
from scraper import scraper

log = logging.getLogger("wsmartbuy")

GROQ_URL = "https://api.groq.com/openai/v1"
QUERY_RULES = (" The query is for Google Shopping in India: 3 to 8 words naming one main kind of item, "
               "with no repeated words. Keep any budget the user gives.")
ADVICE_RULES = " Write two or three short paragraphs of plain text: no markdown, lists, headings or asterisks."


class PhotoUnreadable(Exception):
    """The model couldn't look at the photo, so any advice about it would be made up."""


class FashionRecommendationSystem:
    def __init__(self):
        # Any OpenAI-compatible server works: Groq by default, or llama-server on this PC.
        self.url = (os.getenv("LLM_URL") or GROQ_URL).rstrip("/")
        self.model = os.getenv("LLM_MODEL") or "qwen/qwen3.8-27b"
        key = os.getenv("GROQ_API_KEY") if self.url == GROQ_URL else None
        self.headers = {"Authorization": f"Bearer {key}"} if key else {}
        self.llm = bool(key) or self.url != GROQ_URL

    def _make_llm_request(self, messages: List[Dict], max_tokens: int = 1000, temperature: float = 0.7) -> Optional[str]:
        if not self.llm:
            return None
        try:
            # A local model answers one request at a time, so this one may have to wait its turn.
            r = requests.post(f"{self.url}/chat/completions", headers=self.headers, timeout=50, json={
                "model": self.model, "messages": messages, "max_tokens": max_tokens, "temperature": temperature})
            if r.ok:
                return r.json()["choices"][0]["message"]["content"]
            log.error("stylist model said %s: %s", r.status_code, r.text[:200])
        except (requests.RequestException, KeyError, ValueError) as e:
            log.error("stylist model unreachable: %s", type(e).__name__)
        return None

    def _make_multimodal_request(self, text: str, image_data_url: str, max_tokens: int = 1000) -> Optional[str]:
        return self._make_llm_request([{"role": "user", "content": [
            {"type": "text", "text": text},
            {"type": "image_url", "image_url": {"url": image_data_url}},
        ]}], max_tokens)

    @staticmethod
    def _one_line(query: str) -> str:
        """Small models sometimes add quotes, tags or a second line, which would spoil the product search."""
        lines = [re.sub(r"<[^>]*>", " ", l).strip(' "\'`*') for l in query.splitlines()]
        return next((l for l in lines if l), "")[:120]

    def analyze_fashion_image(self, image_data_url: str, user_message: str = "") -> Dict[str, str]:
        """Analyze uploaded fashion image to identify clothing type, color, and style"""
        
        analysis_prompt = f"""You are a fashion expert and stylist. Analyze this clothing image and provide:

1. Clothing Type: Identify the specific type of garment (e.g., t-shirt, dress, jeans, blazer, etc.)
2. Color: Describe the primary color(s) and any patterns
3. Style: Describe the style/aesthetic (e.g., casual, formal, vintage, modern, streetwear, etc.)
4. Fabric/Material: If visible, describe the apparent fabric type
5. Key Features: Notable design elements, cuts, or details

User's additional context: {user_message}

Provide a concise analysis focusing on these key attributes that will help in fashion recommendations."""

        analysis = self._make_multimodal_request(analysis_prompt, image_data_url, max_tokens=500)
        
        if not analysis:
            raise PhotoUnreadable()
        
        # Parse the analysis to extract key components
        analysis_lower = analysis.lower()
        
        # Extract clothing type
        clothing_keywords = ['shirt', 'dress', 'pants', 'jeans', 'jacket', 'blazer', 'top', 'skirt', 'sweater', 'hoodie', 'coat', 'shorts', 'blouse']
        clothing_type = 'garment'
        for keyword in clothing_keywords:
            if keyword in analysis_lower:
                clothing_type = keyword
                break
        
        # Extract color information
        color_keywords = ['black', 'white', 'red', 'blue', 'green', 'yellow', 'pink', 'purple', 'brown', 'gray', 'navy', 'beige']
        detected_colors = [color for color in color_keywords if color in analysis_lower]
        color = detected_colors[0] if detected_colors else 'neutral'
        
        return {
            'clothing_type': clothing_type,
            'color': color,
            'style': 'fashionable',
            'analysis': analysis
        }

    def enhance_fashion_query_with_image(self, user_message: str, image_analysis: Dict[str, str], user_preferences: Dict = None) -> str:
        """Enhanced query generation that incorporates image analysis"""
        
        if self.llm:
            context = self._build_context(user_preferences)
            image_context = f"""
Image Analysis:
- Clothing Type: {image_analysis.get('clothing_type', 'garment')}
- Color: {image_analysis.get('color', 'neutral')}
- Style: {image_analysis.get('style', 'casual')}
- Analysis: {image_analysis.get('analysis', '')}
"""
            
            messages = [
                {
                    "role": "system",
                    "content": """You are a fashion search expert. The user has uploaded an image of clothing and wants recommendations. 
                    Based on the image analysis and user query, create an effective shopping search query.
                    
                    Consider these scenarios:
                    - If they want "similar items" -> focus on the clothing type, color, and style from the image
                    - If they want "outfits with this" -> focus on complementary pieces that would match
                    - If they want "styling advice" -> consider pieces that would complete the look
                    
                    Return only the enhanced search query, nothing else. Keep it concise and search-friendly.""" + QUERY_RULES
                },
                {
                    "role": "user", 
                    "content": f"{context}\n{image_context}\nUser Query: {user_message}\n\nEnhanced Search Query:"
                }
            ]
            
            enhanced = self._make_llm_request(messages, max_tokens=40, temperature=0.2)
            query = self._one_line(enhanced or "")
            if query:
                return query
        
        # Fallback logic for image-based queries
        clothing_type = image_analysis.get('clothing_type', 'garment')
        color = image_analysis.get('color', '')
        
        if 'similar' in user_message.lower() or 'like this' in user_message.lower():
            base_query = f"{color} {clothing_type}" if color else clothing_type
        elif 'outfit' in user_message.lower() or 'match' in user_message.lower():
            # Find complementary pieces
            complementary_items = {
                'shirt': 'pants trousers',
                'dress': 'shoes accessories',
                'pants': 'shirt top',
                'jeans': 'shirt blouse',
                'jacket': 'shirt pants',
                'top': 'bottoms pants',
                'skirt': 'top blouse'
            }
            base_query = complementary_items.get(clothing_type, f"{clothing_type} outfit")
        else:
            base_query = f"{color} {clothing_type}" if color else clothing_type
        
        # Add user preferences
        if user_preferences:
            gender = user_preferences.get('gender')
            if gender:
                gender_prefix = 'men' if gender.lower() == 'male' else 'women'
                base_query = f"{gender_prefix} {base_query}"
        
        return base_query

    def enhance_fashion_query(self, user_message: str, user_preferences: Dict = None) -> str:
        # Use LLM if available, otherwise enhance with basic logic
        if self.llm:
            context = self._build_context(user_preferences)
            
            messages = [
                {
                    "role": "system",
                    "content": "You are a fashion search expert. Convert user queries into effective shopping search terms based on user profile. Return only the enhanced search query, nothing else. Keep it concise and search-friendly." + QUERY_RULES
                },
                {
                    "role": "user", 
                    "content": f"{context}\nUser Query: {user_message}\n\nEnhanced Search Query:"
                }
            ]
            
            enhanced = self._make_llm_request(messages, max_tokens=40, temperature=0.2)
            query = self._one_line(enhanced or "")
            if query:
                return query
        
        return self._enhance_query_basic(user_message, user_preferences)

    def _build_context(self, user_preferences: Dict) -> str:
        if not user_preferences:
            return ""
        
        return f"""
User Profile:
- Name: {user_preferences.get('firstName', '')} {user_preferences.get('lastName', '')}
- Gender: {user_preferences.get('gender', 'Not specified')}
- Age: {user_preferences.get('age', 'Not specified')}
- Style: {user_preferences.get('stylePreference', 'Not specified')}
- Budget: {user_preferences.get('budgetRange', 'Not specified')}
- Season: {user_preferences.get('seasonalPreference', 'Not specified')}
- Colors: {user_preferences.get('colorPreference', 'Not specified')}
- Occasion: {user_preferences.get('occasionPreference', 'Not specified')}
"""

    def _enhance_query_basic(self, user_message: str, user_preferences: Dict = None) -> str:
        message_lower = user_message.lower()
        
        # Map basic clothing keywords to enhanced terms
        clothing_keywords = {
            'dress': 'women dress',
            'shirt': 'shirt casual formal',
            'pant': 'pants trousers',
            'jean': 'jeans denim',
            'shoe': 'shoes footwear',
            'jacket': 'jacket outerwear',
            'top': 'tops blouse',
            'skirt': 'skirt women',
            'suit': 'suit formal wear'
        }
        
        base_query = user_message
        for keyword, enhancement in clothing_keywords.items():
            if keyword in message_lower:
                base_query = enhancement
                break
        
        # Add user preferences to query
        if user_preferences:
            gender = user_preferences.get('gender')
            if gender and gender.lower() == 'male' and 'men' not in base_query.lower():
                base_query = f"men {base_query}"
            elif gender and gender.lower() == 'female' and 'women' not in base_query.lower():
                base_query = f"women {base_query}"
            
            style = user_preferences.get('stylePreference')
            if style and style not in base_query.lower():
                base_query += f" {style}"
                
            color = user_preferences.get('colorPreference')
            if color and color not in base_query.lower():
                base_query += f" {color}"
        
        return base_query

    def generate_search_queries(self, enhanced_query: str, user_preferences: Dict = None) -> List[str]:
        base_queries = [enhanced_query]
        query_lower = enhanced_query.lower()
        if user_preferences and user_preferences.get('gender'):
            gender = user_preferences['gender'].lower()
            if gender == 'male' and 'men' not in query_lower:
                base_queries.append(f"men {enhanced_query}")
            elif gender == 'female' and 'women' not in query_lower:
                base_queries.append(f"women {enhanced_query}")

        if user_preferences and user_preferences.get('stylePreference'):
            style = user_preferences['stylePreference']
            if style not in enhanced_query.lower():
                base_queries.append(f"{enhanced_query} {style}")
        
        return list(set(base_queries))[:3]

    def generate_default_query(self, user_preferences: Dict) -> str:
        if not user_preferences:
            return "trending fashion clothes"
        
        query_parts = []
        gender = (user_preferences.get('gender') or '').lower()
        if gender in ('male', 'female'):
            query_parts.append('men' if gender == 'male' else 'women')
        
        for key in ['stylePreference', 'colorPreference', 'occasionPreference']:
            value = user_preferences.get(key, '')
            if value:
                query_parts.append(value)
        
        return f"{' '.join(query_parts)} clothes" if query_parts else "trending fashion clothes"

    def get_trending_items(self) -> List[str]:
        return [
            "Oversized blazers",
            "Wide-leg trousers", 
            "Crop tops",
            "Midi skirts",
            "Statement earrings",
            "Chunky sneakers",
            "Denim jackets",
            "Floral dresses"
        ]

    def process_fashion_request(self, user_message: str, user_id: str = None, image_data: str = None) -> Dict[str, Any]:
        user_preferences = scraper.preferences_lookup(user_id) or {} if user_id else {}
        
        # Handle image-based requests
        if image_data:
            # Convert base64 to data URL if needed
            if not image_data.startswith('data:'):
                image_data_url = f"data:image/jpeg;base64,{image_data}"
            else:
                image_data_url = image_data
            
            # Analyze the uploaded image
            image_analysis = self.analyze_fashion_image(image_data_url, user_message)
            enhanced_query = self.enhance_fashion_query_with_image(user_message, image_analysis, user_preferences)
            
            # Generate styling advice with image context
            styling_advice = self._generate_styling_advice_with_image(user_message, image_analysis, user_preferences)
        else:
            # Regular text-only request
            enhanced_query = self.enhance_fashion_query(user_message, user_preferences)
            styling_advice = self._generate_styling_advice(user_message, enhanced_query, user_preferences)
        
        search_queries = self.generate_search_queries(enhanced_query, user_preferences)
        clothes_results = scraper.search_multiple_queries(search_queries, user_id)
        articles_found = []  # skipped: the UI never shows articles and each call costs a Serper query
        trending_items = self.get_trending_items()
        
        result = {
            'enhanced_query': enhanced_query,
            'search_queries': search_queries,
            'clothes_results': clothes_results,
            'total_products': len(clothes_results),
            'articles_found': len(articles_found),
            'trending_items': trending_items,
            'user_preferences': user_preferences,
            'styling_advice': styling_advice
        }
        
        # Add image analysis if present
        if image_data:
            result['image_analysis'] = image_analysis
        
        return result

    def _generate_styling_advice_with_image(self, user_message: str, image_analysis: Dict[str, str], user_preferences: Dict) -> str:
        """Generate styling advice incorporating image analysis"""
        if not self.llm:
            clothing_type = image_analysis.get('clothing_type', 'item')
            return f"Great choice! I can see you have a nice {clothing_type}. Here are some items that would complement it perfectly."
            
        messages = [
            {
                "role": "system",
                "content": """You are a fashion styling expert. The user has uploaded an image of clothing. Based on the image analysis and their request, provide personalized styling advice.

                Focus on:
                - How to style the item they uploaded
                - What pieces would complement it
                - Color coordination tips
                - Occasion-appropriate suggestions
                
                Keep the response under 150 words, practical, and encouraging.""" + ADVICE_RULES
            },
            {
                "role": "user",
                "content": f"""User uploaded an image and said: "{user_message}"

Image Analysis: {image_analysis.get('analysis', '')}
Clothing Type: {image_analysis.get('clothing_type', 'garment')}
Color: {image_analysis.get('color', 'neutral')}

User Preferences: {self._build_context(user_preferences)}

Provide styling advice:"""
            }
        ]
        
        advice = self._make_llm_request(messages, max_tokens=250)
        advice = (advice or "").replace("*", "").strip()
        return advice if advice else f"Great {image_analysis.get('clothing_type', 'piece')}! Here are some complementary items that would create a perfect look with what you've shown me."

    def _generate_styling_advice(self, user_message: str, enhanced_query: str, user_preferences: Dict) -> str:
        if not self.llm:
            return "Here are some items that match your request. Consider mixing and matching these pieces to create your perfect outfit!"
            
        messages = [
            {
                "role": "system",
                "content": """You are a fashion styling expert. Provide concise, practical advice on how to style the requested outfit. 
                Include tips on layering, color coordination, and occasion-appropriate styling. 
                Keep the response under 100 words and focus on practical, actionable advice.""" + ADVICE_RULES
            },
            {
                "role": "user",
                "content": f"""Based on this request: "{user_message}"
                And these preferences: {self._build_context(user_preferences)}
                Provide styling advice for: {enhanced_query}"""
            }
        ]
        
        advice = self._make_llm_request(messages, max_tokens=200)
        advice = (advice or "").replace("*", "").strip()
        return advice if advice else "Here are some items that match your request. Consider mixing and matching these pieces to create your perfect outfit!"