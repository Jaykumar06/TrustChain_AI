# TrustChain AI Demo

## Architecture Overview

```mermaid
flowchart TD
    subgraph UI[Streamlit UI]
        A[New Case Form] --> B[Decision Engine]
        B --> C[Evidence Builder]
        B --> D[ML Model (optional)]
        C --> E[Audit Engine]
        E --> F[Decision Trace (JSON)]
        F --> G[SQLite DB]
        G --> H[Outcome Feedback]
    end
    subgraph Core[Core Logic]
        B[Decision Engine] -->|uses| I[Rule‑based policies]
        D[ML Model] -.->|provides label + confidence| B
        C[Evidence Builder] --> J[Evidence objects]
        E[Audit Engine] --> K[Policy checks]
        E --> L[Conflict detection]
        E --> M[Evidence quality score]
        K --> N[AuditResult]
        L --> N
        M --> N
    end
    subgraph Persistence[Persistence]
        G[SQLite DB] --> O[Cases table]
        G --> P[Traces table]
        G --> Q[Outcomes table]
    end
```

The system follows a **modular, explainable** design:
* **Decision Engine** – rule‑based, optionally overridden by a trained ML classifier.
* **Evidence Builder** – converts raw inputs into typed `Evidence` objects with source reliability and status.
* **Audit Engine** – deterministic checks for missing data, conflicts, policy compliance, evidence quality, and the *overconfident on weak evidence* rule.
* **Trace Generator** – records the full processing pipeline as JSON for auditability.
* **SQLite persistence** – stores raw cases, JSON traces, and outcome feedback.
* **Streamlit UI** – multi‑page interface for creating cases, viewing results, graphs, and recording outcomes.

## Setup & Installation

1. **Clone the repository** (or unzip the provided folder).
2. **Create a virtual environment** (recommended):
   ```powershell
   python -m venv .venv
   .\.venv\Scripts\activate
   ```
3. **Install dependencies**:
   ```powershell
   pip install -r trustchain\requirements.txt
   ```
   The requirements include:
   * `streamlit`
   * `pandas`
   * `scikit-learn`
   * `networkx`
   * `matplotlib`
   * `pytest`
   * (optional) `pyvis` for interactive graphs – install with `pip install pyvis`.
4. **Run the app**:
   ```powershell
   streamlit run trustchain\app.py
   ```
   The UI will open in your default browser.
5. **Run the test suite**:
   ```powershell
   pytest trustchain\tests
   ```

## Demo Script

The demo ships with three predefined cases in `trustchain/data/demo_cases.json`:
1. **Clean case** – all evidence consistent and compliant.
2. **Income conflict** – two sources for `monthly_income` (50 000 from a document, 35 000 from a user declaration).
3. **Missing income document** – `income_document_uploaded` is `false`.

### Using the Demo Cases
1. Open the **New Case** page.
2. Expand the **Load demo case** section.
3. Select a case from the dropdown and click **Load demo case**.
4. The pipeline runs automatically; you can then explore the other pages (Decision Result, Evidence Viewer, Graph, etc.).

### Manual Entry
If you prefer, fill in the form fields and optionally add a conflicting second income source.

## Known Limitations
* **Synthetic ML model** – the classifier is trained on generated data that mirrors the rule‑based policy; it does not represent a real‑world credit‑scoring model.
* **No external data sources** – all evidence must be supplied manually; connectors to real APIs (e.g., credit bureaus) are out of scope.
* **Static policy rules** – policies are hard‑coded in `audit.verify_policy_compliance`; extending them requires code changes.
* **SQLite for persistence** – suitable for a demo but not for high‑throughput production workloads.
* **Graph layout** – the NetworkX graph uses a spring layout; for very large case graphs the visualization may become cluttered.
* **Security** – the app runs locally; no authentication or user isolation is implemented.

---

*Enjoy experimenting with TrustChain AI! If you encounter issues, feel free to open a ticket or modify the code – the project is intentionally simple and extensible.*
