"""
STAGE 1: FETCH
================
Pulls raw trending items per domain. In production this hits real news
sources; here we use Google News RSS because it's free, needs no API
key, and returns clean structured data (title, link, published date,
source) — good for a first version / student budget.

WHY RSS AND NOT A SEARCH API:
- NewsAPI / GDELT / SerpAPI all work too, but need paid keys at scale.
- Google News RSS is rate-limit-friendly for a once-a-day batch job
  (we are NOT calling this per-user-request, only once daily per domain).
- Downside: less control over ranking. For v2, swap this module for
  a proper news API without touching Stage 2/3 — that's the point of
  keeping fetch/reframe/enrich as separate stages.

NOTE: This module needs outbound access to news.google.com, which the
sandbox this was built in does NOT have (it's restricted to package
registries). It WILL work fine on a normal server/hosting provider.
This is the code you'd actually deploy.
"""
import feedparser
import urllib.parse
from datetime import datetime
from dataclasses import dataclass


@dataclass
class RawTrendItem:
    title: str
    link: str
    published: str
    source: str


# Search query per domain — tuned to bias toward debate-worthy news,
# not just any mention of the domain.
DOMAIN_SEARCH_QUERIES = {
    "politics": "politics policy government",
    "technology": "AI technology regulation",
    "society": "society culture social issue",
    "environment": "climate environment policy",
    "business": "business economy market",
    "sports": "sports controversy rule change",
    "entertainment": "entertainment media industry",
    "science-health": "health science research",
    "philosophy": "ethics debate controversy",
    "personal-abstract": None,  # not news-driven, always generic mode only
}


def fetch_trends_for_domain(domain_slug: str, max_items: int = 15) -> list[RawTrendItem]:
    query = DOMAIN_SEARCH_QUERIES.get(domain_slug)
    if not query:
        return []  # domains like "personal-abstract" never have a trending mode

    encoded = urllib.parse.quote(query)
    feed_url = f"https://news.google.com/rss/search?q={encoded}&hl=en-US&gl=US&ceid=US:en"

    feed = feedparser.parse(feed_url)
    items = []
    for entry in feed.entries[:max_items]:
        items.append(RawTrendItem(
            title=entry.get("title", ""),
            link=entry.get("link", ""),
            published=entry.get("published", ""),
            source=entry.get("source", {}).get("title", "unknown"),
        ))
    return items


if __name__ == "__main__":
    # Quick manual test (requires network access to news.google.com)
    for slug in ["technology", "politics"]:
        print(f"\n--- {slug} ---")
        for item in fetch_trends_for_domain(slug, max_items=5):
            print(f"  {item.title}  ({item.source})")
