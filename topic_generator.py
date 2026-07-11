"""
STAGE 2 + 3: REFRAME + ENRICH
===============================
Takes a raw headline and turns it into:
  (a) a debatable speaking prompt (reframe)
  (b) 3-4 value points for the 1-minute prep window (enrich)
  (c) a difficulty tag

We do (a), (b), (c) in ONE Claude API call per headline (not three
separate calls) — cheaper, faster, and the difficulty rating is more
consistent when the model sees the value points it just wrote.

WHY AN LLM FOR THIS STEP (this is the actual "AI" in your AI project):
Reframing a headline into a *debatable, speakable* question is a
judgment call — "Tesla launches robotaxis in Miami" isn't itself a
topic, but "should robotaxis operate without human oversight" is.
That transformation needs language understanding, not a lookup table.
This is a textbook case for an LLM: narrow, well-specified task,
structured output, no need for the model to "reason" beyond one step.

COST NOTE: this runs once per headline per day during the batch job —
NOT per user request. With ~10 domains x ~5 kept headlines/day x 1 call
each = ~50 calls/day total across your entire user base. Cheap.
"""
import json
import os
import anthropic
from dataclasses import dataclass, asdict

client = anthropic.Anthropic(api_key=os.environ.get("ANTHROPIC_API_KEY"))

SYSTEM_PROMPT = """You convert news headlines into impromptu-speaking practice topics.

Given a headline, respond with ONLY valid JSON, no other text, in this exact shape:
{
  "topic": "a single debatable question, phrased so a speaker can argue either side, under 20 words",
  "difficulty": "easy" | "medium" | "hard",
  "value_points": ["point 1", "point 2", "point 3", "point 4"]
}

Rules:
- topic must NOT assume the reader knows the headline's specific names/companies unless
  those names are essential to the debate (e.g. keep "Tesla" if the topic is about Tesla
  specifically, drop irrelevant proper nouns).
- difficulty reflects how much background knowledge is needed to speak confidently:
  easy = anyone can form an opinion instantly, medium = benefits from knowing 1-2 facts,
  hard = requires weighing competing values or specialized knowledge.
- value_points are short (under 15 words each), factual or angle-based prep hints —
  NOT the answer, just ammunition. Mix at least one point FOR and one AGAINST the
  implied position so the speaker can pick a side.
"""


@dataclass
class GeneratedTopic:
    text: str
    difficulty: str
    value_points: list[str]
    source_url: str


def generate_topic_from_headline(headline: str, source_url: str) -> GeneratedTopic:
    response = client.messages.create(
        model="claude-sonnet-4-6",
        max_tokens=400,
        system=SYSTEM_PROMPT,
        messages=[{"role": "user", "content": f"Headline: {headline}"}],
    )
    raw_text = response.content[0].text.strip()
    # Defensive: strip markdown fences if the model adds them despite instructions
    raw_text = raw_text.replace("```json", "").replace("```", "").strip()
    parsed = json.loads(raw_text)

    return GeneratedTopic(
        text=parsed["topic"],
        difficulty=parsed["difficulty"],
        value_points=parsed["value_points"],
        source_url=source_url,
    )


def generate_topics_batch(raw_items: list, min_topics_needed: int = 5) -> list[GeneratedTopic]:
    """
    Processes raw trend items until we have enough good topics.
    Skips items that fail to parse (bad JSON, refused, etc.) rather than
    crashing the whole daily batch job over one bad headline.
    """
    results = []
    for item in raw_items:
        if len(results) >= min_topics_needed:
            break
        try:
            topic = generate_topic_from_headline(item.title, item.link)
            results.append(topic)
        except (json.JSONDecodeError, KeyError, IndexError) as e:
            print(f"  Skipped headline (parse error): {item.title[:60]}... ({e})")
            continue
    return results
