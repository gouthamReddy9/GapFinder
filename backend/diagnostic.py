import json,re
from rag_engine import retrieve_context,generate_grounded,json_result
def topic_map(uid):
    blocks=retrieve_context(uid,"syllabus units chapters topics","syllabus",12)
    if not blocks:return []
    fallback=[]
    for b in blocks:
        for line in re.split(r"[.;\\n]",b["content"]):
            line=line.strip(" -•")
            if 4<len(line)<85 and len(line.split())<12:fallback.append({"name":line,"subtopics":[]})
    raw=generate_grounded('Extract syllabus topics. Return JSON: {"topics":[{"name":"topic","subtopics":["subtopic"]}]}',blocks,json.dumps({"topics":fallback[:25]}))
    return json_result(raw,{"topics":fallback[:25]}).get("topics",[])[:40]
def make_quiz(uid,topic,count=3):
    blocks=retrieve_context(uid,topic,"study_material",5)
    if not blocks:return []
    fallback=[]
    for b in blocks[:count]:
        excerpt=b["content"][:160]
        fallback.append({"question":f"Which statement is supported by this passage? {excerpt}","options":[excerpt[:110],"The passage states the reverse.","The passage does not discuss this.","None of the above"],"correct_answer":excerpt[:110],"explanation":"This option is supported by the retrieved passage.","citation":b["citation"],"source_excerpt":b["content"]})
    task=f'Create {count} source-grounded MCQs about {topic}. Return JSON only: {{"questions":[{{"question":"...","options":["...","...","...","..."],"correct_answer":"exact option","explanation":"...","citation":"filename, Page N"}}]}}'
    raw=generate_grounded(task,blocks,json.dumps({"questions":fallback}))
    questions=json_result(raw,{"questions":fallback}).get("questions",fallback)
    for i,q in enumerate(questions):
        q["topic"]=topic;q["citation"]=q.get("citation") or blocks[min(i,len(blocks)-1)]["citation"];q["source_excerpt"]=blocks[min(i,len(blocks)-1)]["content"]
    return questions[:count]
def evaluate(q,answer):
    ok=str(answer).strip().lower()==str(q["correct_answer"]).strip().lower()
    blocks=[{"content":q.get("source_excerpt",""),"citation":q.get("citation","Uploaded material")}]
    explanation=generate_grounded(f"Evaluate student answer. Question: {q['question']} Correct answer: {q['correct_answer']} Student answer: {answer}. Explain why right or wrong.",blocks,q.get("explanation","Compare your response with the cited passage."))
    return {"correct":ok,"correct_answer":q["correct_answer"],"explanation":explanation}
def gaps(topics,attempts,freq):
    out=[]
    for t in topics:
        aa=[a for a in attempts if a["topic"]==t["name"]]
        total=sum(a["total"] for a in aa);correct=sum(a["correct"] for a in aa)
        acc=correct/total*100 if total else 0
        status="Weak" if acc<50 else "Medium" if acc<80 else "Strong"
        reason=f"{correct} of {total} questions correct." if total else "Not yet assessed; take a diagnostic quiz."
        out.append({"topic":t["name"],"accuracy":round(acc,1),"status":status,"correct":correct,"total":total,"exam_frequency":freq.get(t["name"],0),"reason":reason})
    return sorted(out,key=lambda x:({"Weak":0,"Medium":1,"Strong":2}[x["status"]],-x["exam_frequency"]))
def revision_plan(report,days,hours):
    ranked=sorted(report,key=lambda x:(1-x["accuracy"]/100)*(1+x["exam_frequency"]*.2),reverse=True)
    remaining=[max(.5,(1-x["accuracy"]/100)*(1+x["exam_frequency"]*.2)) for x in ranked]
    schedule=[]
    for day in range(days):
        tasks=[];available=hours
        while available>.05 and any(x>.05 for x in remaining):
            i=next(i for i,x in enumerate(remaining) if x>.05)
            take=min(1,available,remaining[i])
            tasks.append({"topic":ranked[i]["topic"],"hours":round(take,1),"task":"Review cited notes and solve practice questions"})
            remaining[i]-=take;available-=take
        schedule.append({"day":day+1,"tasks":tasks})
    return schedule


def map_past_papers(uid, topics):
    # Approximate question-to-topic mapping from retrieved past-paper chunks.
    from rag_engine import collection
    counts={t["name"]:0 for t in topics}
    try:
        found=collection.get(where={"$and":[{"user_id":str(uid)},{"doc_type":"past_paper"}]},include=["documents"])
        for chunk in found.get("documents",[]):
            words=set(re.findall(r"[a-z0-9]+",chunk.lower()))
            ranked=[]
            for name in counts:
                tokens=[w for w in re.findall(r"[a-z0-9]+",name.lower()) if len(w)>2]
                score=sum(1 for w in tokens if w in words)
                ranked.append((score,name))
            if ranked:
                score,name=max(ranked)
                if score>0: counts[name]+=1
    except Exception as e:
        print("Past-paper mapping fallback:",e)
    return counts
