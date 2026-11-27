import os,re,json,hashlib,math
from dotenv import load_dotenv
import chromadb
load_dotenv()
os.makedirs(os.getenv("CHROMA_DIR","../storage/chroma_db"),exist_ok=True)
client=chromadb.PersistentClient(path=os.getenv("CHROMA_DIR","../storage/chroma_db"))
collection=client.get_or_create_collection("gapfinder_materials")
def embed(texts):
    key=os.getenv("GEMINI_API_KEY","")
    if key:
        try:
            from google import genai
            c=genai.Client(api_key=key)
            return [c.models.embed_content(model="text-embedding-004",contents=t).embeddings[0].values for t in texts]
        except Exception as e: print("Embedding fallback:",e)
    vectors=[]
    for text in texts:
        v=[0.0]*384
        for word in re.findall(r"[a-z0-9]+",text.lower()):
            v[int(hashlib.md5(word.encode()).hexdigest(),16)%384]+=1
        n=math.sqrt(sum(x*x for x in v)) or 1
        vectors.append([x/n for x in v])
    return vectors
def index_chunks(uid,docid,chunks):
    if not chunks:return
    collection.upsert(ids=[f"{uid}_{docid}_{i}" for i in range(len(chunks))],
      documents=[x["text"] for x in chunks],
      metadatas=[{**x["metadata"],"user_id":str(uid),"doc_id":docid} for x in chunks],
      embeddings=embed([x["text"] for x in chunks]))
def retrieve_context(uid,query,doc_type="study_material",k=4):
    # RETRIEVAL STAGE: vector search only; no LLM call.
    r=collection.query(query_embeddings=embed([query]),n_results=k,
      where={"$and":[{"user_id":str(uid)},{"doc_type":doc_type}]})
    out=[]
    for text,meta in zip((r.get("documents") or [[]])[0],(r.get("metadatas") or [[]])[0]):
        out.append({"content":text,"citation":f"{meta.get('filename')}, Page {meta.get('page')}"})
    return out
def generate_grounded(task,blocks,fallback):
    # GENERATION STAGE: the model receives only retrieved chunks and their citations.
    context="\\n\\n".join(f"[SOURCE: {b['citation']}]\\n{b['content']}" for b in blocks)
    prompt=f"Use ONLY the source context. If absent, say the uploaded material does not cover it. Cite filename and page. TASK: {task}\\nSOURCE CONTEXT:\\n{context}"
    key=os.getenv("GEMINI_API_KEY","")
    if key:
        try:
            from google import genai
            response=genai.Client(api_key=key).models.generate_content(model=os.getenv("GEMINI_MODEL","gemini-2.0-flash"),contents=prompt)
            if response.text:return response.text
        except Exception as e: print("Gemini fallback:",e)
    return fallback
def json_result(text,default):
    try:return json.loads(re.sub(r"^```(?:json)?|```$","",text.strip(),flags=re.I|re.M).strip())
    except:return default
