# Handoff: china-ma-match (mamatch)

Last updated 29 Oct 2026. Read this first, then `README.md`. Private background (not in the public repo):
`docs/research.md`, `docs/design-v2.md`, and Joe's pilot plan at
`~/Documents/kimi/tasks/2026-10-24/21-21-56-3d0b2468/china_small_ma_pilot_and_ai_website_plan.md`.
Research brief for Kimi (26 Oct): `docs/kimi-handoff.md`; Kimi writes its findings to `docs/kimi-research/`
(both gitignored). Read `docs/kimi-research/00-index.md` first when it exists.

Keep this file current after each meaningful piece of work (Joe's standing instruction).

The Teaser Studio provides upload, sequential batch scanning and extraction, inline source
review, generation of both language drafts and protected PDF preview and download. It
leaves unusable files isolated and reuses drafts when the inputs and checks match.

PR #36 follow-up: the teaser PDF now localises the transaction overview from existing saved
teaser facts, including sector, province, financial bands and transaction type. Both editions
use separators supported by their PDF fonts. The Linux acceptance run uses the committed
exporter for both fictional companies and checks the four outputs in Poppler.

## Multiple fiscal years from one tax upload

Combined annual tax returns and explicitly headed year-comparison columns now produce
separate fiscal-year proposals with local units and page-level evidence. Confirmation uses
the existing review workflow to preserve other years. Full regression: 259 passed.
[PR #40](https://github.com/joechangaloha-sys/china-ma-match/pull/40).

## Teaser Studio layout and mixed uploads

The Studio groups documents, financial review, follow-up questions and draft export in a responsive bilingual
layout. A batch can mix financial, tax and corporate evidence. The browser processes only newly uploaded files
through the existing quarantine and local scanner. Content-based classification sends known statements and tax
forms to the rules parser and lets the analyst classify uncertain files. Later batches preserve prior reviews,
and qualitative disclosures still require manual verification. Full regression: 260 passed.
[PR #41](https://github.com/joechangaloha-sys/china-ma-match/pull/41) is deployed.

## Private review draft after upload

The new upload action opens a bilingual internal teaser preview after the batch is scanned and parsed.
Proposed values are marked, disputed values are withheld and missing values stay visible. The preview has no
export or release record. Reviewers can correct and confirm figures directly, then generate the exportable
version through the existing verified-data and release controls.
Local Chrome verified the three-year fictional Orchid workflow in Chinese. Full regression: 261 passed.
[PR #42](https://github.com/joechangaloha-sys/china-ma-match/pull/42) was deployed and verified on live Orchid.

## Chinese Orchid walkthrough

The deal-manager dashboard and landing page show a 66-second Chinese Orchid video beside the teaser launcher.
It covers batch upload, the private draft, three-year review, and the Chinese institutional PDF export. The
same-site video uses the deal-manager access check and supports byte ranges for playback and seeking. Full regression: 262 passed.
[PR #43](https://github.com/joechangaloha-sys/china-ma-match/pull/43).
The Studio also shows the same walkthrough above the upload form for deal managers who open a project directly. Full regression: 262 passed.
[PR #44](https://github.com/joechangaloha-sys/china-ma-match/pull/44).
Both placements now use the 68-second Chinese Orchid walkthrough with the iPhone Safari review cards,
confirmation status, and expandable evidence. Full regression: 262 passed.
[PR #46](https://github.com/joechangaloha-sys/china-ma-match/pull/46).

## Teaser Studio financial review on mobile

The three-year review gives each figure its own card on narrow screens in both editions. Each
card includes the fiscal year, metric, amount and status, with source evidence and review
controls directly below them. Long source filenames and quotations wrap inside the card.
On wider screens, the same evidence and controls appear in the financial table.
Safari passed 14 bilingual viewport checks from 320 to 1440 px using all 15 Orchid figures.
Full regression: 262 tests passed. [PR #45](https://github.com/joechangaloha-sys/china-ma-match/pull/45).

## Three-year institutional teaser and source-backed company profile

Institutional PDFs can carry a three-year confirmed financial table and an anonymised operating
profile, including licence/ownership, customers, competition and outstanding creditor categories.
Disclosure uses saved claims with the existing release controls. The brief and legacy PDFs remain
available, and incomplete three-year history is omitted. Full regression: 256 passed.
[PR #39](https://github.com/joechangaloha-sys/china-ma-match/pull/39) is awaiting deployment approval.

## Dashboard shortcut for teaser creation

The deal-manager landing page and pilot metrics dashboard let the manager select a project
and open its existing Teaser Studio directly. The shortcut is bilingual and uses the same
internal role checks as the studio. Total regression: 255 passed. Browser spot checks passed
for the English desktop landing page and Chinese mobile metrics dashboard. Live verification
confirmed Orchid opens directly from both entry points in both languages. [PR #38](https://github.com/joechangaloha-sys/china-ma-match/pull/38).

## Institutional PDF and streamlined demo entry

Branch `chatgpt/institutional-teaser-export` adds a two-page institutional export alongside the
brief, with the same bilingual layout and protected download route. Both formats use the saved
anonymised version. The institutional format includes financial ranges and controlled transaction
terms and omits unsupported terms. Demo sign-in now presents only role choices; an eight-character
demo passcode is allowed with an independent cookie-signing key and limited submission attempts.
Rotating the live demo passcode is a separate configuration operation.
Full regression: 253 passed. [PR #37](https://github.com/joechangaloha-sys/china-ma-match/pull/37).

## Teaser Studio follow-up — 14 December 2026

PR #36 adds an evidence-linked transcription flow for handwriting and unclear scans, a bounded local
OCR contrast retry, more conservative A100000/A105000 extraction, and Poppler/ClamAV binaries in
the standard container build. The legacy extraction route also enforces local-only processing.
Studio drafts require confirmed values linked to originals that still pass the integrity check.
Encrypted files require an authorised, locally unlocked copy. The scanner still needs current signatures.

## Automated teaser construction studio — 14 December 2026

Branch `chatgpt/automated-teaser-studio` adds batch quarantine uploads, local PDF/XLSX/DOCX/image processing,
macOS Vision or local Tesseract Chinese OCR, A100000/A105000 extraction, three-year financial reconciliation and
automatic follow-up questions. Local OCR uses Tesseract or macOS Vision when available and a bundled RapidOCR/ONNX
fallback verified against the fictional Chinese scan. Accounting profit, net profit, taxable income and income tax remain separate.
Every proposed value retains document/page/source text/confidence and needs deal-manager confirmation before it can
seed the existing anonymised bilingual teaser engine. Existing re-identification, evidence, seller-approval and
release gates remain unchanged. The new bilingual studio exports institutional Easy Deal PDFs. Two complete fictional
packages (stable Project Orchid and volatile/loss-recovery Project Ember), focused end-to-end tests, operating guide
and video script are included. No external AI, provider account, production deployment, publication or main merge was
performed. Validation: 243 tests passed; bilingual desktop/mobile browser QA passed with no horizontal overflow.
PR: https://github.com/joechangaloha-sys/china-ma-match/pull/36

## Public marketing sitemap — 24 November 2026

[Pull request 25](https://github.com/joechangaloha-sys/china-ma-match/pull/25) adds anonymous crawl instructions and a sitemap for the Chinese and English introduction and services pages on the production marketing branch. Private routes retain the existing demo gate. The production rollout and Google sitemap submission are pending.

## Sell page trust and wording fixes, plus a debug crawl — 18 November 2026

A blind review of `/sell` (as an owner in their 60s, an accountant and a skeptical owner) found trust gaps, stiff
wording and two bugs. Branch `claude/sell-page-trust`:
- Company name is now optional (stored as `未提供 Not given`). Only name and contact are required.
- A confidentiality promise sits beside the submit button.
- The Chinese form asks for revenue and profit in 万元, using a hidden `unit=wan` field. The server divides by 100,
  so figures are still stored in RMB m. The English form still uses RMB m.
- Plainer wording:
  - 委托授权核验 → 确认出售权限
  - 投资方关注事项 → 买方会问的问题
  - New third "why now" point
  - Adviser fee-share sentence rewritten
  - English step and field labels fixed
- Nav item 出售项目/Opportunities is now 在售企业/Businesses for sale.
- Bug: the label `工业服务(检测/维保)` broke the Chinese/English split, so it is now `工业服务（检测、维保）`.
- Bug: added the ten missing provinces (new macro-region 华南) and an `其他` option. The listings filter skips `其他`.
- Debug crawl: 330 GET loads (5 roles × both editions). No 5xx or exceptions. The remaining mixed-language flags
  are seeded names or user-entered data. The demo offer conditions stay
  in both languages on purpose (the seller page splits them). The buyer's edit box shows the raw text, which is fine for data.

Waiting on Joe: an operator identity line above the form (entity, city, phone, named deal manager) and actual
amounts for the preparation and outreach fees in the seller FAQ.

## Sell page "why now" block — 18 November 2026

Joe confirmed the pilot's main early problem is getting enough sellers to list. Branch `claude/sell-why-now`
adds a short block above the process steps on `/zh/sell` and `/en/sell`: successors are hard to find, inheriting
shares is complicated, starting early keeps the owner in control. There is deliberately no tax argument, because
China has no inheritance tax. The tone stays gentle: no pressure or fear wording. 210 tests pass. Checked both
editions on desktop and at 375px (no overflow). The static demo rebuilds from `main` via Pages.

## Internal language cleanup — 31 October 2026

Joe reported mixed Chinese/English on 试点数据 and other internal pages; each edition must be monolingual.
PR: https://github.com/joechangaloha-sys/china-ma-match/pull/17 (unmerged, cumulative over #16).
Converted legacy hard-coded bilingual templates for metrics, adviser/buyer checks, mandates, pipeline,
new-mandate form, audit, target workspace and shared fee panels to explicit selected-edition labels.
Localised status dictionaries, controls, accessible labels, placeholders and audit captions. Added display
aliases for known fictional seed labels only; original records and audit JSON remain unchanged. Registry,
licence, invoice and contact identifiers remain data. Original source disclosures remain editable data.
Teaser/memo lists show only the selected edition. Locale links and original dropdown submission values
are preserved. 210 tests passed, including legacy live pipeline notes, language checks on seven internal routes, document filtering,
immutable saved records and English province-label/Chinese canonical-value regression coverage.
Deployed 28356cf on Tencent. Verified seven internal routes in both editions at 390/1366px; no horizontal overflow.
Chinese dashboard is fully Chinese and English dashboard fully English. Legacy pipeline note also verified clean.
MFA remains disabled; the local scanner remains active. Do not merge older cumulative PRs independently.

## MFA prepared but not live — 31 October 2026

Joe: "got it. set it up but no need to make it live. so i don't ned to send an email".
No email, invitation, personal account or phone enrollment is needed now. Keep MFA code prepared,
but set MAMATCH_MFA_ENABLED=false and MAMATCH_MFA_REQUIRED=false on Tencent. The feature switch hides
links and disables all enrollment/challenge/activation routes. Existing enrolled users must never be
downgraded to password-only access; confirmed live enrollment count is zero. Local scanner stays active.
PR: https://github.com/joechangaloha-sys/china-ma-match/pull/16 (unmerged).
Verified on Tencent: both flags false, MFA routes return 404, links absent, no enrolled accounts, scanner ready.
199 offline tests pass. Branch kimi/mfa-staged is cumulative over #15; do not merge older PRs independently.
Enable MFA only after a new explicit activation instruction. No merge authorised for this task.

## Local scanner and personal MFA — 31 October 2026

PR: https://github.com/joechangaloha-sys/china-ma-match/pull/15 (unmerged).
Cumulative branch includes #13/#14; review/merge #15 rather than merging all independently.
Joe authorised installing the local scanner and setting up MFA. Existing SSH access suffices.
Installed host ClamAV/FreshClam, downloaded official signatures and configured a 0660 group-restricted
Unix socket, no TCP scanner port, automatic updates/self-check reload, single scan thread and memory
limits suitable for the 2 GiB host. Web container streams bytes locally and checks loaded-definition age;
stale/offline/error results remain quarantined. A pre-MFA database backup is saved on Tencent.
Generated a persistent Fernet key in the private server env without displaying or committing it.
MFA-required policy applies to personal accounts at password-first login/registration/activation.
Shared seeded fictional demo accounts are explicitly exempt only in demo mode and cannot enroll phones.
Encrypted seeds, replay protection, one-use recovery codes, challenge/account attempt limits, session
revocation and sensitive-page headers are implemented. Activation tokens are redacted in access logs.
Private account settings: /zh/account/mfa and /en/account/mfa. See docs/MFA.md and docs/UPLOAD_SECURITY.md.
198 offline tests pass. The first deployment exposed a legacy PostgreSQL Boolean-default migration bug;
the previous review build was restored, and the helper now uses portable TRUE/FALSE literals with regression coverage. User's personal email was requested; the user must choose their password and
scan/confirm their own authenticator. Do not enroll an agent-owned device, print seeds/recovery codes,
send an invitation email or create an administrator without the user's chosen email.
Deployed review branch kimi/scanner-mfa as 2364a9c. Actual clean-file/EICAR detection and rollback-only
PostgreSQL MFA enrollment/replay/recovery checks passed. Preserved 3 targets, 40 buyers, 13 matches,
0 documents, 2 handoffs, 6 handoff events and 5 existing users. Both language editions passed 320/390/1366
layout and monolingual checks. Loaded daemon database timestamps are rendered in UTC explicitly;
Ubuntu's read-only VERSION command is enabled for freshness checks, while shutdown/reload remain disabled.
Joe replied "WHAT IS MFA" to the personal-email question; explain password plus phone authenticator
codes. No personal email was supplied, no invitation/account was created, and no personal device was enrolled.
Your next user-dependent step is explaining enrollment and obtaining Joe's chosen personal email. External signing/VDR connections remain deferred.

## Upload quarantine and session controls — 31 October 2026

PR: https://github.com/joechangaloha-sys/china-ma-match/pull/14 (unmerged).
This cumulative branch includes the readiness dashboard from PR #13; review/merge #14 rather than
merging both independently. Joe authorised secure uploads and pilot access hardening, not a main merge.
All new/legacy files are quarantined; bounded format checks precede storage, and a local scan must pass
before downloads, extraction, claim/financial-field review or data-room inclusion. Integrity is rechecked
at use. Text parsers run in a bounded child process. Body limits apply before form/CSRF parsing.
The Tencent review environment has no scanner configured: uploads stay blocked, with a clear notice.
Local ClamAV image/signatures/update monitoring and EICAR verification remain outstanding; no external
scanner, signature provider or VDR connection/account was created. See docs/UPLOAD_SECURITY.md.
Sessions now expire at 30 idle minutes/12 hours; legacy sessions require fresh login. Users can revoke
all their own sessions at /account/sessions. MFA remains outstanding for real-data use.
New internal queue: /zh/internal/upload-security and /en/internal/upload-security, linked in navigation.
Both pages share the institutional layout, monolingual editions and laptop/phone checks.
Validation: 179 offline tests passed, including legacy upgrade, scanner result/error/timeout simulation,
format/package rejection, hash replacement, roles, evidence gates, body limits and session controls.
Before deployment, database backup saved on Tencent; baseline business counts: 3 targets, 40 buyers,
13 matches, 0 documents, 2 handoffs, 6 handoff events. Deploy branch kimi/secure-uploads for review.

## Deal-readiness review build — 31 October 2026

PR: https://github.com/joechangaloha-sys/china-ma-match/pull/13 (unmerged).
Added private `/zh/internal/readiness` and `/en/internal/readiness`, linked from internal navigation
and mandate pages. Read-only snapshots use latest language-specific versions, existing evidence/source
approval gates, verified buyers and current unexpired demo access. Links lead to actual review/handoff
screens; no approval, disclosure, signature, invitation or access grant is created. Non-example mandates
remain blocked pending external services. External connections remain deferred.
Shared institutional layout and locale-preserving navigation; static export included.
Validation: 156 offline tests pass, including role isolation, language purity, stale approvals,
expired access and no-write checks. Laptop and phone layouts checked. Deploy review branch
`kimi/deal-readiness` to Tencent; do not merge without Joe's review instruction.
Recommended next work: secure upload validation/quarantine, then pilot access hardening;
provider onboarding only when Joe resumes it.

## Main merged and Tencent deployment — 31 October 2026

Joe explicitly instructed: "merge the new pages with main so the website will show all the changes".
Cumulative PR #9 was merged as `fae4f62` and `main` deployed to Tencent Lighthouse.
This includes the teaser, information memo, NDA and LOI demos, both language editions,
shared institutional palette, approval controls and deferred NDA/VDR workflow.
The code is identical to the reviewed version that passed 150 tests.
The old rule against agent merges remains the default for future tasks; this merge
was explicitly authorised by Joe. Older review PRs contain superseded copies of
these changes and should not be merged over main. External providers remain deferred.



## NDA/VDR mock workflow and deferred connections (31 Oct 2026)

- Joe: "lets set up external connections later. record them as to-dos and continue building".
  Deferred checklist: `docs/INTEGRATIONS_TODO.md` and private `/internal/connections`. Intended account
  owner is a mainland company; pilot signers are mainland companies/individuals. No accounts, credentials,
  subscriptions, real signatures or external invitations were requested or created.
- Added persisted `DealHandoff` + append-only `HandoffEvent` ledger, mock request/completion/cancellation,
  agreement/party hashes, duplicate/stale receipt checks, human signatory-authority review, owner approval
  bound to room/viewer role/expiry, separate mock provisioning, expiry and revocation.
- Internal mandate match rows link to `/internal/handoffs/{match_id}`; owners approve/revoke in their
  seller portal. Old timestamp-only data-room grants no longer suffice. Every demo download and memo view
  rechecks active/current/unexpired access. Real mandates remain blocked. Cancellation applies only to
  unsigned pending requests; an old completion replay cannot revive revoked access.
- `/zh/handoff` and `/en/handoff` demonstrate nine scenarios in isolated temporary databases, linked from
  the existing workflow demo. Internal to-do/handoff screens are included in the static export too.
- External callbacks, provider-side enforcement, provider accounts and procurement remain deferred.
  Do not confuse a mock completion or local access flag with a real provider acknowledgement.
- Branch `kimi/nda-vdr-handoff` includes prior review work because main is still unchanged.
  PR: https://github.com/joechangaloha-sys/china-ma-match/pull/3. All 143 offline tests pass.
  Prior-version upgrade preserved 3 targets, 40 buyers, 13 matches and 0 documents; mock records/events
  were seeded once. Browser checks passed pending/revoked states and 375px Chinese/checklist layouts.
  Validate offline suite, legacy database upgrade, live zh/en scenarios, role checks and phone layouts;
  back up existing Tencent PostgreSQL before deploying the pushed review branch. Never merge for Joe.
- Live Lighthouse checks passed all 18 zh/en handoff scenarios, internal checklist/handoff views, role
  restrictions and CSRF denial. Existing records remain 3 targets/40 buyers/13 matches/0 documents;
  walkthroughs did not mutate saved handoffs. Mock records/events: 2/6. The pushed review branch is live;
  a restricted PostgreSQL backup was saved under `/opt/mamatch/backups/` before the upgrade.

## Evidence-bound document release (31 Oct 2026, branch kimi/release-controls)

- Joe approved the review recommendations and asked to build and show them on the website. First
  implementation: bilingual `/workflow` fictional walkthrough, clearer fee wording and worked examples,
  `ReleaseClaim` evidence records linked to mandate documents and hashes, analyst/seller approval hashes,
  seller info-memo approval, and release checks on public listing/detail pages and teaser distribution.
- Source/content/evidence changes invalidate release. Every assertion and public card field needs human
  evidence review. Fictional reviews are labelled and isolated from real mandates. Legacy hashless
  approvals are not trusted; example documents are regenerated, real documents require review.
- Document AI calls are disabled. Real mandates cannot use demo click NDAs, in-app buyer document downloads,
  name disclosure, post-NDA memo display or indicative offers until the verified-signature/external-VDR
  handoff is integrated. Fictional examples retain their demonstration flow.
- CSRF tokens protect signed-in forms; cross-origin submissions are rejected. Account sign-ins are limited
  after ten failures in a rolling 15-minute window. Docker now installs `uv.lock` with pinned uv.
- Prices are unchanged; the fee page explicitly shows the 15% effective minimum at RMB 2m and credits.
- Pending integrations: signature provider and signer authority proof; external VDR expiry/revocation;
  MFA, malware scanning, formal migrations, legal/data review; opt-in alerts/WeChat. The website labels
  these limits. Do not present this as a production launch or mainland CloudBase deployment.
- Validation: full offline test suite, legacy SQLite upgrade preserving 3 targets/40 buyers/13 matches,
  browser scenario checks and 375px layouts. PR: https://github.com/joechangaloha-sys/china-ma-match/pull/2. All 117 offline tests pass. Existing seller FAQ PR #1 is included
  in this branch; no merge or direct main push. The review branch is deployed to Lighthouse.
- Live HTTPS verification passed all 14 zh/en workflow scenarios, fee examples, seller wording, internal
  evidence view and a CSRF-protected form round-trip. PostgreSQL still has 3 targets, 40 buyers, 13 matches
  and 0 uploaded documents. A restricted database backup was saved under `/opt/mamatch/backups/` before
  the additive upgrade. Real-data/provider prerequisites above remain open.

## Seller-page success-fee FAQ (31 Oct 2026, branch kimi/seller-fee-faq)

- Added a "Questions from sellers" / 卖方常见问题 section to the public seller page (`page_sell.html`), with one
  bilingual entry explaining the success fee for outreach clients: 4% of the deal value, minimum RMB 300,000,
  earlier preparation and outreach fees credited, charged only at closing; free-listing sellers pay no success
  fee. Amounts come from `config.py` (`SUCCESS_FEE_RATE`, `SUCCESS_FEE_MIN_RMB`), so they stay in step with the
  fees page, and the entry links to `/fees`. All 104 tests pass (`uv run pytest`); both editions render with no
  language leakage. PR: pending push access from this environment.

## Live fictional demo and Git updates (29 Oct 2026)

- **Lighthouse demo:** Singapore server `43.153.223.242`, temporary HTTPS address
  `https://43.153.223.242.sslip.io`. The public `main` branch contains the dynamic demo (`056ad25`) and Git
  deployment route (`93be97b`). Joe reports that the deployed site responds, `/health/ready` returns 200, existing
  records survived the switch (40 buyers, 15 teasers, 13 matches and others), and the outer passcode is unchanged.
- **Routine updates use Git, not ZIP uploads.** Change and test locally, commit, run `git push`, then run
  `deploy/lighthouse/deploy.sh` from the repository root. An optional branch argument deploys another branch.
  Only code pushed to GitHub is deployed. `UPLOAD_TO_LIGHTHOUSE.command` and `install.sh` are first-install-only;
  do not build new ZIP bundles for ordinary updates.
- `deploy.sh` connects as `ubuntu` using Joe's SSH key (`~/.ssh/id_ed25519`), then clones/pulls `origin/main` into
  `/opt/mamatch-src` and matches it exactly to GitHub with a remote hard reset. It rebuilds with Docker Compose,
  waits for `/health/ready`, and prunes old images. Never edit `/opt/mamatch-src` directly on the server.
- **Server layout:** `/opt/mamatch-src` is the deployment source; `/opt/mamatch` retains `.env` (PostgreSQL password,
  demo passcode and public URL) and `DEMO_LOGIN.txt`. Compose reads secrets with `--env-file`; `show_login.sh`
  remains the way to retrieve demo login details. `compose.git.yaml` changes only the web build context to `../..`.
  The Compose project remains `mamatch-lighthouse`, preserving the PostgreSQL, uploads, Caddy-data and Caddy-config
  volumes. **Never run `docker compose down -v`.**
- The repository is **public**: never commit `.env`, passwords, keys or genuine business data. Fictional demo data
  only. `.gitignore` excludes `release/`, `.test-tools/` and `.DS_Store`. On 29 Oct the old release ZIPs (with
  their `.sha256` files) and the extracted `release/mamatch-lighthouse-demo 2/3/4` folders were moved to the macOS
  Trash. `release/` still holds the original extracted folder, the two guides and the `verify-*` test folders.

## Where things are

- **Code:** public repo https://github.com/joechangaloha-sys/china-ma-match (`main`, remote `origin`). This Mac's
  `gh` and git use the **joechangaloha-sys** account by default.
- **Static demo (for reviewers, e.g. a colleague in China):** https://joechangaloha-sys.github.io/china-ma-match/
  (demo guide: `/zh/demo/index.html`). Rebuilt and redeployed by `.github/workflows/pages.yml` (tests + export,
  Node 24 action versions) on every push to `main`. Build locally with `uv run mamatch export-static`.
  github.io can be slow in mainland China; fallback is zipping `static-demo/` and sending it.
- **Kept out of the public repo:** `docs/research.md`, `docs/design-v2.md` (gitignored; scrubbed from history on
  25 Oct; a pre-rewrite backup bundle was saved in `$TMPDIR`).
- **Pending:** deleting the empty old repo `joechang-aloha/china-ma-match`. A terminal tab ("Delete old repo") runs
  `gh auth refresh -s delete_repo` for joechang-aloha, then deletes it and switches back to joechangaloha-sys;
  it was waiting for Joe to press Enter after approving in the browser. Check with
  `gh api repos/joechang-aloha/china-ma-match` (404 = deleted) and `gh api user --jq .login` (should be
  joechangaloha-sys).

## What Joe wants (decisions so far)

- An MVP following the pilot plan: a curated, AI-assisted marketplace and deal workspace for small private-company
  sales (pilot deals about RMB 2–20m), in Chinese and English, open to domestic and international buyers.
- **Stack: Python** (FastAPI + Jinja + SQLAlchemy; SQLite now, PostgreSQL when deployed). No Next.js rewrite.
- **Public site shows sellers only** (anonymised listings with size and the seller's ask, detailed search).
  Nothing about buyers is public. **Private portals** for sellers, buyers and advisers; **internal** pages for
  deal managers, clearly marked internal. Seller pages never mention plans or buyer-demand statistics.
- **Authority:** nothing reaches buyers until a deal manager verifies the owner's authority to sell. Advisers
  (accountants, lawyers, consultants) must be verified professionals and act only under the owner's own signed,
  revocable authorisation; approvals stay with the owner.
- **Fees** (placeholders in `config.py`): free listing and browsing; preparation pack RMB 40k; outreach retainer
  RMB 20k per 182 days; success fee 4% (min RMB 300k) for outreach clients, earlier fees credited; the platform
  takes 25% of fees the partner adviser invoices (site copy says so, disclosed to the client).
- **Brand:** "Easy Deal", company domain `easydeal.com.cn` (renamed from "mamatch" on 11 Nov 2026; the Python
  package, `MAMATCH_*` settings and `@demo.mamatch.test` demo sign-ins keep the old identifier); tagline 把企业交棒给对的人 / Hand your company on to the right owner. Founders
  described as having bulge-bracket, major law firm and Big Four experience; no personal names on the site.
  "Relay"/接棒 rejected as a brand (too close to existing M&A platforms and "Relay" M&A firms).
- **Look and languages** follow a separate reference project in `~/Documents` (read-only; never modify it):
  navy/brass house style; `/zh/` and `/en/` editions; neutral homepage picks the remembered switch choice, then the
  browser language, then English.
- Data residency, ICP and licensing are handled by Joe in China, outside the code. Patents: not now.
- Always ask before deleting any file under `~/Documents`.

## State of the code

104 tests pass (`MAMATCH_LLM=off uv run pytest`), including permission tests (other buyer, other seller, no data-room grant,
anonymous, adviser scope, revoked authorisation), the static export and dynamic-demo access/configuration tests.
Structure and routes: README.md.

Added 26 Oct: dynamic fictional-data demo deployment support. `web/demo.py` adds an expiring signed passcode
cookie, safe redirects, noindex headers and liveness/readiness checks; `web/app.py` validates configuration,
initialises the database and optionally seeds examples. `Dockerfile`, `container.py`, `compose.demo.yaml` and
`psycopg` support non-root CloudRun on `$PORT` with PostgreSQL. `deploy/tencent-cloud/README.md` is Joe's
account-to-publish guide; `demo.env.example` contains placeholders only. CloudRun maximum instances must stay
at 1 while startup seeding is enabled. Local uploads remain ephemeral until COS is implemented. Verified with
the full test suite, the `npm run dev` host/port preview check, and an equivalent isolated Docker/PostgreSQL 16
smoke test covering passcode access, health, seed data, English pages, seller form persistence and DB read-back.
`node scripts/visual_demo.mjs` also passed in isolated headless Chrome: passcode redirect, fictional-data warning,
Chinese homepage, English opportunities and 375 px Chinese opportunities, with no horizontal overflow. Screenshots
are in `artifacts/demo-visual/`; the script starts and stops the app and Chrome itself. Docker Compose itself was
not installed, so that exact Compose command was not executed. No Tencent resources were created and no real
credentials/data were used.

Local preview fix (27 Oct): executable `START_LOCAL_DEMO.command` starts the seeded fictional demo on port 7100
with passcode `demo-gate-local-only`; keep its Terminal window open, Ctrl+C stops it. It supports `--host`/`--port`,
and `npm run dev` uses the same launcher. Both `scripts/smoke_preview.py` and the full headless-Chrome visual test
pass through this launcher. This fixed Joe's `localhost refused to connect` report: a server must actually be running;
the preview URL alone does not start one in his external browser.

Tencent handoff package added 26 Oct: `scripts/build_tencent_bundle.py` creates `release/mamatch-tencent-demo.zip`,
a standalone operator guide and SHA256 file. The ZIP has Dockerfile at archive root and 105 files, with no local
DB, virtualenv, Git metadata, screenshots, research or credentials. `deploy/tencent-cloud/README.md` is the
comprehensive console-upload/redeploy/acceptance/troubleshooting guide; `deploy_demo.sh` is an optional redeploy
helper (`--check` tested only; no cloud deploy). The extracted ZIP independently passed all 104 tests and its
Docker image passed the isolated PostgreSQL 16 passcode/health/seed/seller-form/read-back smoke test. Verification
extraction directories are gitignored. The release ZIP is ready for console upload but is not deployed.

Layout is checked on phones and laptops: no page overflows sideways at 320, 375, 414, 768, 1280 or 1440 px (30
pages incl. every role's portal and the internal pages); the menu wraps on phones; wide tables scroll inside their
own box. Re-check with the iframe overflow script approach after big layout changes.

Added 25 Oct (after research on Acquire.com, Axial and similar marketplaces): **indicative offers** after the NDA in a fixed format
(`IndicativeOffer`, `offers.submit_offer`), compared side by side on the seller page (anonymised) and internally;
**send to ticked buyers in one step** on the seller page (`offers.approve_many`); **listing share panel** (QR code via
`segno`, copy text and link; links use `config.PUBLIC_BASE_URL`, set to the Pages address by the export); **guided
tour** (8 steps, both languages) in the static demo, started from the demo guide (`export.tour_steps`, `static-demo.js`).
Suggested but not built: a free indicative value range for sellers (careful: the plan rules out unreviewed AI
valuations) and saved searches with new-listing alerts for buyers.

Added 26 Oct (after a look across Axial and BizBuySell): listing pages show **what the sale includes** (premises,
permits, inventory: `Target.premises/permits/inventory`, vocab in `taxonomy.py`, set in the internal ask form), the
**year the figures cover** (`listing.figures_year`), **what buyers can get next** (NDA, info memo, data room:
`listing.readiness`) and **similar opportunities** (`listing.similar`). The board keeps short cards (`listing_card(full=)`).
**Report a problem** (`/opportunities/{id}/report`, stored as `listing_report` audit events, shown on the internal
mandate page) and a **code of conduct** page (`/conduct`, footer link). Six FAQ questions: what is sold, owner
handover, how the price is paid, no direct contact, avoiding scams, rules for everyone. Other ideas from that look,
not built: a seller "buyer demand" count, listing statistics for sellers, saved searches, buyer track-record
profiles, a quarterly market snapshot once there is enough data, a closed-deals page, and a buyer-side success fee
on a sliding scale as a pricing option.

Language: public pages and both portals show one language only, including match reasons (`i18n.reason`),
drafted teasers and memos (examples drafted separately in zh and en; `teaser.localised`), fee amounts and the
data-check label. Free text people type (offer conditions, notes) appears as typed. Test:
`test_wrong_language_text_stays_off_portal_pages`.

Rationale added to the FAQ and homepage (Joe's reasoning, 25 Oct; on 26 Oct the
market comparison on the site and in the FAQ became the US market: investment banks rarely below USD 25–50m, brokers and
marketplaces such as BizBuySell, PE-backed roll-ups in vets/HVAC/auto repair); the bakery and car-repair/dry-cleaner
examples; small companies are owners' main wealth; in China trust is the hard part. Joe's internal view: buyers
and sellers would use it even if ~7 in 10 listings were fully reliable at first, aiming for 9 in 10. The public
copy states only the 9-in-10 goal and shows per-listing verification (`listing.checks`). Next trust step promised
in the FAQ: document integrity checks (edited PDFs, registry-code match, balance sheet balances, figures agreeing
across documents, repeated invoice numbers), flagged for people to review.

Recent additions: detailed search (bands only, earnings only where the seller agreed), product/service line on
listings, landing-page rationale and FAQ, adviser portal with verified authorisation, tagline, static export,
GitHub Pages workflow.

## Next steps / open items

1. Finish deleting the old joechang-aloha repo (see Pending above).
2. Counsel review needed for the NDA text (`offers.NDA_TEXT`) and the owner's authorisation text
   (`authority.AUTH_TEXT`); final prices in `config.py`.
3. Not translated yet: matching reasons shown to sellers (English only); AI-drafted teasers and memos appear in the
   language they were drafted in.
4. From the plan, not built: MFA for deal managers, document watermarks, malware scanning of uploads, sign-in rate
   limiting, CSRF tokens, semantic matching (pgvector), WeChat sign-in, buyer saved searches, durable COS uploads
   and production database migrations.
5. Routine Lighthouse updates now follow the Git route above; `deploy/lighthouse/README.md` is the operating guide.
   Do not request Joe's password, secret keys or full database URL. No real domain or production/ICP launch yet.

## Useful commands

```bash
uv sync
uv run pytest
MAMATCH_LLM=off uv run mamatch init-db --seed     # local DB with fictional examples and demo users (see seed.py)
uv run mamatch create-user you@example.com --role deal_manager
uv run mamatch serve                               # http://127.0.0.1:8600
uv run mamatch export-static --out static-demo     # static demo; preview with the static-demo launch config (port 8601)
```

## Kimi standalone teaser integration — 31 October 2026

The original Project Willow page from Kimi's ZIP is served at `/teaser-demo/` inside
the existing demo passcode gate. Open **Teaser demo** in the main navigation or
**Open the standalone teaser demo** on the homepage. Chinese navigation labels
the original English page clearly. The approval workflow also links to it.

The original rendering, checks, data/rules panels, copy, JSON download and print/PDF
controls remain available. This is fictional demonstration data; browser checks
and illustrative approval fields do not approve or publish real deals. External
e-signature and VDR connections remain deferred. Assets are packaged with the app;
the routes are disabled outside demo mode. Work branch: `kimi/standalone-teaser`.

Review PR: https://github.com/joechangaloha-sys/china-ma-match/pull/4.
Validation: 145 tests passed; original assets included in wheel; browser render, checks,
data panel and 375px layout verified. Live route: https://43.153.223.242.sslip.io/teaser-demo/.

## Information memo, NDA and LOI demos — 31 October 2026

Bilingual `/en/document-demos` and `/zh/document-demos` provide three fictional
Project Willow documents: `info-memo`, `nda`, and `loi`. Linked from the main menu,
homepage and original teaser. Each has three read-only stage previews, a labelled
text export and print/PDF layout. They never query or mutate mandates, sign/send
agreements, submit offers or grant VDR access. No external connections were added.
The memo uses the teaser's financial bands and discloses diligence gaps; the NDA
contains illustrative terms and unresolved legal items; the LOI distinguishes
enterprise value, equity value and the acquired stake. All new transaction terms
are fictional assumptions. Counsel review remains outstanding for real use.
All pages share the passcode gate and are disabled outside demo mode. Branch:
`kimi/document-demos`; cumulative review includes PRs #1–#4, with no merge to main.

Review PR: https://github.com/joechangaloha-sys/china-ma-match/pull/5.
Validation: 146 tests passed; browser stage switching, downloaded watermark/content,
Chinese LOI and 375px no-overflow layout checked.

Tencent deployed commit `695e5fc`: all 18 bilingual document stages, navigation/homepage
links, teaser cross-link, installed export script and passcode gate passed live HTTPS
checks. Saved records remain 3 targets / 40 buyers / 13 matches / 0 documents /
2 handoffs / 6 events. No provider connections or real signing/sending performed.

## Language editions and Chinese transaction style — 31 October 2026

Joe requests English-only English pages and Chinese-only Chinese pages, with a formal
mainland investment-banking register. `docs/LANGUAGE_STYLE.md` records the convention.
Public page labels, project names, currency labels, demo stages and documents are
localised; Chinese teaser links now open `/zh/teaser-demo/`, with the same fictional
financial bands in Chinese. The original English Kimi page remains `/en/teaser-demo/`.
Chinese text exports and filenames are localised. No cross-language fallback for
product descriptions. Stored identities, records, economics and release controls
are not changed. Public/demo language isolation checks include all document stages.
Branch: `kimi/language-editions`, cumulative prior review work, no merge to main.

Review PR: https://github.com/joechangaloha-sys/china-ma-match/pull/6.
Validation: all 147 tests pass; public/demo language isolation includes listing detail,
report form, gate screen and all document stages. Chinese LOI browser preview and
downloaded text contain no English prose or abbreviations. User explicitly requested
and received a standing language-style preference note in Codex memory.

Tencent deployed `aba63ed`; 52 live public/demo views passed rendered-language
isolation checks. Chinese teaser, edition links, export script and passcode gate
verified. Existing counts remain 3 targets / 40 buyers / 13 matches / 0 documents /
2 handoffs / 6 events. Internal operating screens are not covered by this public/demo
language audit; stored identities and technical identifiers are preserved.

## Institutional palette — 31 October 2026

Joe requested a Wall Street style closer to Japan IR Index. The original mamatch
house palette and Japan IR Index's current last-loaded navy edition were inspected.
Shared `web/static/palette.css` now supplies navy/white/cool-grey tokens to the main
site and Kimi teaser. Removed bright yellow, sky-blue and olive fills, gold accents,
oversized condensed headings and pill controls. Serif headings and restrained navy
actions align the teaser and document demos. `docs/VISUAL_STYLE.md` records the guide.
147 tests pass; browser checks confirm matching navy headers/white paper, white text
on primary actions, working teaser checks and no horizontal overflow at 375px.
Branch `kimi/institutional-palette` includes prior review work; no merge to main.

Review PR: https://github.com/joechangaloha-sys/china-ma-match/pull/7.

Tencent deployed `5b3c75f`: shared palette verified on nine live English/Chinese
home/teaser/document-demo views; new teaser CSS and favicon verified. Passcode gate
remains active. Existing counts: 3 targets / 40 buyers / 13 matches / 0 documents /
2 handoffs / 6 events.

## Matching Chinese/English teaser layout — 31 October 2026

The Chinese teaser now uses the canonical standalone teaser shell and the same
CSS, JavaScript renderer, sidebar, actions, tabs and print layout as the English
version. Removed the separate generic Chinese document preview. An explicit
Chinese shell dictionary translates visible copy and accessibility labels; Chinese
fictional data, dates, validation feedback and labelled JSON export are localised.
Financial ranges and source-claim relationships remain the same in both editions.
Chinese data is bundled explicitly in the Docker context and wheel.
English: `/en/teaser-demo/`; Chinese: `/zh/teaser-demo/`.
Checks compare shell and rendered-body structure, require Chinese-only rendered
copy/export, preserve validation regressions and verify unchanged numeric values.
Branch `kimi/chinese-teaser-layout` includes prior review work; no merge to main.

Review PR: https://github.com/joechangaloha-sys/china-ma-match/pull/8.
149 tests passed; browser checked Chinese controls/data tab, JSON download and 375px
layout. Chinese rendered body and export contain no English prose or abbreviations.

Tencent deployed `aca07d5`: live English/Chinese shell structures and CSS/renderer
bytes match; Chinese data packaged and numeric ranges/claim IDs unchanged. Live
Chinese page rendered fully in the visible browser using the existing demo gate.
Screenshot saved for Joe. Saved counts remain 3/40/13/0 targets/buyers/matches/documents
and 2 handoffs/6 events. No real provider connection or transaction action added.

## Document-demo layout parity — 31 October 2026

Information memo, NDA and LOI editions share one template and now a dedicated
`web/static/document-demos.css` using the institutional palette. Added structural
parity checks for all nine stages in both languages, including controls and print
styles. Chinese download filenames identify the document type. No document terms,
workflow permissions or provider connections changed. Branch: `kimi/document-layout-parity`.

Review PR: https://github.com/joechangaloha-sys/china-ma-match/pull/9.
All 150 tests passed, including all nine English/Chinese structural parity pairs.

Tencent deployed `3da3237`; all nine live language/stage pairs have matching
structures. Shared styles, print rules and named exports verified. Chinese memo,
NDA and LOI opened in separate visible browser tabs; each has grid layout, navy
header, white paper and no English prose. Screenshots saved for Joe. Saved records
remain 3 targets / 40 buyers / 13 matches / 0 documents / 2 handoffs / 6 events.

## Main-site standing standards — 31 October 2026

Joe reaffirmed language/design rules as standing instructions; saved them in Codex
memory, AGENTS.md and the language guide. Extended parity checks to the main public
pages, including registration/adviser registration, with existing language-isolation
checks. Refined Chinese homepage and seller/buyer terminology; aligned old AI claims
in both languages with model calls being disabled in this demo. Uses the existing
shared Japan IR Index-inspired navy/white/cool-grey palette; removed decorative
amber from promotional/internal banners and fixed internal badge contrast. No
transaction economics, permissions, stored identities or external services changed.
Branch: `kimi/main-site-standards`.

PR: https://github.com/joechangaloha-sys/china-ma-match/pull/11. All 151 tests pass.
Targets the main website as Joe requested; standing rules are persisted in memory
and repository instructions. Public-page structures and language isolation verified.

## Laptop and phone formatting — 31 October 2026

Added 44px phone touch targets, 16px form inputs, stacked home actions, safer grid
shrinking and keyboard-focusable table scroll regions. Document demos and teaser
have phone shortcuts to their action panels; document controls become full-width.
Existing desktop structure, shared palette and language parity are preserved.
Browser QA: 180 public/demo checks across both editions at 320/390/768/1024/1366px, plus
28 representative signed-in views at 390/1366px across manager/seller/buyer/adviser.
No page-level horizontal overflow found. Wide tables intentionally scroll inside
their containers. Local QA uses fictional isolated data, not live account mutations.
Branch `kimi/responsive-layouts`.

Review PR: https://github.com/joechangaloha-sys/china-ma-match/pull/12. All 151 tests pass.
Browser checks confirm 44px phone actions and a working document-controls shortcut.

## Easy Deal rename (11 Nov 2026)

Branch `claude/easy-deal-rebrand`. The English brand shown on the site, the teaser demo and the static-export
title is now "Easy Deal" (was "mamatch" / "M&A Match"); the authenticator issuer label is "Easy Deal". Joe chose to show
"Easy Deal" unchanged on the Chinese edition too (the brand slot previously read 中小企业并购平台); it is the one
Latin-script exception to the Chinese-only rule, and the monolingual tests allow exactly that name. The company domain is
`easydeal.com.cn`; `deploy/lighthouse/install.sh` now takes it as an optional second argument, but no deployment
has been switched (on 11 Nov the domain resolved to 82.157.169.23, not the Lighthouse demo server, and did not
answer on ports 80/443). Not renamed: the repository, the `mamatch` package and command, `MAMATCH_*` settings,
`/opt/mamatch`, database names and the `@demo.mamatch.test` demo sign-ins.

## Phone UX pass (16 Nov 2026)

Branch `claude/phone-ux-pass`, from an iPhone 17 simulator review (notes in Joe's vault). Unless noted, changes apply
only under 640px, so laptops are unchanged.
- The header is 147→106px: the language switch sits on the brand row next to Sign in (the separate top strip is hidden on
  phones), and the menu stays on one row that scrolls sideways with a fade at the right edge.
- Opportunity page: an "Ask about this company ↓" button sits under the asking price (it reads "Request an introduction"
  for signed-in buyers), and the enquiry form now follows the listing card, ahead of Share and Similar.
  The button moved from 1,795px to 371px down the page.
- Opportunities list: sector and region share one row, so the first result starts at 603px.
- Fees: both tables stack into labelled blocks with no sideways scrolling inside the box.
- Panels no longer leave empty space under their last paragraph.
- On all screen sizes: every page now has a meta description (public pages each have their own; a listing page's is
  built from its region, sector, asking price and revenue), Open Graph tags, theme-color, and JSON-LD
  (Organization / WebSite / WebPage). Absolute URLs come from `MAMATCH_PUBLIC_URL`, falling back to the request host.
- Also on all screen sizes: the sell page's Chinese process list uses full-width ：. Login now says to ask the deal manager
  to reset a forgotten password, because there is no self-service reset. The sell and enquiry forms have
  name/organization autocomplete hints.
- Not changed, waiting on Joe's decision: the language switch still reads 英文 / Chinese (not 中文 / English).
- Review PR: https://github.com/joechangaloha-sys/china-ma-match/pull/20. All 210 tests pass.

## Beijing live server and combined branch (30 Nov 2026)

- **Live site:** easydeal.com.cn runs on the Tencent Lighthouse server `82.157.169.23` (console region 北京六区,
  instance `lhins-rob7k7eo`, 宝塔 image; the panel is not used to serve the site). The Singapore server is stopped.
  Log in as `root` with Joe's SSH key, which was bound in the console on 30 Nov.
- **Layout:** same Docker Compose project as Lighthouse (`mamatch-lighthouse`: web, PostgreSQL, Caddy), plus
  server-only files in `/opt/mamatch`: `.env`, `Beijing.Caddyfile` (domain + www redirect) and
  `beijing.compose.yaml` (pins the web image tag `easydeal-beijing:<tag>`).
- **Until 30 Nov the server built from a local branch** with 7 commits not on main (3 never pushed). They're
  backed up as `beijing/live-2026-11-30` and merged with the open-pages gate (#26) in #27.
- **Deploy:** `deploy/lighthouse/deploy_beijing.sh [branch]` switches `/opt/mamatch-src` to GitHub, builds
  `easydeal-beijing:<commit>`, updates the pinned tag and restarts only `web`. `--rollback` restores the previous tag.

## Easy Deal favicon (19 Dec 2026)

[PR #47](https://github.com/joechangaloha-sys/china-ma-match/pull/47) adds the approved vermilion 成 seal to both language editions through the pilot, services and shared templates. SVG, ICO and Apple touch assets live in the public static directory. All 262 tests passed for 66db6f1.
