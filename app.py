from flask import Flask, jsonify, render_template, request
from werkzeug.utils import secure_filename
from config import Config
from src.retrieval import PolicyIndex,get_embeddings
from src.agent.assistant import ClaimAssistant

ALLOWED={".pdf",".txt",".md"}
def create_app(index=None):
    app=Flask(__name__);app.config.from_object(Config);app.config["MAX_CONTENT_LENGTH"]=20*1024*1024
    if index is None:
        index=PolicyIndex.load(Config.INDEX_DIR,get_embeddings(Config.EMBEDDING_PROVIDER),Config.MAX_CHUNK_CHARS)
        if index is False:
            Config.UPLOAD_DIR.mkdir(parents=True,exist_ok=True)
            index=PolicyIndex.build_from_directory(Config.UPLOAD_DIR,get_embeddings(Config.EMBEDDING_PROVIDER),Config.MAX_CHUNK_CHARS)
            index.save(Config.INDEX_DIR)
    app.extensions["policy_index"]=index;app.extensions["assistant"]=ClaimAssistant(index,Config.LLM_PROVIDER,Config.LLM_MODEL)
    @app.errorhandler(413)
    def too_large(e):return jsonify(error="Upload exceeds 20 MB"),413
    @app.get("/")
    def home():return render_template("index.html")
    @app.get("/health")
    def health():return jsonify(status="ok",documents=len(index.documents()))
    @app.get("/api/policies")
    def policies():return jsonify([{ "source":s,"chunks":sum(d.metadata.get("source")==s for d in index.documents())} for s in index.sources()])
    @app.get("/api/clauses")
    def clauses():
        source=request.args.get("source");return jsonify([{"clause_id":d.metadata["clause_id"],"title":d.metadata["title"],"section":d.metadata["section"],"source":d.metadata["source"],"page":d.metadata["page_start"],"text":d.metadata["text"]} for d in index.documents() if not source or d.metadata["source"]==source])
    @app.post("/api/ask")
    def ask():
        data=request.get_json(silent=True) or {};q=(data.get("question") or "").strip()
        if not q or len(q)>2000:return jsonify(error="question is required and must be at most 2000 characters"),400
        overrides={k:data[k] for k in ("policy_start","treatment_date","is_accident","is_pre_existing","claim_type") if k in data};return jsonify(app.extensions["assistant"].ask(q,overrides))
    @app.post("/api/upload")
    def upload():
        f=request.files.get("file")
        if not f:return jsonify(error="file is required"),400
        name=secure_filename(f.filename or "");ext=__import__("pathlib").Path(name).suffix.lower()
        if not name or ext not in ALLOWED:return jsonify(error="Only PDF, TXT and MD files are supported"),400
        Config.UPLOAD_DIR.mkdir(parents=True,exist_ok=True);path=Config.UPLOAD_DIR/name;f.save(path)
        try:index.add_file(path);index.save(Config.INDEX_DIR)
        except Exception as e:path.unlink(missing_ok=True);return jsonify(error=str(e)),400
        return jsonify(source=name,chunks=sum(d.metadata.get("source")==name for d in index.documents())),201
    @app.delete("/api/policies/<path:source>")
    def remove(source):
        source=secure_filename(source)
        if source not in index.sources():return jsonify(error="policy not found"),404
        index.remove_source(source);index.save(Config.INDEX_DIR)
        path=Config.UPLOAD_DIR/source
        if path.exists():path.unlink()
        return jsonify(ok=True)
    return app

if __name__=="__main__":create_app().run(port=5000)
