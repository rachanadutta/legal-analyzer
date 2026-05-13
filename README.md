# ⚖️ Legal Document Analyzer

NLP-powered contract analyzer — Python (FastAPI + spaCy) backend + plain HTML/CSS/JS frontend.

---

## 📁 Project Structure

```
legal-analyzer/
├── backend/
│   ├── main.py            ← FastAPI app (all NLP logic)
│   └── requirements.txt   ← Python dependencies
└── frontend/
    └── index.html         ← Single-file frontend (no build step)
```

---

## 🚀 Setup & Run

### 1. Create a virtual environment (recommended)
```bash
python -m venv venv
source venv/bin/activate        # Mac/Linux
venv\Scripts\activate           # Windows
```

### 2. Install dependencies
```bash
cd backend
pip install -r requirements.txt
python -m spacy download en_core_web_sm
```

### 3. Start the server
```bash
uvicorn main:app --reload
```

The server runs at **http://localhost:8000**

The frontend is served automatically at **http://localhost:8000** (FastAPI serves the `frontend/` folder).

---

## 🔍 What It Analyzes

| Feature               | Description                                        |
|-----------------------|----------------------------------------------------|
| **Clause Detection**  | Termination, NDA, Liability, IP, Non-Compete, etc. |
| **Risk Assessment**   | High / Medium / Low risk scoring with flagged terms|
| **Named Entities**    | People, Organizations, Locations via spaCy NER     |
| **Key Info**          | Dates, monetary amounts, durations                 |
| **Document Stats**    | Word count, sentence count, reading time           |

---

## 📄 Input Methods

- **Upload PDF** — drag & drop or click to browse
- **Paste Text** — directly paste contract text

---

## 🛠 Tech Stack

| Layer    | Technology                    |
|----------|-------------------------------|
| Backend  | Python, FastAPI, uvicorn      |
| NLP      | spaCy (en_core_web_sm), regex |
| PDF      | pdfplumber                    |
| Frontend | Plain HTML + CSS + JavaScript |

---

## 💡 Notes

- No database, no login — runs entirely locally
- The spaCy model (`en_core_web_sm`) is ~12MB and downloads once
- For scanned PDFs (images), OCR is not included — use text-based PDFs
