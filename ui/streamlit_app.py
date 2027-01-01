
import os
from datetime import date

import requests
import streamlit as st


# ---------------------------------------------------------
# CONFIGURATION
# ---------------------------------------------------------

st.set_page_config(
    page_title="FreshCheck | Content Freshness Analysis",
    page_icon="🔎",
    layout="wide",
    initial_sidebar_state="collapsed",
)

DEFAULT_API_URL = "http://127.0.0.1:8000"

try:
    API_URL = st.secrets.get(
        "FRESHCHECK_API_URL",
        os.getenv("FRESHCHECK_API_URL", DEFAULT_API_URL),
    )
except Exception:
    API_URL = os.getenv("FRESHCHECK_API_URL", DEFAULT_API_URL)

API_URL = API_URL.rstrip("/")


# ---------------------------------------------------------
# DESIGN SYSTEM
# ---------------------------------------------------------

st.markdown(
    """
    <style>
    @import url(
      'https://fonts.googleapis.com/css2?family=DM+Sans:wght@400;500;600;700&family=Manrope:wght@400;500;600;700;800&display=swap'
    );

    :root {
        --ink: #172B3A;
        --muted: #647681;
        --teal: #147D78;
        --teal-light: #E8F4F1;
        --paper: #F7F9F8;
        --line: #E4EBE8;
        --white: #FFFFFF;
    }

    .stApp {
        background: var(--paper);
        color: var(--ink);
        font-family: 'DM Sans', sans-serif;
    }

    html, body, [class*="css"] {
        font-family: 'DM Sans', sans-serif;
    }

    .block-container {
        max-width: 1120px;
        padding-top: 2.4rem;
        padding-bottom: 3rem;
    }

    h1, h2, h3 {
        font-family: 'Manrope', sans-serif !important;
        color: var(--ink) !important;
        letter-spacing: -0.5px;
    }

    .brand {
        font-family: 'Manrope', sans-serif;
        font-size: 2.35rem;
        font-weight: 800;
        letter-spacing: -1.5px;
        color: var(--ink);
        line-height: 1.15;
    }

    .brand-accent {
        color: var(--teal);
    }

    .tagline {
        color: var(--muted);
        font-size: 1.02rem;
        margin-top: 0.55rem;
        line-height: 1.65;
        max-width: 720px;
    }

    .eyebrow {
        color: var(--teal);
        font-size: 0.72rem;
        font-weight: 700;
        letter-spacing: 1.7px;
        text-transform: uppercase;
        margin-bottom: 0.6rem;
    }

    .section-heading {
        font-family: 'Manrope', sans-serif;
        font-size: 1.25rem;
        font-weight: 750;
        color: var(--ink);
        margin-bottom: 0.25rem;
    }

    .section-subtitle {
        color: var(--muted);
        font-size: 0.88rem;
        margin-bottom: 1rem;
    }

    .notice {
        background: #EEF4F5;
        border: 1px solid #DCE8E9;
        border-left: 4px solid var(--teal);
        border-radius: 10px;
        padding: 1rem 1.15rem;
        margin: 1.7rem 0 2rem 0;
    }

    .notice-title {
        color: var(--ink);
        font-weight: 700;
        font-size: 0.91rem;
        margin-bottom: 0.35rem;
    }

    .notice-text {
        color: #536873;
        font-size: 0.83rem;
        line-height: 1.6;
    }

    .metric-card {
        background: var(--white);
        border: 1px solid var(--line);
        border-radius: 12px;
        padding: 1.1rem 1.15rem;
        min-height: 112px;
    }

    .metric-label {
        color: var(--muted);
        font-size: 0.78rem;
        font-weight: 600;
        margin-bottom: 0.55rem;
    }

    .metric-value {
        font-family: 'Manrope', sans-serif;
        color: var(--ink);
        font-size: 1.75rem;
        font-weight: 800;
        line-height: 1.2;
    }

    .metric-caption {
        color: var(--muted);
        font-size: 0.73rem;
        margin-top: 0.3rem;
    }

    .claim-card {
        background: var(--white);
        border: 1px solid var(--line);
        border-radius: 12px;
        padding: 1.2rem;
        margin: 0.7rem 0 1rem 0;
    }

    .claim-id {
        color: var(--muted);
        font-size: 0.72rem;
        font-weight: 700;
        letter-spacing: 1px;
        text-transform: uppercase;
    }

    .claim-text {
        color: var(--ink);
        font-size: 1rem;
        font-weight: 600;
        line-height: 1.55;
        margin: 0.55rem 0 0.8rem 0;
    }

    .verdict {
        display: inline-block;
        padding: 0.3rem 0.7rem;
        border-radius: 6px;
        font-size: 0.72rem;
        font-weight: 700;
        text-transform: uppercase;
        letter-spacing: 0.5px;
    }

    .verdict-fresh {
        color: #176B50;
        background: #E6F4ED;
    }

    .verdict-stale {
        color: #A64B36;
        background: #FBECE7;
    }

    .verdict-unverifiable {
        color: #765D9A;
        background: #F0EBF7;
    }

    .evidence-card {
        background: #FAFCFB;
        border: 1px solid var(--line);
        border-radius: 9px;
        padding: 0.9rem 1rem;
        margin: 0.55rem 0;
    }

    .evidence-title {
        color: var(--ink);
        font-weight: 650;
        font-size: 0.88rem;
        line-height: 1.5;
    }

    .evidence-meta {
        color: var(--muted);
        font-size: 0.74rem;
        margin-top: 0.35rem;
    }

    .footer {
        border-top: 1px solid var(--line);
        margin-top: 3rem;
        padding-top: 1.2rem;
        color: var(--muted);
        font-size: 0.76rem;
        line-height: 1.65;
    }

    div[data-testid="stTextArea"] textarea {
        background: #FFFFFF;
        border: 1px solid #DCE5E1;
        border-radius: 10px;
        color: var(--ink);
        font-size: 0.93rem;
        line-height: 1.65;
    }

    div[data-testid="stTextArea"] textarea:focus {
        border-color: var(--teal);
        box-shadow: 0 0 0 1px var(--teal);
    }

    div[data-testid="stDateInput"] input {
        background: #FFFFFF;
        border-radius: 8px;
    }

    div.stButton > button {
        background: var(--teal);
        color: white;
        border: 1px solid var(--teal);
        border-radius: 8px;
        padding: 0.65rem 1.5rem;
        font-weight: 650;
        min-height: 44px;
        transition: all 0.2s ease;
    }

    div.stButton > button:hover {
        background: #106B67;
        border-color: #106B67;
        color: white;
    }

    div[data-testid="stExpander"] {
        background: white;
        border: 1px solid var(--line);
        border-radius: 9px;
    }

    a {
        color: var(--teal) !important;
    }

    hr {
        border-color: var(--line);
    }

    @media (max-width: 700px) {
        .brand {
            font-size: 1.9rem;
        }

        .block-container {
            padding: 1.3rem 1rem 2rem 1rem;
        }
    }
    </style>
    """,
    unsafe_allow_html=True,
)


# ---------------------------------------------------------
# HELPERS
# ---------------------------------------------------------

def percentage(value):
    if value is None:
        return "N/A"

    try:
        return f"{float(value) * 100:.1f}%"
    except (ValueError, TypeError):
        return "N/A"


def safe_text(value, fallback="Not available"):
    if value is None or value == "":
        return fallback
    return str(value)


def render_metric(label, value, caption=""):
    st.markdown(
        f"""
        <div class="metric-card">
            <div class="metric-label">{label}</div>
            <div class="metric-value">{value}</div>
            <div class="metric-caption">{caption}</div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def render_evidence(evidence):
    if not isinstance(evidence, dict):
        return

    title = safe_text(evidence.get("title"))
    url = evidence.get("url")
    publisher = safe_text(
        evidence.get("publisher_domain"),
        "Unknown publisher",
    )
    category = safe_text(
        evidence.get("source_category"),
        "Unclassified",
    )

    st.markdown(
        f"""
        <div class="evidence-card">
            <div class="evidence-title">{title}</div>
            <div class="evidence-meta">
                {publisher} &nbsp;·&nbsp; {category}
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    if isinstance(url, str) and url.startswith(("http://", "https://")):
        st.markdown(f"[Open source]({url})")

    snippet = evidence.get("snippet")
    if snippet:
        st.caption(str(snippet))

    dates = []
    for field, label in [
        ("published_at", "Published"),
        ("updated_at", "Updated"),
        ("retrieved_at", "Retrieved"),
    ]:
        if evidence.get(field):
            dates.append(f"{label}: {evidence[field]}")

    if dates:
        st.caption(" · ".join(dates))


def render_claim(claim, index):
    if not isinstance(claim, dict):
        return

    claim_id = safe_text(claim.get("claim_id"), f"C{index + 1}")
    claim_text = safe_text(
        claim.get("claim_text"),
        "Claim text unavailable",
    )
    verdict = str(claim.get("verdict", "unverifiable")).lower()

    if verdict not in {"fresh", "stale", "unverifiable"}:
        verdict = "unverifiable"

    st.markdown(
        f"""
        <div class="claim-card">
            <div class="claim-id">{claim_id}</div>
            <div class="claim-text">{claim_text}</div>
            <span class="verdict verdict-{verdict}">
                {verdict}
            </span>
        </div>
        """,
        unsafe_allow_html=True,
    )

    explanation = claim.get("explanation")
    if explanation:
        st.markdown("**Assessment**")
        st.write(explanation)

    temporal = claim.get("temporal_interpretation")
    if temporal:
        st.markdown("**Temporal interpretation**")
        st.write(temporal)

    confidence = claim.get("model_confidence")
    if confidence is not None:
        st.caption(
            f"Model-reported confidence: {percentage(confidence)}. "
            "This is not a calibrated probability."
        )

    supporting = claim.get("supporting_evidence") or []
    contradicting = claim.get("contradicting_evidence") or []

    if supporting:
        with st.expander(
            f"Supporting evidence ({len(supporting)})"
        ):
            for evidence in supporting:
                render_evidence(evidence)

    if contradicting:
        with st.expander(
            f"Contradicting evidence ({len(contradicting)})"
        ):
            for evidence in contradicting:
                render_evidence(evidence)

    uncertainty = claim.get("uncertainty_notes") or []
    if uncertainty:
        with st.expander("Uncertainty and review notes"):
            for note in uncertainty:
                st.write(f"• {note}")

    st.divider()


def render_analysis(data):
    if not isinstance(data, dict):
        st.error("The API returned an unexpected result format.")
        return

    summary = data.get("document_summary") or {}
    explanations = data.get("explanations") or []

    st.markdown(
        '<div class="eyebrow">Analysis report</div>',
        unsafe_allow_html=True,
    )
    st.markdown(
        '<div class="section-heading">Document overview</div>',
        unsafe_allow_html=True,
    )

    st.caption(
        f"Evaluation date: "
        f"{safe_text(summary.get('evaluation_date', data.get('evaluation_date')))}"
    )

    total = summary.get("total_claims", 0)
    fresh = summary.get("fresh_count", 0)
    stale = summary.get("stale_count", 0)
    unverifiable = summary.get("unverifiable_count", 0)

    cols = st.columns(4)

    with cols[0]:
        render_metric("Total claims", total, "Claims identified")

    with cols[1]:
        render_metric("Fresh", fresh, "Supported as current")

    with cols[2]:
        render_metric("Stale", stale, "Identified as outdated")

    with cols[3]:
        render_metric(
            "Unverifiable",
            unverifiable,
            "Insufficient or uncertain evidence",
        )

    st.markdown("")

    metric_cols = st.columns(3)

    with metric_cols[0]:
        render_metric(
            "Decision coverage",
            percentage(summary.get("evidence_coverage")),
            "Fresh + stale decisions / total claims",
        )

    with metric_cols[1]:
        render_metric(
            "Freshness among decided",
            percentage(summary.get("freshness_among_decided")),
            "Fresh / (fresh + stale)",
        )

    with metric_cols[2]:
        render_metric(
            "Unverifiable rate",
            percentage(summary.get("unverifiable_rate")),
            "Unverifiable / total claims",
        )

    st.markdown("")
    st.caption(
        "Decision coverage indicates the proportion of claims receiving "
        "a fresh or stale verdict. It does not measure retrieval coverage."
    )

    overall_status = summary.get("overall_status")
    if overall_status:
        st.info(
            f"Analysis status: {str(overall_status).replace('_', ' ').title()}"
        )

    st.markdown("---")
    st.markdown(
        '<div class="section-heading">Claim-level assessments</div>',
        unsafe_allow_html=True,
    )
    st.markdown(
        '<div class="section-subtitle">'
        'Review each claim, its temporal interpretation and retrieved evidence.'
        '</div>',
        unsafe_allow_html=True,
    )

    if not explanations:
        st.info("No claim explanations were returned.")
    else:
        for index, claim in enumerate(explanations):
            render_claim(claim, index)

    st.caption(
        "FreshCheck provides evidence-assisted temporal assessments. "
        "A fresh verdict is not a guarantee of factual correctness."
    )


# ---------------------------------------------------------
# HEADER
# ---------------------------------------------------------

st.markdown(
    """
    <div class="eyebrow">AI CONTENT · TEMPORAL VERIFICATION</div>
    <div class="brand">
        Fresh<span class="brand-accent">Check</span>
    </div>
    <div class="tagline">
        Assess whether factual claims in AI-generated content remain
        current through evidence retrieval and temporal analysis.
    </div>
    """,
    unsafe_allow_html=True,
)


# ---------------------------------------------------------
# RESEARCH PROTOTYPE NOTICE
# ---------------------------------------------------------

st.markdown(
    """
    <div class="notice">
        <div class="notice-title">
            ◈ Research prototype · Usage notice
        </div>
        <div class="notice-text">
            FreshCheck currently relies on third-party AI and
            evidence-retrieval services with limited free-tier quotas.
            Requests may be temporarily unavailable when token or API
            usage limits are reached, or when a provider experiences
            service interruptions. If this happens, please try again later.
            <br><br>
            This prototype is intended for research and demonstration.
            Its assessments are evidence-assisted and should not be
            interpreted as definitive verification of factual accuracy.
        </div>
    </div>
    """,
    unsafe_allow_html=True,
)


# ---------------------------------------------------------
# INPUT SECTION
# ---------------------------------------------------------

st.markdown(
    '<div class="section-heading">Analyse your content</div>',
    unsafe_allow_html=True,
)
st.markdown(
    '<div class="section-subtitle">'
    'Paste text containing factual claims to assess their temporal freshness.'
    '</div>',
    unsafe_allow_html=True,
)

with st.container(border=True):

    text = st.text_area(
        "Content to analyse",
        height=230,
        max_chars=10000,
        placeholder=(
            "Paste AI-generated content here...\n\n"
            "Example: Microsoft was founded in 1975. "
            "Satya Nadella is the CEO of Microsoft."
        ),
        label_visibility="visible",
    )

    left, right = st.columns([1, 1])

    with left:
        evaluation_date = st.date_input(
            "Evaluate claims as of",
            value=date.today(),
            help=(
                "The date against which FreshCheck assesses "
                "the temporal validity of claims."
            ),
        )

    with right:
        st.markdown(
            "<div style='height: 1.9rem'></div>",
            unsafe_allow_html=True,
        )
        analyze_button = st.button(
            "Analyse content  →",
            type="primary",
            use_container_width=True,
        )


# ---------------------------------------------------------
# ANALYSIS REQUEST
# ---------------------------------------------------------

if analyze_button:

    if not text or len(text.strip()) < 20:
        st.warning(
            "Please enter at least 20 characters of content to analyse."
        )

    else:

        payload = {
            "text": text.strip(),
            "evaluation_date": evaluation_date.isoformat(),
        }

        with st.spinner(
            "Analysing claims, retrieving evidence and assessing freshness..."
        ):

            try:
                response = requests.post(
                    f"{API_URL}/analyze",
                    json=payload,
                    timeout=240,
                )

                if response.status_code == 422:
                    st.error(
                        "The submitted content did not meet the API's "
                        "input requirements."
                    )
                    with st.expander("Technical details"):
                        st.code(response.text)

                elif response.status_code == 502:
                    st.error(
                        "FreshCheck could not complete the analysis. "
                        "A processing stage or external service failed."
                    )
                    try:
                        detail = response.json().get("detail", {})
                        if isinstance(detail, dict):
                            st.write(
                                f"Failed stage: "
                                f"{detail.get('stage', 'Unknown')}"
                            )
                            st.write(
                                detail.get(
                                    "message",
                                    "No additional information available.",
                                )
                            )
                        else:
                            st.write(detail)
                    except ValueError:
                        st.caption("The API returned an error response.")

                elif response.status_code == 429:
                    st.warning(
                        "An API usage limit has been reached. "
                        "Please try again later."
                    )

                elif response.ok:
                    result = response.json()

                    if not isinstance(result, dict) or "result" not in result:
                        st.error(
                            "The API response did not contain the expected "
                            "analysis result."
                        )
                    else:
                        st.success("Analysis completed successfully.")
                        render_analysis(result["result"])

                else:
                    st.error(
                        f"Request failed with status "
                        f"{response.status_code}."
                    )
                    with st.expander("Technical details"):
                        st.code(response.text[:3000])

            except requests.exceptions.Timeout:
                st.error(
                    "The analysis request timed out. "
                    "The pipeline may need more time or an external "
                    "provider may be unavailable."
                )

            except requests.exceptions.ConnectionError:
                st.error(
                    "Could not connect to the FreshCheck API. "
                    "Check that the FastAPI backend is running."
                )

            except requests.exceptions.RequestException:
                st.error(
                    "A network error occurred while contacting FreshCheck."
                )

            except ValueError:
                st.error(
                    "The API returned a response that could not be "
                    "interpreted as JSON."
                )


# ---------------------------------------------------------
# LIMITATIONS
# ---------------------------------------------------------

st.markdown("---")

st.markdown(
    '<div class="section-heading">Understanding the results</div>',
    unsafe_allow_html=True,
)

col1, col2, col3 = st.columns(3)

with col1:
    st.markdown("**Fresh**")
    st.write(
        "Available evidence supports the claim as current "
        "on the selected evaluation date."
    )

with col2:
    st.markdown("**Stale**")
    st.write(
        "Evidence indicates that the claim was previously valid "
        "but is no longer valid on the evaluation date."
    )

with col3:
    st.markdown("**Unverifiable**")
    st.write(
        "Available evidence is insufficient, ambiguous or conflicting. "
        "This does not mean the claim is false."
    )

st.markdown(
    """
    <div class="footer">
        <strong>FreshCheck</strong> · Research prototype for
        evidence-based temporal freshness assessment.
        <br>
        Results depend on retrieved evidence, source quality,
        temporal metadata and model interpretation. Evidence sources
        may require independent review. FreshCheck does not guarantee
        factual correctness and is not a substitute for human verification.
    </div>
    """,
    unsafe_allow_html=True,
)
