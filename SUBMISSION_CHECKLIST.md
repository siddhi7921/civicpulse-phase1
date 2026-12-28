# Week 4 Submission Checklist — CivicPulse Phase 1

**Client:** Vidarbha Urja Vitaran Limited (Prakash Deshmukh)  
**Repository:** https://github.com/siddhi7921/civicpulse-phase1  
**Submission Opens (T-5 days):** **Thursday, December 31, 2026**  
**Week 4 Deadline:** **Tuesday, January 5, 2027**

---

## Five Required Deliverables

- [x] **1. Source code** — Clean, PII-free repository pushed to `main` (`https://github.com/siddhi7921/civicpulse-phase1`). Confirm `data/raw/` is NOT committed and `pytest -v` passes.
- [x] **2. Live deployment URL** — [https://civicpulse-phase1.streamlit.app/](https://civicpulse-phase1.streamlit.app/) (Streamlit Community Cloud, with upload & built-in demo dataset fallback so it works cleanly with no local DB).
- [ ] **3. Demo video (60–90s)** — Concise screen-recorded walkthrough demonstrating filters, all 5 canonical KPIs (Volume, Median Close Time, P90 Close Time, Open Backlog, SLA Share), ranked subdivision table, and trends.
- [ ] **4. Feedback video** — Recorded client/reviewer feedback video uploaded to the portal.
- [ ] **5. Report** — Finalized [`report/findings.md`](report/findings.md) populated via `scripts/generate_report_metrics.py` (with exported PDF/Markdown if required by portal).

---

## Portal Check Reminder (T-5 Days)

- [ ] **Thursday, December 31, 2026:** Open the submission portal when it unlocks (5 days before the January 5, 2027 deadline).
- [ ] Verify all 5 upload slots, accepted file formats, and maximum video/PDF file sizes.
- [ ] Confirm all 5 deliverables show as **Uploaded** before the **January 5, 2027** deadline.

---

## Team Ownership & Live-Edit Rehearsal Plan

Each member must be able to **explain their own part** AND **make one small live change** during the rehearsal without help:

| Team Member | Owned Files / Areas | Rehearsal Walkthrough & Live-Edit Task |
| :--- | :--- | :--- |
| **Siddhinath** | `pipeline.py`, `sql/`, `src/civicpulse/measures.py` (`measures.py`), `tests/` | Walk through ingestion, PII stripping, DuckDB warehouse schema, and the 5 canonical KPIs. **Live edit:** Adjust or verify a filter/SQL assertion or add a pytest check and re-run `pytest -v`. |
| **Manali** | `app.py`, `requirements.txt`, Streamlit Community Cloud deployment | Walk through the live Streamlit dashboard, sidebar filters, ranked table, and graceful empty-DB handling. **Live edit:** Update a dashboard label, default filter, or chart layout and verify the live reload. |
| **Harshini** | `report/findings.md`, `scripts/generate_report_metrics.py`, client KPI walkthrough | Present the client findings answering Prakash Deshmukh's core question using the 5 canonical measures and urban (4h) vs. rural (24h) SLA targets. **Live edit:** Run `python scripts/generate_report_metrics.py` or update a recommendation/table in `report/findings.md`. |

---

## Final Sign-Off Gate ("Done When")

- [ ] All five items appear as uploaded in the submission portal before **January 5, 2027**.
- [ ] Live dashboard link opens and the client's walkthrough passes in rehearsal.
- [ ] Siddhinath, Manali, and Harshini each complete their live explanation and edit independently.
