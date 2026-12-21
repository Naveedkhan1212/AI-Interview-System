# Testing, debugging and security review (Phase 13)

This page records what Phase 13 checked, what it found, what was changed and what could **not** be verified.
Numbers below are from real runs; nothing here is estimated.

## 1. The eight test errors

The full run (`python manage.py test`) discovered 499 tests and ended with `errors=8`. The errors were reproduced
and traced to **one root cause**:

* All eight were in `apps.cv_analysis.tests.AccessTests`.
* `test_admin_can_open_candidate_cv` called `response.close()` by hand on a streamed PDF download. For streamed
  responses Django's test client closes the file *itself* once the content has been read, with database-connection
  closing switched off. A manual `close()` fires `request_finished` while it is switched on, which **closes the
  test's database connection in the middle of its transaction**.
* The broken transaction then made the next queries fail (`TransactionManagementError`, `MySQL server has gone away`).
  The following tests of the same class then failed in their set-up with
  `IntegrityError: Duplicate entry '<id>-Python' for key 'unique_skill_per_cv'`. That is why the eight errors looked
  like a "duplicate skill" problem. Evidence that seven of them were innocent tests hurt by the first one: each of those
  seven **passes when run alone**, and only `test_admin_can_open_candidate_cv` fails alone. (The exact way the broken
  connection leaves data behind was not traced further; removing the cause removed all eight errors.)
* It is a defect in the test, not in the application. `test_owner_can_download_own_pdf` had the same pattern but
  was the last query of its test, so it did not show up on its own.
* Fix: the tests now read the stream (which closes the file safely, exactly as a real server does) and no longer
  call `close()` by hand. No assertion was removed or weakened; one new assertion checks that the admin download is a real PDF.

## 2. A real race condition that was fixed

`analyze_cv()` deletes a CV's skills and inserts them again. If two requests analyse the same CV at the same time
(for example a job page and the CV page opened together, or an old CV that still needs analysing), both could insert
the same skill and the database refused the second one with the same `unique_skill_per_cv` error.

* Fix (`apps/cv_analysis/analysis.py`): the CV row is locked (`select_for_update`) at the start of the analysis,
  so the second request waits and then simply repeats the work. If the CV was deleted meanwhile, nothing happens.
* Proof: `AnalysisConcurrencyTests` starts four real parallel database connections. **Without** the lock the test
  failed 3 times out of 3; **with** the lock it passed 5 times out of 5.

## 3. Security review

Reviewed by reading every view, form, decorator and template, and by tests:

| Area | Result |
|---|---|
| Role checks | Every admin page uses `@admin_required`, every candidate page `@candidate_required`; anonymous users go to login. Checked for **every** URL by a role matrix test (GET and POST). |
| Object-level access (IDOR) | Candidate pages always filter by `application__candidate=request.user` (or `candidate=request.user`); another candidate's interview, chat, report, dispute and CV give 404/403. Tested. |
| Disputes | Lock + one dispute per question, 14-day window, decisions final, AI score never overwritten, scores validated (0-10, NaN/inf refused). Extra POST fields cannot set a decision. Tested. |
| CSRF | Middleware on; every POST form tested with token checking switched on. Logout is POST-only. |
| XSS | No `\|safe` / `mark_safe` anywhere; chat JavaScript uses `textContent`; chart data uses `json_script`. Existing tests also cover typed HTML. |
| Registration | The role is never taken from the form. Tested with `role=ADMIN`, `is_staff`, `is_superuser` in the POST. |
| CV upload | Extension, size, real `%PDF-` header, full PDF parse (not encrypted, page limit, readable text). The browser-supplied content type is deliberately **not** trusted: the sender controls it, and strict checking could reject genuine PDFs. Stored under a random name in `private_media/`, which has no public address. |
| Queries | Admin lists, job detail and report pages were measured: the number of queries stays the same with 1 or 9 applicants (no N+1). |
| Settings | New, optional, environment-controlled HTTPS settings (see below). A weak or placeholder `DJANGO_SECRET_KEY` is refused when `DJANGO_DEBUG=False`. |

### Production settings (new, off by default)
With `DJANGO_DEBUG=False` the project already used secure cookies. Phase 13 adds these `.env` options:
`DJANGO_SECURE_SSL_REDIRECT`, `DJANGO_HSTS_SECONDS`, `DJANGO_HSTS_INCLUDE_SUBDOMAINS`, `DJANGO_BEHIND_HTTPS_PROXY`
and `DJANGO_CSRF_TRUSTED_ORIGINS`. They stay off until you set them, because turning HTTPS options on for a site that
is not served over HTTPS locks you out. `python manage.py check --deploy` with `DEBUG=False` and the options on reports only
two optional advisories (HSTS subdomains and preload).

## 4. Findings that were NOT changed (need your decision)

1. **Deleting a job deletes everything under it.** `Application.job` is `CASCADE`, so an administrator who deletes
   a job also deletes its applications, interviews, reports and **dispute records**. The delete page shows the number
   of applications but not interviews. Changing this (for example `PROTECT`, or "close" instead of delete) changes
   behaviour and needs a migration, so it was left alone. Recommendation: close jobs instead of deleting them.
2. **No login rate limiting.** Wrong passwords can be tried without limit. Django has no built-in throttle;
   adding one is a feature, not a bug fix. Recommendation: add `django-axes` or a reverse-proxy limit before public use.
3. **Two quick clicks on "start interview"** from two browser tabs at the same moment could in theory create two interviews
   for one application (there is no database uniqueness rule). Not reproduced; left as is.
4. `DJANGO_DEBUG` defaults to `True` when the variable is missing. Your `.env` sets it explicitly. Always set it to `False` when deployed.

## 5. What was and was not verified

Verified in the build environment (Linux, Python 3.13, Django 5.2.20, **MariaDB 10.11** as the MySQL-compatible server,
a fake Ollama server for the AI parts):

* all automated tests (see the numbers in the delivery message), `manage.py check`, `makemigrations --check`, `check --deploy`.

**Not** verified here, so please run on your machine:

* Python 3.11.9 and MySQL 8.4.9 on Windows (same code, but a different Python and database version).
* The real Ollama model (`qwen2.5:3b`): all tests use a fake AI server, so real answer quality and speed are untested.
* A real browser: layouts, the JavaScript chat and charts were not opened in a browser (that is Phase 14 work).
* HTTPS deployment settings (only the Django checks were run).

## 6. Test inventory

New files: `apps/reports/test_security.py` (role matrix, isolation, CSRF, methods, tampering),
`apps/cv_analysis/test_upload_security.py` (upload validation, analysis integrity, concurrency).
Changed test file: `apps/cv_analysis/tests.py` (the two `response.close()` lines described in section 1).
