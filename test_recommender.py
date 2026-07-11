"""
Demo/test: pull the Technology domain, 'easy' difficulty, for user_id=1
repeatedly. We only seeded 1 easy-technology topic in this sample bank,
so the SECOND call should trigger a recycle (recycled=True) since the
pool of 1 topic gets exhausted immediately. This proves the no-repeat +
recycle logic works.

We'll also run against 'medium' Society & Culture, which has more range
relative to the tiny seed set, to show randomness across a fuller pool
using Politics (easy + medium + hard mixed via difficulty=None).
"""
import sys
import os
sys.path.insert(0, os.path.dirname(__file__))
from recommender import TopicRecommender

DB_PATH = os.path.join(os.path.dirname(__file__), "..", "db", "app.db")
rec = TopicRecommender(DB_PATH)

USER_ID = 1
TECH_DOMAIN_ID = 2  # 2nd inserted domain = Technology & AI

print("=== Requesting 'easy' Technology topics 3x in a row ===")
for i in range(3):
    result = rec.get_topic(USER_ID, TECH_DOMAIN_ID, mode="generic", difficulty="easy")
    print(f"Call {i+1}: \"{result['text']}\" | recycled={result['recycled']}")

print("\n=== Requesting Politics topics (any difficulty, random each time) x5 ===")
POLITICS_DOMAIN_ID = 1
for i in range(5):
    result = rec.get_topic(USER_ID, POLITICS_DOMAIN_ID, mode="generic", difficulty=None)
    print(f"Call {i+1}: [{result['difficulty']}] \"{result['text']}\" | recycled={result['recycled']}")
