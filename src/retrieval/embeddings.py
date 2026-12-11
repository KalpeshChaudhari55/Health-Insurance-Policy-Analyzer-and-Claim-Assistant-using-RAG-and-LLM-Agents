import hashlib, math, re
from collections import defaultdict
from langchain_core.embeddings import Embeddings

class HashingEmbeddings(Embeddings):
    def __init__(self, dim=2048): self.dim=dim
    def _embed(self, text):
        words=re.findall(r"[a-z0-9]+",text.lower()); words=[w[:-1] if len(w)>5 and w.endswith("s") else w for w in words if w not in {"the","and","for","with","that","this","from","are","was","will","shall","policy","hospital"}]
        feats=words+list(zip(words,words[1:]))+[text.lower()[i:i+3] for i in range(max(0,len(text)-2))]
        v=[0.0]*self.dim
        for x in feats:
            h=hashlib.md5(str(x).encode()).digest(); idx=int.from_bytes(h[:4],"little")%self.dim; v[idx]+=1 if h[4]&1 else -1
        norm=math.sqrt(sum(x*x for x in v)) or 1
        return [x/norm for x in v]
    def embed_documents(self,texts): return [self._embed(t) for t in texts]
    def embed_query(self,text): return self._embed(text)

def get_embeddings(provider="hashing",model=None):
    if provider=="openai":
        from langchain_openai import OpenAIEmbeddings
        return OpenAIEmbeddings(model=model or "text-embedding-3-small")
    if provider=="huggingface":
        from langchain_community.embeddings import HuggingFaceEmbeddings
        return HuggingFaceEmbeddings(model_name=model or "sentence-transformers/all-MiniLM-L6-v2")
    return HashingEmbeddings()
