import os,uuid,json
from fastapi import FastAPI,Depends,HTTPException,UploadFile,File,Form
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy.orm import Session
from passlib.context import CryptContext
from database import Base,engine,get_db,SessionLocal
from models import User,Document,Topic,Attempt,Plan
from ingestion import extract_chunks
from rag_engine import index_chunks,retrieve_context,generate_grounded
from diagnostic import topic_map,make_quiz,evaluate,gaps,revision_plan,map_past_papers
Base.metadata.create_all(bind=engine)
pwd=CryptContext(schemes=["bcrypt"],deprecated="auto")
app=FastAPI(title="GapFinder AI API")
origins = os.getenv(
    "CORS_ORIGINS",
    "http://localhost:5173"
).split(",")

app.add_middleware(
    CORSMiddleware,
    allow_origins=[origin.strip() for origin in origins],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"]
)
UPLOAD=os.getenv("UPLOAD_DIR","../storage/uploads");os.makedirs(UPLOAD,exist_ok=True)
QUIZZES={}
db=SessionLocal()
if not db.query(User).filter_by(email="student@demo.com").first():
    db.add(User(email="student@demo.com",password_hash=pwd.hash("demo123"),name="Demo Student"));db.commit()
db.close()
def user(uid,db):
    u=db.query(User).filter_by(id=uid).first()
    if not u:raise HTTPException(401,"Invalid session. Please log in.")
    return u
@app.get("/")
def root():return {"app":"GapFinder AI","status":"running","docs":"/docs"}
@app.get("/api/health")
def health():return {"ok":True}
@app.post("/api/login")
def login(data:dict,db:Session=Depends(get_db)):
    u=db.query(User).filter_by(email=data.get("email")).first()
    if not u or not pwd.verify(data.get("password",""),u.password_hash):raise HTTPException(401,"Invalid email or password")
    return {"user_id":u.id,"name":u.name,"email":u.email}
@app.get("/api/documents")
def documents(user_id:int,db:Session=Depends(get_db)):
    user(user_id,db)
    return [{"id":d.id,"filename":d.filename,"doc_type":d.doc_type,"pages":d.pages} for d in db.query(Document).filter_by(user_id=user_id).all()]
@app.post("/api/upload")
async def upload(user_id:int=Form(...),doc_type:str=Form(...),file:UploadFile=File(...),db:Session=Depends(get_db)):
    user(user_id,db)
    if doc_type not in ["syllabus","study_material","past_paper"]:raise HTTPException(400,"Invalid document type")
    if not file.filename.lower().endswith((".pdf",".txt")):raise HTTPException(400,"Only PDF and TXT files supported")
    name=os.path.basename(file.filename);path=os.path.join(UPLOAD,uuid.uuid4().hex+"_"+name)
    data=await file.read()
    if len(data)>20*1024*1024:raise HTTPException(413,"Maximum file size is 20 MB")
    open(path,"wb").write(data)
    d=Document(user_id=user_id,filename=name,doc_type=doc_type);db.add(d);db.commit();db.refresh(d)
    chunks=extract_chunks(path,name,doc_type);index_chunks(user_id,d.id,chunks)
    d.pages=max([c["metadata"]["page"] for c in chunks],default=1);db.commit()
    return {"filename":name,"chunks":len(chunks),"pages":d.pages}
@app.post("/api/topics/build")
def build_topics(user_id:int,db:Session=Depends(get_db)):
    user(user_id,db);items=topic_map(user_id)
    if not items:raise HTTPException(400,"Upload a readable syllabus first.")
    db.query(Topic).filter_by(user_id=user_id).delete()
    for t in items:
        db.add(Topic(user_id=user_id,name=t["name"],exam_frequency=0))
        for s in t.get("subtopics",[]):db.add(Topic(user_id=user_id,name=s,parent=t["name"]))
    db.commit()
    frequencies=map_past_papers(user_id,items)
    for row in db.query(Topic).filter_by(user_id=user_id,parent=None).all():
        row.exam_frequency=frequencies.get(row.name,0)
    db.commit()
    return {"topics":items,"past_paper_frequency":frequencies}
@app.get("/api/topics")
def topics(user_id:int,db:Session=Depends(get_db)):
    user(user_id,db);rows=db.query(Topic).filter_by(user_id=user_id).all()
    return [{"id":t.id,"name":t.name,"exam_frequency":t.exam_frequency,"subtopics":[s.name for s in rows if s.parent==t.name]} for t in rows if not t.parent]
@app.post("/api/quiz/generate")
def quiz_generate(user_id:int=Form(...),topic:str=Form(...),count:int=Form(3),db:Session=Depends(get_db)):
    user(user_id,db);qs=make_quiz(user_id,topic,count)
    if not qs:raise HTTPException(400,"Upload study notes/textbook material first.")
    QUIZZES[f"{user_id}:{topic}"]=qs
    return {"topic":topic,"questions":[{k:v for k,v in q.items() if k not in ["source_excerpt","correct_answer"]} for q in qs]}
@app.post("/api/quiz/submit")
def quiz_submit(user_id:int,payload:dict,db:Session=Depends(get_db)):
    user(user_id,db);topic=payload["topic"];qs=QUIZZES.get(f"{user_id}:{topic}",[])
    if not qs:raise HTTPException(400,"Generate a quiz first.")
    results=[];correct=0
    for i,a in enumerate(payload.get("answers",[])):
        if i>=len(qs):break
        r=evaluate(qs[i],a.get("answer",""));correct+=int(r["correct"])
        results.append({"question":qs[i]["question"],"answer":a.get("answer",""),**r,"citation":qs[i]["citation"]})
    total=len(results);acc=correct/total*100 if total else 0
    db.add(Attempt(user_id=user_id,topic=topic,correct=correct,total=total,accuracy=acc,details=json.dumps(results)));db.commit()
    return {"correct":correct,"total":total,"accuracy":round(acc,1),"results":results}
@app.get("/api/gap-report")
def gap_report(user_id:int,db:Session=Depends(get_db)):
    user(user_id,db);ts=db.query(Topic).filter_by(user_id=user_id,parent=None).all();aa=db.query(Attempt).filter_by(user_id=user_id).all()
    return gaps([{"name":t.name} for t in ts],[{"topic":a.topic,"correct":a.correct,"total":a.total} for a in aa],{t.name:t.exam_frequency for t in ts})
@app.post("/api/plan")
def plan(user_id:int,payload:dict,db:Session=Depends(get_db)):
    user(user_id,db);days=int(payload["days"]);hours=float(payload["hours_per_day"])
    if not 1<=days<=90 or not 0<hours<=16:raise HTTPException(400,"Enter valid days and hours.")
    report=gap_report(user_id,db);schedule=revision_plan(report,days,hours)
    db.add(Plan(user_id=user_id,days=days,hours=hours,data=json.dumps(schedule)));db.commit()
    return {"schedule":schedule}
@app.get("/api/progress")
def progress(user_id:int,db:Session=Depends(get_db)):
    user(user_id,db);aa=db.query(Attempt).filter_by(user_id=user_id).order_by(Attempt.id).all()
    return [{"attempt":i+1,"topic":a.topic,"accuracy":a.accuracy,"correct":a.correct,"total":a.total} for i,a in enumerate(aa)]
@app.post("/api/chat")
def chat(user_id:int,payload:dict,db:Session=Depends(get_db)):
    user(user_id,db);blocks=retrieve_context(user_id,payload["topic"]+": "+payload["question"],"study_material",5)
    if not blocks:raise HTTPException(400,"No relevant uploaded material found.")
    answer=generate_grounded("Answer this question using only context: "+payload["question"],blocks,"\\n\\n".join(b["content"] for b in blocks))
    return {"answer":answer,"citations":[b["citation"] for b in blocks]}
