"""Regression tests for archive."""
from tests.desk import Desk


class ArchiveTests(Desk):
    def test_lists_initial_release(self):
        state=self.call("circular-history",{"code":"TRV-12","at":1800000000},"admin")
        self.assertEqual(state["circular"]["department"],"campus-office")
        self.assertEqual(state["active"],1)
        self.assertEqual(state["versions"][0]["clauses"],3)
        self.assertEqual(state["versions"][0]["state"],"released")

    def test_rejects_publishing_without_clauses(self):
        data={"code":"TRV-12","starts":1800000100,"ends":1800000300}
        draft=self.call("draft-circular",data,"operator")
        self.assertEqual(draft["parent"],1)
        self.rejects("missing_clause","sign-circular",{"code":"TRV-12","version":draft["version"]},"admin")
        visible=self.call("circular-history",{"code":"TRV-12","at":data["starts"]},"admin")
        self.assertEqual(visible["active"],1)
        self.assertEqual(visible["versions"][0]["state"],"draft")

    def test_rejects_live_clause_write(self):
        body={"code":"TRV-12","version":1,"number":1,"subject":"parking","audience":"all","locale":"en","statement":"A replacement."}
        self.rejects("signed_version","write-clause",body,"operator")
        self.assertEqual(self.call("circular-history",{"code":"TRV-12","at":1800000000},"admin")["versions"][0]["clauses"],3)

    def test_future_release_activates_at_exact_boundary(self):
        body={"code":"TRV-12","starts":1800000100,"ends":1800100000}
        draft=self.call("draft-circular",body,"operator")
        key={"code":"TRV-12","version":draft["version"]}
        clause={"subject":"travel","number":1,"audience":"staff","locale":"en","statement":"Travel claim needs signed authorization."}
        self.call("write-clause",{**key,**clause},"operator")
        self.call("sign-circular",key,"admin")
        before=self.call("circular-history",{"code":"TRV-12","at":body["starts"]-1},"admin")
        after=self.call("circular-history",{"code":"TRV-12","at":body["starts"]},"admin")
        self.assertEqual((before["active"],after["active"]),(1,2))
        self.assertEqual(after["versions"][0]["clauses"],1)

    def test_degrades_withdrawn_revision_without_fallback(self):
        header={"code":"TRV-12","starts":1800000100,"ends":1800100000}
        draft=self.call("draft-circular",header,"operator")
        key={"code":"TRV-12","version":draft["version"]}
        clause={"number":1,"subject":"travel","audience":"all","locale":"en","statement":"Travel requires an itinerary."}
        self.call("write-clause",{**key,**clause},"operator")
        self.call("sign-circular",key,"admin")
        self.call("withdraw-circular",key,"admin")
        result=self.call("circular-history",{"code":"TRV-12","at":header["starts"]},"admin")
        self.assertIsNone(result["active"])
        self.assertEqual([r["state"] for r in result["versions"]],["withdrawn","released"])

    def test_rejects_operator_withdrawal(self):
        version={"code":"TRV-12","version":1}
        self.rejects("forbidden","withdraw-circular",version,"operator",403)
        result=self.call("circular-history",{"code":"TRV-12","at":1800000000},"admin")
        self.assertEqual(result["active"],1)

    def test_rejects_releasing_parallel_draft_after_new_signature(self):
        header={"code":"TRV-12","starts":1800001000,"ends":1800100000}
        drafts=[self.call("draft-circular",{**header,"starts":header["starts"]+index},"operator") for index in range(2)]
        for draft in drafts:
            key={"code":"TRV-12","version":draft["version"]}
            self.call("write-clause",{**key,"number":1,"subject":"travel","audience":"staff","locale":"en","statement":"Complete a trip form."},"operator")
        self.call("sign-circular",{"code":"TRV-12","version":drafts[0]["version"]},"admin")
        self.rejects("stale_parent","sign-circular",{"code":"TRV-12","version":drafts[1]["version"]},"admin")
