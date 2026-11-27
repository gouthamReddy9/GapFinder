from sqlalchemy import Column,Integer,String,Float,Text,ForeignKey,DateTime
from sqlalchemy.sql import func
from database import Base
class User(Base):
    __tablename__="users"
    id=Column(Integer,primary_key=True); email=Column(String,unique=True,index=True); password_hash=Column(String); name=Column(String)
class Document(Base):
    __tablename__="documents"
    id=Column(Integer,primary_key=True); user_id=Column(Integer,index=True); filename=Column(String); doc_type=Column(String); pages=Column(Integer,default=1)
class Topic(Base):
    __tablename__="topics"
    id=Column(Integer,primary_key=True); user_id=Column(Integer,index=True); name=Column(String); parent=Column(String,nullable=True); exam_frequency=Column(Integer,default=0)
class Attempt(Base):
    __tablename__="attempts"
    id=Column(Integer,primary_key=True); user_id=Column(Integer,index=True); topic=Column(String); correct=Column(Integer); total=Column(Integer); accuracy=Column(Float); details=Column(Text); created_at=Column(DateTime,server_default=func.now())
class Plan(Base):
    __tablename__="plans"
    id=Column(Integer,primary_key=True); user_id=Column(Integer,index=True); days=Column(Integer); hours=Column(Float); data=Column(Text); created_at=Column(DateTime,server_default=func.now())
