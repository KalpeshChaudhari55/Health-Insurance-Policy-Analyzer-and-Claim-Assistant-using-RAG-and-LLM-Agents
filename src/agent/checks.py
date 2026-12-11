from dataclasses import dataclass
from datetime import date
import re

@dataclass
class CheckResult:
    name:str; status:str; summary:str; citations:list; details:dict
    def to_dict(self):return {"name":self.name,"status":self.status,"summary":self.summary,"citations":self.citations,"details":self.details}

def citation(doc,score=None):
    m=doc.metadata; text=m.get("text",doc.page_content)
    if len(text)>1600:text=doc.page_content.split("\n",1)[-1]
    d={"clause_id":m.get("clause_id"),"title":m.get("title"),"section":m.get("section"),"section_type":m.get("section_type"),"source":m.get("source"),"page":m.get("page_start"),"page_end":m.get("page_end"),"text":text}
    if score is not None:d["score"]=score
    return d

def key_terms(text):
    words=set(re.findall(r"[a-z]+",text.lower())); out=set(words)-{"a","an","and","are","at","above","below","can","claim","covered","cover","degree","degrees","diopter","diopters","dioptre","dioptres","do","does","expenses","for","from","how","in","is","it","medical","my","of","on","or","please","policy","procedure","surgery","the","than","this","to","treatment","under","what","whether","with","hospital","benefit"}
    if "lasik" in words:out.add("refractive")
    if words & {"ivf","fertility"}:out.add("infertility")
    if words & {"pregnancy","delivery","maternity"}:out.add("maternity")
    if words & {"knee","hip"}:out.add("replacement")
    return out

def _matched(index,terms,types=None):
    found=[]
    for d in index.documents():
        if types and d.metadata.get("section_type") not in types:continue
        body=(d.metadata.get("text","")+" "+d.metadata.get("title","")).lower()
        if any(re.search(rf"\b{re.escape(t)}\b",body) for t in terms):found.append(d)
    return found

def run_exclusions(index,parsed):
    treatment=parsed.get("treatment",""); terms=key_terms(treatment); docs=_matched(index,terms,{"exclusion"})
    accident=parsed.get("is_accident"); results=[]
    for d in docs:
        cid=d.metadata["clause_id"]; text=d.metadata["text"].lower(); status="excluded"
        if cid=="4.7" and accident:status="exception_may_apply"
        if cid=="4.1" and accident:status="exception_may_apply"
        results.append(citation(d))
    status="excluded" if results else "not_found"
    if any(c["clause_id"] in {"4.1","4.7"} for c in results) and accident:status="exception_may_apply"
    return CheckResult("check_exclusions",status,"Relevant exclusion clauses found." if results else "No matching permanent exclusion found.",results,{"is_accident":accident})

def run_waiting_period(index,parsed,today=None):
    today=today or date.today(); terms=key_terms(parsed.get("treatment", "")); matches=[]
    for d in index.documents():
        if d.metadata.get("section_type")!="waiting_period":continue
        body=d.metadata.get("text","").lower()
        if any(re.search(rf"\b{re.escape(t)}\b",body) for t in terms):matches.append(d)
    if parsed.get("is_pre_existing"):
        matches=index.get_clause("3.3") or matches
    if not matches:
        initial=index.get_clause("3.1")
        if not initial:return CheckResult("check_waiting_period","unknown","No specific waiting period matched.",[],{})
        d=initial[0]; start=parsed.get("policy_start"); eligible=None; status="unknown"
        if parsed.get("is_accident"):status="satisfied"
        elif start:
            from datetime import timedelta
            eligible=date.fromisoformat(start)+timedelta(days=30);td=date.fromisoformat(parsed["treatment_date"]) if parsed.get("treatment_date") else today;status="not_satisfied" if td<eligible else "satisfied"
        return CheckResult("check_waiting_period",status,"Initial waiting period assessed.",[citation(d)],{"clause_id":"3.1","months":0,"eligible_from":eligible.isoformat() if eligible else None})
    d=matches[0];cid=d.metadata["clause_id"];text=d.metadata["text"].lower();months=24 if cid=="3.2" else 36 if cid in {"3.3","3.5"} else 9 if cid=="3.4" else 0
    if parsed.get("is_accident") and "unless arising due to an accident" in text:return CheckResult("check_waiting_period","satisfied","Accident exception applies.",[citation(d)],{"clause_id":cid})
    start=parsed.get("policy_start"); eligible=None; status="unknown"
    if start and months:
        y,m,day=map(int,start.split("-")); total=y*12+(m-1)+months; ny,nm=divmod(total,12); import calendar; eligible=date(ny,nm+1,min(day,calendar.monthrange(ny,nm+1)[1])); td=date.fromisoformat(parsed["treatment_date"]) if parsed.get("treatment_date") else today; status="not_satisfied" if td<eligible else "satisfied"
    return CheckResult("check_waiting_period",status,"Waiting period applies." if status=="not_satisfied" else "Waiting period assessed.",[citation(d)],{"clause_id":cid,"months":months,"eligible_from":eligible.isoformat() if eligible else None})

def run_claim_checklist(index,parsed):
    documents=index.documents(); candidates=[]
    for doc in documents:
        text=str(doc.metadata.get("text",doc.page_content))
        lower=text.lower()
        if "following is the document list" in lower or "documents required for claim" in lower or "documents to be submitted" in lower:
            candidates.append((doc,text))
    if not candidates:
        candidates=[(doc,str(doc.metadata.get("text",doc.page_content))) for doc in index.get_clause("5.4")]
    if not candidates:
        candidates=[(doc,str(doc.metadata.get("text",doc.page_content))) for doc in documents if "claim" in str(doc.metadata.get("text","")).lower() and "document" in str(doc.metadata.get("text","")).lower()]
    candidates.sort(key=lambda pair:"following is the document list for claim submission" in pair[0].page_content.lower(),reverse=True)

    items=[]; cites=[]; seen=set()
    for doc,text in candidates:
        key=(doc.metadata.get("source"),doc.metadata.get("clause_id"))
        if key in seen:continue
        seen.add(key)
        match=re.search(r"following is the document list for claim submission\s*:\s*(.*?)(?:\s+v\.\s*claims processing|\s+claims processing\s*:)",text,re.I)
        if match:
            body=match.group(1)
            bullets=list(re.finditer(r"(?<![A-Za-z0-9])([a-f])\.\s+",body,re.I))
            if bullets and bullets[0].group(1).lower()=="a":
                expected=ord("a")
                for pos,bullet in enumerate(bullets):
                    letter=bullet.group(1).lower()
                    if ord(letter)!=expected:break
                    end=bullets[pos+1].start() if pos+1<len(bullets) else len(body)
                    item=body[bullet.end():end].strip(" ,;\n")
                    if item:items.append(item)
                    expected+=1
        if not items and doc.metadata.get("clause_id")=="5.4":
            body=text.split(":",1)[-1]
            items.extend(x.strip() for x in body.split(";") if x.strip())
        if not items:
            continue
        cites.append(citation(doc))
        break

    if parsed.get("is_accident"):
        acc=[d for d in documents if d.metadata.get("clause_id")=="5.5" or ("accident" in str(d.metadata.get("text","")).lower() and any(term in str(d.metadata.get("text","")).lower() for term in ("fir","medico-legal","mlc")))]
        if acc:
            extra=citation(acc[0]);cites.append(extra)
            if not any("fir" in item.lower() or "medico-legal" in item.lower() for item in items):items.append("FIR or Medico-Legal Certificate (MLC), if applicable")
    summary="Required claim documents were found in the uploaded policy." if items else "No claim document list could be identified in the uploaded policy."
    return CheckResult("claim_checklist","info",summary,cites,{"items":items})
