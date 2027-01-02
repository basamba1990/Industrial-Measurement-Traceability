"""Organization onboarding MVP. Memory store is for tests/local use only; production persistence must be supplied by a transactional repository."""
from __future__ import annotations
import hashlib, secrets, threading, uuid
from datetime import datetime, timedelta, timezone
from typing import Any
from fastapi import APIRouter, Header, HTTPException

ROLES = {"owner", "admin", "member", "viewer"}

def now(): return datetime.now(timezone.utc)
def stamp(v=None): return (v or now()).isoformat()
def fail(status, code): raise HTTPException(status, detail={"error": code})

class MemoryOnboardingStore:
    """Atomic, lock-protected fixture repository; not a durable production backend."""
    def __init__(self):
        self.lock=threading.RLock(); self.organizations={}; self.profiles={}; self.org_requests={}; self.join_requests={}; self.invitations={}; self.audit_events=[]; self.outbox=[]; self.approvers=set()
    def seed_profile(self,user_id,org_id,role="member",active=True):
        self.profiles[(org_id,user_id)]={"user_id":user_id,"organization_id":org_id,"role":role,"is_active":active}

class OnboardingService:
    def __init__(self, store): self.s=store
    def profile(self,u,o): return self.s.profiles.get((o,u))
    def authorize(self,u,o,admin=False,owner=False):
        p=self.profile(u,o)
        if not p or not p["is_active"]: fail(403,"organization_access_denied")
        if owner and p["role"]!="owner": fail(403,"insufficient_permissions")
        if admin and p["role"] not in {"owner","admin"}: fail(403,"insufficient_permissions")
        return p
    def audit(self,u,o,action,target,meta=None): self.s.audit_events.append({"id":str(uuid.uuid4()),"organization_id":o,"actor_id":u,"action":action,"target_id":target,"metadata":meta or {},"created_at":stamp()})
    def create_org_request(self,u,b):
        required = ("name", "organization_type", "country", "city", "industry", "professional_email", "requester_name", "requester_title")
        if any(not isinstance(b.get(k), str) or not b[k].strip() for k in required): fail(422,"invalid_request")
        clean = {k: str(v).strip()[:500] for k,v in b.items() if isinstance(v, (str,int,float,bool))}
        clean["name"] = clean["name"][:200]
        with self.s.lock:
            if any(x["requester_id"]==u and x["status"]=="pending" for x in self.s.org_requests.values()): fail(409,"pending_request_exists")
            r={"id":str(uuid.uuid4()),"requester_id":u,**clean,"status":"pending","created_at":stamp()};self.s.org_requests[r["id"]]=r;return r
    def decide_org(self,u,i,approved,reason=None):
        with self.s.lock:
            if u not in self.s.approvers: fail(403,"platform_approval_required")
            r=self.s.org_requests.get(i)
            if not r or r["status"]!="pending": fail(404,"not_found")
            org=None
            if approved:
                org={"id":str(uuid.uuid4()),"name":r["name"]};self.s.organizations[org["id"]]=org;self.s.seed_profile(r["requester_id"],org["id"],"owner");r["organization_id"]=org["id"]
            r.update(status="approved" if approved else "rejected",decided_by=u,decision_reason=(reason or "")[:300],decided_at=stamp())
            self.audit(u, r.get("organization_id"), "organization_request_decided", i, {"decision": r["status"]})
            return r
    def request_join(self,u,o,relationship=""):
        if not isinstance(relationship,str) or len(relationship)>200: fail(422,"invalid_request")
        with self.s.lock:
            if o not in self.s.organizations: fail(404,"not_found")
            if self.profile(u,o) and self.profile(u,o)["is_active"]: fail(409,"already_member")
            if any(x["organization_id"]==o and x["requester_id"]==u and x["status"]=="pending" for x in self.s.join_requests.values()): fail(409,"pending_request_exists")
            r={"id":str(uuid.uuid4()),"organization_id":o,"requester_id":u,"relationship":relationship[:200],"status":"pending","created_at":stamp()};self.s.join_requests[r["id"]]=r;return r
    def decide_join(self,u,i,approve):
        with self.s.lock:
            r=self.s.join_requests.get(i)
            if not r: fail(404,"not_found")
            self.authorize(u,r["organization_id"],admin=True)
            if r["requester_id"]==u: fail(403,"self_approval_forbidden")
            if r["status"]!="pending": fail(409,"request_not_pending")
            if approve: self.s.seed_profile(r["requester_id"],r["organization_id"],"member",True)
            r.update(status="approved" if approve else "rejected",decided_by=u,decided_at=stamp());self.audit(u,r["organization_id"],"membership_request_decided",i,{"decision":r["status"]});return r
    def invite(self,u,o,email,role="member",ttl=7):
        self.authorize(u,o,admin=True)
        if role not in {"member","viewer"}: fail(422,"invalid_role")
        if not isinstance(email,str) or "@" not in email or not 1<=ttl<=30: fail(422,"invalid_request")
        token=secrets.token_urlsafe(32); i={"id":str(uuid.uuid4()),"organization_id":o,"email":email.strip().casefold(),"role":role,"token_hash":hashlib.sha256(token.encode()).hexdigest(),"expires_at":stamp(now()+timedelta(days=ttl)),"status":"pending","created_by":u}
        with self.s.lock:
            self.s.invitations[i["id"]]=i; self.s.outbox.append({"id":str(uuid.uuid4()),"event":"invitation.created","organization_id":o,"invitation_id":i["id"],"email":i["email"],"role":role,"created_at":stamp(),"status":"pending"});self.audit(u,o,"invitation_created",i["id"],{"role":role})
        return {k:v for k,v in i.items() if k!="token_hash"}|{"token":token,"delivery":"queued"}
    def accept(self,u,email_verified,email,token):
        digest=hashlib.sha256(token.encode()).hexdigest()
        with self.s.lock:
            i=next((x for x in self.s.invitations.values() if secrets.compare_digest(x["token_hash"],digest)),None)
            if not i or i["status"]!="pending" or datetime.fromisoformat(i["expires_at"])<=now(): fail(404,"invitation_unavailable")
            if not email_verified or email.strip().casefold()!=i["email"]: fail(403,"invitation_email_mismatch")
            if (i["organization_id"],u) in self.s.profiles and self.profile(u,i["organization_id"])["is_active"]: fail(409,"already_member")
            self.s.seed_profile(u,i["organization_id"],i["role"],True);i.update(status="accepted",accepted_by=u,accepted_at=stamp());self.audit(u,i["organization_id"],"invitation_accepted",i["id"]);return {k:v for k,v in i.items() if k!="token_hash"}
    def member_patch(self,u,o,target,role=None,active=None):
        with self.s.lock:
            actor=self.authorize(u,o,admin=True); p=self.profile(target,o)
            if not p: fail(404,"not_found")
            if p["role"]=="owner" or role=="owner": fail(403,"owner_change_requires_transfer")
            if actor["role"]=="admin" and (p["role"]=="admin" or role=="admin"): fail(403,"insufficient_permissions")
            if role is not None and role not in {"admin","member","viewer"}: fail(422,"invalid_role")
            if active is False and p["is_active"] and p["role"]=="owner": fail(409,"last_owner_protected")
            if role is not None:p["role"]=role
            if active is not None:p["is_active"]=bool(active)
            self.audit(u,o,"member_updated",target,{"role":p["role"],"is_active":p["is_active"]});return dict(p)
    def transfer(self,u,o,target):
        with self.s.lock:
            self.authorize(u,o,owner=True); old=self.profile(u,o); new=self.profile(target,o)
            if not new or not new["is_active"]: fail(404,"not_found")
            old["role"]="admin";new["role"]="owner";self.audit(u,o,"ownership_transferred",target);return {"organization_id":o,"owner_user_id":target}

    # Public repository-shaped operations used by the API router. Keeping
    # memory-specific collection access here lets persistent adapters expose
    # the same contract without leaking implementation details into routes.
    def organizations_for_user(self,u):
        return [dict(o) for oid,o in self.s.organizations.items() if self.profile(u,oid) and self.profile(u,oid)["is_active"]]
    def search_organizations(self,q,limit=20):
        needle=q.strip().casefold()
        return [{"id":o["id"],"name":o["name"]} for o in self.s.organizations.values() if needle and needle in o["name"].casefold()][:min(max(limit,1),20)]
    def list_organization_requests(self,requester_user_id=None,approver_user_id=None,pending_only=False,limit=100,offset=0):
        rows=list(self.s.org_requests.values())
        if requester_user_id is not None: rows=[x for x in rows if x["requester_id"]==requester_user_id]
        elif pending_only:
            if approver_user_id not in self.s.approvers: fail(403,"platform_approval_required")
            rows=[x for x in rows if x["status"]=="pending"]
        else: fail(422,"invalid_scope")
        return rows[max(0,offset):max(0,offset)+min(max(limit,1),200)]
    def cancel_organization_request(self,u,i):
        with self.s.lock:
            x=self.s.org_requests.get(i)
            if not x or x["requester_id"]!=u or x["status"]!="pending": fail(404,"not_found")
            x["status"]="cancelled";self.audit(u,None,"organization_request_cancelled",i);return x
    def list_membership_requests(self,requester_user_id=None,actor_user_id=None,organization_id=None,limit=100,offset=0):
        rows=list(self.s.join_requests.values())
        if requester_user_id is not None: rows=[x for x in rows if x["requester_id"]==requester_user_id]
        elif organization_id:
            self.authorize(actor_user_id,organization_id,admin=True)
            rows=[x for x in rows if x["organization_id"]==organization_id and x["status"]=="pending"]
        else: fail(422,"invalid_scope")
        return rows[max(0,offset):max(0,offset)+min(max(limit,1),200)]
    def cancel_membership_request(self,u,i):
        with self.s.lock:
            x=self.s.join_requests.get(i)
            if not x or x["requester_id"]!=u or x["status"]!="pending": fail(404,"not_found")
            x["status"]="cancelled";self.audit(u,x["organization_id"],"membership_request_cancelled",i);return x
    def list_invitations(self,u,verified_email=None,limit=100,offset=0):
        email=verified_email.casefold() if verified_email else None
        rows=[{k:v for k,v in x.items() if k!="token_hash"} for x in self.s.invitations.values()
              if x["created_by"]==u or (email and x["email"]==email)]
        return rows[max(0,offset):max(0,offset)+min(max(limit,1),200)]
    def revoke_invitation(self,u,i):
        with self.s.lock:
            x=self.s.invitations.get(i)
            if not x: fail(404,"not_found")
            self.authorize(u,x["organization_id"],admin=True)
            if x["status"]!="pending": fail(409,"invitation_not_pending")
            x["status"]="revoked";self.audit(u,x["organization_id"],"invitation_revoked",i)
            return {k:v for k,v in x.items() if k!="token_hash"}
    def list_members(self,u,o):
        self.authorize(u,o)
        return [dict(p) for (oid,_),p in self.s.profiles.items() if oid==o]
    def list_audit(self,u,o,limit=100):
        self.authorize(u,o)
        return [x for x in self.s.audit_events if x["organization_id"]==o][-max(1,min(limit,200)):]
    def create_organization_request(self,u,values): return self.create_org_request(u,values)
    def decide_organization_request(self,u,i,approve,reason=None): return self.decide_org(u,i,approve,reason)
    def create_membership_request(self,u,o,relationship=""): return self.request_join(u,o,relationship)
    def decide_membership_request(self,u,i,approve): return self.decide_join(u,i,approve)
    def create_invitation(self,u,o,email,role="member",expires_in_days=7): return self.invite(u,o,email,role,expires_in_days)
    def accept_invitation(self,u,email,token): return self.accept(u,True,email,token)
    def update_member(self,u,o,target,role=None,is_active=None): return self.member_patch(u,o,target,role,is_active)
    def transfer_ownership(self,u,o,target): return self.transfer(u,o,target)


def build_onboarding_router(service, context, verifier=None):
    """REST contract router. context(headers) returns verified user id; all tenancy is checked using profiles."""
    r=APIRouter(prefix="/api/v1/onboarding")
    def auth(authorization):
        if not authorization or not authorization.startswith("Bearer ") or verifier is None: fail(401,"unauthorized")
        u=verifier.verify(authorization[7:])
        if not u: fail(401,"unauthorized")
        return u
    @r.get("/organizations")
    def organizations(authorization:str|None=Header(default=None)):
        return service.organizations_for_user(auth(authorization))
    @r.get("/organizations/search")
    def search(q:str="",authorization:str|None=Header(default=None)):
        auth(authorization);return service.search_organizations(q,20)
    @r.post("/organization-requests")
    def org_request(body:dict[str,Any],authorization:str|None=Header(default=None)): return service.create_organization_request(auth(authorization),body)
    @r.get("/organization-requests/mine")
    def org_mine(authorization:str|None=Header(default=None)):
        u=auth(authorization);return service.list_organization_requests(requester_user_id=u)
    @r.post("/organization-requests/{i}/cancel")
    def org_cancel(i:str,authorization:str|None=Header(default=None)):
        return service.cancel_organization_request(auth(authorization),i)
    @r.get("/organization-requests/pending")
    def org_pending(authorization:str|None=Header(default=None)):
        u=auth(authorization);return service.list_organization_requests(approver_user_id=u,pending_only=True)
    @r.post("/organization-requests/{i}/decision")
    def org_decision(i:str,body:dict[str,Any],authorization:str|None=Header(default=None)):
        decision=body.get("decision")
        if decision not in {"approve","reject"}: fail(422,"invalid_decision")
        return service.decide_organization_request(auth(authorization),i,decision=="approve",body.get("reason"))
    @r.post("/membership-requests")
    def join(body:dict[str,Any],authorization:str|None=Header(default=None)):
        # `message` is the public UI field; keep `relationship` as a backwards-compatible API alias.
        relationship = body.get("message", body.get("relationship", ""))
        return service.create_membership_request(auth(authorization),body.get("organization_id",""),relationship)
    @r.get("/membership-requests/mine")
    def join_mine(authorization:str|None=Header(default=None)):
        u=auth(authorization);return service.list_membership_requests(requester_user_id=u)
    @r.get("/membership-requests/pending")
    def join_pending(organization_id:str="",authorization:str|None=Header(default=None)):
        u=auth(authorization)
        if not organization_id: fail(422,"organization_id_required")
        return service.list_membership_requests(actor_user_id=u,organization_id=organization_id)
    @r.post("/membership-requests/{i}/cancel")
    def join_cancel(i:str,authorization:str|None=Header(default=None)):
        return service.cancel_membership_request(auth(authorization),i)
    @r.post("/membership-requests/{i}/decision")
    def join_decision(i:str,body:dict[str,Any],authorization:str|None=Header(default=None)):
        decision=body.get("decision")
        if decision not in {"approve","reject"}: fail(422,"invalid_decision")
        return service.decide_membership_request(auth(authorization),i,decision=="approve")
    @r.get("/invitations/mine")
    def invitations_mine(authorization:str|None=Header(default=None)):
        u=auth(authorization); trusted=getattr(verifier,"verified_email_for_token",None)
        email=trusted(authorization[7:]) if callable(trusted) else None
        email=email.casefold() if email else None
        return service.list_invitations(u,verified_email=email)
    @r.post("/invitations")
    def invite(body:dict[str,Any],authorization:str|None=Header(default=None)):
        ttl=body.get("expires_in_days",7)
        if type(ttl) is not int: fail(422,"invalid_expiration")
        return service.create_invitation(auth(authorization),body.get("organization_id",""),body.get("email",""),body.get("role","member"),ttl)
    @r.post("/invitations/{token}/accept")
    def accept(token:str,authorization:str|None=Header(default=None)):
        u=auth(authorization)
        # Email confirmation is authoritative only when derived from Supabase
        # Auth by the verifier. Never trust client-supplied email/verified flags.
        trusted=getattr(verifier,"verified_email_for_token",None)
        email=trusted(authorization[7:]) if callable(trusted) else None
        if not email: fail(403,"verified_auth_email_required")
        return service.accept_invitation(u,email,token)
    @r.post("/invitations/{i}/revoke")
    def revoke(i:str,authorization:str|None=Header(default=None)):
        return service.revoke_invitation(auth(authorization),i)
    @r.get("/members")
    def members(organization_id:str,authorization:str|None=Header(default=None)):
        u=auth(authorization);return service.list_members(u,organization_id)
    @r.patch("/members/{user_id}")
    def patch_member(user_id:str,body:dict[str,Any],organization_id:str,authorization:str|None=Header(default=None)):return service.update_member(auth(authorization),organization_id,user_id,body.get("role"),body.get("is_active"))
    @r.post("/ownership-transfer")
    def transfer(body:dict[str,Any],organization_id:str,authorization:str|None=Header(default=None)):return service.transfer_ownership(auth(authorization),organization_id,body.get("user_id",""))
    @r.get("/audit")
    def audit(organization_id:str,limit:int=100,authorization:str|None=Header(default=None)):
        return service.list_audit(auth(authorization),organization_id,limit)
    return r
