"""Regression tests for grants."""
from tests.desk import Desk


class GrantsTests(Desk):
    def test_gives_only_authenticated_role_scope(self):
        body={"at":1800000000,"principal":"admin"}
        viewer=self.call("my-office-access",body)
        staff=self.call("my-office-access",body,"operator")
        self.assertEqual(viewer["principal"],"viewer")
        self.assertEqual(viewer["granted"],[])
        self.assertEqual(staff["granted"],[{"department":"campus-office","revision":1}])

    def test_rejects_stale_grant_revision(self):
        body={"department":"campus-office","principal":"operator","at":1800000000,"expected":1}
        revoked=self.call("change-office-access",{**body,"action":"revoke"},"admin")
        self.assertFalse(revoked["allowed"])
        self.assertEqual(revoked["revision"],2)
        self.rejects("grant_revision","change-office-access",{**body,"action":"grant"},"admin")
        view=self.call("office-access-history",body,"admin")
        self.assertEqual(view["events"][0]["action"],"revoke")
        self.assertFalse(view["allowed"])

    def test_honors_the_exact_grant_end(self):
        payload={"department":"campus-office","principal":"viewer","expected":0,
                 "action":"grant","at":1800000000,"starts":1800000005,"ends":1800000015}
        change=self.call("change-office-access",payload,"admin")
        self.assertFalse(change["allowed"])
        start=self.call("my-office-access",{"at":1800000005})
        end=self.call("my-office-access",{"at":1800000015})
        self.assertEqual(start["granted"],[{"department":"campus-office","revision":1}])
        self.assertEqual(end["granted"],[])

    def test_rejects_revoke_without_grant(self):
        payload={"department":"campus-office","principal":"viewer","expected":0,
                 "action":"revoke","at":1800000000}
        self.rejects("no_grant","change-office-access",payload,"admin")
        self.assertEqual(self.call("office-access-history",payload,"admin")["revision"],0)

    def test_rejects_reader_attempt_to_change_scope(self):
        payload={"department":"campus-office","principal":"viewer","expected":0,
                 "action":"grant","at":1800000000,"starts":1800000000,"ends":1800000100}
        self.rejects("forbidden","change-office-access",payload,"viewer",403)
        self.assertEqual(self.call("my-office-access",{"at":1800000000})["granted"],[])

    def test_records_independent_grant_revisions(self):
        base={"department":"campus-office","principal":"operator","at":1800000000}
        self.call("change-office-access",{**base,"expected":1,"action":"revoke"},"admin")
        self.call("change-office-access",{**base,"expected":2,"action":"grant",
                  "starts":1800000000,"ends":1800000050},"admin")
        journal=self.call("office-access-history",base,"admin")
        self.assertEqual(journal["revision"],3)
        self.assertEqual([row["action"] for row in journal["events"]],["grant","revoke","grant"])
        self.assertEqual(journal["range"],[1800000000,1800000050])

    def test_rejects_lapsed_permission_window(self):
        self.rejects("grant_window","change-office-access",{
            "department":"campus-office","principal":"viewer","expected":0,
            "action":"grant","at":1800000000,"starts":1799999970,"ends":1800000000,
        },"admin")
        self.assertEqual(self.call("my-office-access",{"at":1799999975})["granted"],[])

    def test_shows_only_grants_expiring_inside_queue_window(self):
        grant={"department":"campus-office","principal":"viewer","expected":0,"action":"grant",
               "at":1800000000,"starts":1800000000,"ends":1800003600}
        self.call("change-office-access",grant,"admin")
        report=self.call("office-renewal-queue",{"at":1800000000,"hours":1},"admin")
        self.assertEqual(report["pending"],[{
            "department":"campus-office","principal":"viewer","revision":1,
            "ends":1800003600,"remaining":3600,
        }])
        expires=self.call("office-renewal-queue",{"at":1800003600,"hours":1},"admin")
        self.assertEqual(expires["pending"],[])

    def test_confirms_scope_matrix_does_not_treat_public_as_grant(self):
        body={"department":"facilities","at":1800000000}
        one=self.call("office-access-matrix",body,"admin")
        two=self.call("office-access-matrix",{**body,"department":"campus-office"},"admin")
        self.assertEqual(one["restricted_records"],0)
        self.assertEqual(two["restricted_records"],1)
        self.assertTrue(all(not record["allowed"] for record in one["roles"]))
        self.assertEqual([role["allowed"] for role in two["roles"]],[False,True])
        self.assertEqual([role["revision"] for role in two["roles"]],[0,1])
