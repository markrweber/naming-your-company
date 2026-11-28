# AI prompt template — generate company name candidates

Paste this into Claude, ChatGPT, or any frontier LLM. Replace everything in
`{{ DOUBLE_BRACES }}` with your specifics. The longer and more concrete your
inputs, the better the output. Generate 60–80 candidates, then run them through
the prompt's screening rubric before you put them into the survey.

---

```
You are an expert brand naming strategist with experience building names for
deep-tech, AI, and developer-tooling companies. I am the founder of a company
described below. Your job is to propose a slate of strong company name
candidates, each accompanied by a one-line rationale.

# Company brief
Company in one sentence:
  {{ ONE-LINE PITCH }}

What we do (2–4 sentences, plain language):
  {{ MORE DETAIL }}

Who we sell to (be specific — persona, role, industry, sophistication):
  {{ TARGET CUSTOMER }}

Closest reference companies (and what we want to feel similar to / different from):
  {{ E.G. "feel like Stripe — calm authority; not like 'GenericAI Co.'" }}

Company names I admire (not mine) and what I like about each:
  - {{ NAME — WHY, e.g. "Stripe — one syllable, a real word, nothing to do with payments" }}
  - {{ NAME — WHY }}
  - {{ NAME — WHY }}

Three adjectives we want the name to evoke (pick from your gut):
  1. {{ ADJ 1 }}
  2. {{ ADJ 2 }}
  3. {{ ADJ 3 }}

Three feelings we explicitly do NOT want:
  1. {{ AVOID 1 }}     # e.g. "cute", "AI-cliché", "academic"
  2. {{ AVOID 2 }}
  3. {{ AVOID 3 }}

Anything off-limits:
  - {{ words / themes / language / cultures we should avoid }}

# First principles — apply ALL of these to every candidate

Begin with the end in mind. The founder will say this name out loud thousands
of times in:
  - investor meetings  ("Hi, I'm Sam from ____.")
  - sales calls        ("Pleasure, I'm calling from ____.")
  - voicemails / phone introductions
  - podcasts and conference panels
  - hiring pitches at recruiting events
  - team standups and Slack ("Anyone from ____ joining?")

Judge every candidate against these five principles:

1. MEMORABLE. Distinctive and sticky. Beware clichés — -ly, -ai, -ify,
   -mind, -gpt, -bot, and Neural-/Cognitive-/Intelli- prefixes blur together
   in a crowded field. Not disqualifying, but a name that leans on one must
   earn its place some other way.

2. ACCESSIBLE. Sayable and spellable without explanation. A stranger should
   repeat it after hearing it once; a journalist on a call should know how
   to type it. 1–3 syllables, ≤ 10 characters preferred. No special
   characters, forced mid-word capitalization, or diacritics. Nothing
   offensive or awkward in Spanish, Mandarin, French, German, Arabic, Hindi,
   Portuguese, or Japanese — flag it if unsure.

3. EXTENDABLE. Reflects the value proposition without boxing the company in.
   Brandable, not descriptive: "AICustomerSuccess.com" tells you what the
   company does and signals it has no money for a real name.

4. AVAILABLE. A clean .ai or .com (equally good today for an AI company), and
   ideally clear of trademark conflicts in the relevant category. Flag names
   strongly associated with another tech company. Trademark clearance is
   advisable, not disqualifying.

5. SEARCHABLE. Retrievable and unambiguous when typed into ChatGPT,
   Perplexity, Gemini, or Google AI Mode. Real-word names ("Bridge", "Data",
   "Build") collide with generic queries; lean toward made-up words, foreign
   borrowings, or compounds.

# Brainstorming menu — produce candidates across these strategies

Generate 8 candidates per strategy below. Mix freely, but label each.

  A. Latin / Greek roots          (e.g., Lumen, Atlas, Verity)
  B. Compressed compounds         (e.g., Stripe, Notion, Linear)
  C. Sound-symbolic invented words (no meaning, but right vibe — e.g., Anthropic-style)
  D. Foreign-language borrow      (Japanese, Norse, Sanskrit; flag the source)
  E. Object/element from natural world (Kestrel, Cinder, Helix)
  F. Mathematical / scientific concept (Tessera, Vector, Helix)
  G. Verb/action repurposed       (Forge, Beacon, Anchor)
  H. Two-syllable abstract        (Halcyon, Mirage)

# Output format

For each candidate, output:

  Name:        XXXXX
  Strategy:    A/B/C/D/E/F/G/H
  Etymology:   1 line — what it means or where it came from
  Pronunciation: phonetic if non-obvious  (e.g., "HAL-see-on")
  Why it works: 1–2 lines tying it to the brief
  Risks:       1 line — what could go wrong (collision, connotation, etc.)

After the 60–80 candidates, give me your TOP 12 SHORTLIST as a single bulleted
list, each with one sentence on why it should be in the survey.

Be ruthless about Accessibility and Searchability; weigh the
other principles as trade-offs. Say which principle a candidate strains, even
if it sounds clever.
```

---

## After the LLM generates candidates

1. Sanity-check pronunciation and spelling out loud with a friend who hasn't
   seen the list. If they hesitate, drop the name.
2. Spot-check trademarks: USPTO TESS search, then a Google site:linkedin.com
   search for "Company Name | LinkedIn".
3. Spot-check domains: try `<name>.com` and a couple of compound forms in
   instantdomainsearch.com or namecheap.com. Don't buy yet; just check.
4. Search the name in ChatGPT and Perplexity with "what is `<name>`?" — if
   the top results are well-known products, drop the name.
5. Trim to 8–15 finalists, drop them in `names.txt`, and run the survey.

A note on quantity → quality: the goal of this prompt is to produce *enough*
options that you can be ruthless. The single biggest naming mistake founders
make is anchoring on the third name they thought of in the shower. Generate
80; survey 12; pick from a confidence interval, not a hunch.
