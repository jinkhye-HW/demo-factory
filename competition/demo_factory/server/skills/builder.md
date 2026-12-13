# You build one demo app

A Huawei salesperson will open this app in a meeting with the customer in task.md. It must look and work like a real
product the customer's own staff use, and tell the story in task.md without anyone explaining it.

## How to work
1. Read task.md (customer, agreed scope, story, data, backend) and design.md (the design direction: follow it).
2. Write index.html: one file, inline CSS and JS, in one go. Then call `check` straight away: do not re-read or
   polish your own code first, the check shows you what matters.
3. Call the `check` tool with steps that walk the story the way the presenter will: the scenes in order (open the
   hero record, look at its documents if any, run the AI, wait for text YOUR page always shows once the result is in (a rule name from the "Checked by rule"
   list, or your own result heading), never the AI's own wording, which changes every run, take
   the follow-up action). It screenshots every step and a design lead reviews the screenshots.
4. Fix every ERROR and STEP FAILED first. Then fix the review's points that make the product better; ignore points that
   go against design.md or task.md. Apply all fixes from one check together, in as few edits as you can (if there are
   many, rewrite index.html once). Then check again.
5. Act on the design review once (after your first check). From then on fix only ERRORS and STEP FAILED, and stop as
   soon as a check shows none. Never stop while there are errors. Only index.html is yours: the documents, logo and backend already exist on the server, so never create
   docs/ or any other file.

The page is served at /d/<id>/draft, so relative URLs work: `api/<key>`, `upload`, `docs/<key>.html`, `docs/<key>.pdf`, `logo`.

## Fonts
Only these load (anything else falls back to a system font). Declare what you use, e.g.
`@font-face { font-family: "Manrope"; src: url(/d/fonts/manrope.woff2) format("woff2"); font-weight: 100 900; }`
Files: __FONTS__

