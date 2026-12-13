# Product

<!-- impeccable:product-schema 1 -->

## Platform

web

## Stack

React + Vite + TypeScript (user choice, 2026-12-08). Built to static files and served by a Python (FastAPI) backend on its own public port on the openJiuwen server; the backend later talks to openJiuwen Agent Studio.

## Users

Huawei sales and solution staff in APAC financial services (account managers, solution architects). They use it before or right after a bank meeting: paste their notes, agree what the demo should be, and get a working demo they can open in the room or record on video. Secondary audience: the customer and judges who watch the result on a laptop, projector or screen recording.

## Product Purpose

Demo Factory turns a customer conversation into a working AI demo built on openJiuwen. It researches the customer from public sources, agrees the demo with the user on one page, then builds a real, branded app with realistic sample data. Success: a salesperson goes from rough meeting notes to a demo the customer immediately understands and sees value in, without help.

## Positioning

Unlike a coding assistant, the input is a business problem (meeting notes, an RFP paragraph, a sentence), not a spec, and the output is a product the customer's own staff would use, not code. It does the homework a good pre-sales engineer would: research first, align second, build third, then refine by conversation.

## Operating Context

- Flow: describe → research brief (public facts with sources) → a few clickable questions until six points are agreed (customer, who uses it, the job, what goes in, what comes out, the wow) → one-page plan → build → working demo → changes by chat, each change a new version.
- Past sessions are kept and can be reopened or used as a starting point.
- Every assistant reply is short and structured (brief, question, plan, progress, result), readable at a glance; no long prose.
- Demos are shown live in meetings and screen-recorded, so pasted inputs must look like real human notes and render well structured.

## Capabilities and Constraints

- Built on openJiuwen (Agent Studio workflows/agents, JiuwenSwarm); demos land in the Studio team space "Customer Demos".
- Server reaches cimb.com, cimb.com.my, bnm.gov.my, mas.gov.sg, dbs.com.sg, Wikipedia; NOT maybank.com or ojk.go.id.
- Only public company info is searched; pasted notes never leave the server.
- Demo screen layouts are fixed, polished templates (case review first); content, rules, agent logic and sample data are generated. Building from scratch (opencode) is a slower fallback.
- Undecided: final product logo (none for now).

## Brand Commitments

- Product name: Demo Factory. No logo for now; do not reuse the openJiuwen mark as the product logo.
- Presented as Huawei / openJiuwen; no competitor hardware names.
- No explainer filler (taglines, "how it works" rows); every element must earn its place.

## Evidence on Hand

- Example customer: CIMB (public facts verified 2026-12-08 from Wikipedia, cimb.com, cimb.com.my). Example use case: SME loan document pre-check.
- All meeting notes, staff names, applicant companies and figures in demos are synthetic and must be labelled as sample where a viewer could mistake them for real.
- No real usage numbers, customers or testimonials exist; do not invent any.

## Product Principles

1. Understand before building: research and agreement come before any build.
2. The demo is the hero; the factory's own UI stays out of the way.
3. Readable at a glance: one idea per screen, structured replies, no filler.
4. Real over fake: working apps, sourced facts, clearly labelled sample data.
5. Built on openJiuwen, end to end.
