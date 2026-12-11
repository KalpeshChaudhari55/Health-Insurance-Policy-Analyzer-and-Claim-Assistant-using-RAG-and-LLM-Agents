from pathlib import Path
import re
from langchain_community.vectorstores import FAISS
from src.ingestion import load_directory, load_document, chunk_pages

class PolicyIndex:
    def __init__(self, embeddings, max_chunk_chars=1200): self.embeddings=embeddings; self.max_chunk_chars=max_chunk_chars; self.store=None; self._docs=[]
    @classmethod
    def build_from_directory(cls,directory,embeddings,max_chunk_chars=1200):
        obj=cls(embeddings,max_chunk_chars); docs=chunk_pages(load_directory(directory),max_chunk_chars); obj._set(docs); return obj
    def _set(self,docs):
        self._docs=docs; self.store=FAISS.from_documents(docs,self.embeddings) if docs else None
    def add_file(self,path):
        source=Path(path).name; docs=[d for d in self._docs if d.metadata.get("source")!=source]+chunk_pages(load_document(path),self.max_chunk_chars); self._set(docs)
    def remove_source(self,source): self._set([d for d in self._docs if d.metadata.get("source")!=source])
    def save(self,path):
        path=Path(path)
        if self.store:
            path.mkdir(parents=True,exist_ok=True)
            self.store.save_local(str(path))
        else:
            for name in ("index.faiss","index.pkl"):
                (path/name).unlink(missing_ok=True)
    @classmethod
    def load(cls,path,embeddings,max_chunk_chars=1200):
        p=Path(path); obj=cls(embeddings,max_chunk_chars)
        if not p.exists() or not (p/"index.faiss").exists(): return False
        obj.store=FAISS.load_local(str(p),embeddings,allow_dangerous_deserialization=True); obj._docs=list(obj.store.docstore._dict.values()); return obj
    def documents(self): return list(self._docs)
    def sources(self): return sorted({d.metadata.get("source") for d in self._docs})
    def get_clause(self,clause_id): return [d for d in self._docs if d.metadata.get("clause_id")==str(clause_id)]
    def by_section_type(self,typ): return [d for d in self._docs if d.metadata.get("section_type")==typ]
    def search(self,query,k=5,section_type=None,source=None):
        if not self.store:return []
        docs=self.store.similarity_search_with_score(query,k=max(k*4, k),filter={key:value for key,value in (("section_type",section_type),("source",source)) if value})
        q=set(re.findall(r"\w+",query.lower())); scored=[]
        for d,dist in docs:
            terms=set(re.findall(r"\w+",(d.metadata.get("text","")+" "+d.page_content).lower())); overlap=len(q&terms)/max(1,len(q)); score=.6*(1-float(dist)/2)+.4*overlap
            scored.append((d,score))
        scored.sort(key=lambda x:x[1],reverse=True); out=[]; seen=set()
        for d,s in scored:
            key=(d.metadata.get("source"),d.metadata.get("clause_id"),d.metadata.get("part"))
            if key not in seen:out.append((d,s));seen.add(key)
            if len(out)>=k:break
        return out
