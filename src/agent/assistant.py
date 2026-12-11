import re
from typing import Literal
from pydantic import BaseModel
from src.agent.checks import run_exclusions,run_waiting_period,run_claim_checklist,citation
from src.agent.query_parser import parse_question

class VerdictOutput(BaseModel):
    verdict:Literal["COVERED","COVERED_WITH_CONDITIONS","NOT_COVERED","NOT_YET_ELIGIBLE","NEEDS_REVIEW","INFO"]
    answer:str
    cited_clause_ids:list[str]=[]
    conditions:list[str]=[]

class ClaimAssistant:
    def __init__(self,index,llm_provider="",llm_model="",temperature=0):self.index=index;self.llm_provider=llm_provider;self.llm_model=llm_model;self.temperature=temperature;self.mode="llm" if llm_provider else "offline"
    def _package(self,verdict,answer,conditions,checks,parsed,cited_ids=None,mode=None,warning=None,checklist=None):
        valid=[]; seen=set()
        for cid in cited_ids or []:
            if cid not in seen and self.index.get_clause(cid):valid.append(cid);seen.add(cid)
        if not valid:
            ids=set(re.findall(r"Clause\s+([A-Za-z0-9_-]+(?:\.[A-Za-z0-9_-]+)*)",answer,re.I))
            for ch in checks:
                for c in ch.citations:
                    cid=c["clause_id"]
                    if cid in ids and cid not in seen and self.index.get_clause(cid):valid.append(cid);seen.add(cid)
        if verdict not in {"INFO"} and valid:
            for cid in valid:
                if not re.search(rf"Clause\s+{re.escape(cid)}\b",answer):answer+=f" (Clause {cid})"
        citations=[]
        for cid in valid:
            d=self.index.get_clause(cid)[0];item=citation(d)
            match=re.fullmatch(r"([A-Za-z0-9_-]+)\.(\d+)",cid)
            section_slug=re.sub(r"[^a-z0-9]+","_",str(item.get("section","")).lower()).strip("_")
            if match and section_slug.startswith(match.group(1).lower()):item["reference"]=f"{item.get('section') or 'Policy'} · item {match.group(2)}"
            else:item["reference"]=f"Clause {cid}"
            citations.append(item)
        labels={"COVERED":"The policy describes this benefit","COVERED_WITH_CONDITIONS":"May be covered, subject to conditions","NOT_COVERED":"An exclusion may apply","NOT_YET_ELIGIBLE":"Waiting period not completed","NEEDS_REVIEW":"More information or a closer review is needed","INFO":"Claim information"}
        if "does not include the measured refractive error" in answer:
            plain_language="The policy excludes eyesight correction when the refractive error is below 7.5 dioptres. Your question does not include that measurement, so this clause alone cannot show whether the exclusion applies."
            next_steps=["Check the refractive error measurement on the prescription or with the eye-care provider.","Ask the insurer or claims administrator to confirm how this clause applies to the proposed treatment."]
        elif not citations and verdict=="NEEDS_REVIEW":
            plain_language="I could not find a closely matching clause in the uploaded policy. This does not mean the treatment is covered or excluded."
            next_steps=["Check that the complete, readable policy was uploaded.","Try the treatment name used in the policy, or ask the insurer to locate the relevant clause."]
        elif verdict=="NOT_COVERED":
            plain_language="The policy wording below matches an exclusion for the treatment you asked about. Check the quoted wording for limits or exceptions that may affect your situation."
            next_steps=["Read the quoted exclusion and any exceptions in the full policy.","Confirm the decision with the insurer or claims administrator before treatment."]
        elif verdict=="NOT_YET_ELIGIBLE":
            plain_language="The policy includes a waiting period for this treatment, and the dates provided indicate it has not finished yet."
            next_steps=["Check the policy start date and treatment date are correct.","Ask the insurer to confirm the waiting-period calculation and any applicable exceptions."]
        elif verdict=="COVERED_WITH_CONDITIONS":
            plain_language="The policy has wording that may support this benefit, but limits, exclusions, and claim requirements can still apply."
            next_steps=["Review the quoted wording and related limits or conditions.","Ask the insurer for confirmation for the specific treatment and claim."]
        elif verdict=="INFO":
            plain_language="The uploaded policy lists the documents below for this type of claim. The insurer may ask for additional information."
            next_steps=["Gather the listed documents and check whether the insurer requires anything else."]
        else:
            plain_language="A relevant clause was found, but the information provided is not enough to determine how it applies."
            next_steps=["Review the quoted policy wording and provide any missing dates or medical details.","Confirm the interpretation with the insurer or claims administrator."]
        checklist_sources=[source for check in checks if check.name=="claim_checklist" for source in check.citations]
        return {"verdict":verdict,"status_label":labels.get(verdict,verdict.replace("_"," ").title()),"answer":answer,"plain_language":plain_language,"next_steps":next_steps,"conditions":conditions,"citations":citations,"checklist":checklist or [],"checklist_sources":checklist_sources,"checks":[{"name":c.name,"status":c.status,"summary":c.summary} for c in checks],"parsed":parsed,"mode":mode or self.mode,**({"warning":warning} if warning else {})}
    def ask(self,question,overrides=None):
        parsed=parse_question(question,overrides)
        if not self.index.documents():return self._package("NEEDS_REVIEW","No policy documents are indexed.",[],[],parsed)
        if self.mode=="llm":
            try:return self._ask_llm(question,parsed)
            except Exception as e:
                result=self._ask_offline(question,parsed);result["mode"]="offline";result["warning"]=f"LLM unavailable; used offline checks: {e}";return result
        return self._ask_offline(question,parsed)
    def _ask_offline(self,question,parsed):
        if parsed["intent"]=="claim":
            check=run_claim_checklist(self.index,parsed)
            if check.details.get("items"):
                ids=[c["clause_id"] for c in check.citations]
                answer="The uploaded policy lists the claim documents shown below. Check the quoted passage for any timing or submission instructions."
                return self._package("INFO",answer,[],[check],parsed,ids,checklist=check.details["items"])
            return self._package("NEEDS_REVIEW","I could not locate a claim-document list in the uploaded policy.",[],[check],parsed)
        ex=run_exclusions(self.index,parsed); wait=run_waiting_period(self.index,parsed); document_check=run_claim_checklist(self.index,parsed); checks=[ex,wait,document_check]; terms=parsed.get("treatment","").lower(); found=[]
        question_terms=f"{question} {terms}".strip()
        retrieved=self.index.search(question_terms,k=8)
        for d,s in retrieved:
            if d.metadata.get("section_type")=="coverage" and s>=0.35:found.append((d,s))
        ids=[];conditions=[]
        if ex.status=="excluded":
            ids=[c["clause_id"] for c in ex.citations]
            limited=next((c for c in ex.citations if re.search(r"less than\s+(\d+(?:\.\d+)?)\s*(?:dioptres|diopters)",c["text"],re.I)),None)
            measured=re.search(r"(\d+(?:\.\d+)?)\s*(?:dioptres|diopters)\b",question,re.I)
            if limited:
                cutoff=float(re.search(r"less than\s+(\d+(?:\.\d+)?)",limited["text"],re.I).group(1))
                if measured and float(measured.group(1))<cutoff:
                    verdict="NOT_COVERED";answer=f"The policy excludes refractive error below {cutoff:g} dioptres under Clause {limited['clause_id']}."
                elif measured:
                    verdict="NEEDS_REVIEW";answer=f"The cited exclusion applies below {cutoff:g} dioptres, while the question gives {measured.group(1)} dioptres. This clause alone does not establish coverage; review the remaining policy terms."
                else:
                    verdict="NEEDS_REVIEW";answer=f"The policy excludes correction of eyesight for refractive error below {cutoff:g} dioptres under Clause {limited['clause_id']}. The question does not include the measured refractive error, so coverage cannot be determined from this clause alone."
            else:
                verdict="NOT_COVERED";answer="This treatment is excluded under " + ", ".join(f"Clause {x}" for x in ids)+"."
        elif ex.status=="exception_may_apply":
            verdict="COVERED_WITH_CONDITIONS";ids=[c["clause_id"] for c in ex.citations];conditions.append("The stated accident exception requires claim review.");answer=f"An exception may apply under Clause {ids[0]}; the claim needs review."
        elif wait.status=="not_satisfied":
            verdict="NOT_YET_ELIGIBLE";cid=wait.details["clause_id"];ids=[cid];eligible=wait.details.get("eligible_from");answer=f"The waiting period is not satisfied; eligibility begins {eligible} under Clause {cid}."
        elif wait.status=="satisfied":
            cid=wait.details.get("clause_id");ids=[cid];verdict="COVERED_WITH_CONDITIONS";conditions.append("Subject to policy limits and claim assessment.");answer=f"The specific waiting period is served. Coverage remains subject to policy terms under Clause {cid}."
        elif found:
            d=found[0][0];cid=d.metadata["clause_id"];ids=[cid];verdict="COVERED_WITH_CONDITIONS";conditions.append("Subject to the stated benefit limit and policy terms.");answer=f"The policy describes a relevant benefit under Clause {cid}, subject to its limits."
        else:
            candidates=[(d,s) for d,s in retrieved if s>=0.35]
            ids=list(dict.fromkeys(d.metadata["clause_id"] for d,s in candidates[:3]))
            verdict="NEEDS_REVIEW"
            if ids:answer=f"I found related policy wording in {', '.join(f'Clause {cid}' for cid in ids)}, but could not determine whether it applies. Review the cited text and any related definitions or conditions."
            else:answer="I could not find a sufficiently relevant clause in the uploaded policy. Try wording the question with the treatment name used in the policy, or review the policy manually."
        return self._package(verdict,answer,conditions,checks,parsed,ids,checklist=document_check.details.get("items",[]))
    def _ask_llm(self,question,parsed):
        from langchain.chat_models import init_chat_model
        from langchain.agents import create_agent
        from langchain_core.tools import tool
        @tool
        def check_exclusions(query:str)->str:
            """Check relevant permanent exclusions."""
            return str(run_exclusions(self.index,{**parsed,"treatment":query}).to_dict())
        @tool
        def check_waiting_period(query:str)->str:
            """Calculate the applicable waiting period."""
            return str(run_waiting_period(self.index,{**parsed,"treatment":query}).to_dict())
        @tool
        def check_claim_checklist()->str:
            """Build the claim document checklist."""
            return str(run_claim_checklist(self.index,parsed).to_dict())
        model=init_chat_model(self.llm_model,model_provider=self.llm_provider,temperature=self.temperature)
        agent=create_agent(model,[check_exclusions,check_waiting_period,check_claim_checklist],system_prompt="Answer only from tool results. Compute waiting periods using the check_waiting_period tool. Cite clauses as Clause X.Y. Use INFO for document checklists.",response_format=VerdictOutput)
        state=agent.invoke({"messages":[{"role":"user","content":question}]});out=state["structured_response"]
        trail=[]
        for message in state.get("messages",[]):
            name=getattr(message,"name",None)
            if not name and getattr(message,"type",None)=="tool":name=getattr(message,"tool_call_id",None)
            if name in {"check_exclusions","check_waiting_period","check_claim_checklist"}:
                if name=="check_exclusions":trail.append(run_exclusions(self.index,parsed))
                elif name=="check_waiting_period":trail.append(run_waiting_period(self.index,parsed))
                else:trail.append(run_claim_checklist(self.index,parsed))
        document_check=run_claim_checklist(self.index,parsed)
        if document_check.details.get("items"):trail.append(document_check)
        checklist=document_check.details.get("items",[])
        return self._package(out.verdict,out.answer,out.conditions,trail,parsed,out.cited_clause_ids,mode="llm",checklist=checklist)
