import argparse,json
from config import Config
from src.retrieval import PolicyIndex,get_embeddings
from src.agent.assistant import ClaimAssistant

def make_index():
    idx=PolicyIndex.load(Config.INDEX_DIR,get_embeddings(Config.EMBEDDING_PROVIDER),Config.MAX_CHUNK_CHARS)
    if idx is not False:return idx
    Config.UPLOAD_DIR.mkdir(parents=True,exist_ok=True)
    return PolicyIndex.build_from_directory(Config.UPLOAD_DIR,get_embeddings(Config.EMBEDDING_PROVIDER),Config.MAX_CHUNK_CHARS)
def main():
    p=argparse.ArgumentParser();sub=p.add_subparsers(dest="cmd",required=True);sub.add_parser("ingest");ask=sub.add_parser("ask");ask.add_argument("question");ask.add_argument("--policy-start");ask.add_argument("--treatment-date");ask.add_argument("--accident",action="store_true");ask.add_argument("--pre-existing",action="store_true");ask.add_argument("--claim-type");ask.add_argument("--json",action="store_true");sub.add_parser("clauses");a=p.parse_args()
    if a.cmd=="ingest":
        Config.UPLOAD_DIR.mkdir(parents=True,exist_ok=True)
        idx=PolicyIndex.build_from_directory(Config.UPLOAD_DIR,get_embeddings(Config.EMBEDDING_PROVIDER),Config.MAX_CHUNK_CHARS);Config.INDEX_DIR.parent.mkdir(parents=True,exist_ok=True);idx.save(Config.INDEX_DIR);print(f"Indexed {len(idx.documents())} chunks from uploaded policies")
    else:
        idx=make_index();assistant=ClaimAssistant(idx,Config.LLM_PROVIDER,Config.LLM_MODEL)
        if a.cmd=="clauses":
            for d in idx.documents():print(f"Clause {d.metadata['clause_id']} — {d.metadata['title']} [{d.metadata['source']}]")
        else:
            overrides={"policy_start":a.policy_start,"treatment_date":a.treatment_date,"is_accident":a.accident,"is_pre_existing":a.pre_existing,"claim_type":a.claim_type};r=assistant.ask(a.question,overrides)
            if a.json:print(json.dumps(r,indent=2))
            else:
                print(f"{r['verdict']}\n{r['answer']}\nConditions: {', '.join(r['conditions'])}\nChecklist: {', '.join(r['checklist'])}")
                for c in r["citations"]:print(f"Clause {c['clause_id']}: {c['title']} — {c['text']}")
if __name__=="__main__":main()
