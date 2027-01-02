import unittest
from fastapi import HTTPException
from fastapi.testclient import TestClient
from industrial_measurement_traceability.onboarding import MemoryOnboardingStore, OnboardingService
from industrial_measurement_traceability.supabase_api import StaticTokenVerifier
from industrial_measurement_traceability.onboarding import build_onboarding_router
from fastapi import FastAPI

class OnboardingTests(unittest.TestCase):
    def setUp(self):
        self.db=MemoryOnboardingStore();self.s=OnboardingService(self.db)
        self.org={"id":"org-1","name":"Acme"};self.db.organizations[self.org["id"]]=self.org
        self.db.seed_profile("owner","org-1","owner");self.db.seed_profile("admin","org-1","admin");self.db.seed_profile("member","org-1","member")

    def test_organization_approval_requires_explicit_platform_principal_and_creates_owner(self):
        req=self.s.create_org_request("applicant",{"name":"Institute","organization_type":"laboratory","country":"FR","city":"Paris","industry":"metrology","professional_email":"lab@example.org","requester_name":"A. User","requester_title":"Director"})
        with self.assertRaises(HTTPException):self.s.decide_org("tenant-owner",req["id"],True)
        self.db.approvers.add("platform-approver")
        result=self.s.decide_org("platform-approver",req["id"],True)
        self.assertEqual(result["status"],"approved")
        self.assertEqual(self.db.profiles[(result["organization_id"],"applicant")]["role"],"owner")

    def test_join_decision_is_admin_scoped_and_defaults_to_member(self):
        req=self.s.request_join("outsider","org-1")
        with self.assertRaises(HTTPException):self.s.decide_join("member",req["id"],True)
        result=self.s.decide_join("admin",req["id"],True)
        self.assertEqual(result["status"],"approved")
        self.assertEqual(self.db.profiles[("org-1","outsider")]["role"],"member")

    def test_invitation_token_is_only_returned_once_hashed_at_rest_and_one_use(self):
        inv=self.s.invite("admin","org-1","person@example.org","viewer")
        token=inv.pop("token")
        stored=self.db.invitations[inv["id"]]
        self.assertNotEqual(stored["token_hash"],token)
        self.assertNotIn(token,str(self.db.audit_events)+str(self.db.outbox))
        accepted=self.s.accept("invitee",True,"PERSON@example.org",token)
        self.assertEqual(accepted["status"],"accepted")
        with self.assertRaises(HTTPException):self.s.accept("invitee",True,"person@example.org",token)
        self.assertEqual(self.db.profiles[("org-1","invitee")]["role"],"viewer")

    def test_owner_transfer_only_from_current_owner_and_admin_cannot_escalate(self):
        self.s.member_patch("admin","org-1","member",role="viewer")
        with self.assertRaises(HTTPException):self.s.member_patch("admin","org-1","member",role="owner")
        with self.assertRaises(HTTPException):self.s.transfer("admin","org-1","member")
        self.s.transfer("owner","org-1","member")
        self.assertEqual(self.db.profiles[("org-1","member")]["role"],"owner")
        self.assertEqual(self.db.profiles[("org-1","owner")]["role"],"admin")

    def test_routes_require_bearer_and_never_trust_client_email_verification(self):
        verifier=StaticTokenVerifier({"token":"owner"}); app=FastAPI();app.include_router(build_onboarding_router(self.s,None,verifier));c=TestClient(app)
        self.assertEqual(c.get("/api/v1/onboarding/organizations").status_code,401)
        headers={"Authorization":"Bearer token"}
        self.assertEqual(c.get("/api/v1/onboarding/organizations",headers=headers).status_code,200)
        self.assertEqual(c.post("/api/v1/onboarding/invitations/fake/accept",headers=headers,json={"email":"a@b.org","email_verified":True}).status_code,403)

    def test_organization_request_requires_institutional_fields_and_prevents_duplicates(self):
        with self.assertRaises(HTTPException):
            self.s.create_org_request("requester", {"name": "Institute"})
        payload={"name":"Institute","organization_type":"research institute","country":"FR","city":"Lyon","industry":"metrology","professional_email":"contact@example.org","requester_name":"A User","requester_title":"Director"}
        created=self.s.create_org_request("requester",payload)
        self.assertEqual(created["country"],"FR")
        with self.assertRaises(HTTPException):self.s.create_org_request("requester",payload)

    def test_invitation_expiration_and_role_escalation_are_rejected(self):
        from datetime import timedelta
        invitation=self.s.invite("admin","org-1","person@example.org","member")
        self.s.s.invitations[invitation["id"]]["expires_at"]=(__import__("industrial_measurement_traceability.onboarding",fromlist=["now"]).now()-timedelta(seconds=1)).isoformat()
        with self.assertRaises(HTTPException):self.s.accept("invitee",True,"person@example.org",invitation["token"])
        with self.assertRaises(HTTPException):self.s.member_patch("admin","org-1","member",role="admin")

    def test_owner_deactivation_is_blocked_and_audit_records_transfers(self):
        with self.assertRaises(HTTPException):self.s.member_patch("owner","org-1","owner",active=False)
        self.s.transfer("owner","org-1","member")
        self.assertEqual(self.s.s.audit_events[-1]["action"],"ownership_transferred")

    def test_http_organization_request_and_mine_contract(self):
        verifier=StaticTokenVerifier({"token":"requester"});app=FastAPI();app.include_router(build_onboarding_router(self.s,None,verifier));client=TestClient(app)
        headers={"Authorization":"Bearer token"}
        payload={"name":"Research Lab","organization_type":"laboratory","country":"CA","city":"Montreal","industry":"traceability","professional_email":"office@example.org","requester_name":"R. Person","requester_title":"Director"}
        created=client.post("/api/v1/onboarding/organization-requests",headers=headers,json=payload)
        self.assertEqual(created.status_code,200,created.text)
        mine=client.get("/api/v1/onboarding/organization-requests/mine",headers=headers)
        self.assertEqual(mine.status_code,200)
        self.assertEqual(mine.json()[0]["name"],"Research Lab")

    def test_http_membership_request_preserves_public_message_field(self):
        verifier=StaticTokenVerifier({"token":"outsider"});app=FastAPI();app.include_router(build_onboarding_router(self.s,None,verifier));client=TestClient(app)
        response=client.post("/api/v1/onboarding/membership-requests", headers={"Authorization":"Bearer token"}, json={"organization_id":"org-1","message":"Équipe de recherche en expérimentation"})
        self.assertEqual(response.status_code,200,response.text)
        self.assertEqual(response.json()["relationship"],"Équipe de recherche en expérimentation")

    def test_self_approval_and_self_rejection_are_forbidden(self):
        # An admin who is also the requester must not decide their own request.
        self.db.seed_profile("admin-requester","org-1","admin")
        req=self.s.request_join("admin-requester","org-1") if False else None
        # request_join rejects active members; simulate the request directly.
        import uuid as _uuid
        from industrial_measurement_traceability.onboarding import stamp as _stamp
        req={"id":str(_uuid.uuid4()),"organization_id":"org-1","requester_id":"admin-requester","relationship":"","status":"pending","created_at":_stamp()}
        self.db.join_requests[req["id"]]=req
        for approve in (True,False):
            with self.assertRaises(HTTPException) as caught:
                self.s.decide_join("admin-requester",req["id"],approve)
            self.assertEqual(caught.exception.status_code,403)
            self.assertEqual(caught.exception.detail["error"],"self_approval_forbidden")
        self.assertEqual(self.db.join_requests[req["id"]]["status"],"pending")
        # Another admin can still decide.
        result=self.s.decide_join("admin",req["id"],True)
        self.assertEqual(result["status"],"approved")

    def test_pending_membership_list_is_admin_scoped_and_org_isolated(self):
        self.db.organizations["org-2"]={"id":"org-2","name":"Other"}
        self.db.seed_profile("admin2","org-2","admin")
        self.s.request_join("outsider","org-1")
        self.s.request_join("outsider2","org-2")
        pending=self.s.list_membership_requests(actor_user_id="admin",organization_id="org-1")
        self.assertEqual([r["requester_id"] for r in pending],["outsider"])
        # Viewer/member of org-1 cannot list pending requests.
        with self.assertRaises(HTTPException) as caught:
            self.s.list_membership_requests(actor_user_id="member",organization_id="org-1")
        self.assertEqual(caught.exception.status_code,403)
        # Admin of org-2 cannot see org-1 requests.
        with self.assertRaises(HTTPException):
            self.s.list_membership_requests(actor_user_id="admin2",organization_id="org-1")
        # Non-member outsider cannot list either.
        with self.assertRaises(HTTPException):
            self.s.list_membership_requests(actor_user_id="outsider",organization_id="org-1")

    def test_http_pending_endpoint_requires_org_and_admin(self):
        self.s.request_join("outsider","org-1")
        verifier=StaticTokenVerifier({"token-admin":"admin","token-member":"member","token-outsider":"outsider"})
        app=FastAPI();app.include_router(build_onboarding_router(self.s,None,verifier));client=TestClient(app)
        ok=client.get("/api/v1/onboarding/membership-requests/pending?organization_id=org-1",headers={"Authorization":"Bearer token-admin"})
        self.assertEqual(ok.status_code,200,ok.text)
        self.assertEqual([r["requester_id"] for r in ok.json()],["outsider"])
        denied=client.get("/api/v1/onboarding/membership-requests/pending?organization_id=org-1",headers={"Authorization":"Bearer token-member"})
        self.assertEqual(denied.status_code,403)
        missing=client.get("/api/v1/onboarding/membership-requests/pending",headers={"Authorization":"Bearer token-admin"})
        self.assertEqual(missing.status_code,422)

    def test_viewer_cannot_decide_membership_request(self):
        self.db.seed_profile("viewer1","org-1","viewer")
        req=self.s.request_join("outsider","org-1")
        with self.assertRaises(HTTPException) as caught:
            self.s.decide_join("viewer1",req["id"],True)
        self.assertEqual(caught.exception.status_code,403)

if __name__=="__main__": unittest.main()
