from fastapi import FastAPI, File, UploadFile, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
import pdfplumber
import spacy
import re
import io
import os

app = FastAPI(title="Legal Document Analyzer API")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

# Load spaCy model
try:
    nlp = spacy.load("en_core_web_sm")
except OSError:
    import subprocess
    subprocess.run(["python", "-m", "spacy", "download", "en_core_web_sm"])
    nlp = spacy.load("en_core_web_sm")

# ── Clause patterns ────────────────────────────────────────────────────────────

CLAUSE_PATTERNS = {
    "Termination": [
        r"terminat(?:e|ion|ed|ing)\b",
        r"end\s+(?:of\s+)?(?:this\s+)?(?:agreement|contract)",
        r"expir(?:e|ation|y)\b",
    ],
    "Confidentiality / NDA": [
        r"confidential(?:ity|ly)?\b",
        r"non-disclosure\b",
        r"proprietary\s+information",
        r"trade\s+secret",
    ],
    "Liability": [
        r"liabilit(?:y|ies)\b",
        r"indemnif(?:y|ication)\b",
        r"hold\s+harmless",
        r"limitation\s+of\s+liability",
    ],
    "Payment / Compensation": [
        r"payment\b",
        r"compensation\b",
        r"fee[s]?\b",
        r"invoice\b",
        r"salary\b",
        r"remuneration\b",
    ],
    "Intellectual Property": [
        r"intellectual\s+property\b",
        r"copyright\b",
        r"patent\b",
        r"trademark\b",
        r"ownership\s+of\s+work",
    ],
    "Dispute Resolution": [
        r"arbitration\b",
        r"mediation\b",
        r"dispute\s+resolution",
        r"governing\s+law",
        r"jurisdiction\b",
    ],
    "Non-Compete": [
        r"non-compete\b",
        r"non\s+compete\b",
        r"restraint\s+of\s+trade",
        r"competitive\s+activity",
    ],
    "Force Majeure": [
        r"force\s+majeure\b",
        r"act\s+of\s+god",
        r"beyond\s+(?:the\s+)?(?:reasonable\s+)?control",
    ],
    "Renewal": [
        r"auto(?:matic)?(?:ally)?\s+renew",
        r"renewal\b",
        r"evergreen\s+clause",
    ],
    "Warranties": [
        r"warrant(?:y|ies|s)\b",
        r"representation[s]?\b",
        r"as-is\b",
        r"disclaimer\b",
    ],
}

RISK_KEYWORDS = {
    "high": [
        "unlimited liability", "sole discretion", "irrevocable",
        "waive all rights", "indemnify and hold harmless",
        "perpetual license", "assign without consent",
        "unilateral termination", "liquidated damages",
    ],
    "medium": [
        "automatic renewal", "non-compete", "exclusivity",
        "binding arbitration", "no warranty", "as-is",
        "personal guarantee", "unlimited", "in perpetuity",
    ],
    "low": [
        "notice period", "30 days", "reasonable efforts",
        "mutual agreement", "good faith",
    ],
}

DATE_RE = re.compile(
    r"\b(?:\d{1,2}[\/\-]\d{1,2}[\/\-]\d{2,4}"
    r"|\d{4}[\/\-]\d{1,2}[\/\-]\d{1,2}"
    r"|(?:January|February|March|April|May|June|July|August"
    r"|September|October|November|December)\s+\d{1,2},?\s+\d{4})\b",
    re.IGNORECASE,
)
MONEY_RE = re.compile(
    r"(?:USD|EUR|GBP|INR|₹|\$|€|£)\s*[\d,]+(?:\.\d{1,2})?|[\d,]+(?:\.\d{1,2})?\s*(?:USD|EUR|GBP|INR)",
    re.IGNORECASE,
)
DURATION_RE = re.compile(r"\b\d+\s+(?:day|week|month|year)s?\b", re.IGNORECASE)


# ── Core analysis functions ────────────────────────────────────────────────────

def extract_pdf_text(file_bytes: bytes) -> str:
    text = ""
    with pdfplumber.open(io.BytesIO(file_bytes)) as pdf:
        for page in pdf.pages:
            t = page.extract_text()
            if t:
                text += t + "\n"
    return text.strip()


def detect_clauses(text: str) -> list:
    found = []
    text_lower = text.lower()
    sentences = [s.strip() for s in re.split(r'(?<=[.!?])\s+', text) if len(s.strip()) > 20]

    for name, patterns in CLAUSE_PATTERNS.items():
        count = 0
        snippet = ""
        for p in patterns:
            count += len(re.findall(p, text_lower))
            if not snippet:
                for s in sentences:
                    if re.search(p, s.lower()):
                        snippet = s[:280]
                        break
        if count:
            found.append({"clause": name, "snippet": snippet, "mentions": count})

    return sorted(found, key=lambda x: x["mentions"], reverse=True)


def assess_risk(text: str) -> dict:
    tl = text.lower()
    details = {lvl: [kw for kw in kws if kw in tl] for lvl, kws in RISK_KEYWORDS.items()}
    score = len(details["high"]) * 3 + len(details["medium"]) * 1.5 + len(details["low"]) * 0.5
    overall = "High" if score >= 6 else "Medium" if score >= 3 else "Low"
    return {"overall": overall, "score": round(score, 1), "details": details}


def extract_entities(text: str) -> dict:
    doc = nlp(text[:100_000])
    label_map = {"PERSON": "persons", "ORG": "organizations", "DATE": "dates_ner",
                 "TIME": "dates_ner", "GPE": "locations", "LOC": "locations"}
    result = {k: [] for k in set(label_map.values())}
    seen = set()
    for ent in doc.ents:
        key = label_map.get(ent.label_)
        if key and ent.text not in seen:
            seen.add(ent.text)
            result[key].append(ent.text)
    return {k: v[:12] for k, v in result.items()}


def extract_key_info(text: str) -> dict:
    words = len(text.split())
    return {
        "dates": list(dict.fromkeys(DATE_RE.findall(text)))[:8],
        "amounts": list(dict.fromkeys(MONEY_RE.findall(text)))[:8],
        "durations": list(dict.fromkeys(DURATION_RE.findall(text)))[:8],
        "word_count": words,
        "sentence_count": len(re.split(r'(?<=[.!?])\s+', text)),
        "reading_minutes": max(1, round(words / 200)),
    }


def run_analysis(text: str) -> dict:
    clauses = detect_clauses(text)
    risk = assess_risk(text)
    entities = extract_entities(text)
    info = extract_key_info(text)

    clause_names = [c["clause"] for c in clauses[:5]]
    high_risks = risk["details"]["high"]
    summary = (
        f"This document contains {len(clauses)} detected clause type(s). "
        + (f"Key topics: {', '.join(clause_names)}. " if clause_names else "")
        + f"Overall risk level is {risk['overall']}. "
        + (f"High-risk terms detected: {', '.join(high_risks[:3])}. " if high_risks else "No high-risk terms found. ")
        + "Review all clauses carefully before signing."
    )

    return {
        "summary": summary,
        "clauses": clauses,
        "risk": risk,
        "entities": entities,
        "key_info": info,
        "text_preview": text[:600] + ("..." if len(text) > 600 else ""),
    }


# ── API routes ─────────────────────────────────────────────────────────────────

class TextPayload(BaseModel):
    text: str

@app.post("/analyze/text")
async def analyze_text(payload: TextPayload):
    if len(payload.text.strip()) < 50:
        raise HTTPException(400, "Text too short to analyze.")
    return run_analysis(payload.text)

@app.post("/analyze/pdf")
async def analyze_pdf(file: UploadFile = File(...)):
    if not file.filename.lower().endswith(".pdf"):
        raise HTTPException(400, "Only PDF files are supported.")
    contents = await file.read()
    try:
        text = extract_pdf_text(contents)
    except Exception as e:
        raise HTTPException(422, f"Could not parse PDF: {e}")
    if not text or len(text.strip()) < 50:
        raise HTTPException(422, "No readable text found in this PDF.")
    return run_analysis(text)

@app.get("/health")
async def health():
    return {"status": "ok"}

# Serve frontend
frontend_dir = os.path.join(os.path.dirname(__file__), "..", "frontend")
if os.path.exists(frontend_dir):
    app.mount("/", StaticFiles(directory=frontend_dir, html=True), name="static")
