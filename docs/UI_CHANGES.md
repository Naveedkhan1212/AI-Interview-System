# Phase 14 - UI changes summary

Approach: a new CSS layer (`static/css/theme.css`) is loaded after Bootstrap and the existing `main.css`. `main.css` was not edited. Bootstrap stays the framework. No backend business logic, URL, model or migration was changed.

## Design system
- Design tokens (CSS variables) for colour, surface, border, text, shadows, focus ring; Bootstrap 5.3 colour modes (`data-bs-theme`) give a light and a dark theme.
- Colours checked for WCAG AA contrast (text 4.5:1 or better) with a script; lowest pair measured: 5.02:1 (light) and 5.41:1 (dark).
- Inter variable font bundled locally (`static/vendor/fonts/inter`, SIL OFL licence included), so the UI works offline.
- Logical CSS properties, so right-to-left languages (Arabic, Urdu) mirror correctly. Checked with the Urdu setting: no horizontal overflow.
- Print always uses the light theme.

## What changed on each screen
| Screen | Change |
|---|---|
| All pages | Skip-to-content link, glass top bar, theme toggle (remembers choice, follows the system setting until chosen), focus ring, reduced-motion support |
| Landing page | Full redesign using only real features; stale "Phase 3" badge removed; system status link moved to the footer |
| Login / Register | Split layout, show/hide password button, loading state on submit |
| Dashboards (candidate, admin) | Grouped sidebar with section labels and `aria-current`, avatar user menu, quick-action cards, stat cards, fixed "0%" profile value that was blank |
| Jobs, CV, tables, forms | Restyled cards, tables, badges, chips (markup preserved), file input, pagination |
| Interview chat | Restyled bubbles, typing indicator, header; all JavaScript hook IDs unchanged |
| Reports / match scores | Ring score indicator (`--pct`), charts follow the theme |
| Alerts | Icons + accessible close button, no auto-dismiss |
| Error pages | Styled 403 / 404 |
| Mobile | Off-canvas sidebar with `aria-expanded`; one table (admin application detail) wrapped to stop overflow |

## Behaviour added (all progressive enhancement; pages work without JavaScript)
`static/js/theme-init.js`, `theme.js` (theme), `ui.js` (loading state without disabling the button so its name/value is still posted, password toggle, optional character counter), small additive edits to `dashboard.js` and `charts.js`.

## New / modified files
New: `static/css/theme.css`, `static/js/{theme-init,theme,ui}.js`, `static/vendor/fonts/inter/*`, `templates/base/_theme_toggle.html`, `templates/base/auth_layout.html`, `apps/accounts/test_ui.py` (7 tests), `docs/UI_CHANGES.md`, `docs/Final_Report.md`, `docs/screenshots/*` (11 images, fake demo data).
Modified: `README.md`, `static/js/{charts,dashboard}.js`, templates: `base/{base,home,_messages}.html`, `layouts/{dashboard,_sidebar_admin,_sidebar_candidate,_stat_card}.html`, `accounts/{login,register,candidate_home,admin_home}.html`, `jobs/{_match_result,admin_application_detail}.html`, `interviews/{chat,admin_interview_detail}.html`, `reports/report.html`.

## Automated tests
Full suite after the UI changes: 531 tests OK (524 earlier + 7 new in `apps/accounts/test_ui.py`).

## Visual checks performed
Headless Chromium (Playwright), 60 page loads per viewport set over 3 viewports (1440, 820, 390 px) x light/dark x anonymous/candidate/admin: no horizontal overflow after the one fix above; no JavaScript errors; the only console errors are the expected 403/404 on the two deliberate error-page checks. Not tested: real Safari/Firefox, screen readers, real phones.
