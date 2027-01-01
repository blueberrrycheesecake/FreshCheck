# FreshCheck

**An Evidence-Based Framework for Temporal Freshness Assessment of AI-Generated Content**

FreshCheck is a research-oriented framework designed to identify factual claims in AI-generated content that may have become outdated over time.

AI-generated systems can produce information that was once accurate but is no longer valid. FreshCheck addresses this problem by evaluating individual factual claims against retrieved evidence and their temporal context.

Rather than treating every unsupported claim as false, FreshCheck distinguishes between information that is currently supported, information that has become outdated, and information that cannot be reliably verified.

## Overview

FreshCheck processes input text through a multi-stage pipeline:

1. **Claim Extraction** – Identifies individual factual claims from the input text.
2. **Claim Normalization** – Standardizes claims to improve evidence retrieval and comparison.
3. **Volatility Classification** – Classifies claims according to how frequently the underlying information may change.
4. **Evidence Retrieval** – Retrieves external evidence relevant to each claim.
5. **Temporal Verification** – Evaluates whether the evidence supports the claim as of a specified evaluation date.
6. **Explanation Generation** – Produces an explanation for each verification decision.
7. **Result Aggregation** – Combines claim-level results into a structured summary.

## Verification Categories

FreshCheck uses three primary temporal verification verdicts:

| Verdict | Description |
|---|---|
| `Fresh` | Sufficient evidence supports the claim as valid on the evaluation date. |
| `Stale` | Evidence indicates that the claim was previously valid but is no longer valid on the evaluation date. |
| `Unverifiable` | Available evidence is insufficient, ambiguous, conflicting, or unsuitable for a reliable decision. |

**Important:** An unverifiable claim is not automatically false. FreshCheck focuses on temporal freshness rather than attempting to establish the overall truthfulness of every statement.

## System Architecture

The project is organized into modular components.

```text
freshcheck/
│
├── app/
│   ├── main.py
│   ├── config.py
│   │
│   ├── schemas/
│   │   ├── api.py
│   │   ├── claims.py
│   │   ├── evidence.py
│   │   ├── llm.py
│   │   ├── verification.py
│   │   └── volatility.py
│   │
│   └── services/
│       ├── aggregation.py
│       ├── explanations.py
│       ├── extract.py
│       ├── llm_client.py
│       ├── normalize.py
│       ├── pipeline.py
│       ├── retrieve.py
│       ├── source_quality.py
│       ├── tavily_search.py
│       ├── temporal_verify.py
│       └── volatility.py
│
├── data/
│   ├── raw/
│   ├── interim/
│   └── processed/
│
├── docs/
├── results/
│
├── scripts/
│   └── test_tavily_live.py
│
├── tests/
│
├── ui/
│   └── streamlit_app.py
│
├── requirements.txt
├── .env.example
└── README.md
```

## Technology Stack

| Component | Technology |
|---|---|
| Programming language | Python |
| API framework | FastAPI |
| User interface | Streamlit |
| LLM integration | OpenAI-compatible API |
| LLM provider | OpenRouter |
| Evidence retrieval | Tavily |
| Data validation | Pydantic |
| Testing | Pytest |
| Environment configuration | Python dotenv |

The LLM provider and model are configurable through environment variables.

## Getting Started

### 1. Clone the repository

```powershell
git clone <YOUR_GITHUB_REPOSITORY_URL>
cd freshcheck
```

### 2. Create a virtual environment

```powershell
python -m venv .venv
```

Activate it:

```powershell
.venv\Scripts\Activate.ps1
```

### 3. Install dependencies

```powershell
python -m pip install --upgrade pip
pip install -r requirements.txt
```

### 4. Configure environment variables

Create a `.env` file in the project root using `.env.example` as a reference.

Configure the following variables:

```env
LLM_PROVIDER=openrouter
LLM_API_KEY=your_llm_api_key
LLM_MODEL=your_model_name
LLM_BASE_URL=https://openrouter.ai/api/v1

TAVILY_API_KEY=your_tavily_api_key

EVALUATION_DATE=2026-12-11
```

Replace the placeholder values with your own credentials and configuration.

**Security:** Never commit `.env` or expose API keys in the repository.

### 5. Start the FastAPI backend

From the project root:

```powershell
uvicorn app.main:app --reload
```

The API documentation is available at:

```text
http://127.0.0.1:8000/docs
```

### 6. Start the Streamlit interface

Open another terminal, activate the virtual environment, and run:

```powershell
streamlit run ui/streamlit_app.py
```

## Running Tests

Run the automated test suite from the project root:

```powershell
python -m pytest -q
```

The tests cover the implemented modules, including:

- Claim extraction and normalization
- Volatility classification
- LLM client behaviour
- Evidence retrieval
- Source-quality assessment
- Temporal verification
- Explanation generation
- Result aggregation
- API behaviour

Automated tests validate software behaviour and expected component outputs. They do not, by themselves, establish the real-world accuracy of temporal verification.

## Research Direction

FreshCheck is being developed to investigate the role of external evidence and temporal information in identifying outdated factual claims.

The research direction includes evaluating different verification approaches, such as:

- LLM-only verification
- Retrieval-assisted verification
- Temporal metadata-based verification
- Combined evidence and temporal verification
- Component ablation experiments

The aim is to examine whether incorporating temporal validity information alongside retrieved evidence can improve the identification of outdated claims.

Research conclusions will be based on benchmark evaluation and experimental results rather than implementation assumptions.

## Current Limitations

FreshCheck is an ongoing research prototype. Its current limitations include:

- Evidence availability and quality can vary across claims.
- Publication and update dates may be unavailable.
- Retrieved sources can contain conflicting or incomplete information.
- Source-domain classification is not a guarantee of source authority.
- LLM-generated verification decisions may be affected by model limitations.
- The current implementation requires broader benchmark evaluation and human assessment before making claims about general verification accuracy.



## License

License information to be added.