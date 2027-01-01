from datetime import date, datetime
from zoneinfo import ZoneInfo
from typing import Literal
from fastapi import Request, HTTPException
from pydantic import BaseModel, Field, HttpUrl

class Entry(BaseModel):
    kind:Literal['Buyer','Owner','Partner','Visit']
    person:str=Field(min_length=2,max_length=100)
    phone:str=Field(pattern=r'^[6-9][0-9]{9}$')
    area:Literal['Chikkamagaluru','Sakleshpur','Coorg']
    acres:float|None=Field(None,ge=1,le=500)
    lakhs:float|None=Field(None,gt=0,le=1000000)
    details:str=Field(default='',max_length=900)
    photo:HttpUrl|None=None
    video:HttpUrl|None=None
    visit:date|None=None
    estate:int|None=None

class Decision(BaseModel):
    status:Literal['Contacted','Published','Closed','Confirmed']
    description:str=Field(default='',max_length=600)
    fee:float=Field(default=0,ge=0,le=100000000)

def install(app,conn,role):
    def setup(c):
        c.execute("""CREATE TABLE IF NOT EXISTS green_requests(
        id bigserial PRIMARY KEY, created timestamptz DEFAULT now(), kind text,person text,phone text,
        area text, acres numeric, lakhs numeric, details text, photo text, video text,
        visit date, estate bigint, status text DEFAULT 'New',description text DEFAULT '',fee numeric DEFAULT 0)""")

    @app.post('/api/green')
    def register(d:Entry):
        if not d.person.strip() or (d.kind=='Owner' and not (d.acres and d.lakhs)):
            raise HTTPException(422,'Enter name, acreage and total price.')
        if d.kind=='Visit' and (not d.visit or d.visit<datetime.now(ZoneInfo('Asia/Kolkata')).date()):
            raise HTTPException(422,'Choose today or a future date.')
        for url in (d.photo,d.video):
            if url and (url.scheme!='https' or url.username or url.password):
                raise HTTPException(422,'Use public HTTPS links.')
        with conn() as c:
            setup(c)
            if d.estate is not None and not c.execute("SELECT id FROM green_requests WHERE id=%s AND status='Published' AND area=%s",(d.estate,d.area)).fetchone():
                raise HTTPException(409,'Listing unavailable. Refresh the page.')
            return c.execute("""INSERT INTO green_requests(kind,person,phone,area,acres,lakhs,details,photo,video,visit,estate)
             VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s) RETURNING id""",
             (d.kind,d.person.strip(),d.phone,d.area,d.acres,d.lakhs,d.details,str(d.photo or ''),str(d.video or ''),d.visit,d.estate)).fetchone()

    @app.get('/api/green')
    def listings():
        with conn() as c:
            setup(c)
            return c.execute("SELECT id,area,acres,lakhs,description,photo,video FROM green_requests WHERE kind='Owner' AND status='Published' ORDER BY id DESC").fetchall()

    @app.get('/api/green/admin')
    def dashboard(request:Request):
        role(request,'admin')
        with conn() as c:
            setup(c)
            return c.execute('SELECT * FROM green_requests ORDER BY id DESC').fetchall()

    @app.post('/api/green/admin/{key}')
    def manage(key:int,d:Decision,request:Request):
        role(request,'admin')
        with conn() as c:
            row=c.execute("SELECT kind FROM green_requests WHERE id=%s",(key,)).fetchone()
            if not row or (d.status=='Published' and (row['kind']!='Owner' or not d.description.strip())) or (d.status=='Confirmed' and row['kind']!='Visit'):
                raise HTTPException(422,'Check request type and public description.')
            return c.execute('UPDATE green_requests SET status=%s, description=%s,fee=%s WHERE id=%s RETURNING id',(d.status,d.description,d.fee,key)).fetchone()
