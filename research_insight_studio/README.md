# BioInsight Studio — Life Sciences Research Paper Insight Extractor

A standalone Streamlit application under `avenger_framework` for pharmaceutical R&D literature synthesis, experimental extraction, and unified semantic exploration backed by the shared `core.vector_db` ChromaDB component.

## Capabilities
- **Multi-Source Ingestion:**
  - **PubMed Live API:** Queries NCBI E-utilities (`esearch` + `efetch` XML) and parses JATS/PubMed XML.
  - **bioRxiv Preprints API:** Fetches and filters recent bioRxiv preprints by keyword and lookback window.
  - **PDF / XML / ZIP Uploads:** Extracts text (`core.document_loader`) and parses uploaded articles or batch archives cleanly.
- **IMRaD Section Segmentation & Experimental Extraction:**
  - Segments papers into Background, Methods, Results, Discussion/Conclusions.
  - Extracts compounds, targets/biomarkers, diseases, cohort sizes, quantitative metrics (`IC50`, `EC50`, `ORR`, `PFS`, `AUC`, `p-value`), safety notes, and traceable verbatim evidence quotes.
  - Interactive multi-keyword highlighting across sections.
- **Shared Core ChromaDB Integration (`core.vector_db`):**
  - Indexes papers (`lifesci_papers`), sections (`lifesci_sections`), and feedback (`lifesci_feedback`), while unified search/Q&A seamlessly bridges external literature with internal knowledge chunks (`rag_knowledge_chunks`).
- **Visualizations, Governance & Export:**
  - Interactive ECharts biomedical knowledge graph (`on_select` node drill-down), study distribution analytics, license compliance tracking, stakeholder views (`Principal Investigator`, `Research Associate`, `Data Scientist`), and one-click **Markdown**, **PDF**, and **JSON** dossier downloads.

## Running Locally
From `d:\ai_workspace\avenger_framework`:
```powershell
.\.venv\Scripts\python.exe -m streamlit run research_insight_studio\streamlit_app.py --server.port 8503
```
Or double-click `run.bat`.
