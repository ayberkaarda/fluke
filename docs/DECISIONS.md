# Decisions

Small choices that are cheap to reverse. Larger ones are in [docs/adr](adr).

| Date | Decision | Reason |
|---|---|---|
| 2026-12-30 | The lab opens in Turkish if the browser asks for Turkish first, otherwise in English | Most visitors come from the repository, which is in English |
| 2026-12-30 | English is the source of the texts, and Turkish has to have the same keys | The compiler then reports a missing translation |
| 2026-12-30 | The content security policy is a `meta` element | GitHub Pages cannot send headers |
| 2026-12-30 | All libraries of the plan are locked from the first day, also those that later phases use | The set was resolved as a whole |
| 2026-12-30 | There is no `.env.example` | The project has no secrets and no required settings |
