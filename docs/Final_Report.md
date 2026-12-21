# Automated AI Interview System - Final Project Report

Group: Naveed Khan (leader), Rahmat Ullah Afridi, Anas Afridi, Danyal Amjad, Syed Soban Ahmed Shah.
Course / institution / supervisor: *to be added by the group.*

Evidence rule: this report describes what exists in the submitted source code. Statements about testing give only results that were actually executed (see section 17).

## 1. Introduction
The Automated AI Interview System is a Django web application that conducts screening interviews with a language model running locally through Ollama. It covers the whole path from CV upload to a scored report and a review of disputed scores.

## 2. Problem statement
Manual screening interviews take time and vary between interviewers. Cloud AI tools solve part of this but send CVs and answers to third parties. The problem is to build an interview assistant that is consistent, explainable and private.

## 3. Objectives
CV analysis and job matching; local question generation; chat interview; rubric-based scoring; reports and transcripts; a dispute process with audit trail; role-based access; multilingual, accessible interface.

## 4. Proposed solution
A monolithic Django application with five apps (`accounts`, `jobs`, `cv_analysis`, `interviews`, `reports`) and a `services/` package of plain-Python AI logic. MySQL stores data; Ollama (Qwen 2.5 3B) generates questions and judges answers; spaCy and Sentence Transformers run in-process.

## 5. Functional requirements (implemented)
FR1 register/login with Candidate and Administrator roles; FR2 candidate profile; FR3 admin job management; FR4 job list, apply, my applications; FR5 PDF CV upload and analysis; FR6 job-match score with matched/missing skills; FR7 interview preparation (question generation); FR8 chat interview with follow-ups; FR9 answer evaluation; FR10 final score and report; FR11 transcript view and print; FR12 score disputes and admin decisions; FR13 admin AI status page; FR14 six interface languages; FR15 light/dark theme (Phase 14).

## 6. Non-functional requirements
Privacy (local processing, private CV storage); security (CSRF, escaping, object-level permissions, validated uploads); reliability (AI fallback and retry, no guessed scores); usability (responsive, accessible, keyboard and reduced-motion support); maintainability (thin views, services, tests); portability (offline frontend assets).

## 7. Technology stack
Python 3.11 / Django 5.2 / MySQL 8.4 / Bootstrap 5.3 / Chart.js / Ollama + Qwen 2.5:3b / PyMuPDF / spaCy / scikit-learn / Sentence Transformers / Git.

## 8. System architecture
Browser -> Django views and templates -> services -> MySQL, Ollama (localhost:11434), in-process NLP. See `docs/architecture.md`. Interview preparation and evaluation run in background threads and the browser polls their status.

## 9. Database design
`User` (role) 1-1 `CandidateProfile`; `User` 1-1 `CV` 1-N `CVSkill`; `Job` 1-N `Application` (candidate, job); `Application` 1-N `Interview`; `Interview` 1-N `InterviewQuestion` and `InterviewMessage`; `InterviewQuestion` 1-1 `AnswerEvaluation` and 1-1 `ScoreDispute`; `Interview` 1-1 `InterviewReport`. `AnswerEvaluation.score` (the AI's value) is never overwritten; an accepted dispute sets `adjusted_score`.

## 10. Module descriptions
accounts (auth, roles, dashboards); jobs (postings, applications, match display); cv_analysis (upload, parsing, skills, education, experience); interviews (state machine, chat, evaluation polling, admin views); reports (report, transcript, charts, disputes). Management commands exist for checking the LLM and embeddings and for batch analysis / generation / evaluation.

## 11. AI integration and local LLM
`services/ollama_client.py` talks to Ollama over localhost with timeouts, fixed seed and temperature 0. `check_llm` and the admin AI status page show whether the model is reachable. A test double (`services/fake_ollama.py`) lets the test suite run without the model.

## 12. CV analysis
PDF validated by extension, size, `%PDF-` header and a full parse; text extracted with PyMuPDF; skills matched against a skill dictionary with mention counts and levels; education level and years of experience (stated or estimated) extracted; job match score from required vs. found skills. Analysis takes a row lock to avoid a race found in Phase 13.

## 13. Interview question generation
The LLM produces questions in categories (general, technical, project, behavioural) with 2-4 expected key points each, based on the job and the candidate's skills; output is validated, and a fallback is used when the model gives unusable output. The number of questions and follow-ups is configurable.

## 14. Answer evaluation and scoring
Four criteria (correctness 30%, completeness 25%, relevance 20%, clarity 10%) plus key-point coverage (15%), judged by the LLM and cross-checked by embeddings; flags for disagreement, off-topic (score capped at 3.0), "don't know" (0) and instructions hidden in answers; final score is a category-weighted average. Details: `docs/evaluation_rubric.md`. Scores are advisory.

## 15. Reporting and dispute management
Reports show summary, strengths, weaknesses, missing concepts, recommendations, charts and a transcript. A candidate may dispute one question once, within `DISPUTE_WINDOW_DAYS`; an administrator accepts (with a new score) or rejects with an explanation; decisions are final; the original AI score is retained and the final score is recalculated. Details: `docs/review_and_disputes.md`.

## 16. Security and access control
Role checks on every view; candidates only reach their own objects; CVs in private storage served through checked views; CSRF and auto-escaping on; production options (HTTPS redirect, HSTS, proxy header, trusted origins) controlled by environment variables and a weak secret key is refused when `DEBUG=False`; secrets only in `.env` (git-ignored). The system is **not** claimed to be production-secure; no login throttling exists.

## 17. Testing methodology and results
Method: Django `TestCase` suites per app and for `services/`, a fake Ollama server, role and object-access tests, invalid input, AI-fallback cases, score and dispute calculations, a threaded concurrency test, and mutation checks (a test must fail when its protection is removed).
Executed results (sandbox: Linux, Python 3.13, Django 5.2, MariaDB 10.11):
- Phase 13: 524 tests, 0 failures, 0 errors; 8 errors found at the start were traced to a test harness problem and one real race condition, both fixed.
- Phase 14: 531 tests (524 from Phase 13 + 7 new interface tests), 0 failures, 0 errors, run in parallel (4 processes) in about 99 seconds.
- `manage.py check` clean; `makemigrations --check` reports no changes.
- Visual QA with Chromium on three screen sizes, two themes, and an RTL language (see `docs/UI_CHANGES.md`).
Not verified: Python 3.11.9, MySQL 8.4.9, Windows, the real Qwen model, other browsers, HTTPS deployment, screen readers.

## 18. Screenshots
See `docs/screenshots/` (landing, login, candidate dashboard, job match, CV analysis, interview chat, report, admin dashboard, dispute review, dark theme, mobile). They come from a demo database with fake users, and a fake AI server supplied the question and feedback text.

## 19. Limitations
Small 3B model limits quality; scores are advisory; no login throttling; deleting a job cascades to its interviews and reports; possible double start of an interview; `DJANGO_DEBUG` defaults to True when unset; translation files are empty so non-English languages show English text (layout and direction do switch); PDF CVs only; no email notifications.

## 20. Future improvements
Rate limiting; soft delete; larger or fine-tuned models; speech interviews; notifications; CI; full translations; deployment guide with HTTPS.

## 21. Conclusion
The system delivers the complete workflow from CV to disputed-score review on a single local machine, with a documented scoring rule, role-based access and an automated test suite. Phase 14 added a consistent, responsive, accessible interface and documentation. Remaining items are listed honestly in sections 17 and 19.
