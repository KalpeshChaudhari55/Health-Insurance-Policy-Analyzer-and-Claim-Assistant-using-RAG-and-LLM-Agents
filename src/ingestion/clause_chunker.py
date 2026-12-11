import re
from langchain_core.documents import Document

SECTION_RE = re.compile(r"^\s*(?:SECTION|PART|CHAPTER)\s+([\w.-]+)\s*[:-]?\s*(.*?)\s*$", re.I)
CLAUSE_RE = re.compile(r"^\s*(?:Clause\s+)?(\d+(?:\.\d+)+)\s+(.+?)\s*$", re.I)
LIST_CLAUSE_RE = re.compile(r"^\s*(\d{1,3})[.)]\s+(.+?)\s*$")
HEADING_RE = re.compile(r"^[A-Z][A-Z0-9 &,()/\-]{2,}$")

def classify(text):
    t = text.lower()
    if "waiting period" in t: return "waiting_period"
    if any(x in t for x in ("exclusion", "excluded", "not covered", "cosmetic", "infertility", "refractive")): return "exclusion"
    if any(x in t for x in ("claim", "settlement", "cashless", "reimbursement")): return "claim"
    if "definition" in t or any(x in t for x in ("means", "shall mean")): return "definition"
    if any(x in t for x in ("benefit", "cover", "coverage")): return "coverage"
    return "general"

def chunk_pages(pages, max_chars=1200):
    units=[]; section="General"; current=None; pre=[]
    def flush():
        nonlocal current
        if current:
            units.append(current); current=None
    for pg in pages:
        for line in pg.text.splitlines():
            m=SECTION_RE.match(line)
            if m:
                flush(); section=f"SECTION {m.group(1)}: {m.group(2)}".strip(); continue
            heading=line.strip()
            if HEADING_RE.fullmatch(heading):
                flush(); section=heading.title(); continue
            c=CLAUSE_RE.match(line)
            if c:
                flush(); current={"id":c.group(1),"text":c.group(2).strip(),"section":section,"start":pg.page,"end":pg.page,"source":pg.source}; continue
            c=LIST_CLAUSE_RE.match(line)
            if c:
                flush()
                section_id=re.sub(r"[^A-Za-z0-9]+","_",section.split(":",1)[-1].strip()).strip("_").upper() or "POLICY"
                current={"id":f"{section_id}.{c.group(1)}","text":c.group(2).strip(),"section":section,"start":pg.page,"end":pg.page,"source":pg.source}; continue
            if current is not None and line.strip():
                current["text"] += " " + line.strip(); current["end"] = pg.page
            elif line.strip(): pre.append(line.strip())
    flush()
    if pre: units.insert(0,{"id":"PREAMBLE","text":" ".join(pre),"section":"Preamble","start":pages[0].page if pages else 1,"end":pages[0].page if pages else 1,"source":pages[0].source if pages else "unknown"})
    docs=[]
    for unit in units:
        raw=unit["text"].strip(); title=(raw.split(": ",1)[0] if ": " in raw else raw.split(". ",1)[0])[:80]
        st=classify(unit["section"])
        bodytype=classify(raw[:200])
        if st in {"general","coverage"} and bodytype in {"waiting_period","exclusion"}: st=bodytype
        sentences=re.split(r"(?<=[.!?])\s+",raw); parts=[]; buf=""
        for sentence in sentences:
            if buf and len(buf)+len(sentence)+1>max_chars: parts.append(buf); buf=sentence
            else: buf=(buf+" "+sentence).strip()
        if buf: parts.append(buf)
        for i,part in enumerate(parts,1):
            citation_text=part if unit["id"]=="PREAMBLE" else raw
            docs.append(Document(page_content=f"[Clause {unit['id']}] {title} | {unit['section']}\n{part}",metadata={"chunk_id":f"{unit['source']}:{unit['id']}:{i}","clause_id":unit["id"],"part":i,"title":title,"section":unit["section"],"section_type":st,"page_start":unit["start"],"page_end":unit["end"],"source":unit["source"],"text":citation_text}))
    return docs
