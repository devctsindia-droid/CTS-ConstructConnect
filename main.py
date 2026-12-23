
import os, secrets, hashlib, hmac, time, json, base64
import requests
import psycopg
from psycopg.rows import dict_row
from contextlib import contextmanager
from pathlib import Path
from fastapi import FastAPI, HTTPException, Request, Response, UploadFile, File, Form
from fastapi.responses import FileResponse, HTMLResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from starlette.middleware.sessions import SessionMiddleware
from starlette.middleware.gzip import GZipMiddleware

BASE=Path(__file__).resolve().parent
DATABASE_URL=os.environ.get("DATABASE_URL","")
SECRET=os.environ.get("CTS_SECRET","development-only-secret-change-me")
RAZORPAY_KEY_ID=os.environ.get("RAZORPAY_KEY_ID","")
RAZORPAY_KEY_SECRET=os.environ.get("RAZORPAY_KEY_SECRET","")
MEMBERSHIP_PLANS={
    "starter":{"name":"Starter Visibility","amount_paise":99900,"days":30,"description":"30-day verified supplier listing"},
    "growth":{"name":"Growth Promotion","amount_paise":299900,"days":90,"description":"90-day verified listing and promotion access"},
    "annual":{"name":"Annual Partner","amount_paise":999900,"days":365,"description":"12-month verified supplier membership"},
}
SUPPLIER_TRIAL_SECONDS=30*86400
CANDIDATE_REGISTRATION_AMOUNT_PAISE=50000
app=FastAPI(title="CTS ConstructConnect and RMX Jobs & Careers")
app.add_middleware(GZipMiddleware, minimum_size=500)
app.add_middleware(SessionMiddleware,secret_key=SECRET,https_only=os.environ.get("CTS_HTTPS","0")=="1",same_site="lax",max_age=86400*7)
app.mount("/static",StaticFiles(directory=BASE/"static"),name="static")
CATS=["Cement","Steel & TMT","Hardware & Tools","M-Sand & Aggregates","Ready-Mix Concrete","Bricks & Blocks","Electrical","Plumbing & Sanitary","Paints & Chemicals","Tiles & Flooring","Construction Equipment","Crusher & Plant Spares","Equipment Rental","Contractors & Services","Manpower","Transport & Logistics","Real Estate","Tenders & Projects","Industrial Supplies","Safety Equipment"]
JOB_ROLES=["Housekeeping Staff","Office Boy / Pantry Staff","Helper / General Worker","Security Guard","Driver","Delivery Executive","Warehouse / Packing Staff","Machine Operator","CNC Operator","Plant Operator","Electrician","Plumber","Welder / Fabricator","Fitter / Technician","Mechanic","AC / HVAC Technician","Lift Technician","RMC / Batching Plant Operator","Crusher / M-Sand Plant Operator","Skilled Construction Worker","Supervisor / Foreman","Site Engineer","Civil Engineer","Mechanical Engineer","Electrical Engineer","Electronics Engineer","Instrumentation Engineer","Production Engineer","Quality Engineer","Safety Officer","Quantity Surveyor","Billing Engineer","Land Surveyor / Survey Team","Planning Engineer","Project Engineer","Project Manager","Construction Manager","Sales Executive","Business Development Executive","Telecaller / Customer Support","Retail Staff","Accountant","Finance Executive","HR / Recruiter","Admin Executive","Hotel / Hospitality Staff","Cook / Chef","Healthcare Staff","Nurse","Pharmacist","Teacher / Trainer","Data Entry Operator","Computer Operator","Graphic Designer","Software Engineer / IT","Digital Marketing","Procurement / Purchase","Store Keeper","Logistics / Supply Chain","Operations Manager","Department Head","General Manager","Senior Management / CXO","Other Job Category"]
MATERIAL_CATS={"Cement","Steel & TMT","Hardware & Tools","M-Sand & Aggregates","Ready-Mix Concrete","Bricks & Blocks","Electrical","Plumbing & Sanitary","Paints & Chemicals","Tiles & Flooring","Industrial Supplies","Safety Equipment"}
MACHINERY_CATS={"Construction Equipment","Crusher & Plant Spares","Equipment Rental"}
@contextmanager
def conn():
    if not DATABASE_URL:
        raise RuntimeError("DATABASE_URL is not configured")
    c=psycopg.connect(DATABASE_URL,row_factory=dict_row)
    c.execute("SET search_path TO cts_app")
    try:
        yield c
        c.commit()
    except Exception:
        c.rollback()
        raise
    finally:
        c.close()
def pwdhash(p,salt=None):
    salt=salt or secrets.token_hex(16)
    return salt+":"+hashlib.pbkdf2_hmac("sha256",p.encode(),bytes.fromhex(salt),260000).hex()
def checkpwd(p,h):
    try:salt,_=h.split(":");return hmac.compare_digest(pwdhash(p,salt),h)
    except:return False
def init():
    with conn() as c:
        email=os.environ.get("CTS_ADMIN_EMAIL","").strip().lower()
        password=os.environ.get("CTS_ADMIN_PASSWORD","")
        if email and password and len(password)>=12 and not c.execute("SELECT 1 FROM users WHERE email=%s",(email,)).fetchone():
            c.execute("INSERT INTO users(email,name,role,password_hash,approved,created) VALUES(%s,%s,%s,%s,1,%s)",(email,"RMX Administrator","admin",pwdhash(password),int(time.time())))
init()
def seed_verified_jobs():
    seed_path=BASE/"data"/"verified_jobs_seed_2026-11-28.json"
    if not seed_path.exists(): return
    items=json.loads(seed_path.read_text(encoding="utf-8"))
    with conn() as c:
        for d in items:
            c.execute("""
                INSERT INTO job_posts(company,title,role,city,state_region,experience,vacancies,
                                      description,source_name,source_url,status,verified,expires_at,created)
                VALUES(%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,'open',TRUE,0,%s)
                ON CONFLICT(source_url) DO NOTHING
            """,(d["company"],d["title"],d["role"],d.get("city",""),d.get("state_region",""),
                 d.get("experience",""),d.get("vacancies",1),d.get("description",""),
                 d["source_name"],d["source_url"],int(time.time())))
seed_verified_jobs()

class Register(BaseModel):
    name:str=Field(min_length=2,max_length=100)
    email:str=Field(min_length=5,max_length=180)
    phone:str=Field(min_length=10,max_length=20)
    password:str=Field(min_length=10,max_length=200)
    role:str
    country:str=Field(default="India",min_length=2,max_length=90)
    state_region:str=Field(default="",max_length=100)
    city:str=Field(min_length=2,max_length=90)
    district:str=Field(default="",max_length=90)
    postal_code:str=Field(default="",max_length=20)
    pin:str=Field(default="",max_length=20)
    whatsapp:str=Field(default="",max_length=30)
    website:str=Field(default="",max_length=250)
    company_type:str=Field(default="",max_length=100)
    products_services:str=Field(default="",max_length=1000)
    target_markets:str=Field(default="",max_length=500)
    public_contact:bool=False
    category:str=Field(default="",max_length=80)
    service_areas:str=Field(default="",max_length=500)
class QuickRegister(BaseModel):
    name:str=Field(min_length=2,max_length=100)
    phone:str=Field(min_length=7,max_length=20)
    role:str
    city:str=Field(min_length=2,max_length=90)
    category:str=Field(default="",max_length=80)

class JobPostIn(BaseModel):
    company:str=Field(min_length=2,max_length=180)
    title:str=Field(min_length=2,max_length=180)
    role:str=Field(min_length=2,max_length=120)
    city:str=Field(default="",max_length=90)
    state_region:str=Field(default="",max_length=100)
    experience:str=Field(default="",max_length=100)
    vacancies:int=Field(default=1,ge=1,le=10000)
    description:str=Field(default="",max_length=3000)
    source_name:str=Field(min_length=2,max_length=120)
    source_url:str=Field(min_length=8,max_length=600)
    expires_at:int=Field(default=0,ge=0)

class JobApplyIn(BaseModel):
    phone:str=Field(min_length=7,max_length=20)
    consent:bool=False

class Login(BaseModel):
    email:str;password:str
class Requirement(BaseModel):
    category:str;product:str=Field(min_length=3,max_length=160);quantity:str=Field(min_length=1,max_length=80);city:str=Field(min_length=2,max_length=90);district:str=Field(min_length=2,max_length=90);pin:str=Field(default="",max_length=6);details:str=Field(default="",max_length=1200);target_supplier_id:int|None=None
class GuestRequirement(Requirement):
    name:str=Field(min_length=2,max_length=100)
    phone:str=Field(min_length=7,max_length=20)
class Quote(BaseModel):
    requirement_id:int;amount:float=Field(gt=0,le=10000000000);notes:str=Field(default="",max_length=600)
class Review(BaseModel):
    requirement_id:int
    rating:int=Field(ge=1,le=5)
    comment:str=Field(min_length=2,max_length=800)
class Ad(BaseModel):
    image_base64:str=Field(default="",max_length=2800000)
    image_type:str=Field(default="",max_length=30)
    headline:str=Field(min_length=4,max_length=150);category:str;target_city:str=Field(min_length=2,max_length=90);target_district:str=Field(default="",max_length=90)
class PaymentVerify(BaseModel):
    razorpay_order_id:str
    razorpay_payment_id:str
    razorpay_signature:str
class PaymentOrderIn(BaseModel):
    plan_id:str=Field(default="starter",max_length=30)
class CandidatePaymentVerify(BaseModel):
    candidate_id:int
    phone:str
    registration_token:str
    razorpay_order_id:str
    razorpay_payment_id:str
    razorpay_signature:str
class PublicListingIn(BaseModel):
    name:str=Field(min_length=2,max_length=180)
    phone:str=Field(default="",max_length=30)
    category:str=Field(min_length=2,max_length=80)
    country:str=Field(default="India",min_length=2,max_length=90)
    state_region:str=Field(default="",max_length=100)
    city:str=Field(min_length=2,max_length=90)
    district:str=Field(default="",max_length=90)
    website:str=Field(default="",max_length=300)
    products_services:str=Field(default="",max_length=1000)
    source_name:str=Field(min_length=2,max_length=120)
    source_url:str=Field(min_length=8,max_length=600)
def me(request):
    uid=request.session.get("uid")
    if not uid:raise HTTPException(401,"Please log in")
    with conn() as c:
        u=c.execute("SELECT password_hash,id,email,phone,name,role,country,state_region,city,district,postal_code,pin,whatsapp,website,company_type,products_services,target_markets,public_contact,category,service_areas,approved,membership_until FROM users WHERE id=%s",(uid,)).fetchone()
    if not u:raise HTTPException(401,"Session expired")
    digest=u.pop("password_hash")
    if u["role"]=="admin" and request.session.get("revision")!=admin_revision(digest):raise HTTPException(401,"Please log in")
    return dict(u)
def role(request,r):
    u=me(request)
    if u["role"]!=r:raise HTTPException(403,"This action requires "+r+" access")
    return u
def publicuser(u):
    fields=["id","name","role","country","state_region","city","district","postal_code","category","service_areas","website","company_type","products_services","target_markets","approved","review_rating","review_count"]
    out={k:u[k] for k in fields}
    if u.get("public_contact"):
        out["phone"]=u.get("phone","")
        out["whatsapp"]=u.get("whatsapp","")
    return out
def matches(req,supplier):
    if req["category"]!=supplier["category"]:return False
    areas=[supplier["city"],supplier["district"],supplier["pin"]]+[a.strip() for a in supplier["service_areas"].split(",")]
    locs=[req["city"],req["district"],req["pin"]]
    return any(a.strip() and b.strip() and a.casefold().strip()==b.casefold().strip() for a in areas for b in locs)
def supplier_access(u):
    return bool(u["approved"] or u["membership_until"]>int(time.time()))
def requirement_out(row):
    out=dict(row)
    out["enquiry_no"]=f"RMX-REQ-{out['id']:06d}"
    out["source_label"]="Through RMX Jobs & Careers"
    return out
@app.get("/health")
def health():return {"ok":True}

@app.get("/")
def index():return FileResponse(BASE/"static"/"rmx-home.html",headers={"Cache-Control":"no-cache, no-store, must-revalidate"})
@app.get("/manifest.webmanifest")
def manifest():return FileResponse(BASE/"static"/"manifest.webmanifest",media_type="application/manifest+json")
@app.get("/sw.js")
def sw():return FileResponse(BASE/"static"/"sw.js",media_type="text/javascript",headers={"Cache-Control":"no-cache, no-store, must-revalidate"})
@app.get("/icon.svg")
def icon():return FileResponse(BASE/"static"/"icon.svg",media_type="image/svg+xml")
@app.get("/rmx-jobs")
def rmx_jobs_home():return FileResponse(BASE/"static"/"rmx-jobs.html",headers={"Cache-Control":"no-cache, no-store, must-revalidate"})
@app.get("/rmx-jobs-manifest.webmanifest")
def rmx_jobs_manifest():return FileResponse(BASE/"static"/"rmx-jobs-manifest.webmanifest",media_type="application/manifest+json")
@app.get("/rmx-jobs-icon.svg")
def rmx_jobs_icon():return FileResponse(BASE/"static"/"rmx-jobs-icon.svg",media_type="image/svg+xml")

@app.get("/api/categories")
def categories():return CATS
@app.post("/api/quick-register")
def quick_register(d:QuickRegister):
    if d.role not in ("buyer","supplier","job_seeker","employer"):
        raise HTTPException(400,"Choose supplier, buyer, looking for job, or hiring")
    if d.role=="supplier" and d.category not in CATS:
        raise HTTPException(400,"Choose a supplier category")
    if d.role in ("job_seeker","employer") and d.category not in JOB_ROLES:
        raise HTTPException(400,"Choose a job role")
    phone="".join(ch for ch in d.phone if ch.isdigit())
    if len(phone)<7 or len(phone)>15:
        raise HTTPException(400,"Enter a valid WhatsApp/mobile number")
    email=f"member-{phone}@phone.cts.invalid"
    now=int(time.time())
    with conn() as c:
        existing=c.execute("SELECT id FROM users WHERE phone=%s OR email=%s",(phone,email)).fetchone()
        if existing:
            return {"ok":True,"message":"You are already registered. RMX will contact you shortly.","id":existing["id"]}
        trial_until=now+SUPPLIER_TRIAL_SECONDS if d.role=="supplier" else 0
        stored_category=d.category if d.role in ("supplier","job_seeker","employer") else ""
        approved=1 if d.role in ("buyer","job_seeker","employer") else 0
        cur=c.execute("INSERT INTO users(email,phone,name,role,password_hash,country,state_region,city,district,postal_code,pin,whatsapp,website,company_type,products_services,target_markets,public_contact,category,service_areas,approved,membership_until,created) VALUES(%s,%s,%s,%s,%s,'India','',%s,'','','',%s,'','','','',FALSE,%s,'',%s,%s,%s) RETURNING id",(email,phone,d.name.strip(),d.role,pwdhash(secrets.token_urlsafe(24)),d.city.strip(),phone,stored_category,approved,trial_until,now))
        member_id=cur.fetchone()["id"]
    messages={
        "supplier":"Free registration successful. Suppliers receive 30 days free access to matched RMX enquiries.",
        "buyer":"Buyer registration successful. RMX will contact you shortly.",
        "job_seeker":"Job-seeker registration successful. RMX will contact you when suitable opportunities are available.",
        "employer":"Hiring requirement registered. RMX will contact you to collect the vacancy details."
    }
    return {"ok":True,"id":member_id,"message":messages[d.role]}

@app.post("/api/job-seeker-register")
async def job_seeker_register(
    name:str=Form(...),
    phone:str=Form(...),
    city:str=Form(...),
    category:str=Form(...),
    resume:UploadFile=File(...)
):
    name=name.strip();city=city.strip();category=category.strip()
    if len(name)<2 or len(name)>100: raise HTTPException(400,"Enter your full name")
    if len(city)<2 or len(city)>90: raise HTTPException(400,"Enter your city")
    if category not in JOB_ROLES: raise HTTPException(400,"Choose a job role")
    clean_phone="".join(ch for ch in phone if ch.isdigit())
    if len(clean_phone)<7 or len(clean_phone)>15: raise HTTPException(400,"Enter a valid WhatsApp/mobile number")
    filename=(resume.filename or "").strip()
    ext=Path(filename).suffix.lower()
    allowed_exts={".pdf",".doc",".docx"}
    allowed_types={"application/pdf","application/msword","application/vnd.openxmlformats-officedocument.wordprocessingml.document","application/octet-stream","binary/octet-stream"}
    # Android file pickers often label valid documents as application/octet-stream.
    # Validate the safe document extension and reject only an explicitly incompatible MIME type.
    if ext not in allowed_exts or (resume.content_type and resume.content_type not in allowed_types):
        raise HTTPException(400,"Upload résumé as PDF, DOC or DOCX")
    data=await resume.read(5242881)
    if not data: raise HTTPException(400,"The résumé file is empty")
    if len(data)>5242880: raise HTTPException(400,"Résumé must be 5 MB or smaller")
    email=f"member-{clean_phone}@phone.cts.invalid"
    now=int(time.time())
    with conn() as c:
        existing=c.execute("SELECT id,role FROM users WHERE phone=%s OR email=%s ORDER BY id LIMIT 1",(clean_phone,email)).fetchone()
        if existing and existing["role"]!="job_seeker":
            raise HTTPException(409,"This mobile number is already registered in another category. Please contact RMX to update it.")
        if existing:
            member_id=existing["id"]
            c.execute("UPDATE users SET name=%s,city=%s,category=%s,approved=1 WHERE id=%s",(name,city,category,member_id))
        else:
            member_id=c.execute("INSERT INTO users(email,phone,name,role,password_hash,country,state_region,city,district,postal_code,pin,whatsapp,website,company_type,products_services,target_markets,public_contact,category,service_areas,approved,membership_until,created) VALUES(%s,%s,%s,'job_seeker',%s,'India','',%s,'','','',%s,'','','','',FALSE,%s,'',1,0,%s) RETURNING id",(email,clean_phone,name,pwdhash(secrets.token_urlsafe(24)),city,clean_phone,category,now)).fetchone()["id"]
        c.execute("INSERT INTO job_resumes(user_id,filename,content_type,file_data,file_size,created) VALUES(%s,%s,%s,%s,%s,%s) ON CONFLICT(user_id) DO UPDATE SET filename=EXCLUDED.filename,content_type=EXCLUDED.content_type,file_data=EXCLUDED.file_data,file_size=EXCLUDED.file_size,created=EXCLUDED.created",(member_id,filename,resume.content_type,data,len(data),now))
    return {"ok":True,"id":member_id,"payment_required":False,"message":"Registration successful. Your résumé has been received. RMX will contact you regarding suitable opportunities."}

@app.post("/api/job-seeker-payment/verify")
def job_seeker_payment_verify(d:CandidatePaymentVerify):
    clean_phone="".join(ch for ch in d.phone if ch.isdigit())
    expected_token=hmac.new(SECRET.encode(),f"{d.candidate_id}|{clean_phone}|{d.razorpay_order_id}".encode(),hashlib.sha256).hexdigest()
    if not hmac.compare_digest(expected_token,d.registration_token):
        raise HTTPException(400,"Registration verification failed")
    if not RAZORPAY_KEY_SECRET:
        raise HTTPException(503,"Payment gateway is temporarily unavailable")
    expected_signature=hmac.new(RAZORPAY_KEY_SECRET.encode(),f"{d.razorpay_order_id}|{d.razorpay_payment_id}".encode(),hashlib.sha256).hexdigest()
    if not hmac.compare_digest(expected_signature,d.razorpay_signature):
        raise HTTPException(400,"Payment verification failed")
    now=int(time.time())
    with conn() as c:
        candidate=c.execute("SELECT id FROM users WHERE id=%s AND phone=%s AND role='job_seeker'",(d.candidate_id,clean_phone)).fetchone()
        if not candidate: raise HTTPException(404,"Candidate registration not found")
        payment=c.execute("SELECT id,status,amount_paise FROM payments WHERE provider_order_id=%s AND user_id=%s",(d.razorpay_order_id,d.candidate_id)).fetchone()
        if not payment or payment["amount_paise"]!=CANDIDATE_REGISTRATION_AMOUNT_PAISE:
            raise HTTPException(404,"Registration payment order not found")
        if payment["status"]!="paid":
            c.execute("UPDATE payments SET provider_payment_id=%s,status='paid',paid_at=%s WHERE id=%s",(d.razorpay_payment_id,now,payment["id"]))
        c.execute("UPDATE users SET approved=1 WHERE id=%s AND role='job_seeker'",(d.candidate_id,))
    return {"ok":True,"receipt":d.razorpay_payment_id,"message":"₹500 payment verified. Your RMX registration and résumé are now active."}

@app.get("/api/admin/resumes/{user_id}")
def admin_resume(user_id:int,request:Request):
    role(request,"admin")
    with conn() as c:
        item=c.execute("SELECT filename,content_type,file_data FROM job_resumes WHERE user_id=%s",(user_id,)).fetchone()
    if not item: raise HTTPException(404,"Résumé not found")
    safe_name="".join(ch for ch in item["filename"] if ch.isalnum() or ch in "._- ")[:120] or "resume"
    return Response(bytes(item["file_data"]),media_type=item["content_type"],headers={"Content-Disposition":f'attachment; filename="{safe_name}"',"X-Content-Type-Options":"nosniff","Cache-Control":"private, no-store"})

@app.post("/api/register")
def register(d:Register):
    if d.role not in ("buyer","supplier"):raise HTTPException(400,"Invalid role")
    if d.role=="supplier" and d.category not in CATS:raise HTTPException(400,"Select a supplier category")
    country=d.country.strip()
    postal=(d.postal_code or d.pin).strip()
    if not country:raise HTTPException(400,"Select or enter a country")
    if postal and (len(postal)<3 or len(postal)>20):raise HTTPException(400,"Enter a valid postal / ZIP code")
    phone="".join(ch for ch in d.phone if ch.isdigit())
    whatsapp="".join(ch for ch in d.whatsapp if ch.isdigit())
    if len(phone)<7 or len(phone)>15:raise HTTPException(400,"Enter a valid international phone number with country code")
    if whatsapp and (len(whatsapp)<7 or len(whatsapp)>15):raise HTTPException(400,"Enter a valid WhatsApp number with country code")
    website=d.website.strip()
    if website and not website.lower().startswith(("http://","https://")):website="https://"+website
    with conn() as c:
        try:
            now=int(time.time());trial_until=now+SUPPLIER_TRIAL_SECONDS if d.role=="supplier" else 0
            c.execute("INSERT INTO users(email,phone,name,role,password_hash,country,state_region,city,district,postal_code,pin,whatsapp,website,company_type,products_services,target_markets,public_contact,category,service_areas,approved,membership_until,created) VALUES(%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)",(d.email.strip().lower(),phone,d.name.strip(),d.role,pwdhash(d.password),country,d.state_region.strip(),d.city.strip(),d.district.strip(),postal,postal,whatsapp,website,d.company_type.strip(),d.products_services.strip(),d.target_markets.strip(),d.public_contact,d.category if d.role=="supplier" else "",d.service_areas.strip() if d.role=="supplier" else "",1 if d.role=="buyer" else 0,trial_until,now))
        except psycopg.IntegrityError:raise HTTPException(409,"Email or mobile number already registered")
    return {"ok":True,"message":"Supplier registered with 30 days free access to matched RMX enquiries. Please sign in." if d.role=="supplier" else "Buyer account created successfully. Please sign in to post your requirement."}
def admin_revision(digest):
    return hmac.new(SECRET.encode(),digest.encode(),hashlib.sha256).hexdigest()

class RecoveryEmail(BaseModel):
    email:str=Field(max_length=200)

@app.post("/api/elite/send-code")
def email_admin_code(d:RecoveryEmail):
    key=os.getenv("RMX_RESEND_KEY")
    sender=os.getenv("RMX_MAIL_FROM")
    if not key or not sender:
        raise HTTPException(503,"Automatic email is not connected. Use the code delivered by RMX support.")
    with conn() as c:
        user=c.execute("SELECT id,email FROM users WHERE role='admin' AND email=%s",(d.email.strip().lower(),)).fetchone()
        if not user:return {"ok":True}
        uid=user["id"]
        allowed=c.execute("""INSERT INTO elite_mail_limit VALUES(%s,now()) ON CONFLICT(admin_id)
            DO UPDATE SET last_sent=now() WHERE elite_mail_limit.last_sent<now()-interval '3 minutes' RETURNING admin_id""",(uid,)).fetchone()
        if not allowed:return {"ok":True}
        code=secrets.token_hex(16)
        c.execute("""INSERT INTO rmx_admin_recovery VALUES(%s,%s,now()+interval '15 minutes')
            ON CONFLICT(admin_id) DO UPDATE SET token_hash=excluded.token_hash,expires=excluded.expires""",(uid,hashlib.sha256(code.encode()).hexdigest()))
        try:
            r=requests.post("https://api.resend.com/emails",headers={"Authorization":"Bearer "+key},
                json={"from":sender,"to":[user["email"]],"subject":"RMX admin password recovery",
                "text":"Your single-use RMX code expires in 15 minutes. Keep it private. If you did not request this, ignore this email. Code: "+code},timeout=10,allow_redirects=False)
            if not 200<=r.status_code<300:raise ValueError()
        except (requests.RequestException,ValueError):
            raise HTTPException(503,"Delivery failed. Please try later.")
    return {"ok":True}

class AdminPassword(BaseModel):
    email:str=""
    current:str=Field(default="",max_length=512)
    code:str=Field(default="",max_length=64)
    new_password:str=Field(min_length=12,max_length=128)
    confirm:str

@app.post("/api/elite/password")
def save_admin_password(d:AdminPassword,request:Request):
    if d.new_password!=d.confirm or not d.new_password.strip():
        raise HTTPException(400,"New passwords must match and cannot be blank")
    email=d.email.strip().lower() if d.code else role(request,"admin")["email"]
    with conn() as c:
        row=c.execute("SELECT id,password_hash FROM users WHERE email=%s AND role='admin' FOR UPDATE",(email,)).fetchone()
        if d.code:
            token=hashlib.sha256(d.code.strip().lower().encode()).hexdigest()
            if not row or not c.execute("DELETE FROM rmx_admin_recovery WHERE admin_id=%s AND token_hash=%s AND expires>now() RETURNING admin_id",(row["id"],token)).fetchone():
                raise HTTPException(400,"Invalid or expired recovery code")
        elif not row or not checkpwd(d.current,row["password_hash"]):
            raise HTTPException(400,"Current password is incorrect")
        if checkpwd(d.new_password,row["password_hash"]):raise HTTPException(400,"Choose a different password")
        c.execute("UPDATE users SET password_hash=%s WHERE id=%s AND role='admin'",(pwdhash(d.new_password),row["id"]))
        c.execute("DELETE FROM rmx_admin_recovery WHERE admin_id=%s",(row["id"],))
    request.session.clear()
    return {"ok":True}

@app.post("/api/login")
def login(d:Login,request:Request):
    with conn() as c:u=c.execute("SELECT * FROM users WHERE email=%s",(d.email.strip().lower(),)).fetchone()
    if not u or not checkpwd(d.password,u["password_hash"]):raise HTTPException(401,"Invalid email or password")
    request.session.clear();request.session["uid"]=u["id"]
    if u["role"]=="admin":request.session["revision"]=admin_revision(u["password_hash"])
    return {"ok":True,"role":u["role"]}
@app.post("/api/logout")
def logout(request:Request):request.session.clear();return {"ok":True}
@app.get("/api/me")
def who(request:Request):return me(request)
@app.get("/api/suppliers")
def suppliers(category:str="",city:str="",country:str="",division:str=""):
    with conn() as c:rows=[dict(r) for r in c.execute("SELECT u.id,u.name,u.role,u.phone,u.country,u.state_region,u.city,u.district,u.postal_code,u.category,u.service_areas,u.whatsapp,u.website,u.company_type,u.products_services,u.target_markets,u.public_contact,u.approved,COALESCE(ROUND(AVG(rv.rating)::numeric,1),0) review_rating,COUNT(rv.id) review_count FROM users u LEFT JOIN reviews rv ON rv.supplier_id=u.id WHERE u.role='supplier' AND u.approved=1 GROUP BY u.id ORDER BY u.id DESC LIMIT 300")]
    allowed=MACHINERY_CATS if division=="machinery" else MATERIAL_CATS if division=="materials" else None
    return [publicuser(r) for r in rows if (not category or r["category"]==category) and (allowed is None or r["category"] in allowed) and (not country or r["country"].casefold()==country.casefold()) and (not city or city.casefold() in " ".join([r["city"],r["district"],r["state_region"],r["country"],r["service_areas"]]).casefold())]
@app.get("/api/public-listings")
def public_listings(category:str="",city:str="",country:str="",division:str=""):
    allowed=MACHINERY_CATS if division=="machinery" else MATERIAL_CATS if division=="materials" else None
    where=[];params=[]
    if category:
        where.append("category=%s");params.append(category)
    elif allowed:
        where.append("category=ANY(%s)");params.append(list(allowed))
    if country:
        where.append("country ILIKE %s");params.append(country)
    if city:
        where.append("CONCAT_WS(' ',city,district,state_region,country) ILIKE %s");params.append("%"+city+"%")
    clause=" WHERE "+" AND ".join(where) if where else ""
    with conn() as c:
        total=c.execute("SELECT COUNT(*) AS count FROM public_listings"+clause,params).fetchone()["count"]
        items=[dict(x) for x in c.execute("SELECT id,name,phone,category,country,state_region,city,district,website,products_services,source_name,source_url,status FROM public_listings"+clause+" ORDER BY id DESC LIMIT 300",params)]
    return {"total":total,"items":items}
@app.post("/api/requirements")
def post_requirement(d:Requirement,request:Request):
    u=role(request,"buyer")
    if d.category not in CATS:raise HTTPException(400,"Invalid category")
    with conn() as c:
        if d.target_supplier_id:
            supplier=c.execute("SELECT id,category FROM users WHERE id=%s AND role='supplier' AND approved=1",(d.target_supplier_id,)).fetchone()
            if not supplier:raise HTTPException(404,"Selected supplier is not available")
            if supplier["category"]!=d.category:raise HTTPException(400,"Requirement category must match the selected supplier")
        cur=c.execute("INSERT INTO requirements(buyer_id,category,product,quantity,city,district,pin,details,target_supplier_id,created) VALUES(%s,%s,%s,%s,%s,%s,%s,%s,%s,%s) RETURNING id",(u["id"],d.category,d.product,d.quantity,d.city,d.district,d.pin,d.details,d.target_supplier_id,int(time.time())))
        itemid=cur.fetchone()["id"]
        return {"ok":True,"id":itemid,"enquiry_no":f"RMX-REQ-{itemid:06d}","message":f"Requirement registered as RMX-REQ-{itemid:06d}."}
@app.post("/api/requirements/guest")
def post_guest_requirement(d:GuestRequirement):
    if d.category not in CATS:raise HTTPException(400,"Invalid category")
    phone="".join(ch for ch in d.phone if ch.isdigit())
    if len(phone)<7 or len(phone)>15:raise HTTPException(400,"Enter a valid phone or WhatsApp number with country code")
    now=int(time.time())
    guest_email=f"voice-{phone}@guest.cts.invalid"
    with conn() as c:
        u=c.execute("SELECT id FROM users WHERE phone=%s OR email=%s ORDER BY id LIMIT 1",(phone,guest_email)).fetchone()
        if u:
            buyer_id=u["id"]
        else:
            cur=c.execute("INSERT INTO users(email,phone,name,role,password_hash,country,state_region,city,district,postal_code,pin,whatsapp,website,company_type,products_services,target_markets,public_contact,category,service_areas,approved,created) VALUES(%s,%s,%s,'buyer',%s,'India','',%s,%s,%s,%s,%s,'','','','','','','',1,%s) RETURNING id",(guest_email,phone,d.name.strip(),pwdhash(secrets.token_urlsafe(24)),d.city.strip(),d.district.strip(),d.pin.strip(),d.pin.strip(),phone,now))
            buyer_id=cur.fetchone()["id"]
        if d.target_supplier_id:
            supplier=c.execute("SELECT id,category FROM users WHERE id=%s AND role='supplier' AND approved=1",(d.target_supplier_id,)).fetchone()
            if not supplier:raise HTTPException(404,"Selected supplier is not available")
            if supplier["category"]!=d.category:raise HTTPException(400,"Requirement category must match the selected supplier")
        cur=c.execute("INSERT INTO requirements(buyer_id,category,product,quantity,city,district,pin,details,target_supplier_id,created) VALUES(%s,%s,%s,%s,%s,%s,%s,%s,%s,%s) RETURNING id",(buyer_id,d.category,d.product,d.quantity,d.city,d.district,d.pin,"Voice/guest submission — "+d.details,d.target_supplier_id,now))
        itemid=cur.fetchone()["id"]
    return {"ok":True,"id":itemid,"enquiry_no":f"RMX-REQ-{itemid:06d}","message":f"Requirement registered as RMX-REQ-{itemid:06d} through RMX Jobs & Careers."}
@app.get("/api/requirements")
def requirements(request:Request):
    u=me(request)
    with conn() as c:
        rs=[dict(x) for x in c.execute("SELECT r.*,u.name buyer_name FROM requirements r JOIN users u ON u.id=r.buyer_id ORDER BY r.id DESC LIMIT 300")]
    if u["role"]=="buyer":return [requirement_out(r) for r in rs if r["buyer_id"]==u["id"]]
    if u["role"]=="supplier":
        if not supplier_access(u):return []
        return [requirement_out(r) for r in rs if (r.get("target_supplier_id")==u["id"] or (not r.get("target_supplier_id") and matches(r,u)))]
    return [requirement_out(r) for r in rs]
@app.post("/api/quotes")
def post_quote(d:Quote,request:Request):
    u=role(request,"supplier")
    if not supplier_access(u):raise HTTPException(403,"Your free trial has ended. Activate membership to respond to RMX enquiries.")
    with conn() as c:
        r=c.execute("SELECT * FROM requirements WHERE id=%s",(d.requirement_id,)).fetchone()
        if not r:raise HTTPException(404,"Requirement not found")
        if r.get("target_supplier_id") and r["target_supplier_id"]!=u["id"]:raise HTTPException(403,"This enquiry was sent directly to another supplier")
        if not r.get("target_supplier_id") and not matches(dict(r),u):raise HTTPException(403,"Requirement is outside your matching area/category")
        try:
            c.execute("INSERT INTO quotes(requirement_id,supplier_id,amount,notes,created) VALUES(%s,%s,%s,%s,%s)",(d.requirement_id,u["id"],d.amount,d.notes,int(time.time())))
            c.execute("UPDATE requirements SET status='quotation_received' WHERE id=%s AND status IN ('new_requirement','supplier_matched')",(d.requirement_id,))
        except psycopg.IntegrityError:raise HTTPException(409,"You have already quoted for this requirement")
    return {"ok":True,"message":f"Quotation submitted through RMX for RMX-REQ-{d.requirement_id:06d}."}
@app.get("/api/quotes/{reqid}")
def quotes(reqid:int,request:Request):
    u=me(request)
    with conn() as c:
        r=c.execute("SELECT buyer_id FROM requirements WHERE id=%s",(reqid,)).fetchone()
        if not r:raise HTTPException(404,"Requirement not found")
        if u["role"]=="buyer" and r["buyer_id"]!=u["id"]:raise HTTPException(403,"Not your requirement")
        if u["role"]=="supplier":
            q=c.execute("SELECT 1 FROM quotes WHERE requirement_id=%s AND supplier_id=%s",(reqid,u["id"])).fetchone()
            if not q:raise HTTPException(403,"Not your quotation")
        return [dict(x) for x in c.execute("SELECT q.id,q.supplier_id,q.amount,q.notes,q.created,q.accepted,u.name supplier_name FROM quotes q JOIN users u ON u.id=q.supplier_id WHERE q.requirement_id=%s ORDER BY q.accepted DESC,q.amount",(reqid,))]
@app.post("/api/quotes/{quoteid}/accept")
def accept_quote(quoteid:int,request:Request):
    u=role(request,"buyer")
    with conn() as c:
        q=c.execute("SELECT q.id,q.requirement_id,r.buyer_id FROM quotes q JOIN requirements r ON r.id=q.requirement_id WHERE q.id=%s",(quoteid,)).fetchone()
        if not q:raise HTTPException(404,"Quotation not found")
        if q["buyer_id"]!=u["id"]:raise HTTPException(403,"Not your requirement")
        c.execute("UPDATE quotes SET accepted=CASE WHEN id=%s THEN TRUE ELSE FALSE END WHERE requirement_id=%s",(quoteid,q["requirement_id"]))
        c.execute("UPDATE requirements SET status='order_confirmed' WHERE id=%s",(q["requirement_id"],))
    return {"ok":True,"enquiry_no":f"RMX-REQ-{q['requirement_id']:06d}","message":f"RMX order confirmed for RMX-REQ-{q['requirement_id']:06d}."}
@app.post("/api/reviews")
def create_review(d:Review,request:Request):
    u=role(request,"buyer")
    with conn() as c:
        order=c.execute("SELECT q.supplier_id FROM requirements r JOIN quotes q ON q.requirement_id=r.id AND q.accepted=TRUE WHERE r.id=%s AND r.buyer_id=%s AND r.status='order_confirmed'",(d.requirement_id,u["id"])).fetchone()
        if not order:raise HTTPException(403,"A review can be given only after confirming a supplier quotation")
        try:c.execute("INSERT INTO reviews(requirement_id,buyer_id,supplier_id,rating,comment,created) VALUES(%s,%s,%s,%s,%s,%s)",(d.requirement_id,u["id"],order["supplier_id"],d.rating,d.comment.strip(),int(time.time())))
        except psycopg.IntegrityError:raise HTTPException(409,"You have already reviewed this order")
    return {"ok":True,"message":"Thank you. Your supplier review is now visible."}
@app.get("/api/suppliers/{supplier_id}/reviews")
def supplier_reviews(supplier_id:int):
    with conn() as c:
        return [dict(x) for x in c.execute("SELECT rv.rating,rv.comment,rv.created,u.name buyer_name FROM reviews rv JOIN users u ON u.id=rv.buyer_id WHERE rv.supplier_id=%s ORDER BY rv.id DESC LIMIT 50",(supplier_id,))]
@app.post("/api/ads")
def create_ad(d:Ad,request:Request):
    u=me(request)
    if u["role"] not in ("supplier","admin"):raise HTTPException(403,"This action requires supplier or RMX admin access")
    if d.category not in CATS:raise HTTPException(400,"Invalid category")
    image=None
    if d.image_base64:
        try:image=base64.b64decode(d.image_base64,validate=True)
        except Exception:raise HTTPException(400,"Invalid picture")
        if len(image)>2*1024*1024:raise HTTPException(400,"Picture must be under 2 MB")
        if not ((d.image_type=="image/jpeg" and image[:3]==bytes([255,216,255])) or (d.image_type=="image/png" and image[:8]==bytes([137,80,78,71,13,10,26,10]))):raise HTTPException(400,"Use JPG or PNG")
    supplier_id=u["id"]
    if u["role"]=="admin":
        with conn() as c:
            supplier=c.execute("SELECT id FROM users WHERE role='supplier' AND (LOWER(name) LIKE %s OR LOWER(email)=%s) ORDER BY id LIMIT 1",("%construction therapy%","constructiontherapysolutions@gmail.com")).fetchone()
        if supplier:supplier_id=supplier["id"]
    with conn() as c:c.execute("INSERT INTO ads(supplier_id,headline,category,target_city,target_district,created,image_data,image_type) VALUES(%s,%s,%s,%s,%s,%s,%s,%s)",(supplier_id,d.headline,d.category,d.target_city,d.target_district,int(time.time()),image,d.image_type if image else None))
    return {"ok":True,"message":"Advertisement submitted for RMX approval"}
@app.get("/api/ads")
def ads(city:str=""):
    with conn() as c:rows=[dict(x) for x in c.execute("SELECT a.id,a.headline,a.category,a.target_city,a.target_district,u.name supplier_name FROM ads a JOIN users u ON u.id=a.supplier_id WHERE a.approved=1 ORDER BY a.id DESC LIMIT 100")]
    return [x for x in rows if not city or city.casefold() in (x["target_city"]+" "+x["target_district"]).casefold()]
@app.get("/api/membership")
def membership(request:Request):
    u=me(request)
    return {"plans":[{"id":k,**v} for k,v in MEMBERSHIP_PLANS.items()],"currency":"INR","membership_until":u["membership_until"],"configured":bool(RAZORPAY_KEY_ID and RAZORPAY_KEY_SECRET)}

@app.post("/api/payments/order")
def payment_order(d:PaymentOrderIn,request:Request):
    u=role(request,"supplier")
    plan=MEMBERSHIP_PLANS.get(d.plan_id)
    if not plan: raise HTTPException(400,"Choose a valid supplier plan")
    if not RAZORPAY_KEY_ID or not RAZORPAY_KEY_SECRET:
        raise HTTPException(503,"Payment gateway setup is being completed")
    receipt=f"cts-{d.plan_id}-{u['id']}-{int(time.time())}"
    try:
        response=requests.post("https://api.razorpay.com/v1/orders",auth=(RAZORPAY_KEY_ID,RAZORPAY_KEY_SECRET),json={"amount":plan["amount_paise"],"currency":"INR","receipt":receipt,"notes":{"plan_id":d.plan_id,"supplier_id":str(u["id"])}},timeout=15)
        response.raise_for_status()
        order=response.json()
    except Exception:
        raise HTTPException(502,"Unable to create payment order")
    with conn() as c:
        c.execute("INSERT INTO payments(user_id,provider_order_id,amount_paise,currency,status,created) VALUES(%s,%s,%s,%s,%s,%s)",(u["id"],order["id"],plan["amount_paise"],"INR","created",int(time.time())))
    return {"key":RAZORPAY_KEY_ID,"order_id":order["id"],"amount":plan["amount_paise"],"currency":"INR","name":"RMX Jobs & Careers","description":plan["name"]+" — "+plan["description"],"prefill":{"name":u["name"],"email":u["email"],"contact":u["phone"]}}

@app.post("/api/payments/verify")
def payment_verify(d:PaymentVerify,request:Request):
    u=role(request,"supplier")
    if not RAZORPAY_KEY_SECRET:
        raise HTTPException(503,"Payment gateway setup is being completed")
    expected=hmac.new(RAZORPAY_KEY_SECRET.encode(),f"{d.razorpay_order_id}|{d.razorpay_payment_id}".encode(),hashlib.sha256).hexdigest()
    if not hmac.compare_digest(expected,d.razorpay_signature):
        raise HTTPException(400,"Payment verification failed")
    now=int(time.time())
    with conn() as c:
        payment=c.execute("SELECT id,status,amount_paise FROM payments WHERE provider_order_id=%s AND user_id=%s",(d.razorpay_order_id,u["id"])).fetchone()
        if not payment: raise HTTPException(404,"Payment order not found")
        if payment["status"]!="paid":
            plan=next((p for p in MEMBERSHIP_PLANS.values() if p["amount_paise"]==payment["amount_paise"]),None)
            if not plan: raise HTTPException(400,"Payment amount does not match an active plan")
            c.execute("UPDATE payments SET provider_payment_id=%s,status='paid',paid_at=%s WHERE id=%s",(d.razorpay_payment_id,now,payment["id"]))
            c.execute("UPDATE users SET membership_until=GREATEST(membership_until,%s)+%s WHERE id=%s",(now,plan["days"]*86400,u["id"]))
    return {"ok":True,"message":"Payment verified. Your supplier plan is active."}

@app.get("/api/admin")
def admin(request:Request):
    role(request,"admin")
    with conn() as c:
        return {
            "users":[dict(x) for x in c.execute("""
                SELECT id,name,email,phone,whatsapp,role,country,state_region,city,
                       district,postal_code,company_type,products_services,
                       target_markets,category,service_areas,approved,
                       membership_until,created,
                       EXISTS(SELECT 1 FROM job_resumes jr WHERE jr.user_id=users.id) AS has_resume
                FROM users
                ORDER BY id DESC
                LIMIT 1000
            """)],
            "ads":[dict(x) for x in c.execute("SELECT a.id,a.headline,a.target_city,a.approved,u.name supplier_name FROM ads a JOIN users u ON u.id=a.supplier_id ORDER BY a.id DESC LIMIT 300")],
            "counts":{k:c.execute("SELECT COUNT(*) AS count FROM "+table).fetchone()["count"] for k,table in [("users","users"),("public listings","public_listings"),("requirements","requirements"),("quotes","quotes"),("ads","ads")]}
        }
@app.post("/api/admin/public-listings")
def create_public_listing(d:PublicListingIn,request:Request):
    role(request,"admin")
    if d.category not in CATS:raise HTTPException(400,"Select a valid category")
    source=d.source_url.strip()
    if not source.lower().startswith(("http://","https://")):raise HTTPException(400,"Enter the public source URL")
    website=d.website.strip()
    if website and not website.lower().startswith(("http://","https://")):website="https://"+website
    phone="".join(ch for ch in d.phone if ch.isdigit() or ch=='+')
    with conn() as c:
        duplicate=c.execute("SELECT id FROM public_listings WHERE LOWER(name)=LOWER(%s) AND LOWER(city)=LOWER(%s) AND phone=%s",(d.name.strip(),d.city.strip(),phone)).fetchone()
        if duplicate:raise HTTPException(409,"This public business listing already exists")
        item=c.execute("INSERT INTO public_listings(name,phone,category,country,state_region,city,district,website,products_services,source_name,source_url,status,created) VALUES(%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,'unclaimed',%s) RETURNING id",(d.name.strip(),phone,d.category,d.country.strip(),d.state_region.strip(),d.city.strip(),d.district.strip(),website,d.products_services.strip(),d.source_name.strip(),source,int(time.time()))).fetchone()
    return {"ok":True,"id":item["id"],"message":"Public business listing added as unclaimed"}
@app.post("/api/admin/approve/{kind}/{itemid}")
def approve(kind:str,itemid:int,request:Request):
    role(request,"admin")
    table={"supplier":"users","ad":"ads"}.get(kind)
    if not table:raise HTTPException(400,"Invalid approval type")
    with conn() as c:
        if kind=="supplier":c.execute("UPDATE users SET approved=1 WHERE id=%s AND role='supplier'",(itemid,))
        else:c.execute("UPDATE ads SET approved=1 WHERE id=%s",(itemid,))
    return {"ok":True}

@app.get("/api/ads/{adid}/picture")
def ad_picture(adid:int,request:Request):
    with conn() as c:a=c.execute("SELECT supplier_id,approved,image_data,image_type FROM ads WHERE id=%s",(adid,)).fetchone()
    if not a or not a["image_data"]:raise HTTPException(404,"Picture not found")
    if not a["approved"]:
        u=me(request)
        if u["role"]!="admin" and u["id"]!=a["supplier_id"]:raise HTTPException(403,"Awaiting approval")
    return Response(bytes(a["image_data"]),media_type=a["image_type"],headers={"Cache-Control":"private, no-store","X-Content-Type-Options":"nosniff"})



@app.get("/join",response_class=HTMLResponse)
def quick_join_page():
    options="".join(f'<option value="{x}">{x}</option>' for x in CATS)
    job_options="".join(f'<option value="{x}">{x}</option>' for x in JOB_ROLES)
    return HTMLResponse(f"""<!doctype html><html lang="en"><head><meta name="viewport" content="width=device-width,initial-scale=1"><title>Free RMX Registration</title><style>
body{{margin:0;background:#071827;color:#fff;font-family:Arial,sans-serif}}main{{max-width:520px;margin:auto;padding:24px}}.card{{background:#fff;color:#13202b;border-radius:22px;padding:22px;box-shadow:0 18px 55px #0008}}h1{{margin:0 0 8px;color:#ef6c00}}p{{line-height:1.45}}label{{display:block;font-weight:700;margin-top:14px}}input,select,button{{box-sizing:border-box;width:100%;padding:14px;margin-top:6px;border:1px solid #b8c2cc;border-radius:12px;font-size:16px}}button{{background:#ef6c00;color:white;border:0;font-weight:800;margin-top:20px}}.small{{font-size:13px;color:#56616b}}#msg{{font-weight:800;margin-top:16px}}.brand{{text-align:center;margin-bottom:18px}}.free{{display:inline-block;background:#daf5e4;color:#17653a;padding:7px 12px;border-radius:999px;font-weight:800}}</style></head><body><main><div class="brand"><h2>RMX Jobs & Careers</h2><span class="free" id="feeBadge">REGISTRATION</span></div><div class="card"><h1>Join in 60 seconds</h1><p>You can speak in your preferred language.<br>Buyers, suppliers, job seekers and employers across the construction industry.</p><form id="f"><label>Name / Company</label><input name="name" required minlength="2"><label>WhatsApp / Mobile</label><input name="phone" required inputmode="tel"><label>I am a</label><select name="role" id="role"><option value="supplier">Supplier / Service Provider</option><option value="buyer">Buyer / Contractor</option><option value="job_seeker">Looking for Job</option><option value="employer">Post a Job / Hiring</option></select><label>City</label><input name="city" required><div id="catwrap"><label id="catlabel">Category</label><select name="category" id="category"><option value="">Select category</option>{options}</select></div><div id="resumewrap" style="display:none"><label>Upload Résumé (PDF, DOC or DOCX — max 5 MB)</label><input type="file" name="resume" id="resume" accept=".pdf,.doc,.docx,application/pdf,application/msword,application/vnd.openxmlformats-officedocument.wordprocessingml.document"><div id="jobnotice" style="margin-top:14px;padding:12px;background:#fff4e6;border-radius:10px;font-size:14px;line-height:1.45"><strong>How RMX placement support works</strong><br>Registration is free. RMX may share your résumé with suitable employers and will contact you only after a genuine employer response or opportunity. Any optional paid service will be explained separately. Payment never guarantees a job.<label style="display:flex;gap:9px;align-items:flex-start;font-weight:400"><input type="checkbox" id="jobconsent" style="width:auto;margin-top:3px"> I consent to RMX storing and sharing my résumé with suitable employers for placement assistance.</label></div></div><button id="submitBtn">CONTINUE</button></form><div id="msg"></div><p class="small" id="feeNote">Job seeker registration is free. Help: +91 78994 25277</p></div></main><script>
const f=document.getElementById('f'),role=document.getElementById('role'),feeBadge=document.getElementById('feeBadge'),submitBtn=document.getElementById('submitBtn'),cw=document.getElementById('catwrap'),cat=document.getElementById('category'),catlabel=document.getElementById('catlabel'),rw=document.getElementById('resumewrap'),resume=document.getElementById('resume'),consent=document.getElementById('jobconsent'),msg=document.getElementById('msg');
const supplierOptions=`<option value="">Select category</option>{options}`;
const jobOptions=`<option value="">Select job role</option>{job_options}`;
function updateRoleFields(){{
  const isJobSeeker=role.value==='job_seeker';rw.style.display=isJobSeeker?'block':'none';resume.required=isJobSeeker;consent.required=isJobSeeker;feeBadge.textContent=isJobSeeker?'FREE REGISTRATION':'FREE BUSINESS REGISTRATION';submitBtn.textContent=isJobSeeker?'REGISTER HERE':'REGISTER';
  if(role.value==='buyer'){{cw.style.display='none';cat.innerHTML='<option value=""></option>';return;}}
  cw.style.display='block';
  if(role.value==='supplier'){{catlabel.textContent='Business Category';cat.innerHTML=supplierOptions;}}
  else if(role.value==='job_seeker'){{catlabel.textContent='Job Role / Profession';cat.innerHTML=jobOptions;}}
  else{{catlabel.textContent='Position You Are Hiring For';cat.innerHTML=jobOptions;}}
}}
const requestedRole=new URLSearchParams(location.search).get('role');if(requestedRole&&[...role.options].some(o=>o.value===requestedRole))role.value=requestedRole;role.onchange=updateRoleFields;updateRoleFields(); f.onsubmit=async e=>{{e.preventDefault();msg.textContent='Registering...';try{{let r;if(role.value==='job_seeker'){{const fd=new FormData(f);fd.delete('role');r=await fetch('/api/job-seeker-register',{{method:'POST',body:fd}});}}else{{const d=Object.fromEntries(new FormData(f));delete d.resume;r=await fetch('/api/quick-register',{{method:'POST',headers:{{'Content-Type':'application/json'}},body:JSON.stringify(d)}});}}const t=await r.text();let j;try{{j=JSON.parse(t)}}catch{{throw Error('Registration service is temporarily unavailable. Please call RMX: +91 78994 25277')}}if(!r.ok)throw Error(j.detail||'Please try again');msg.style.color='#147a3d';msg.textContent='✓ '+j.message;f.reset();updateRoleFields();}}catch(x){{msg.style.color='#b3261e';msg.textContent=x.message;}}}};
</script></body></html>""")


@app.get("/api/jobs")
def public_jobs(role:str="",city:str="",state_region:str=""):
    now=int(time.time())
    with conn() as c:
        rows=[dict(x) for x in c.execute("""
            SELECT id,company,title,role,city,state_region,experience,vacancies,
                   description,source_name,source_url,expires_at,created
            FROM job_posts
            WHERE status='open' AND verified=TRUE AND (expires_at=0 OR expires_at>%s)
            ORDER BY id DESC LIMIT 300
        """,(now,))]
    def ok(x):
        return (not role or role.casefold() in (x["role"]+" "+x["title"]).casefold()) and \
               (not city or city.casefold() in x["city"].casefold()) and \
               (not state_region or state_region.casefold() in x["state_region"].casefold())
    return [x for x in rows if ok(x)]

@app.post("/api/jobs/{job_id}/apply")
def apply_for_job(job_id:int,d:JobApplyIn):
    if not d.consent:
        raise HTTPException(400,"Consent is required to share your profile and résumé with this employer")
    phone="".join(ch for ch in d.phone if ch.isdigit())
    if len(phone)<7 or len(phone)>15:
        raise HTTPException(400,"Enter the mobile number used for RMX registration")
    now=int(time.time())
    with conn() as c:
        job=c.execute("SELECT id FROM job_posts WHERE id=%s AND status='open' AND verified=TRUE AND (expires_at=0 OR expires_at>%s)",(job_id,now)).fetchone()
        if not job: raise HTTPException(404,"This vacancy is no longer available")
        candidate=c.execute("SELECT id FROM users WHERE phone=%s AND role='job_seeker' ORDER BY id LIMIT 1",(phone,)).fetchone()
        if not candidate:
            raise HTTPException(404,"Register as Looking for Job and upload your résumé before applying")
        has_resume=c.execute("SELECT 1 FROM job_resumes WHERE user_id=%s",(candidate["id"],)).fetchone()
        if not has_resume:
            raise HTTPException(400,"Please upload your résumé before applying")
        try:
            c.execute("INSERT INTO job_applications(job_id,candidate_id,status,consent_at,created) VALUES(%s,%s,'applied',%s,%s)",(job_id,candidate["id"],now,now))
        except psycopg.IntegrityError:
            raise HTTPException(409,"You have already applied for this vacancy")
    return {"ok":True,"message":"Application submitted. RMX will update you if the employer shortlists your profile."}

@app.post("/api/admin/jobs")
def admin_create_job(d:JobPostIn,request:Request):
    role(request,"admin")
    source=d.source_url.strip()
    if not source.lower().startswith(("https://","http://")):
        raise HTTPException(400,"Enter the official public vacancy source URL")
    if "linkedin.com/in/" in source.lower():
        raise HTTPException(400,"Personal LinkedIn profiles cannot be used as vacancy sources")
    with conn() as c:
        try:
            item=c.execute("""
                INSERT INTO job_posts(company,title,role,city,state_region,experience,vacancies,
                                      description,source_name,source_url,status,verified,expires_at,created)
                VALUES(%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,'open',TRUE,%s,%s) RETURNING id
            """,(d.company.strip(),d.title.strip(),d.role.strip(),d.city.strip(),d.state_region.strip(),
                 d.experience.strip(),d.vacancies,d.description.strip(),d.source_name.strip(),source,
                 d.expires_at,int(time.time()))).fetchone()
        except psycopg.IntegrityError:
            raise HTTPException(409,"This vacancy source is already listed")
    return {"ok":True,"id":item["id"],"message":"Verified vacancy published"}

@app.get("/api/admin/jobs")
def admin_jobs(request:Request):
    role(request,"admin")
    with conn() as c:
        return [dict(x) for x in c.execute("""
            SELECT j.*,COUNT(a.id) applicant_count
            FROM job_posts j LEFT JOIN job_applications a ON a.job_id=j.id
            GROUP BY j.id ORDER BY j.id DESC LIMIT 500
        """)]

@app.get("/api/admin/job-applications")
def admin_job_applications(request:Request):
    role(request,"admin")
    with conn() as c:
        return [dict(x) for x in c.execute("""
            SELECT a.id,a.status,a.created,j.company,j.title,
                   u.id candidate_id,u.name,u.phone,u.city,u.category,
                   EXISTS(SELECT 1 FROM job_resumes r WHERE r.user_id=u.id) has_resume
            FROM job_applications a
            JOIN job_posts j ON j.id=a.job_id
            JOIN users u ON u.id=a.candidate_id
            ORDER BY a.id DESC LIMIT 1000
        """)]

@app.patch("/api/admin/job-applications/{application_id}/{new_status}")
def admin_update_application(application_id:int,new_status:str,request:Request):
    role(request,"admin")
    allowed={"applied","viewed","shortlisted","interview","selected","rejected"}
    if new_status not in allowed: raise HTTPException(400,"Invalid application status")
    with conn() as c:
        item=c.execute("UPDATE job_applications SET status=%s WHERE id=%s RETURNING id",(new_status,application_id)).fetchone()
    if not item: raise HTTPException(404,"Application not found")
    return {"ok":True,"status":new_status}

@app.get("/jobs",response_class=HTMLResponse)
def jobs_page():
    return HTMLResponse("""<!doctype html><html lang="en"><head><meta name="viewport" content="width=device-width,initial-scale=1">
<title>RMX Jobs & Careers — Confidential Registration</title><style>
body{margin:0;background:linear-gradient(135deg,#071827,#0b796b);font-family:Arial,sans-serif;color:#142536;min-height:100vh;display:grid;place-items:center;padding:20px;box-sizing:border-box}.card{max-width:650px;background:#fff;border-radius:24px;padding:32px;box-shadow:0 20px 60px #0006;text-align:center}h1{color:#071827}p{font-size:18px;line-height:1.55}.note{background:#effaf7;border-radius:14px;padding:15px}.btn{display:inline-block;background:#0b796b;color:#fff;text-decoration:none;font-weight:800;padding:15px 25px;border-radius:12px;margin-top:12px}
</style></head><body><div class="card"><h1>RMX Jobs & Careers</h1><h2>Confidential Candidate Registration</h2><p>Employer and recruitment details are not displayed publicly. Register and upload your résumé. RMX will review your profile and contact you only when a suitable verified opportunity is available or an employer shortlists your résumé.</p><div class="note"><strong>Registration does not guarantee employment.</strong><br>Your contact details and résumé will be shared only for suitable recruitment opportunities with your consent.</div><a class="btn" href="/join?role=job_seeker">REGISTER & UPLOAD RÉSUMÉ</a></div></body></html>""")

# Keep old bookmarks and shared front-end links working on mobile.
# Unknown API routes still return a proper 404 instead of the app shell.

# RMX Elite 100: separate application records; existing recruitment routes unchanged.
class EliteApplication(BaseModel):
    name:str=Field(min_length=2,max_length=100)
    email:str=Field(min_length=5,max_length=180)
    phone:str=Field(min_length=10,max_length=20)
    profession:str=Field(min_length=2,max_length=100)
    company:str=Field(default="",max_length=180)
    city:str=Field(min_length=2,max_length=100)
    consent:bool=False
    referral:str=Field(default="RMX-FOUNDER",max_length=40)

    password:str=Field(min_length=10,max_length=128)

def network_db(c):
    c.execute("SELECT pg_advisory_xact_lock(91827461)")

def ensure_network(ok,msg="Check the entered details"):
    if not ok:raise HTTPException(400,msg)

@app.post("/api/elite/apply")
def elite_apply(d:EliteApplication):
    import re
    ensure_network(d.consent and re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+",d.email.strip()) and re.fullmatch(r"\+?[0-9]{10,15}",d.phone.replace(" ","")) and all(x.strip() for x in (d.name,d.city,d.profession)))
    ref=d.referral.strip().upper() or "RMX-FOUNDER"
    code="RMX-"+secrets.token_hex(6).upper()
    digest=pwdhash(d.password)
    with conn() as c:
        network_db(c)
        if ref!="RMX-FOUNDER":
            ensure_network(c.execute("SELECT 1 FROM elite_accounts WHERE code=%s AND state='Active'",(ref,)).fetchone(),"Sponsor must be active")
        row=c.execute("""INSERT INTO rmx_elite_applications(code,email,name,phone,profession,company,city,referral)
            VALUES(%s,%s,%s,%s,%s,%s,%s,%s) ON CONFLICT(email) DO NOTHING RETURNING code""",
            (code,d.email.strip().lower(),d.name.strip(),d.phone.strip(),d.profession.strip(),d.company.strip(),d.city.strip(),ref)).fetchone()
        ensure_network(row,"Email already registered. Contact RMX for account access.")
        c.execute("INSERT INTO elite_accounts(code,digest) VALUES(%s,%s)",(code,digest))
    return {"code":code}

@app.post("/api/elite/login")
def network_login(d:Login,request:Request):
    with conn() as c:
        network_db(c)
        row=c.execute("SELECT code,digest FROM elite_accounts JOIN rmx_elite_applications USING(code) WHERE email=%s",(d.email.strip().lower(),)).fetchone()
    if not row or not checkpwd(d.password,row["digest"]):raise HTTPException(401,"Check your partner email and password")
    request.session.clear()
    request.session["partner"]=row["code"]
    return {"ok":True}

def allocate_network(c,sale,code):
    # Whole rupees on orders. Each percentage is stored in paise.
    for level,rate in enumerate((200,100,50),1):
        member=c.execute("SELECT state,referral FROM elite_accounts JOIN rmx_elite_applications USING(code) WHERE code=%s",(code,)).fetchone()
        if not member:break
        if member["state"]=="Active":
            c.execute("""INSERT INTO elite_pay(sale,code,tier,paise)
                SELECT id,%s,%s,(amount*%s+50)/100 FROM elite_orders WHERE id=%s ON CONFLICT DO NOTHING""",(code,level,rate,sale))
        code=member["referral"]

@app.post("/api/elite/desk")
def network_desk(request:Request,d:dict):
    code=request.session.get("partner")
    admin=not code
    if admin:role(request,"admin")
    action=d.get("action","view")
    def field(k):
        v=d.get(k)
        ensure_network(isinstance(v,str) and 0<len(v.strip())<=220,"Check "+k)
        return v.strip()
    with conn() as c:
        network_db(c)
        def one(sql,*args):return c.execute(sql,args).fetchone()
        def rows(sql,*args):return c.execute(sql,args).fetchall()
        user=one("SELECT name,state,code FROM elite_accounts JOIN rmx_elite_applications USING(code) WHERE code=%s",code) if code else None
        if not admin:ensure_network(user,"Sign in again")
        if action=="request":
            owner=field("owner") if admin else code
            ensure_network(one("SELECT 1 FROM elite_accounts WHERE code=%s AND state='Active'",owner),"Active partner required")
            c.execute("INSERT INTO elite_orders(code,buyer,location,category,item) VALUES(%s,%s,%s,%s,%s)",(owner,field("buyer"),field("location"),field("category"),field("item")))
        elif action=="decision" and admin:
            target=field("target")
            state=field("state")
            ensure_network(state in ("Active","Declined","Suspended"))
            m=one("SELECT referral FROM rmx_elite_applications WHERE code=%s",target)
            ensure_network(m)
            if state=="Active":
                ref=m["referral"]
                founder=ref=="RMX-FOUNDER"
                ensure_network(founder or one("SELECT 1 FROM elite_accounts WHERE code=%s AND state='Active'",ref),"Inactive sponsor")
                ensure_network(one("SELECT count(*) n FROM elite_accounts JOIN rmx_elite_applications USING(code) WHERE referral=%s AND state='Active' AND code<>%s",ref,target)["n"]<(100 if founder else 10),"Partner limit reached")
            c.execute("UPDATE elite_accounts SET state=%s WHERE code=%s",(state,target))
        elif action=="cost" and admin:
            sale=field("sale")
            cost=field("cost")
            ensure_network(sale.isdigit() and cost.isascii() and cost.isdigit() and len(cost)<=12 and one("SELECT 1 FROM elite_orders WHERE id=%s AND stage='Collected'",int(sale)))
            c.execute("INSERT INTO elite_costs VALUES(%s,%s) ON CONFLICT(sale) DO UPDATE SET cost=excluded.cost",(int(sale),int(cost)))
        elif action=="paid" and admin:
            ensure_network(one("UPDATE elite_pay SET receipt=%s,paid_at=now() WHERE sale=%s AND code=%s AND receipt IS NULL RETURNING sale",field("receipt"),int(field("sale")),field("target")))
        elif action in ("Quoted","Ordered","Dispatched","Delivered","Collected","Cancelled"):
            oid=int(field("sale"))
            o=one("SELECT * FROM elite_orders WHERE id=%s",oid)
            ensure_network(o and (admin or user["state"]=="Active" and o["code"]==code and action in ("Ordered","Cancelled")))
            stages={"Requested":"Quoted","Quoted":"Ordered","Ordered":"Dispatched","Dispatched":"Delivered","Delivered":"Collected"}
            ensure_network(stages.get(o["stage"])==action or action=="Cancelled" and o["stage"] in ("Requested","Quoted"),"Order has changed. Refresh the page.")
            if action=="Quoted":
                a=field("amount")
                ensure_network(a.isascii() and a.isdigit() and 0<int(a)<=100000000000,"Enter whole rupees")
                c.execute("UPDATE elite_orders SET amount=%s,supplier=%s WHERE id=%s",(int(a),field("supplier"),oid))
            c.execute("UPDATE elite_orders SET stage=%s WHERE id=%s",(action,oid))
            if action=="Collected":
                inv=field("invoice").upper()
                ensure_network(not one("SELECT 1 FROM elite_orders WHERE invoice=%s",inv),"Duplicate invoice reference")
                c.execute("UPDATE elite_orders SET settled=now(),invoice=%s WHERE id=%s",(inv,oid))
                month=rows("""SELECT id,amount FROM elite_orders WHERE code=%s AND
                    date_trunc('month',settled AT TIME ZONE 'Asia/Kolkata')=date_trunc('month',now() AT TIME ZONE 'Asia/Kolkata') ORDER BY id""",o["code"])
                if sum(x["amount"] for x in month)>=500000:
                    for x in month:allocate_network(c,x["id"],o["code"])
        else:ensure_network(action=="view","Access denied")
        return dict(user=user,admin=admin,costs=rows("SELECT sale,cost FROM elite_costs") if admin else [],
            members=rows("SELECT code,name,phone,email,profession,company,city,referral,state,digest IS NOT NULL AS login_ready FROM elite_accounts JOIN rmx_elite_applications USING(code) ORDER BY id DESC") if admin else rows("SELECT code,state FROM elite_accounts JOIN rmx_elite_applications USING(code) WHERE referral=%s",code),
            orders=rows("SELECT * FROM elite_orders WHERE %s OR code=%s ORDER BY id DESC",admin,code),
            pay=rows("SELECT * FROM elite_pay WHERE %s OR code=%s ORDER BY sale DESC",admin,code))

@app.get("/api/admin/elite")
def elite_admin(request:Request):
    role(request,"admin")
    with conn() as c:
        return c.execute("SELECT * FROM rmx_elite_applications ORDER BY created DESC").fetchall()

@app.get("/elite/admin/reset",response_class=HTMLResponse)
@app.get("/elite/admin",response_class=HTMLResponse)
@app.get("/elite",response_class=HTMLResponse)
def elite_page():
    return HTMLResponse(r"""<!doctype html><html lang=en><meta charset=utf-8><meta name=viewport content="width=device-width,initial-scale=1"><title>RMX Elite 100 | Supply chain</title>
<style>*{box-sizing:border-box}body{margin:0;background:#f0f4f5;color:#153045;font:16px/1.5 system-ui}header{background:#102f40;color:white;padding:22px 5%}b.logo{font:italic 900 26px system-ui;color:#ffbc58}a{color:inherit}header a{float:right;margin:7px}main{max-width:1100px;margin:auto;padding:18px}h1{font-size:clamp(26px,5vw,44px);letter-spacing:-1px;margin:14px 0}article,details{background:white;padding:18px;border:1px solid #d9e2e6;border-radius:14px;margin:12px 0;overflow-wrap:anywhere}summary{cursor:pointer;font-weight:bold}input,select,button{border:1px solid #bdccd2;border-radius:8px;padding:12px;font:inherit;max-width:100%;margin:5px 0}input:not([type=checkbox]),select{width:100%;display:block}button{background:#00655f;color:white;border:none;cursor:pointer;margin-right:5px}button:disabled{opacity:.5}button.alt{background:#e0ebec;color:#133946}.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,290px),1fr));gap:14px}small{color:#456477}#msg:not(:empty){position:sticky;top:0;background:#ffefcb;padding:12px;z-index:1}strong{color:#00655f}h2{margin:6px 0}nav{display:flex;flex-wrap:wrap}@media print{button,nav,details,#msg,header a{display:none}article{border:0}}</style>
<header><a href="/">Home</a><b class=logo>RMX</b>　ELITE 100<h1>Supply chain network</h1>Construction materials · Machinery · Spares</header>
<main><div id=msg role=status></div><div id=root></div></main>
<script>
const root=document.querySelector('#root'),msg=document.querySelector('#msg'),esc=v=>String(v??'').replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;').replaceAll('"','&quot;'),money=v=>'₹'+Number(v).toLocaleString('en-IN',{maximumFractionDigits:2})
let data,tab='Orders'
const input=(k,l,t='text',extra='')=>'<label>'+l+'<input required maxlength=220 name="'+k+'" type="'+t+'" '+extra+'></label>',btn=(l,a='')=>'<button '+a+'>'+l+'</button>',form=(a,b,l)=>'<form data-action="'+a+'">'+b+btn(l)+'</form>',hidden=(k,v)=>'<input type=hidden name="'+k+'" value="'+esc(v)+'">',credentials=input('email','Email','email')+input('password','Password','password')
const mailReady=__MAIL_READY__
const resetPage=location.pathname==='/elite/admin/reset'
const passFields='<label>New RMX password (12–128 characters)<input type=password minlength=12 maxlength=128 required autocomplete=new-password name=new_password></label><label>Confirm new password<input type=password required autocomplete=new-password name=confirm></label>'
const adminPage=resetPage||location.pathname==='/elite/admin'||location.hash==='#admin'
function home(){
if(resetPage){root.innerHTML='<article><h2>Reset admin password</h2><p>Enter your RMX email and the latest 32-character code sent to your inbox. The code expires after 15 minutes.</p>'+(mailReady?form('send-code',input('email','Admin email','email'),'Email me a code'):'<small>Automatic email is pending setup. Use the code sent by RMX support.</small>')+form('password',input('email','RMX admin email','email')+input('code','One-time code','text','autocomplete=one-time-code pattern="[a-fA-F0-9]{32}" minlength=32 maxlength=32 title="Paste only the 32 letters and numbers from your email"')+passFields,'Reset password')+'<a href="/elite/admin">Back to sign in</a></article>';return}
if(adminPage){root.innerHTML='<article><h2>Admin sign in</h2>'+form("admin",'<label>Admin email<input type=email required name=email autocomplete=username></label><label>RMX admin password<input required type=password name=password autocomplete=current-password></label><label><input type=checkbox id=showpass> Show password</label><br><label><input type=checkbox id=remember> Remember email on this device</label><br>',"Open admin dashboard")+'<p>Use your RMX administrator password. Your Gmail password is separate.</p>'+'<p><a href="/elite/admin/reset">Forgot password? Reset admin password</a></p><a href="/elite">Partner login</a></article>';try{let email=localStorage.getItem('rmxAdminEmail');if(email){document.getElementById('remember').checked=true;root.querySelector('input[type=email]').value=email}}catch{}return}
root.innerHTML='<article><a href="/elite/admin"><strong>Admin sign in →</strong></a></article><div class=grid><article><h2>Apply to join</h2>'+form('apply',input('name','Full name')+input('phone','Mobile','tel')+input('profession','Profession')+'Company (optional)<input name=company>'+input('city','City and state')+input('referral','Sponsor code','text','value="'+esc(new URLSearchParams(location.search).get('ref')||'RMX-FOUNDER')+'"')+credentials+'<small>Use 10 to 128 characters for your new password.</small><p><label><input type=checkbox required name=consent> I agree to RMX storing my application and contacting me. I have permission to participate.</label></p>','Submit application')+'</article><div><article><h2>Partner sign in</h2>'+form('login',credentials,'Open dashboard')+'</article><details '+(location.hash==='#admin'?'open':'')+'><summary>Admin sign in</summary>'+form('admin',credentials,'Open admin dashboard')+'</details><article><b>How it works</b><p>100 founding partners. Each active partner can sponsor up to 10 active members. Submit a requirement, review the supplier quote and track delivery here.</p>No joining fee. No referral payment for registration.</article></div></div>'}
async function api(path,d){
let r=await fetch('/api/'+path,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(d)})
let j=await r.json()
if(!r.ok)throw Error(typeof j.detail==='string'?j.detail:'Check all fields and password length.')
return j}
async function refresh(d={}){data=await api('elite/desk',d);if(adminPage&&!data.admin){home();return}render()}
document.onchange=e=>{if(e.target.id==='showpass')e.target.form.elements.password.type=e.target.checked?'text':'password'}
document.onsubmit=async e=>{
e.preventDefault();if(["paid","Collected","Cancelled","Ordered","decision"].includes(e.target.dataset.action)&&!confirm("Confirm this update?"))return;let f=e.target,a=f.dataset.action,d=Object.fromEntries(new FormData(f))
msg.textContent='Saving…';e.submitter.disabled=true
try{
if(a==='apply'){let j=await api('elite/apply',{...d,consent:true});f.reset();msg.textContent='Pending review. Save your code '+j.code+'. Sign in to check status.';return}
if(a==='send-code'){await api('elite/send-code',d);msg.textContent='For a registered admin, check your inbox and spam. Allow three minutes before requesting again.';return}
if(a==='password'){await api('elite/password',d);location.replace('/elite/admin?changed=1');return}
if(a==='logout'){await api('logout',{});data=null;home()}
else if(a==='admin'||a==='login'){let j=await api(a==='admin'?'login':'elite/login',d);if(a==='admin'&&j.role!=='admin'){await api('logout',{});throw Error('Admin account required')}if(a==='admin'&&adminPage){try{if(document.getElementById('remember').checked)localStorage.setItem('rmxAdminEmail',d.email);else localStorage.removeItem('rmxAdminEmail')}catch{}}tab='Orders';await refresh()}
else await refresh({...d,action:a})
msg.textContent=''
}catch(err){msg.textContent=err.message}finally{e.submitter.disabled=false}}
function render(){
let {user:u,admin,members,orders,pay}=data,active=admin||u.state==='Active',sum=(arr,k)=>arr.reduce((n,x)=>n+x[k],0)
let html='<div style="float:right">'+form('logout','','Sign out')+'</div><h2>'+(admin?'Admin dashboard':esc(u.name))+'</h2>'+(admin?'All partners':esc(u.code)+' · '+esc(u.state))+'<div class=grid><article>Collected sales · all time<h2>'+money(sum(orders.filter(o=>o.stage==='Collected'),'amount'))+'</h2></article><article>Unpaid commission<h2>'+money(sum(pay.filter(p=>!p.receipt),'paise')/100)+'</h2></article><article>Active '+(admin?'partners':'direct referrals')+'<h2>'+members.filter(m=>m.state==='Active').length+'</h2></article></div>'
if(admin)html+='<details><summary>Change password</summary>'+form('password',input('current','Current RMX password','password')+passFields,'Save new password')+'</details>'
if(active&&!admin)html+='<article>Share your invitation link<input readonly onclick="this.select()" value="'+location.origin+'/elite?ref='+esc(u.code)+'"></article>'
html+='<nav>'+['Orders','Members','Commissions','Reports'].map(t=>btn(t,'class="'+(t===tab?'':'alt')+'" data-tab="'+t+'"')).join('')+'</nav>'
if(active&&!admin)html+='<a target="_blank" rel="noopener" href="https://wa.me/?text='+encodeURIComponent('Join my RMX supply network '+location.origin+'/elite?ref='+u.code)+'">Share invitation on WhatsApp</a>'
if(tab==='Reports'){
const day=x=>new Date(x).toLocaleDateString('sv-SE',{timeZone:'Asia/Kolkata'}),today=day(Date.now()),sales=orders.filter(o=>o.stage==='Collected'),costs=new Map(data.costs.map(x=>[x.sale,x.cost]))
html+='<article><h2>Sales collected · IST</h2>Today '+money(sum(sales.filter(o=>day(o.settled)===today),'amount'))+' · This month '+money(sum(sales.filter(o=>day(o.settled).slice(0,7)===today.slice(0,7)),'amount'))+'<p>Commission paid '+money(sum(pay.filter(x=>x.receipt),'paise')/100)+' · Total earned '+money(sum(pay,'paise')/100)+'</p>'+btn('Excel CSV','id=csv')+btn('Print / Save PDF','id=print')+'</article>'
if(admin){
const complete=sales.every(o=>costs.has(o.id))
html+='<article><h2>Estimated earnings · all time</h2>'+(complete?money(sum(sales,'amount')-sum(data.costs,'cost')-sum(pay,'paise')/100):'Enter missing costs to calculate earnings.')+'<p>Collected sales less recorded costs and accrued commissions. Include overheads in costs. Exclude commissions.</p>'+sales.map(o=>form('cost',hidden('sale',o.id)+input('cost','RMX-'+o.id+' · Cost in ₹','number','min=0 value="'+(costs.get(o.id)??'')+'"'),'Save cost')).join('')+'</article>'
let index=new Map(members.map(m=>[m.code,m]))
html+='<article><h2>Partner network</h2>'+members.length+' registered · '+members.filter(m=>m.state==='Pending').length+' pending'+members.map(m=>{let a=index.get(m.referral),b=index.get(a?.referral);return '<p>'+[m,a,b].filter(Boolean).map(x=>esc(x.name)+' ('+esc(x.code)+')').join(' → ')+'</p>'}).join('')+'</article>'}
html+='<article><h2>Order statement</h2>'+orders.map(o=>'<p>RMX-'+o.id+' · '+esc(o.stage)+' · '+esc(o.category)+' · '+money(o.amount)+'</p>').join('')+'</article><article><h2>Commission statement</h2>'+pay.map(p=>'<p>RMX-'+p.sale+' · '+esc(p.code)+' · L'+p.tier+' · '+money(p.paise/100)+' · '+(p.receipt?'Paid':'Due')+'</p>').join('')+'</article>'
}
if(tab==='Orders'){
if(active)html+='<details><summary>＋ New requirement</summary>'+form('request',(admin?input('owner','Active partner code'):'')+input('buyer','Buyer / company and authorised contact')+input('location','Delivery city and PIN')+'Category<select name=category>'+['Machinery','Spares','Cement','Steel','GGBS','Fly ash','Aggregates','M-sand','P-sand','RMC','Chemicals','Paints','Hardware','Services','Other'].map(c=>'<option>'+c+'</option>').join('')+'</select>'+input('item','Product, specification and quantity'),'Send to RMX')+'</details>'
html+=orders.map(o=>{
let next={Requested:'Quoted',Quoted:'Ordered',Ordered:'Dispatched',Dispatched:'Delivered',Delivered:'Collected'}[o.stage],id=hidden('sale',o.id)
return '<article><strong>RMX-'+o.id+' · '+esc(o.stage)+'</strong>　'+money(o.amount)+'<h2>'+esc(o.category)+' · '+esc(o.item)+'</h2>'+[o.buyer,o.location,o.code,o.supplier,o.invoice].filter(Boolean).map(esc).join(' · ')+'<br><small>'+new Date(o.created).toLocaleDateString('en-IN')+'</small>'+
(next&&(admin||active&&next==='Ordered')?form(next,id+(next==='Quoted'?input('supplier','Supplier and terms')+input('amount','Total quote ₹','number','min=1'):next==='Collected'?input('invoice','Unique invoice reference after full collection'):''),{Quoted:'Issue quotation',Ordered:'Confirm order',Dispatched:'Mark dispatched',Delivered:'Confirm delivery',Collected:'Confirm full collection'}[next]):'')+(['Requested','Quoted'].includes(o.stage)?form('Cancelled',id,'Cancel request'):'')+'</article>'}).join('')||'<p>No orders yet.</p>'}
if(tab==='Members')html+=members.map(m=>'<article><strong>'+esc(m.code)+' · '+esc(m.state)+'</strong>'+(admin?'<h2>'+esc(m.name)+'</h2>'+[m.profession,m.company,m.city,m.email,m.phone,'Sponsor '+m.referral].map(esc).join(' · ')+(!m.login_ready?'<p>Legacy application · login setup required</p>':'')+form('decision',hidden('target',m.code)+'<select name=state>'+ (m.state==='Active'?'<option>Suspended</option>':'<option>Active</option><option>Declined</option>')+'</select>','Update status'):'')+'</article>').join('')||'<p>No members yet.</p>'
if(tab==='Commissions')html+='<article>Monthly threshold per originating partner is ₹5 lakh collected (India time). All qualifying monthly sales earn 2% direct, 1% sponsor and 0.5% next sponsor for active participants. Payments are recorded manually.</article>'+pay.map(p=>'<article><strong>'+money(p.paise/100)+'</strong> · RMX-'+p.sale+' · Level '+p.tier+' · '+esc(p.code)+(p.receipt?' · Paid '+esc(p.receipt):admin?form('paid',hidden('sale',p.sale)+hidden('target',p.code)+input('receipt','Payment reference'),'Record payment'):' · Due')+'</article>').join('')
root.innerHTML=html}
document.onclick=e=>{
if(e.target.id==='print')window.print()
if(e.target.id==='csv'){
let rows=[['Order','Partner','Status','Category','Amount INR','Cost INR','Collection date'],...data.orders.map(o=>[o.id,o.code,o.stage,o.category,o.amount,data.costs.find(c=>c.sale===o.id)?.cost,o.settled]),[],['Order','Partner','Tier','Commission INR','Status'],...data.pay.map(p=>[p.sale,p.code,p.tier,p.paise/100,p.receipt?'Paid':'Due'])]
let csv=rows.map(r=>r.map(x=>'"'+String(x??'').replace(/^\s*[=+@-]/,"'document.onclick=e=>{if(e.target.dataset.tab)").replaceAll('"','""')+'"').join(',')).join('\r\n')
let a=document.createElement('a');a.href=URL.createObjectURL(new Blob(['\ufeff'+csv],{type:'text/csv;charset=utf-8'}));a.download='RMX-statement.csv';a.click();setTimeout(()=>URL.revokeObjectURL(a.href),10000)}
if(e.target.dataset.tab){tab=e.target.dataset.tab;render()}}
home();if(location.search==='?changed=1')msg.textContent='Password updated. Sign in with your new password.';if(!resetPage)refresh().catch(e=>{if(e.message!=='Please log in')msg.textContent=e.message})
</script></html>""".replace("__MAIL_READY__", "true" if os.getenv("RMX_RESEND_KEY") and os.getenv("RMX_MAIL_FROM") else "false"),headers={"Cache-Control":"no-store"})

@app.get("/marketplace")
def old_marketplace():return FileResponse(BASE/"static"/"rmx-home.html",headers={"Cache-Control":"no-store"})


class HiringRequest(BaseModel):
    company:str=Field(min_length=2,max_length=180)
    contact:str=Field(min_length=2,max_length=180)
    phone:str=Field(min_length=10,max_length=20)
    email:str=Field(min_length=5,max_length=180)
    position:str=Field(min_length=2,max_length=180)
    city:str=Field(min_length=2,max_length=180)
    vacancies:int=Field(ge=1,le=10000)
    details:str=Field(default="",max_length=3000)
    consent:bool=False

def hiring_table(c):
    c.execute("""CREATE TABLE IF NOT EXISTS rmx_hiring_requests (
      code text PRIMARY KEY, company text NOT NULL, contact text NOT NULL,
      phone text NOT NULL,email text NOT NULL,position text NOT NULL,city text NOT NULL,
      vacancies integer NOT NULL,details text NOT NULL,created timestamptz DEFAULT now())""")

@app.get("/hiring")
def hiring_page():return FileResponse(BASE/"static"/"hiring.html",headers={"Cache-Control":"no-store"})

@app.post("/api/hiring-request")
def hiring_request(d:HiringRequest):
    if not d.consent or "@" not in d.email or not d.phone.replace("+","").replace(" ","").isdigit():
        raise HTTPException(400,"Valid contact details and consent required")
    code="RMX-HR-"+secrets.token_hex(6).upper()
    with conn() as c:
        hiring_table(c)
        c.execute("INSERT INTO rmx_hiring_requests(code,company,contact,phone,email,position,city,vacancies,details) VALUES(%s,%s,%s,%s,%s,%s,%s,%s,%s)",(code,d.company,d.contact,d.phone,d.email,d.position,d.city,d.vacancies,d.details))
    return {"code":code}

@app.get("/api/admin/hiring-requests")
def hiring_admin(request:Request):
    role(request,"admin")
    with conn() as c:
        hiring_table(c)
        return c.execute("SELECT * FROM rmx_hiring_requests ORDER BY created DESC").fetchall()

@app.get("/{full_path:path}", include_in_schema=False)
def frontend_fallback(full_path: str):
    if full_path == "api" or full_path.startswith("api/"):
        raise HTTPException(404, "API endpoint not found")
    return FileResponse(
        BASE/"static"/"rmx-home.html",
        headers={"Cache-Control":"no-cache, no-store, must-revalidate"},
    )
