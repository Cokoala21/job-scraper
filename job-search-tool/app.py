import os
import sys
from datetime import datetime

import pandas as pd
import streamlit as st

from scrapers.jobspy_scraper import search_jobs
from scrapers.remoteok import search_remoteok
from scrapers.getonboard import search_getonboard
from scrapers.workingnomads import search_workingnomads
from scrapers import matching, cv_optimizer, applications, translate

TRACKER_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "applications.json")

st.set_page_config(
    page_title="Job Search",
    page_icon="💼",
    layout="wide",
    initial_sidebar_state="expanded",
)

st.markdown("""
<style>
    .block-container { padding-top: 2rem; }
    .job-title { font-size: 17px; font-weight: 600; margin-bottom: 2px; }
    .job-company { color: #495057; font-size: 15px; }
    .job-meta { color: #6c757d; font-size: 13px; margin-top: 4px; }
    .badge {
        display: inline-block;
        padding: 2px 10px;
        border-radius: 20px;
        font-size: 11px;
        font-weight: 600;
        color: white;
    }
    .metric-card {
        border-radius: 12px;
        padding: 14px 16px;
        color: white;
        text-align: center;
    }
    .metric-card .num { font-size: 26px; font-weight: 700; line-height: 1; }
    .metric-card .lbl { font-size: 12px; opacity: 0.9; margin-top: 4px; }
    .chip {
        display: inline-block;
        background: #eef2f7;
        color: #334;
        border-radius: 12px;
        padding: 1px 8px;
        font-size: 11px;
        margin: 2px 4px 2px 0;
    }
    .score-pill {
        display: inline-block;
        border-radius: 20px;
        padding: 2px 12px;
        font-size: 13px;
        font-weight: 700;
        color: white;
    }
</style>
""", unsafe_allow_html=True)

SITE_COLORS = {
    "linkedin": "#0A66C2",
    "indeed": "#003A9B",
    "glassdoor": "#0CAA41",
    "zip_recruiter": "#00A651",
    "remoteok": "#4A90D9",
    "getonboard": "#5B4FE8",
    "workingnomads": "#16A085",
}
PLATFORMS = [("linkedin", "LinkedIn"), ("indeed", "Indeed"),
             ("glassdoor", "Glassdoor"), ("remoteok", "RemoteOK"),
             ("getonboard", "Get on Board"), ("workingnomads", "Working Nomads")]


def extract_cv_text(uploaded_file) -> str:
    """Best-effort text extraction from an uploaded CV (txt/md, or pdf if pypdf is installed)."""
    if uploaded_file is None:
        return ""
    name = uploaded_file.name.lower()
    if name.endswith(".pdf"):
        try:
            from pypdf import PdfReader
            reader = PdfReader(uploaded_file)
            return "\n".join((page.extract_text() or "") for page in reader.pages)
        except ImportError:
            st.sidebar.warning("Install `pypdf` to parse PDF CVs (`pip install pypdf`). Paste the text instead for now.")
            return ""
        except Exception as e:
            st.sidebar.warning(f"Could not read PDF: {e}")
            return ""
    try:
        return uploaded_file.getvalue().decode("utf-8", errors="ignore")
    except Exception:
        return ""


def score_pill(score: float) -> str:
    color = "#198754" if score >= 60 else "#fd7e14" if score >= 30 else "#adb5bd"
    return f'<span class="score-pill" style="background:{color}">{score:.0f}% match</span>'


# ── Application tracker state (persisted to JSON, survives restarts) ──
if "tracker" not in st.session_state:
    st.session_state.tracker = applications.load(TRACKER_PATH)


def update_status(track_id, title, company, real_url=""):
    """on_change callback for a job card's status selectbox."""
    status = st.session_state[f"status_{track_id}"]
    tracker = st.session_state.tracker
    if status == "—":
        tracker.pop(track_id, None)
    else:
        entry = tracker.get(track_id, {"notes": ""})
        entry.update({"title": title, "company": company,
                      "url": real_url or track_id, "status": status})
        if status == "Applied" and not entry.get("applied_on"):
            entry["applied_on"] = datetime.now().strftime("%Y-%m-%d")
        tracker[track_id] = entry
    applications.save(TRACKER_PATH, tracker)


def render_applications():
    """The application tracker UI — usable with or without an active search."""
    tracker = st.session_state.tracker

    with st.expander("➕ Add an application (e.g. one you applied to elsewhere)",
                     expanded=not tracker):
        with st.form("add_app", clear_on_submit=True):
            fc1, fc2 = st.columns(2)
            company = fc1.text_input("Company")
            title = fc2.text_input("Role / title")
            url = st.text_input("Job URL (optional)")
            fc3, fc4 = st.columns(2)
            status = fc3.selectbox(
                "Status", [s for s in applications.STATUS_OPTIONS if s != "—"], index=1)
            applied_on = fc4.date_input("Applied on", value=datetime.now())
            notes = st.text_area("Notes", height=80)
            if st.form_submit_button("Add to tracker"):
                if not (company.strip() or title.strip()):
                    st.warning("Add at least a company or a role.")
                else:
                    tid = (url.strip() if url.strip().startswith("http")
                           else f"{title.strip()}::{company.strip()}")
                    tracker[tid] = {
                        "title": title.strip(), "company": company.strip(),
                        "status": status, "notes": notes.strip(),
                        "url": url.strip(), "applied_on": applied_on.strftime("%Y-%m-%d"),
                    }
                    applications.save(TRACKER_PATH, tracker)
                    st.success(f"Added {title.strip() or company.strip()}.")

    if not tracker:
        st.info("No tracked applications yet — add one above, or set a status on a job card.")
        return

    status_counts = {}
    for e in tracker.values():
        s = e.get("status", "—")
        status_counts[s] = status_counts.get(s, 0) + 1
    labels = ["Saved", "Applied", "Interviewing", "Offer", "Rejected"]
    mcols = st.columns(len(labels))
    for mc, lbl in zip(mcols, labels):
        mc.metric(lbl, status_counts.get(lbl, 0))

    st.caption("Edit status / notes / dates inline, delete rows, then **Save changes**.")

    rows = [{
        "track_id": tid,
        "Company": e.get("company", ""),
        "Title": e.get("title", ""),
        "Status": e.get("status", "Saved"),
        "Applied": e.get("applied_on", ""),
        "Notes": e.get("notes", ""),
        "URL": e.get("url", ""),
    } for tid, e in tracker.items()]
    df_apps = pd.DataFrame(rows)

    edited = st.data_editor(
        df_apps,
        hide_index=True,
        use_container_width=True,
        num_rows="dynamic",
        column_config={
            "track_id": None,
            "Status": st.column_config.SelectboxColumn(
                "Status", options=[s for s in applications.STATUS_OPTIONS if s != "—"],
                required=True),
            "URL": st.column_config.LinkColumn("Apply", display_text="open ↗"),
        },
        key="apps_editor",
    )

    c_save, c_exp = st.columns(2)
    with c_save:
        if st.button("💾 Save changes", use_container_width=True):
            new_tracker = {}
            for _, r in edited.iterrows():
                title = str(r.get("Title", "")).strip()
                company = str(r.get("Company", "")).strip()
                if not (title or company):
                    continue  # skip blank rows
                tid = r.get("track_id")
                if not tid or (isinstance(tid, float) and pd.isna(tid)):
                    u = str(r.get("URL", "") or "").strip()
                    tid = u if u.startswith("http") else f"{title}::{company}"
                new_tracker[tid] = {
                    "title": title, "company": company,
                    "status": r.get("Status", "Saved"),
                    "notes": str(r.get("Notes", "") or ""),
                    "url": str(r.get("URL", "") or ""),
                    "applied_on": str(r.get("Applied", "") or ""),
                }
            st.session_state.tracker = new_tracker
            applications.save(TRACKER_PATH, new_tracker)
            # Drop card-selectbox widget state so cards re-sync from the saved tracker.
            for k in [k for k in st.session_state if k.startswith("status_")]:
                del st.session_state[k]
            st.success("Saved.")
    with c_exp:
        st.download_button(
            "⬇ Export CSV",
            data=edited.drop(columns=["track_id"]).to_csv(index=False),
            file_name=f"applications_{datetime.now().strftime('%Y%m%d_%H%M')}.csv",
            mime="text/csv",
            use_container_width=True,
        )


# ─── Sidebar ──────────────────────────────────────────────────────────────────

with st.sidebar:
    st.title("💼 Job Search")

    # ── Profile & CV ──
    with st.expander("👤 Profile & CV", expanded=False):
        uploaded_cv = st.file_uploader("Upload CV", type=["txt", "md", "pdf"])
        # Push extracted text into the keyed text area once per new file, so a
        # rerun (e.g. interacting with the tracker) never wipes a pasted CV.
        if uploaded_cv is not None:
            file_sig = (uploaded_cv.name, uploaded_cv.size)
            if st.session_state.get("_cv_file_sig") != file_sig:
                extracted = extract_cv_text(uploaded_cv)
                if extracted:
                    st.session_state["cv_text"] = extracted
                st.session_state["_cv_file_sig"] = file_sig
        cv_text = st.text_area(
            "CV text",
            key="cv_text",
            height=160,
            placeholder="Paste your CV / résumé text here…",
        )
        target_roles = st.text_input("Target roles", placeholder="e.g. Backend Engineer, ML Engineer")
        core_skills = st.text_input("Core skills", placeholder="e.g. Python, AWS, SQL, Kubernetes")
        pref_keywords = st.text_input("Preferred keywords", placeholder="e.g. fintech, remote, startup")

    st.divider()

    # ── Search config ──
    keywords = st.text_input(
        "Keywords",
        value=target_roles or "",
        placeholder="e.g. Product Manager, Python, UX...",
    )
    location = st.text_input("Location", value="Bogota, Colombia",
                             placeholder="e.g. San Francisco, CA")
    country = st.selectbox(
        "Indeed/Glassdoor country",
        ["Colombia", "USA", "Mexico", "Argentina", "Chile", "Spain", "Peru"],
        index=0,
        help="Country used for Indeed & Glassdoor results.",
    )
    bilingual = st.toggle(
        "🌐 Also search in Spanish", value=True,
        help="Runs an extra pass with Spanish role names (e.g. developer → desarrollador) "
             "and merges the results — surfaces local listings.")

    st.markdown("**Platforms**")
    col1, col2 = st.columns(2)
    with col1:
        use_linkedin = st.checkbox("LinkedIn", value=True)
        use_indeed = st.checkbox("Indeed", value=True)
        use_glassdoor = st.checkbox("Glassdoor", value=True)
        use_getonboard = st.checkbox("Get on Board", value=True)
    with col2:
        use_remoteok = st.checkbox("RemoteOK", value=True)
        use_workingnomads = st.checkbox("Working Nomads", value=True)
    st.caption("Get on Board & Working Nomads are LATAM/remote-focused.")

    st.divider()
    st.markdown("**Filters**")
    remote_only = st.toggle("Remote only")
    results_per_site = st.slider("Results per site", min_value=5, max_value=50, value=15, step=5)
    hours_old = st.selectbox(
        "Posted within",
        options=[24, 72, 168, 720],
        index=2,
        format_func=lambda h: {24: "24 hours", 72: "3 days", 168: "1 week", 720: "30 days"}[h],
    )

    score_with_cv = st.toggle("🎯 Score with my CV", value=False,
                              help="Rank jobs by keyword/CV overlap and show a match score on each card.")

    sort_by = st.selectbox(
        "Ordenar por",
        ["Reciente + menos competencia", "Más reciente", "Menos aplicantes", "Mejor match (CV)"],
        index=0,
        help="Por defecto: avisos más recientes primero y, a igualdad de fecha, "
             "los de menos postulantes (dato disponible sobre todo en Get on Board).",
    )

    st.divider()
    search_clicked = st.button("Search Jobs", type="primary", use_container_width=True)

# ─── Run searches (only on button press; results persist in session_state) ─────

if search_clicked:
    if not keywords.strip():
        st.warning("Please enter at least one keyword to search (or set a Target role in your profile).")
    else:
        log_lines = []
        def ui_log(msg):
            log_lines.append(msg)

        all_dfs = []
        errors = []

        jobspy_sites = []
        if use_linkedin:
            jobspy_sites.append("linkedin")
        if use_indeed:
            jobspy_sites.append("indeed")
        if use_glassdoor:
            jobspy_sites.append("glassdoor")

        es_term = translate.to_spanish(keywords) if bilingual else None
        also_terms = [es_term] if es_term else []
        if es_term:
            ui_log(f"bilingual: also searching '{es_term}'")

        if jobspy_sites:
            with st.spinner(f"Searching {', '.join(s.capitalize() for s in jobspy_sites)}…"):
                df = search_jobs(
                    keywords=keywords,
                    location=location,
                    sites=jobspy_sites,
                    results_per_site=results_per_site,
                    hours_old=hours_old,
                    is_remote=remote_only,
                    country=country,
                    also_terms=also_terms,
                    log=ui_log,
                )
                if "error" in df.columns:
                    errors.append("python-jobspy is not installed. Run: `pip install python-jobspy`")
                elif not df.empty:
                    all_dfs.append(df)

        if use_remoteok or remote_only:
            with st.spinner("Searching RemoteOK…"):
                df_rok = search_remoteok(keywords=keywords, limit=results_per_site)
                if not df_rok.empty:
                    all_dfs.append(df_rok)

        if use_getonboard:
            with st.spinner("Searching Get on Board…"):
                df_gob = search_getonboard(keywords=keywords, limit=results_per_site,
                                           remote_only=remote_only, log=ui_log)
                if not df_gob.empty:
                    all_dfs.append(df_gob)

        if use_workingnomads:
            with st.spinner("Searching Working Nomads…"):
                df_wn = search_workingnomads(keywords=keywords, limit=results_per_site,
                                             latam_only=True, log=ui_log)
                if not df_wn.empty:
                    all_dfs.append(df_wn)

        for err in errors:
            st.error(err)

        if not all_dfs:
            st.session_state.pop("results", None)
            st.info("No results found. Try broader keywords, a different location, or a longer time window.")
            if log_lines:
                with st.expander("Search log"):
                    st.code("\n".join(log_lines))
            st.stop()

        combined = pd.concat(all_dfs, ignore_index=True)

        for col in ["site", "title", "company", "location", "job_url", "date_posted",
                    "salary_range", "is_remote", "description"]:
            if col not in combined.columns:
                combined[col] = "" if col != "is_remote" else False

        combined["site"] = combined["site"].fillna("unknown").astype(str).str.lower()
        combined["title"] = combined["title"].fillna("").astype(str)
        combined["company"] = combined["company"].fillna("").astype(str)
        combined["location"] = combined["location"].fillna("").astype(str)
        combined["salary_range"] = combined["salary_range"].fillna("").astype(str)
        combined["is_remote"] = combined["is_remote"].fillna(False).astype(bool)
        combined["description"] = combined["description"].fillna("").astype(str)
        if "tags" not in combined.columns:
            combined["tags"] = ""
        combined["tags"] = combined["tags"].fillna("").astype(str)

        # Prefer job_url, fall back to job_url_direct
        if "job_url_direct" in combined.columns:
            combined["job_url"] = combined["job_url"].where(
                combined["job_url"].astype(str).str.startswith("http"),
                other=combined["job_url_direct"].fillna(""),
            )

        # Optional CV scoring
        if score_with_cv:
            profile = matching.build_profile(cv_text, target_roles, core_skills, pref_keywords)
            if not (profile["key_terms"] or profile["cv_terms"]):
                st.warning("Scoring needs a CV, roles, skills, or keywords in your profile.")
                combined["match_score"] = 0.0
            else:
                job_text = (combined["title"] + " " + combined["company"] + " "
                            + combined["description"] + " " + combined["tags"])
                combined["match_score"] = job_text.apply(lambda t: matching.score_job(t, profile))
                combined["matched"] = job_text.apply(lambda t: matching.matched_terms(t, profile))
                combined = combined.sort_values("match_score", ascending=False).reset_index(drop=True)

        # Terminal summary line
        counts = combined["site"].value_counts().to_dict()
        summary = ", ".join(f"{n} on {label}" for key, label in PLATFORMS if (n := counts.get(key)))
        ts = datetime.now().strftime("%H:%M:%S")
        print(f"[{ts}] [SEARCH] '{keywords}' (loc: {location or 'any'}) — "
              f"Found {len(combined)} jobs: {summary or 'none'}", file=sys.stdout, flush=True)

        st.session_state["results"] = combined
        st.session_state["counts"] = counts
        st.session_state["log_lines"] = log_lines

# ─── Render from session_state (or show the landing page) ──────────────────────

combined = st.session_state.get("results")

if combined is None:
    st.markdown("## Welcome")
    st.markdown(
        "Use the sidebar to configure your search. "
        "Supports **LinkedIn**, **Indeed**, **Glassdoor**, and **RemoteOK**.\n\n"
        "Fill in **Profile & CV** and enable **Score with my CV** to rank results by fit."
    )
    st.divider()
    st.markdown("### 📨 Your applications")
    render_applications()
    st.stop()

counts = st.session_state.get("counts", {})
log_lines = st.session_state.get("log_lines", [])

# ─── Layout: Jobs | CV Optimizer | Applications ────────────────────────────────

st.markdown(f"### {len(combined)} jobs found")
tab_jobs, tab_cv, tab_apps = st.tabs(["📋 Jobs", "🧬 CV Optimizer", "📨 Applications"])

# ─── Jobs tab ─────────────────────────────────────────────────────────────────

with tab_jobs:
    cols = st.columns(len(PLATFORMS) + 1)
    with cols[0]:
        st.markdown(
            f'<div class="metric-card" style="background:#212529">'
            f'<div class="num">{len(combined)}</div><div class="lbl">Total</div></div>',
            unsafe_allow_html=True,
        )
    for col, (key, label) in zip(cols[1:], PLATFORMS):
        with col:
            st.markdown(
                f'<div class="metric-card" style="background:{SITE_COLORS[key]}">'
                f'<div class="num">{counts.get(key, 0)}</div>'
                f'<div class="lbl">{label}</div></div>',
                unsafe_allow_html=True,
            )

    st.write("")

    export_cols = ["site", "title", "company", "location", "salary_range",
                   "date_posted", "job_url"]
    if "match_score" in combined.columns:
        export_cols.insert(1, "match_score")
    csv_data = combined[export_cols].to_csv(index=False)
    st.download_button(
        "⬇ Export to CSV",
        data=csv_data,
        file_name=f"jobs_{datetime.now().strftime('%Y%m%d_%H%M')}.csv",
        mime="text/csv",
    )

    if log_lines:
        with st.expander("Search log"):
            st.code("\n".join(log_lines))

    st.divider()

    for _, row in combined.iterrows():
        site = row["site"]
        color = SITE_COLORS.get(site, "#6c757d")
        title = row["title"] or "Untitled"
        company = row["company"] or "Unknown"
        loc = row["location"]
        url = str(row.get("job_url", "")).strip()
        date_str = str(row.get("date_posted", "")).strip()
        salary = row["salary_range"].strip()
        is_remote = bool(row.get("is_remote", False))
        description = str(row.get("description", "")).strip()

        meta_parts = []
        if loc:
            meta_parts.append(f"📍 {loc}")
        if is_remote or "remote" in loc.lower():
            meta_parts.append("🏠 Remote")
        if salary:
            meta_parts.append(f"💰 {salary}")
        if date_str and date_str != "nan":
            meta_parts.append(f"📅 {date_str}")
        meta_str = "  ·  ".join(meta_parts)

        with st.container():
            left, right = st.columns([5, 1])
            with left:
                if url.startswith("http"):
                    title_html = (f'<a href="{url}" target="_blank" '
                                  f'style="text-decoration:none;color:inherit">{title}</a>')
                else:
                    title_html = title
                st.markdown(f'<div class="job-title">{title_html}</div>', unsafe_allow_html=True)
                st.markdown(f'<div class="job-company">{company}</div>', unsafe_allow_html=True)
                if meta_str:
                    st.markdown(f'<div class="job-meta">{meta_str}</div>', unsafe_allow_html=True)
                matched = row.get("matched")
                if isinstance(matched, list) and matched:
                    chips = "".join(f'<span class="chip">{m}</span>' for m in matched)
                    st.markdown(chips, unsafe_allow_html=True)
            with right:
                badges = f'<span class="badge" style="background:{color}">{site}</span>'
                if "match_score" in combined.columns:
                    badges = score_pill(float(row["match_score"])) + "<br>" + badges
                st.markdown(f'<div style="text-align:right;padding-top:6px">{badges}</div>',
                            unsafe_allow_html=True)

            # Application controls: track status, apply, draft a cover letter
            track_id = url if url.startswith("http") else f"{title}::{company}"
            current = st.session_state.tracker.get(track_id, {}).get("status", "—")
            c_status, c_apply, c_cl = st.columns([2, 1, 3])
            with c_status:
                st.selectbox(
                    "Status", applications.STATUS_OPTIONS,
                    index=applications.STATUS_OPTIONS.index(current),
                    key=f"status_{track_id}",
                    on_change=update_status, args=(track_id, title, company, url),
                    label_visibility="collapsed",
                )
            with c_apply:
                if url.startswith("http"):
                    st.link_button("Apply ↗", url, use_container_width=True)
            with c_cl:
                with st.expander("✍ Tailor CV + cover letter for this job"):
                    st.caption("Copy into ChatGPT / Gemini / Claude. It reads this listing's "
                               "requirements and tailors both your CV and cover letter "
                               "(in the listing's language).")
                    st.code(
                        applications.build_tailor_prompt(
                            cv_text, title, company, description, target_roles),
                        language="markdown",
                    )

            if description and description != "nan":
                with st.expander("Description"):
                    st.markdown(description[:2000] + ("…" if len(description) > 2000 else ""))

            st.divider()

# ─── CV Optimizer tab ─────────────────────────────────────────────────────────

with tab_cv:
    if not cv_text.strip():
        st.info("Add your CV in the **👤 Profile & CV** section of the sidebar to "
                "analyze and optimize it for ATS.")
    else:
        if st.button("🧬 Run CV optimizer", type="primary"):
            # Target vocabulary = your stated terms + the keywords that dominate
            # the jobs we actually scraped.
            job_texts = (combined["title"] + " " + combined["description"] + " "
                         + combined["tags"]).tolist()
            market_terms = cv_optimizer.market_keywords(job_texts)
            profile = matching.build_profile(cv_text, target_roles, core_skills, pref_keywords)
            key_terms = sorted(profile["key_terms"])
            report = cv_optimizer.analyze(cv_text, key_terms, market_terms)
            st.session_state["cv_opt"] = {
                "report": report,
                "optimized": cv_optimizer.optimize(cv_text, report["missing"]),
                "llm_prompt": cv_optimizer.build_llm_prompt(
                    cv_text, target_roles, report["missing"], market_terms),
            }

        cv_opt = st.session_state.get("cv_opt")
        if not cv_opt:
            st.caption("Press **Run CV optimizer** to analyze your CV against your "
                       "targets and the scraped jobs.")
        else:
            report = cv_opt["report"]
            optimized = cv_opt["optimized"]
            llm_prompt = cv_opt["llm_prompt"]

            m1, m2, m3 = st.columns(3)
            ats = report["ats_score"]
            ats_color = "#198754" if ats >= 70 else "#fd7e14" if ats >= 40 else "#dc3545"
            with m1:
                st.markdown(
                    f'<div class="metric-card" style="background:{ats_color}">'
                    f'<div class="num">{ats:.0f}</div><div class="lbl">ATS Score</div></div>',
                    unsafe_allow_html=True,
                )
            m2.metric("Keyword coverage", f"{report['coverage']:.0f}%")
            m3.metric("Words", report["word_count"])

            st.write("")
            gap_l, gap_r = st.columns(2)
            with gap_l:
                st.markdown("**✅ Keywords present**")
                if report["present"]:
                    st.markdown("".join(f'<span class="chip">{t}</span>'
                                        for t in report["present"][:40]), unsafe_allow_html=True)
                else:
                    st.caption("None of the target keywords were found.")
            with gap_r:
                st.markdown("**⚠️ Missing keywords (gap)**")
                if report["missing"]:
                    st.markdown("".join(f'<span class="chip">{t}</span>'
                                        for t in report["missing"][:40]), unsafe_allow_html=True)
                else:
                    st.caption("Great — no gaps against your targets and the market.")

            if report["warnings"]:
                st.markdown("**🛠 Formatting & structure**")
                for w in report["warnings"]:
                    st.markdown(f"- {w}")

            st.divider()
            st.markdown("**🧬 ATS-optimized CV**")
            st.caption("Cleaned to single-column plain text. Missing keywords are listed as "
                       "suggestions only — incorporate them where they reflect your real experience.")
            st.text_area("Optimized CV", value=optimized, height=380, label_visibility="collapsed")
            st.download_button(
                "⬇ Download optimized CV",
                data=optimized,
                file_name=f"cv_ats_optimized_{datetime.now().strftime('%Y%m%d_%H%M')}.txt",
                mime="text/plain",
            )

            st.divider()
            st.markdown("**🤖 Rewrite with ChatGPT / Gemini / Claude**")
            st.caption("For a full prose rewrite, copy this prompt into your favorite LLM. "
                       "It includes your CV, target role, and the keyword gap, and instructs "
                       "the model not to fabricate experience.")
            st.code(llm_prompt, language="markdown")  # built-in copy button
            st.download_button(
                "⬇ Download prompt",
                data=llm_prompt,
                file_name=f"cv_rewrite_prompt_{datetime.now().strftime('%Y%m%d_%H%M')}.txt",
                mime="text/plain",
            )

# ─── Applications tab ─────────────────────────────────────────────────────────

with tab_apps:
    render_applications()
