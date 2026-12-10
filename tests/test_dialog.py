"""Regression tests for dialog."""
from tests.desk import Desk


class DialogTests(Desk):
    def test_inherits_only_current_topic(self):
        body={"audience":"staff","at":1800000000}
        session=self.call("start-inquiry",body,"operator")["session"]
        first=self.call("ask-office",{**body,"session":session,"question":"travel claim"}, "operator")
        self.assertEqual(first["state"],"answered")
        self.assertEqual(first["topic"],"travel claim")
        second=self.call("ask-office",{"session":session,"question":"deadline?",
                          "at":1800000001,"follow_up":1,"expected_turn":1},"operator")
        self.assertEqual(second["turn"],2)
        self.assertEqual(second["state"],"answered")
        self.assertEqual(second["evidence"][0]["source"]["version"],1)

    def test_degrades_after_grant_revocation(self):
        body={"audience":"staff","at":1800000000}
        session=self.call("start-inquiry",body,"operator")["session"]
        first=self.call("ask-office",{**body,"session":session,"question":"travel claim"},"operator")
        self.assertTrue(first["evidence"])
        self.call("change-office-access",{"department":"campus-office","principal":"operator","action":"revoke",
                  "at":1800000001,"expected":1},"admin")
        second=self.call("ask-office",{"session":session,"question":"deadline?","follow_up":1,
                          "at":1800000002,"expected_turn":1},"operator")
        self.assertEqual(second["state"],"context_changed")
        self.assertIsNone(second["answer"])
        self.assertEqual(second["evidence"],[])
        records=self.call("inquiry-history",{"session":session,"at":1800000002},"operator")
        self.assertEqual(records["items"][1]["evidence"][0]["reason"],"access_changed")
        self.assertNotIn("source",records["items"][1]["evidence"][0])

    def test_rejects_other_role_conversation(self):
        body={"audience":"staff","at":1800000000}
        session=self.call("start-inquiry",body,"operator")["session"]
        use={"session":session,"question":"travel claim","at":1800000001}
        self.rejects("not_found","ask-office",use,"viewer",404)
        self.rejects("not_found","inquiry-history",use,"admin",404)
        history=self.call("inquiry-history",use,"operator")
        self.assertEqual(history["items"],[])

    def test_rejects_reusing_a_turn_number(self):
        session=self.call("start-inquiry",{"audience":"staff","at":1800000000})["session"]
        body={"session":session,"question":"hall booking","expected_turn":0,"at":1800000001}
        result=self.call("ask-office",body)
        self.assertEqual(result["turn"],1)
        self.rejects("turn_revision","ask-office",body)
        self.assertEqual(len(self.call("inquiry-history",body)["items"]),1)

    def test_rejects_questions_at_session_end(self):
        body={"audience":"staff","at":1800000000,"minutes":1}
        timebox=self.call("start-inquiry",body)
        before={"session":timebox["session"],"question":"hall booking","at":timebox["expires"]-1}
        self.assertEqual(self.call("ask-office",before)["state"],"answered")
        self.rejects("session_closed","ask-office",{**before,"at":timebox["expires"]})

    def test_asks_for_context_without_prior_evidence(self):
        session=self.call("start-inquiry",{"audience":"staff","at":1800000000})["session"]
        body={"session":session,"question":"and when?","follow_up":1,"at":1800000000}
        result=self.call("ask-office",body)
        self.assertEqual(result["state"],"needs_context")
        self.assertIsNone(result["topic"])
        self.assertEqual(result["evidence"],[])
        self.assertEqual(result["turn"],1)

    def test_returns_multiple_valid_conflicting_clauses(self):
        card={"code":"HALL-8","department":"facilities","title":"Hall interim rule","visibility":"campus"}
        self.call("register-circular",card,"admin")
        draft=self.call("draft-circular",{"code":"HALL-8","starts":1799999990,"ends":1800010000},"operator")
        key={"code":"HALL-8","version":draft["version"]}
        self.call("write-clause",{**key,"number":1,"subject":"hall booking","audience":"all","locale":"en",
                  "statement":"Hall booking closes before ten."},"operator")
        self.call("sign-circular",key,"admin")
        session=self.call("start-inquiry",{"audience":"staff","at":1800000000})["session"]
        result=self.call("ask-office",{"session":session,"question":"hall booking","at":1800000001})
        self.assertEqual(result["state"],"multiple_clauses")
        self.assertIsNone(result["answer"])
        self.assertEqual({link["source"]["code"] for link in result["evidence"]},{"HALL-7","HALL-8"})

    def test_degrades_followup_when_document_switches_before_the_next_turn(self):
        clock=1800000000
        request={"question":"travel claim","at":clock}
        opened=self.call("start-inquiry",{"audience":"staff","at":clock},"operator")
        body={**request,"session":opened["session"]}
        first=self.call("ask-office",body,"operator")
        self.assertEqual(first["state"],"answered")
        header={"code":"TRV-12","starts":clock+50,"ends":clock+500}
        draft=self.call("draft-circular",header,"operator")
        key={"code":"TRV-12","version":draft["version"]}
        self.call("write-clause",{
            **key,"number":1,"subject":"travel claim","audience":"staff",
            "locale":"en","statement":"Travel claims are submitted within five days.",
        },"operator")
        self.call("sign-circular",key,"admin")
        follow=self.call("ask-office",{
            **body,"question":"when?","follow_up":1,"expected_turn":1,"at":clock+50,
        },"operator")
        self.assertEqual(follow["state"],"context_changed")
        self.assertIsNone(follow["answer"])
        self.assertEqual(follow["evidence"],[])
        reissued=self.call("ask-office",{**body,"expected_turn":2,"at":clock+51},"operator")
        self.assertEqual(reissued["evidence"][0]["source"]["version"],2)
        self.assertEqual(reissued["answer"],"Travel claims are submitted within five days.")
