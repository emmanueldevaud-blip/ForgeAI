
import json, urllib.request, urllib.error, datetime
BASE='http://127.0.0.1:8000'
def login(u,p):
    req=urllib.request.Request(BASE+'/auth/login',data=json.dumps({'username':u,'password':p}).encode(),headers={'Content-Type':'application/json'})
    return json.loads(urllib.request.urlopen(req).read())['tokens']['access_token']
def call(method,path,tok,data=None):
    h={'Authorization':'Bearer '+tok,'Content-Type':'application/json'}
    body=json.dumps(data).encode() if data is not None else None
    req=urllib.request.Request(BASE+path,data=body,headers=h,method=method)
    try:
        r=urllib.request.urlopen(req); b=r.read().decode('utf-8','ignore')
        return r.status, (json.loads(b) if b else None)
    except urllib.error.HTTPError as e:
        b=e.read().decode('utf-8','ignore')
        try: j=json.loads(b)
        except: j=b[:300]
        return e.code, j

admin=login('recette_admin','Recette!Admin2026')
out=[]
# Building
# need site_id maybe; fetch sites
s_sites,sites=call('GET','/sites',admin)
site_id = sites['items'][0]['id'] if isinstance(sites,dict) and sites.get('items') else None
payload={"name":"Bâtiment Recette","code":"RECETTE","address":"1 rue du Test","city":"Testville","postal_code":"00000"}
if site_id: payload['site_id']=site_id
s,b=call('POST','/buildings',admin,payload)
out.append(('create building',s,b if s>=400 else b.get('id')))
building_id = b.get('id') if isinstance(b,dict) else None
# Room type
s,rt=call('POST','/buildings/room-types',admin,{"name":"Bureau","code":"BUREAU"})
out.append(('create room type',s,rt if s>=400 else rt.get('id')))
room_type_id = rt.get('id') if isinstance(rt,dict) else None
# Room
room_id=None
if building_id and room_type_id:
    s,r=call('POST','/buildings/rooms',admin,{"name":"Bureau 101","code":"B101","building_id":building_id,"room_type_id":room_type_id,"floor":"1","capacity":2})
    out.append(('create room',s,r if s>=400 else r.get('id')))
    room_id=r.get('id') if isinstance(r,dict) else None
# Housing
housing_id=None
if room_id:
    s,h=call('POST','/housing/housings',admin,{"room_id":room_id,"housing_type":"T2","capacity":2,"beds":2,"nb_rooms":2,"is_active":True})
    out.append(('create housing',s,h if s>=400 else h.get('id')))
    housing_id=h.get('id') if isinstance(h,dict) else None
# Occupant
s,o=call('POST','/housing/occupants',admin,{"first_name":"Alice","last_name":"Recette","email":"alice.recette@example.local","phone":"0600000001"})
out.append(('create occupant',s,o if s>=400 else o.get('id')))
occupant_id=o.get('id') if isinstance(o,dict) else None
# Occupancy
if housing_id and occupant_id:
    today=datetime.date.today()
    s,occ=call('POST','/housing/occupancies',admin,{"housing_id":housing_id,"occupant_ids":[occupant_id],"start_date":str(today),"end_date":str(today+datetime.timedelta(days=7)),"status":"confirmed"})
    out.append(('create occupancy',s,occ if s>=400 else occ.get('id')))
# Email template
s,t=call('POST','/housing/email-templates',admin,{"name":"Template Recette","subject":"Bienvenue","body":"Bonjour {{first_name}}","body_html":"<p>Bonjour {{first_name}}</p>","template_type":"confirmation","is_active":True})
out.append(('create email template',s,t if s>=400 else t.get('id')))

# Maintenance
s,prov=call('POST','/maintenance/providers',admin,{"name":"Prestataire Recette","email":"prestataire.recette@example.local","phone":"0102030405","is_active":True})
out.append(('create provider',s,prov if s>=400 else prov.get('id')))
provider_id=prov.get('id') if isinstance(prov,dict) else None
s,req=call('POST','/maintenance/requests',admin,{"title":"Fuite robinet recette","description":"Demande fictive recette","priority":"medium"})
out.append(('create request',s,req if s>=400 else req.get('id')))
request_id=req.get('id') if isinstance(req,dict) else None
if request_id:
    s,wo=call('POST','/maintenance/work-orders',admin,{"request_id":request_id,"title":"Intervention fuite recette","description":"OT fictif"})
    out.append(('create work order',s,wo if s>=400 else wo.get('id')))
if provider_id:
    s,c=call('POST','/maintenance/contracts',admin,{"provider_id":provider_id,"reference":"CTR-RECETTE-001","subject":"Contrat Recette","label":"Contrat Recette","cost":100.0,"periodicity":"monthly","start_date":str(datetime.date.today()),"renewal_date":str(datetime.date.today()+datetime.timedelta(days=365)),"notes":"Contrat fictif"})
    out.append(('create contract',s,c if s>=400 else c.get('id')))

# Intendance
s,site=call('POST','/intendance/expenses/sites',admin,{"name":"Site Recette","code":"SREC"})
out.append(('create site',s,site if s>=400 else site.get('id')))
s,cat=call('POST','/intendance/expenses/categories',admin,{"name":"Alimentation Recette"})
out.append(('create category',s,cat if s>=400 else cat.get('id')))

# Agenda presence
s,p=call('POST','/agenda/presences',admin,{"presence_date":str(datetime.date.today()),"status":"present","name":"Presence Recette"})
out.append(('create presence',s,p if s>=400 else p))

for line in out:
    print(line)
