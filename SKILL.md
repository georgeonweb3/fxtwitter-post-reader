---
name: fxtwitter_post_reader
description: |
  Read an X/Twitter post via a read-only fallback chain — FxTwitter first,
  then vxTwitter, then Jina Reader, then the official oEmbed endpoint as a
  last resort — without logging in. Trigger when the user shares an X/Twitter
  post link and asks to read or summarize it, or when any task needs the text
  of a specific post. Read-only: never likes, follows, replies, posts, or
  logs in. Do not use for searching X, for posting, or for reading timelines
  — this skill reads one post by ID only. Grok search is documented here
  only as a George-only section; the agent never runs it.
allowed-tools:
  - Bash
metadata:
  author: muse
  version: "2.0.0"
---

# X Post Reader — Fallback Chain (Fx → vx → Jina → oEmbed)

## Purpose

Fetch a single public X/Twitter post and report its text, author,
engagement, and media. No login, no browser spin-up, no cost on layers 1–2
and 4. This is a read, not a verified source of record: FxTwitter and
vxTwitter are unofficial third-party mirrors, Jina Reader is a generic
reader proxy, and oEmbed is X's own official endpoint (but truncates text).

**Layer order is fixed: FxTwitter first, always.** Only move down a layer
when the layer above fails, returns an error, or returns too little to be
the post. Say which layer produced the text in every report.

## Usage

Run the bundled script from this skill directory with either a full post URL
or a bare numeric post ID. It tries FxTwitter, then vxTwitter automatically:

```bash
python3 scripts/read_post.py "https://x.com/Khazix0918/status/2122268349707219333"
python3 scripts/read_post.py 2122268349707219333
# Force one layer (fx or vx):
python3 scripts/read_post.py --layer vx 2122268349707219333
```

The script prints which layer was used, then: author (name + @screen_name),
posted time, full text, likes / reposts / replies / views, photo and video
URLs, and any quoted post (author + first 400 characters). Views and
bookmarks print as `n/a` on the vx layer — vx does not return them.

## The layers

### Layer 1 — FxTwitter (main)

```bash
curl -s -m 30 "https://api.fxtwitter.com/status/<post-id>"
```

- Returns: full text, author (name, @screen_name, followers, verified,
  avatar, bio), posted time, likes / reposts / replies / views / bookmarks,
  photo + video URLs, quoted post (full object), community note.
- Verified live 2026-11-18 on post `2122268349707219333` (@Khazix0918):
  full 694-char text, author 数字生命卡兹克 (@Khazix0918), posted
  Mon Nov 16 09:59:39 +0000 2026, likes 5860, reposts 770, replies 255,
  views 422182, bookmarks 7667, no media, no quote.
- Move to layer 2 if: non-200 `code`, an error `message`, no `tweet`
  object, a response under ~100 bytes, or a Cloudflare block.

### Layer 2 — vxTwitter (backup)

```bash
curl -s -m 30 "https://api.vxtwitter.com/status/<post-id>"
```

- Returns: full text, author (name, @screen_name, avatar URL only — no
  follower count, no bio, no verified flag), posted time, likes / reposts /
  replies, media URLs (`mediaURLs`, `media_extended`), quoted post as
  `qrt` (ID + URL only, no quoted text inline), poll data, hashtags, lang.
- Verified live 2026-11-18 on the same post `2122268349707219333`:
  full 694-char text (identical to Fx), author 数字生命卡兹克
  (@Khazix0918), same date, likes 5860, reposts 770, replies 255 —
  **identical to Fx on all three counts that day**.
- What it does NOT return: views, bookmarks, follower counts, quoted-post
  text, author bio/verified status. If the report needs views or the quote
  text, vx alone is not enough — note the gap.
- Move to layer 3 if: empty/error response, no `text` field, or the post
  is unavailable here too.

### Layer 3 — Jina Reader

```bash
curl -s -m 30 -L "https://r.jina.ai/https://x.com/<user>/status/<post-id>"
# With a Jina API key (see "needs George" note below):
curl -s -m 30 -L -H "Authorization: Bearer <JINA_API_KEY>" \
  "https://r.jina.ai/https://x.com/<user>/status/<post-id>"
```

- Returns: the post page rendered as Markdown/text — post text, author,
  and (when X serves them) replies. No structured metrics: likes/reposts/
  views come back only if they appear in the rendered page text, so do not
  quote numbers from Jina as exact counts.
- Correct URL form: `https://r.jina.ai/` + the full `https://x.com/...`
  post URL. Do NOT use a cache URL or a bare post ID.
- **Status 2026-11-18 (verified live, same post): anonymous Jina is
  BLOCKED from this VM.** `curl` returns HTTP 401
  `AuthenticationRequiredError` — "You have been blocked from performing
  anonymous queries due to bad IP reputation. Please authenticate."
  The browser fetch route is also blocked for `r.jina.ai` by policy.
  So layer 3 currently works only with a Jina API key — see the
  "Needs George" section. Do not keep retrying anonymous Jina; one 401
  means skip to layer 4 and note it.

### Layer 4 — official oEmbed (last resort)

```bash
# -L is REQUIRED: publish.twitter.com 301-redirects to publish.x.com
curl -s -L -m 30 "https://publish.twitter.com/oembed?url=https://x.com/<user>/status/<post-id>"
# Without the embed script tag:
curl -s -L -m 30 "https://publish.twitter.com/oembed?url=https://x.com/<user>/status/<post-id>&omit_script=true"
```

- Returns: `author_name`, `author_url`, and an `html` blockquote with the
  post text and date. This is X's own endpoint, so the author and the
  fact the post exists are authoritative.
- Verified live 2026-11-18 on the same post `2122268349707219333`:
  HTTP 200 (after the 301 to `publish.x.com`), author_name 数字生命卡兹克,
  date "November 16, 2026". **The text is TRUNCATED** — the blockquote
  ends with "…" after roughly the first 3 of the post's 10 items.
- What it does NOT return: full text (truncated), any metrics at all
  (no likes, reposts, replies, views), no media URLs, no quote.
- Last resort only, and always label it: "oEmbed — text truncated, no
  metrics." Never present oEmbed's partial text as the full post.
- Gotcha: without `-L`, curl gets HTTP 301 with a 0-byte body — that is
  the redirect, not a failure of the endpoint.

## When to switch layers

1. Layer 1 fails (error object, <100 bytes, Cloudflare block, no `tweet`)
   → retry once after a short wait → then layer 2.
2. Layer 2 fails (error, no `text`) → layer 3.
3. Layer 3 returns 401 (anonymous blocked) → do NOT retry anonymous;
   if no Jina key is available, go straight to layer 4 and note layer 3
   was skipped as blocked.
4. Layer 4 is the floor. If it also fails, fall back to the browser or
   the X API connector and say so. Never guess the post's content.

## Metric-convention warning — never mix layers' numbers

- Fx and vx agreed exactly on this test post (likes 5860, reposts 770,
  replies 255 on both), but that is not guaranteed: the two mirrors fetch
  at different times and can snapshot different counts. **Never combine
  numbers from two layers in one report** (e.g. Fx likes + vx replies).
  Quote the metrics from the same layer that supplied the text, and name
  that layer.
- vx has no views/bookmarks fields at all — report them as `n/a`, not 0.
- oEmbed has no metrics at all — report none, do not borrow them from
  another layer.
- Jina numbers, if any appear in rendered page text, are page-scrape
  figures, not API counts — do not quote them as exact.

## Rules

- Extract the numeric post ID from the URL. The ID is the digits after
  `/status/` (ignore query strings like `?s=19`).
- Report the post text exactly as returned. Do not rewrite, translate, or
  summarise it away in the report — quote it first, then add the summary.
- If the returned text looks cut off mid-sentence, say so: FxTwitter can
  truncate very long posts to the hook, and oEmbed always truncates. Do
  not present a truncated text as the full post.
- Public posts only. If the post is deleted, protected, or every layer
  returns an error, report that plainly instead of guessing the content.
- Read-only, always. Never like, follow, reply, post, or log in. This skill
  has no write path at all.
- Always say which layer produced the text, so the reader knows how it
  was obtained and which metrics (if any) can be trusted.

## Grok Build search — NEEDS GEORGE (agent never runs this)

Source: @Feljoy_ix's X-research fallback stack, tested 11 days. The split
is: **find = Grok, read = FxTwitter** (this skill). Grok is for *searching*
X — finding posts on a topic — which none of the four layers above can do
(they read one post by ID only). Once Grok finds a post, read it with
layer 1 (FxTwitter) as usual.

- **Needs George, his click only:** a Grok subscription (paid plan —
  SuperGrok ~$30/mo or X Premium+ ~$40/mo, per the standing note) AND a
  device-code login to Grok Build. George approves the device code
  himself; the agent never touches it.
- **The agent must NEVER read credential files** (no `~/.config`,
  no token files, no browser storage) to get Grok access, and must never
  attempt a Grok login.
- **Quota rule:** Grok search eats subscription quota — use it at low
  frequency and narrow scope only (one focused search, not broad sweeps).
- **Read-only throughout:** no likes, follows, replies, or posts via
  Grok either.
- Until George does the device-code login, this section is documentation
  only: if a task needs X search, say so plainly and stop — do not work
  around it with another login.

## Common Errors

- Empty or tiny response (under ~100 bytes): the API did not return the
  post. Treat as a failed fetch, not as an empty post — move down a layer.
- `code` / `message` fields instead of `tweet` (Fx) or no `text` field
  (vx): the API returned an error object. Report the message, move down.
- No `tweet` object: the post is unavailable (deleted, protected, or the
  ID is wrong). Do not invent content.
- oEmbed 301 with 0 bytes: you forgot `-L`. Retry with `-L`; the real
  endpoint is `publish.x.com`.
- Jina 401 `AuthenticationRequiredError` / "bad IP reputation": anonymous
  Jina is blocked from this IP. Skip to layer 4 (or use a key, if George
  has provided one — see "Needs George").
- Jina or oEmbed returning a login wall / "something went wrong" page:
  that layer is unusable for this post; move on, do not treat the wall
  text as the post.

## Verification log

- 2026-11-18, post `2122268349707219333` (@Khazix0918, 10-prompt agent
  post): Fx ✓ full text + full metrics; vx ✓ full text, likes/reposts/
  replies identical to Fx, no views/bookmarks; Jina ✗ 401 anonymous
  blocked (bad IP reputation), key required; oEmbed ✓ (with `-L`)
  author + date correct, text truncated, no metrics. Full per-layer
  record in the coordinator's POST 2 report.
