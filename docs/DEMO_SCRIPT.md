# 3-minute demo script (for a screen recording)

**0:00 Problem (15 s).** "CloudEagle needs users and usage data from every SaaS app, but each integration is engineering work and the long tail never gets built. I built a tool that turns API docs into a safe, tested connector in minutes."

**0:15 Docs (15 s).** Paste the docs URL → Analyse. "It reads the docs and keeps the parts about auth, users, pagination and rate limits."

**0:30 Review (35 s).** "The AI must quote the docs for every claim, and we check each quote really exists. Auth and pagination are verified. The AI also claimed a rate limit of 100 per minute, but that's not in the docs, so it's flagged." Click *Mark as checked*. Point at least-privilege scopes and field mapping. Confirm.

**1:05 Sandbox (10 s).** Paste a read-only token. "It's encrypted and never written into code or sent to the AI."

**1:15 Generate (45 s).** Generate. "Eleven checks run against the API. Attempt 1 failed two: it stopped after page 1, and a bad token crashed it. The AI read the failures and fixed both; here's the diff. Attempt 2 passes every check, including retrying the API's 429 and 503 errors." Show the code tab and sample data.

**2:00 Approve and go live (25 s).** Approve with your name. "Approval is tied to this exact code's hash." Run the production sync: 57 users.

**2:25 Insights (25 s).** "19 of 57 seats show no activity in 30 days: 17 to reclaim, 2 admins to review, about $2,400 a year on one small app." Export CSV.

**2:50 Close (10 s).** "Sandbox first, human approval, read-only by design, and every action audited. Switching from demo mode to a real model is one line in the config file."
