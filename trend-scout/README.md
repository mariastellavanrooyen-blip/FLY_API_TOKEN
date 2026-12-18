# Seamwise Trend Scout

A market and trend research bot for Seamwise's content. Pick platforms, formats, a service to focus on and an
audience; it researches what is trending right now and hands back:

- **Summary** of what is moving and where Seamwise should lean in
- **Trends** (platform formats, SA business and AI news, audience conversations, seasonal moments), each with
  momentum, why it matters for Seamwise, and source links
- **Audience questions** people are actually asking
- **Content ideas**: format, platform, pillar, the service it teaches, the trend it rides, hook, slide-by-slide or
  scene-by-scene outline, caption, CTA, hashtags, visual direction and effort level

Save ideas to the **Idea bank**, move them through Idea → Drafting → Designed → Scheduled → Posted, and export
CSV, Markdown or JSON for your content system (or print). Past research runs are kept too. Everything is stored in
your browser only.

## Three ways to use it

1. **Live research** (best). Deploy `server/` to Fly.io with your Anthropic API key (see the main README), then
   put the URL in Settings. Each run does up to 10 web searches with Claude and takes 1 to 3 minutes; my rough
   estimate is under a dollar (about R5 to R15) per run, depending on how much it searches.
2. **Copy research prompt.** No server needed: builds a prompt with the full Seamwise overview and your brief,
   ready to paste into Claude (with web search on).
3. **Evergreen library.** 20 ready ideas built from the brochure and Product Mastery module. Works offline.

## Settings on the server

- `TREND_SCOUT_MODEL`: defaults to `claude-opus-5-5`.
- `TREND_SCOUT_MAX_SEARCHES`: web searches per run, default 10.

The business overview and brand voice the bot uses are at the top of `server/lib/trendScout.js`. Update them
there when prices or services change; the evergreen ideas are in `trend-scout/ideas.js`.
