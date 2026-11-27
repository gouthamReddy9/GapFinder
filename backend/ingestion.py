import fitz,re
def extract_chunks(path,filename,doc_type):
    pages=[]
    if filename.lower().endswith(".pdf"):
        pdf=fitz.open(path)
        pages=[(i+1,p.get_text("text")) for i,p in enumerate(pdf)]
        pdf.close()
    else:
        pages=[(1,open(path,encoding="utf-8",errors="ignore").read())]
    chunks=[]
    for page,text in pages:
        text=re.sub(r"\\s+"," ",text).strip()
        for start in range(0,len(text),500):
            part=text[start:start+600]
            if len(part.strip())>25:
                chunks.append({"text":part,"metadata":{"filename":filename,"doc_type":doc_type,"page":page}})
    return chunks
