// Seamwise Trend Scout: researches live trends on the web and turns them into
// content ideas (carousels, reels, static posts, LinkedIn documents) that grow
// Seamwise's following and educate its audience.
//
// One manual loop on the Messages API: Claude runs Anthropic's server-side web
// search as often as it needs, then hands the finished brief back by calling
// the `submit_scout_report` tool, whose schema keeps the output machine-readable.
import Anthropic from '@anthropic-ai/sdk'

const client = new Anthropic() // reads ANTHROPIC_API_KEY from env
const MODEL = process.env.TREND_SCOUT_MODEL || 'claude-opus-5-5'
const MAX_SEARCHES = Number(process.env.TREND_SCOUT_MAX_SEARCHES || 10)
const MAX_ROUNDS = 8

// Everything the bot knows about the business, taken from the Seamwise
// service brochure and the Product Mastery training module.
export const SEAMWISE_OVERVIEW = `
SEAMWISE (seamwise.co.za, linkedin.com/company/seamwise-ai)
Tagline: "Your systems, connected." AI and systems integration for South African businesses that have outgrown copy-and-paste.

Core belief: most businesses don't need more software, they need it connected. Website, CRM, accounting, email and WhatsApp each hold part of the picture. When they don't talk, teams retype data, chase updates and build reports by hand. Seamwise connects what the client already has, automates the repetitive work and adds practical AI with a person always in the loop.

The four layers (AI only works when the layers below it are sound):
1. Data: clean, organised, one source of truth.
2. Integration: systems connected so data flows.
3. Automation: repetitive steps run on their own.
4. AI assistants and agents.
Websites and custom software are the front doors where clients and staff interact.

Services (prices exclude VAT):
- Systems integration, from R30,000. Website, CRM, accounting, email and WhatsApp sharing information automatically, so data is captured once. Example: a website enquiry creates a CRM contact, deal and task; a won deal in the CRM creates the client in Xero ready for invoicing.
- Workflow automation, from R25,000. Lead follow-up, quotes, invoices, onboarding and approvals that run on their own, with clear hand-offs. Example: instant personal reply with booking link and a reminder after three days; accepted quote triggers deposit invoice, job creation and payment reminders; weekly report emailed every Friday.
- Data management and dashboards, from R25,000. Clean, structured data and live dashboards so month-end reporting builds itself. Gartner expects 60% of AI projects without AI-ready data to be abandoned.
- AI assistants and agents, from R35,000. Assistants draft replies, answer routine questions and summarise documents, always with human sign-off. Agents take defined actions (e.g. read an email, log it in the CRM, draft a reply for approval). Honest limits: AI can be wrong, it only knows what it is given, it needs clean data, it does not give legal, medical or financial advice.
- Website development, from R18,000. Fast, mobile-first websites connected to the CRM from day one, with booking and optional AI chat, and a POPIA privacy notice.
- Custom software and internal tools, from R45,000. Admin panels, client portals, simple process apps for gaps off-the-shelf software can't fill. Never locked in.

Packages:
- Systems & Data Audit, R19,000 (founding-client price R9,500 for the first three clients), credited in full against the build. Delivers a systems map, list of manual hand-offs, top five automations ranked by hours saved and risk reduced, and a costed plan, within a week.
- Full Systems Transformation, from R95,000: integration, automation, dashboards and one AI assistant as one fixed-scope project.
- AI Ops retainer, from R15,000 a month: monitoring, improvements and new automations.

How it works: free 20-minute systems check, then the audit, then a fixed-scope build in 2 to 6 weeks, then ongoing support. Built in the client's own accounts, fully documented, POPIA-compliant (client is the responsible party, Seamwise the operator under a written operator agreement). Business-grade AI plans only, never free consumer tools for client data.

Tool stack: n8n, Make, Zapier, HubSpot, Google Workspace, Microsoft 365, Xero, Sage, WhatsApp Business, Claude, ChatGPT, Gemini (business plans), Webflow, WordPress, Google Sheets, Looker Studio, Power BI.

Boundaries: no hardware or network IT support, no legal, financial or medical advice, no handling of trust account money, no lock-in.

Worked examples to draw on:
- Dental practice: enquiries by phone, email and social; recalls by hand; no-shows. After: one CRM, instant replies with booking links, automatic recalls and reminders, weekly bookings and no-show dashboard.
- Law firm: FICA documents chased by email, client data in five places. After: secure client portal, FICA checklist with automatic reminders, deduplicated records, AI intake assistant for conflict-check details.
- Trades business: missed calls, quotes written at night, late invoices. After: website and WhatsApp enquiries logged and answered, quotes generated from job details, accepted quotes become jobs and invoices, payment reminders on schedule.
- Boutique hotel or lodge: guest questions late at night, reviews across sites. After: AI guest assistant on WhatsApp and website, one guest CRM, review replies drafted for approval, occupancy and revenue dashboard.

Common client questions: Is my data safe? Do we need new software? Who owns it? What if it breaks? Will AI replace my staff? How long does it take? What does it cost?

Primary call to action: "Book a free 20-minute systems check."
`.trim()

const BRAND_VOICE = `
Brand voice for every hook, caption and script:
- A specialist, not a generalist agency. Technically credible, a peer to sophisticated business owners; never explain what AI is in a patronising way.
- Articulate, straightforward, professional and friendly. Comma-led rhythm, the occasional semicolon. Name the real, specific problem, then the solution, then a forward-looking close.
- Never use em dashes. Never use the word "love". No throat-clearing openers, no hype words (revolutionise, game-changer, unlock, supercharge, in today's fast-paced world, leverage), no generic AI tells.
- Signature closes: "Let's find time to walk through this properly." / "This is worth a proper conversation." / "Let's get time in the diary to unpack this."
- Every piece must have a clear purpose and a clear goal.
- Visuals: Seamwise's own look (deep charcoal, a single signature blue accent, flowing connection lines between nodes, clean sans-serif type) combined with real South African workplaces and people: a dental front desk, a contractor's bakkie, a law firm boardroom, a lodge reception. Never stock AI clichés: glowing brains, robots, binary code, lightbulbs, flickering circuitry.
`.trim()

const REPORT_TOOL = {
  name: 'submit_scout_report',
  description:
    'Submit the finished trend research and content ideas. Call this exactly once, after your research is done. ' +
    'Every trend must come from what you found in web search this session.',
  strict: true,
  input_schema: {
    type: 'object',
    additionalProperties: false,
    required: ['summary', 'trends', 'audienceQuestions', 'ideas'],
    properties: {
      summary: { type: 'string', description: 'Three to five sentences: what is moving right now and where Seamwise should lean in.' },
      trends: {
        type: 'array',
        description: '5 to 8 trends: platform/format trends, industry/news trends, and audience conversation trends.',
        items: {
          type: 'object',
          additionalProperties: false,
          required: ['title', 'type', 'whatsHappening', 'whyItMattersForSeamwise', 'momentum', 'sourceUrls'],
          properties: {
            title: { type: 'string' },
            type: { type: 'string', enum: ['platform-format', 'industry-news', 'audience-conversation', 'seasonal-moment'] },
            whatsHappening: { type: 'string' },
            whyItMattersForSeamwise: { type: 'string' },
            momentum: { type: 'string', enum: ['rising', 'peaking', 'steady', 'evergreen'] },
            sourceUrls: { type: 'array', items: { type: 'string' } },
          },
        },
      },
      audienceQuestions: {
        type: 'array',
        description: 'Real questions and pain points the target audience is voicing online right now, phrased the way they would phrase them.',
        items: { type: 'string' },
      },
      ideas: {
        type: 'array',
        items: {
          type: 'object',
          additionalProperties: false,
          required: [
            'title', 'format', 'platform', 'pillar', 'service', 'goal', 'trendLink', 'hook',
            'outline', 'caption', 'cta', 'hashtags', 'visualDirection', 'effort',
          ],
          properties: {
            title: { type: 'string' },
            format: { type: 'string', enum: ['carousel', 'reel', 'static-image', 'talking-head', 'linkedin-document', 'story', 'text-post', 'infographic'] },
            platform: { type: 'string' },
            pillar: { type: 'string', enum: ['educate', 'awareness', 'proof-and-examples', 'behind-the-build', 'myth-busting', 'trust-and-popia', 'community'] },
            service: { type: 'string', description: 'The Seamwise service or package this idea teaches people about.' },
            goal: { type: 'string', enum: ['followers', 'education', 'awareness', 'leads'] },
            trendLink: { type: 'string', description: 'Which trend this rides and why now. Say "evergreen" if none.' },
            hook: { type: 'string', description: 'The first line or first 2 seconds. Specific, scroll-stopping, in brand voice.' },
            outline: {
              type: 'array',
              description: 'Slide-by-slide for carousels and documents, scene-by-scene (with on-screen text) for video, or layout notes for a static post.',
              items: { type: 'string' },
            },
            caption: { type: 'string', description: 'Ready-to-post caption in brand voice. No em dashes.' },
            cta: { type: 'string' },
            hashtags: { type: 'array', items: { type: 'string' } },
            visualDirection: { type: 'string', description: 'What to shoot or design: setting, props, colours, text overlay, audio if video.' },
            effort: { type: 'string', enum: ['quick', 'medium', 'production'] },
          },
        },
      },
    },
  },
}

function buildPrompt(brief) {
  const lines = [
    `Today's date: ${new Date().toISOString().slice(0, 10)}.`,
    `Platforms: ${(brief.platforms || []).join(', ') || 'Instagram, LinkedIn'}.`,
    `Service to focus on: ${brief.service || 'all Seamwise services'}.`,
    `Audience / industry: ${brief.audience || 'South African SME owners and managers'}.`,
    `Main goal: ${brief.goal || 'grow followers and educate'}.`,
    `Formats wanted: ${(brief.formats || []).join(', ') || 'a mix'}.`,
    `Number of content ideas: ${Math.min(Math.max(Number(brief.ideaCount) || 8, 3), 15)}.`,
  ]
  if (brief.notes) lines.push(`Extra notes from Maria: ${brief.notes}`)
  return (
    'Research what is trending right now and turn it into content for Seamwise.\n\n' +
    lines.join('\n') +
    '\n\nResearch plan:\n' +
    '1. Search for current content format trends on the named platforms (carousel styles, reel formats, hooks, B2B creator trends) from the last 1 to 3 months.\n' +
    '2. Search for current news and conversations about AI, automation, data and POPIA among South African businesses and the named industry (Information Regulator actions, AI adoption surveys, WhatsApp Business changes, local events).\n' +
    '3. Search for the questions and frustrations business owners in that audience are voicing (forums, LinkedIn posts, Reddit, industry press).\n' +
    '4. Note any upcoming seasonal moments in South Africa that content could ride.\n' +
    'Prefer sources from the last 90 days, and South African sources where they exist. Do not invent statistics; if you cite a number, it must come from a source you found.\n\n' +
    'Then design the content ideas. Each idea must teach the audience something useful about one Seamwise service, ride a trend you found (or be marked evergreen), and fit the platform. ' +
    'Mix pillars and formats. Use the worked examples and real prices where they help. ' +
    'When finished, call submit_scout_report once.'
  )
}

function validateReport(input) {
  const ok =
    input &&
    typeof input.summary === 'string' &&
    Array.isArray(input.trends) &&
    Array.isArray(input.audienceQuestions) &&
    Array.isArray(input.ideas) &&
    input.ideas.every((i) => i && typeof i.title === 'string' && Array.isArray(i.outline))
  return ok
}

// Collect every page the web search returned, so the app can list sources.
function collectSources(content, sources) {
  for (const block of content) {
    if (block.type === 'web_search_tool_result' && Array.isArray(block.content)) {
      for (const r of block.content) {
        if (r.type === 'web_search_result' && r.url && !sources.has(r.url)) {
          sources.set(r.url, { url: r.url, title: r.title || r.url, age: r.page_age || null })
        }
      }
    }
  }
}

/**
 * Runs the research. `onStatus(text)` is called with progress lines so the
 * HTTP route can stream them and keep the connection alive.
 */
export async function runTrendScout(brief, onStatus = () => {}) {
  const tools = [
    { type: 'web_search_20260318', name: 'web_search', max_uses: MAX_SEARCHES, user_location: { type: 'approximate', country: 'ZA' } },
    REPORT_TOOL,
  ]
  const system = `You are Seamwise's market and trend research analyst and content strategist. You research live trends and turn them into content that grows Seamwise's following and teaches South African business owners what connected systems, automation and practical AI can do for them.\n\n${SEAMWISE_OVERVIEW}\n\n${BRAND_VOICE}`
  const messages = [{ role: 'user', content: buildPrompt(brief) }]
  const sources = new Map()
  let container
  let nudged = false

  for (let round = 0; round < MAX_ROUNDS; round++) {
    const params = {
      model: MODEL,
      max_tokens: 64000,
      thinking: { type: 'adaptive' },
      output_config: { effort: 'high' },
      betas: ['server-side-fallback-2026-07-01'],
      fallbacks: 'default',
      system,
      tools,
      messages,
    }
    if (container) params.container = container

    const stream = client.beta.messages.stream(params)
    stream.on('contentBlock', (block) => {
      if (block.type === 'server_tool_use' && block.name === 'web_search' && block.input?.query) {
        onStatus(`Searching: ${block.input.query}`)
      } else if (block.type === 'tool_use' && block.name === REPORT_TOOL.name) {
        onStatus('Writing up the brief')
      }
    })
    const message = await stream.finalMessage()
    if (message.container?.id) container = message.container.id
    collectSources(message.content, sources)

    if (message.stop_reason === 'refusal') throw new Error('The model declined this request.')

    if (message.stop_reason === 'pause_turn') {
      onStatus('Still researching')
      messages.push({ role: 'assistant', content: message.content })
      continue
    }

    const call = message.content.find((b) => b.type === 'tool_use' && b.name === REPORT_TOOL.name)
    if (call) {
      if (message.stop_reason === 'max_tokens' || !validateReport(call.input)) {
        throw new Error('The report came back incomplete. Try fewer ideas.')
      }
      return { ...call.input, sources: [...sources.values()], model: message.model, createdAt: new Date().toISOString() }
    }

    // Finished talking without submitting: ask once for the report.
    if (nudged) break
    nudged = true
    messages.push({ role: 'assistant', content: message.content })
    messages.push({ role: 'user', content: 'Please submit your findings now by calling submit_scout_report.' })
  }
  throw new Error('The research did not finish. Please try again.')
}
