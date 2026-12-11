import re
from datetime import date, datetime, timedelta

def parse_date(value):
    if not value:return None
    for fmt in ("%Y-%m-%d","%d-%m-%Y","%d/%m/%Y","%d %B %Y","%d %b %Y"):
        try:return datetime.strptime(value.strip(),fmt).date()
        except ValueError:pass
    return None

def parse_question(question,overrides=None,today=None):
    overrides=overrides or {}; today=today or date.today(); q=question.lower(); dates=list(re.finditer(r"\b(\d{4}-\d{2}-\d{2}|\d{1,2}[/-]\d{1,2}[/-]\d{4}|\d{1,2}\s+(?:January|February|March|April|May|June|July|August|September|October|November|December)\s+\d{4})\b",question,re.I))
    start=parse_date(overrides.get("policy_start")); treatment=parse_date(overrides.get("treatment_date"))
    for m in dates:
        before=question[max(0,m.start()-40):m.start()].lower(); d=parse_date(m.group())
        if any(w in before for w in ("policy","start","bought","since")) and not start:start=d
        elif not treatment:treatment=d
    age=re.search(r"(?:policy\s+is\s+)?(\d+)\s+(month|year)s?\s+old|bought\s+(\d+)\s+(month|year)s?\s+ago",q)
    if age and not start:
        n=int(age.group(1) or age.group(3)); unit=age.group(2) or age.group(4)
        if unit=="month":
            total=today.year*12+today.month-1-n; y,m=divmod(total,12); import calendar; start=date(y,m+1,min(today.day,calendar.monthrange(y,m+1)[1]))
        else:
            y=today.year-n
            try:start=today.replace(year=y)
            except ValueError:start=today.replace(year=y,day=28)
    accident=bool(re.search(r"\b(accident|accidental)\b",q)); pre=bool(re.search(r"\b(pre-existing|preexisting|existing condition|diabetes|hypertension)\b",q))
    intent="claim" if any(x in q for x in ("document","checklist","cashless","reimbursement","file a claim","claim form")) else "waiting_period" if any(x in q for x in ("waiting","eligible","how long")) else "exclusion" if any(x in q for x in ("lasik","ivf","excluded","exclusion")) else "coverage"
    noise={"is","are","the","a","an","my","me","i","what","whether","covered","cover","policy","insurance","please","tell","can","you","does","do","for","after","surgery","treatment","claim","eligible"}
    treatment_words=" ".join(w for w in re.findall(r"[a-z]+",q) if w not in noise)
    return {"intent":overrides.get("intent") or intent,"policy_start":overrides.get("policy_start") or (start.isoformat() if start else None),"treatment_date":overrides.get("treatment_date") or (treatment.isoformat() if treatment else None),"is_accident":overrides.get("is_accident",accident),"is_pre_existing":overrides.get("is_pre_existing",pre),"claim_type":overrides.get("claim_type"),"treatment":overrides.get("treatment") or treatment_words}
