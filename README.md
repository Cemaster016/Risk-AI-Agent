# Risk AI Agent — Intelligent Credit Risk Assistant

> Automate bank statement analysis, financial document review,
> and CAM preparation through AI — reducing analysis time by 70%.

![Python 3.11](https://img.shields.io/badge/Python-3.11-blue)
![FastAPI](https://img.shields.io/badge/FastAPI-0.115-green)
![Azure OpenAI](https://img.shields.io/badge/Azure%20OpenAI-GPT--4o-purple)
![Azure AI Search](https://img.shields.io/badge/Azure%20AI%20Search-Semantic-orange)
![License: MIT](https://img.shields.io/badge/License-MIT-yellow)

---

## Overview

The Risk AI Agent is an enterprise-grade intelligent assistant that
transforms credit risk operations in commercial banking. It automates
the review and analysis of bank statements, financial statements, account
statements, and Credit Appraisal Memorandums (CAMs) — enabling Risk
Management Officers and Credit Analysts to make faster, more informed
credit decisions.

Designed for enterprise deployment with strict data governance: each user
only accesses documents within their authorised branch scope, enforced
at both the application and search layers.

**Deployed at a Tier-1 Nigerian commercial bank across 3 pilot branches
covering 3,000 accounts. Delivered in collaboration with Microsoft Factory.**

---

## The Problem

Credit analysis in a traditional bank requires an analyst to:

1. Collect bank statements, financial statements, and supporting docs
2. Manually read through 12-24 months of transaction history
3. Calculate DTI, DSCR, and LTV ratios by hand
4. Cross-reference figures across multiple documents
5. Write the CAM narrative from scratch
6. Route for senior approval

**This takes 2-4 hours per application and is prone to human error.**

---

## The Solution

An analyst uploads documents and asks:

```
"Analyse the bank statements for this customer and
 prepare a CAM for a ₦15M business loan over 36 months"
```

The agent:
- Extracts and analyses all uploaded documents
- Calculates DTI, DSCR, and LTV from real figures
- Identifies transaction patterns, salary credits, and irregularities
- Generates a structured CAM draft with risk assessment
- Flags data gaps and requests missing documents
- Returns a downloadable Word document in minutes

---

## Architecture

The project evolved through two phases:

### Phase 1 — Microsoft Copilot Studio (Pilot)

```
Users (Teams / Web)
        │
        ▼
Microsoft Copilot Studio
  (Generative Orchestration + Custom Topics)
        │
        ▼
SharePoint Knowledge Base
  (Branch-scoped document library)
```

Rapidly deployed for pilot validation. Proven the concept
but encountered token size and context window limitations
with large financial documents.

### Phase 2 — Azure AI Foundry RAG (Production)

```
┌──────────────────────────────────────────────────────────┐
│                    USER INTERFACE                         │
│          (Web UI / Teams / Copilot Studio)                │
└──────────────────────────┬───────────────────────────────┘
                           │  HTTPS POST
                           ▼
┌──────────────────────────────────────────────────────────┐
│              FASTAPI APPLICATION (Python 3.11)            │
│                                                           │
│  ┌─────────────────────────────────────────────────┐     │
│  │              ACCESS CONTROL LAYER               │     │
│  │  RBAC verification → Branch scope enforcement   │     │
│  └─────────────────────┬───────────────────────────┘     │
│                        │                                  │
│  ┌─────────────────────▼───────────────────────────┐     │
│  │                RAG ENGINE                       │     │
│  │  1. Search Azure AI Search (branch-filtered)    │     │
│  │  2. Build context from top-K chunks             │     │
│  │  3. Call Azure OpenAI GPT-4o                    │     │
│  │  4. Store turn in CosmosDB                      │     │
│  └─────────────────────────────────────────────────┘     │
│                                                           │
│  ┌──────────────┐  ┌──────────────┐  ┌────────────────┐  │
│  │ Document     │  │ Financial    │  │ CAM Generator  │  │
│  │ Processor    │  │ Calculator   │  │                │  │
│  │ PDF/DOCX/    │  │ DTI/DSCR/LTV │  │ Structured     │  │
│  │ XLSX extract │  │ calculations │  │ Word output    │  │
│  └──────────────┘  └──────────────┘  └────────────────┘  │
└──────────────────────────┬───────────────────────────────┘
                           │
        ┌──────────────────┼──────────────────┐
        ▼                  ▼                   ▼
┌──────────────┐  ┌───────────────┐  ┌─────────────────┐
│ Azure AI     │  │ Azure         │  │ Azure Key Vault  │
│ Search       │  │ CosmosDB      │  │ (Secrets)        │
│              │  │               │  │                  │
│ Vector +     │  │ Conversations │  │ Zero Trust       │
│ Semantic     │  │ CAM History   │  │ Security         │
│ search       │  │ Audit Log     │  │                  │
│ Branch-      │  │ User Profiles │  │                  │
│ scoped RLS   │  │               │  │                  │
└──────────────┘  └───────────────┘  └─────────────────┘
```

---

## Tech Stack

| Layer | Technology | Purpose |
|-------|-----------|---------|
| API | FastAPI Python 3.11 | HTTP endpoint layer |
| LLM | Azure OpenAI GPT-4o | Document Q&A + CAM generation |
| Search | Azure AI Search (semantic + vector) | RAG document retrieval |
| Memory | Azure CosmosDB | Conversation history + audit |
| Embeddings | text-embedding-ada-002 | Document vectorisation |
| Storage | Azure Blob Storage | Raw document storage |
| Secrets | Azure Key Vault | Zero Trust credential management |
| Security | RBAC + Branch-scoped search filters | Data governance |

---

## Key Features

### Branch-Scoped RBAC

Every search query includes an OData filter restricting results to the
user's authorised branches. A Branch RMO in Branch A cannot access
any document from Branch B — enforced at the Azure AI Search layer,
not just application logic.

```python
# Filter applied to every search — cannot be bypassed
filter = "branch_code eq 'BR001'"
```

### Financial Ratio Calculations

Automated calculation of the three key credit metrics:

**DTI — Debt-to-Income Ratio**
```
DTI = (Total Monthly Debt Payments / Gross Monthly Income) × 100
Risk bands: Conservative <36% | Moderate 36-43% | Elevated 43-50% | High >50%
```

**DSCR — Debt Service Coverage Ratio**
```
DSCR = Net Operating Income / Total Debt Service
Risk bands: Strong >1.5 | Adequate 1.25-1.5 | Marginal 1.0-1.25 | Insufficient <1.0
```

**LTV — Loan-to-Value Ratio**
```
LTV = (Loan Amount / Property Value) × 100
Risk bands: Low <60% | Moderate 60-75% | High 75-90% | Very High >90%
```

### Three-Layer Document Understanding

1. **Extraction** — PDF, DOCX, XLSX parsed to clean text with
   table structure preserved
2. **Classification** — automatic document type detection
   (bank_statement, financial_statement, cam_draft, policy_document)
3. **Chunking** — sentence-boundary-aware splitting with overlap
   for coherent semantic search results

### CAM Generation

The agent generates a complete structured CAM including:
- Applicant financial summary
- Income assessment from bank statement analysis
- All three financial ratios with interpretation
- Loan feasibility assessment
- Recommended conditions
- Identified data gaps
- Downloadable Word document output

---

## API Reference

### POST /analysis/ask

```json
{
  "session_id": "session-uuid",
  "question": "Summarise the last 6 months of bank transactions",
  "customer_id": "CUST-001",
  "branch_code": "BR001",
  "user_email": "analyst@yourdomain.com"
}
```

### POST /analysis/upload

Multipart form: file + metadata fields

### POST /analysis/calculate-ratios

```json
{
  "monthly_debt": 150000,
  "gross_income": 500000,
  "net_operating_income": 800000,
  "debt_service": 600000,
  "loan_amount": 15000000,
  "property_value": 25000000
}
```

### POST /cam/generate

```json
{
  "customer_id": "CUST-001",
  "branch_code": "BR001",
  "user_email": "analyst@yourdomain.com",
  "session_id": "session-uuid",
  "loan_purpose": "Business expansion",
  "loan_amount": 15000000,
  "loan_tenure_months": 36
}
```

---

## Setup

```bash
git clone https://github.com/Cemaster016/risk-ai-agent.git
cd risk-ai-agent
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
# Fill in .env
uvicorn app.main:app --reload
```

### Create Azure AI Search Index

```bash
python -c "from indexer.document_indexer import DocumentIndexer; DocumentIndexer().create_index()"
```

### Docker

```bash
docker build -t risk-ai-agent .
docker run -p 8000:8000 --env-file .env risk-ai-agent
```

---

## Business Impact

| Metric | Before | After |
|--------|--------|-------|
| Document analysis time | 2-4 hours | Under 30 minutes |
| CAM preparation time | Full day | Under 1 hour |
| Loan booking turnaround | 5-7 business days | 2-3 business days |
| Loan processing capacity | Baseline | +40% without added headcount |
| Financial ratio errors | Manual calculation risk | Zero — automated |
| Estimated ROI timeline | — | 4-6 months post enterprise rollout |

---

## Migration: Phase 1 → Phase 2

The architectural migration from Copilot Studio to Azure AI Foundry
was driven by three production constraints:

**Token limits** — Large financial documents (50+ page bank statements,
detailed financial statements) exceeded Copilot Studio's context window,
causing truncation and incomplete analysis.

**Context window management** — The low-code platform did not provide
fine-grained control over which document sections were included in the
LLM context. The RAG approach gives precise control over top-K chunk
retrieval and context construction.

**Scalability** — Processing high volumes of documents across multiple
branches simultaneously required async processing and batch operations
not available in the low-code environment.

The migration was executed with Microsoft Factory team support across
initiation, execution, and transition phases, with zero downtime for
the pilot branches.

---

## Running Tests

```bash
pip install pytest pytest-mock
pytest tests/ -v
```

---

## License

MIT License — see LICENSE file.

---

## Author

**Olaolu Adeniyi**
Senior AI / ML Engineer · API & Agentic Systems · Banking & FinTech

- Portfolio: [adeniyi-olaolu-portfolio.onrender.com](https://adeniyi-olaolu-portfolio.onrender.com/)
- GitHub: [github.com/Cemaster016](https://github.com/Cemaster016)
- LinkedIn: [linkedin.com/in/adeniyi-olaolu-peter](https://linkedin.com/in/adeniyi-olaolu-peter)
