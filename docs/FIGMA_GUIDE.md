# Figma deliverable: screens, flow and states

The prototype's UI is the high-fidelity design, so the Figma file and the working app match. Screenshots of every screen are in `docs/screens/`.

## How to build the Figma file
1. **Quickest:** create a Figma file and drag in the PNGs from `docs/screens/`, one frame per screen (1440 px wide). Add arrows between frames with Figma's prototype links to show the flow.
2. **Editable layers:** use a Figma plugin that imports web pages (e.g. *html.to.design*) on the running app. Check the plugin's current instructions; for a localhost page you may need its browser extension.
3. Add the **error and empty states** below as extra frames. These show product depth.

## User flow
```
[1 Docs] → [2 Review AI understanding] → [3 Sandbox access] → [4 Generate & test (self-healing)] → [5 Approve] → [6 Go live] → [Insights]
                     ↑ edit / confirm flagged items             ↑ regenerate                                     ↑ rollback
```

## Screens
| # | Screen | Screenshot | Key elements | Why (UX reasoning) |
|---|---|---|---|---|
| 1 | Docs | `01_docs.png` | docs URL, paste fallback, app name, progress timeline | one input to start; fallback for JS-rendered docs |
| 2 | Review AI understanding | `02_review.png`, `02b_review_confirmed.png` | overall confidence; cards for auth, pagination, rate limits with **evidence quote + "Verified in docs" / "Not found in docs"**; endpoints table; least-privilege scopes; field mapping; usage strategy; open questions; data selection; JSON edit | non-developers confirm *facts*, not code; flags draw attention only where needed |
| 3 | Sandbox access | `03_sandbox.png` | base URL, masked token, minimum scopes, "what the sandbox enforces" panel | builds trust before asking for a credential |
| 4 | Generate & test | `04a_generating.png`, `04_generate.png`, `04c_sample.png` | live progress; attempt cards with 11 checks; "AI repaired it" + what changed + diff; code / explanation / sample data / logs tabs; download | shows *proof* it works, not just code |
| 5 | Approve | `05_approve.png` | version, hash, reviewer name, "I reviewed" checkbox, check summary | accountable, auditable go-live |
| 6 | Go live | `06_live.png` | production credentials, run sync, sync history and alerts, versions and rollback | operate and monitor |
| 7 | Insights | `07_insights.png` | KPIs (seats, active, inactive, utilisation, **savings**), by-role bars, recommendations (reclaim vs. review), user table, CSV | connects the integration to CloudEagle's value |
| 8 | Connectors | `08_connectors.png` | metrics strip (first-try pass rate, after self-healing, time, cost), list with status and health | portfolio view |
| 9 | Audit log | `09_audit.png` | who did what, when | security and compliance |
| 10 | AI setup | `10_ai_setup.png` | provider cards (free badges), setup steps, key field, Save & test | anyone can run it for free in minutes |

## Extra states to design (not in screenshots)
- **Docs unreadable:** "Very little text found; page may need JavaScript. Paste docs or the OpenAPI URL."
- **No usage endpoint found:** warning on step 2; insights show "usage unknown".
- **All 3 attempts failed:** red banner with failing checks, "Edit profile" and "Regenerate" actions, and "Request help from CloudEagle".
- **Production sync failed / token expired:** critical alert; "previous data kept"; "Update credentials".
- **Drift alert:** "User count changed −62% since last sync."
- **Empty connectors list:** call to action to build the first one.

## Visual system: "Signal Network"
Derived from what the product does: data flows from many SaaS apps into one hub, and is checked along the way.
- **Background:** live canvas of app nodes connected to a central hub, with data packets flowing in. A dashed **sandbox ring with a radar sweep** surrounds the hub; some packets are stopped there (red) to show that tests catch problems. A slow aurora gradient and film grain sit behind it, with parallax on scroll and mouse.
- **Surfaces:** glass cards (blur 16px, 1px hairline border, inner highlight, layered shadow), a cursor-following spotlight, and a gradient border glow on hover.
- **Fonts:** Space Grotesk (headings), Inter (text), JetBrains Mono (code).
- **Color tokens (dark / light):**
  - background `#050716` / `#F3F5FF`
  - text `#E9ECFF` / `#0D1230`
  - accent `#818CF8` / `#4F46E5`
  - signal `#22D3EE` / `#0891B2`
  - pass `#34D399`, review `#FBBF24`, fail `#FB7185`
- **Motion:**
  - headings reveal word by word
  - sections fade up with a stagger
  - numbers count up; bars and rings fill in
  - a scan line sweeps across each sandbox test
  - 3D tilt on bento tiles; magnetic primary buttons with a shine sweep; ripples on click
  - sliding tab indicator; page transitions with skeleton loaders
  - circular reveal when switching dark/light mode
- **Layout:** bento grids (home, metrics, insights), a sticky stepper, and a sticky "how it works" section.
- **Extra screenshots:** `11_mobile_home.png`, `12_mobile_insights.png`, `13_light_mode_home.png`.
