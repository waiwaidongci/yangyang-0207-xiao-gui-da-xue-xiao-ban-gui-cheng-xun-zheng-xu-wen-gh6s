"""Regression tests for citations."""
from tests.desk import Desk


class CitationsTests(Desk):
    def test_opens_current_citation(self):
        body={"question":"travel claim deadlines","at":1800000000}
        first=self.call("bookmark-clause",body,"operator")
        current=self.call("open-bookmark",{"citation":first["citation"],"at":1800000001},"operator")
        self.assertEqual(first["source"],current["source"])
        self.assertEqual(current["source"]["code"],"TRV-12")
        self.assertEqual(current["source"]["version"],1)
        self.assertNotEqual(current["as_of"],first["as_of"])

    def test_rejects_citation_on_other_role(self):
        body={"question":"travel claim deadlines","at":1800000000}
        first=self.call("bookmark-clause",body,"operator")
        self.rejects("not_found","open-bookmark",{"citation":first["citation"],"at":1800000000},"viewer",404)
        self.assertEqual(self.call("my-bookmarks",{"at":1800000000})["items"],[])

    def test_degrades_old_citation_after_regrant(self):
        body={"question":"travel claim deadlines","at":1800000000}
        first=self.call("bookmark-clause",body,"operator")
        change={"department":"campus-office","principal":"operator","at":1800000001}
        self.call("change-office-access",{**change,"action":"revoke","expected":1},"admin")
        self.call("change-office-access",{**change,"action":"grant","expected":2,
                  "starts":1800000001,"ends":1800000020},"admin")
        recheck=self.call("open-bookmark",{"citation":first["citation"],"at":1800000001},"operator")
        self.assertEqual(recheck["reason"],"access_changed")
        self.assertNotIn("source",recheck)
        self.assertEqual(self.call("bookmark-clause",{**body,"at":1800000001},"operator")["state"],"current")

    def test_degrades_after_signed_withdrawal(self):
        book=self.call("bookmark-clause",{"question":"hall booking","at":1800000000})
        self.call("withdraw-circular",{"code":"HALL-7","version":1},"admin")
        state=self.call("open-bookmark",{"citation":book["citation"],"at":1800000001})
        self.assertEqual(state["state"],"invalid")
        self.assertEqual(state["reason"],"circular_changed")
        self.assertNotIn("source",state)

    def test_rejects_absent_result_ordinal(self):
        request={"question":"hall booking","at":1800000000,"ordinal":10}
        self.rejects("no_match","bookmark-clause",request,"viewer",404)
        self.assertEqual(self.call("my-bookmarks",{"at":1800000000})["items"],[])

    def test_validates_deduped_bundle(self):
        request={"question":"hall booking","at":1800000000}
        first=self.call("bookmark-clause",request)
        second=self.call("bookmark-clause",request)
        keys=[first["citation"],second["citation"],first["citation"]]
        result=self.call("check-citations",{"citations":keys,"at":1800000001})
        self.assertTrue(result["valid"])
        self.assertEqual([item["citation"] for item in result["results"]],keys[:2])
        self.assertTrue(all(item["source"]["number"]==1 for item in result["results"]))

    def test_degrades_serialized_bookmark_without_statement(self):
        request={"question":"hall booking","at":1800000000}
        book=self.call("bookmark-clause",request)
        self.call("withdraw-circular",{"code":"HALL-7","version":1},"admin")
        result=self.call("my-bookmarks",{"at":1800000001})
        self.assertEqual(result["items"],[
            {"citation":book["citation"],"state":"invalid","reason":"circular_changed"},
        ])

    def test_summarizes_bookmark_invalidity_without_excerpt(self):
        clock=1800000000
        self.call("bookmark-clause",{"question":"hall booking","at":clock},"operator")
        self.call("bookmark-clause",{"question":"travel claim","at":clock},"operator")
        self.call("change-office-access",{"department":"campus-office","principal":"operator",
                  "expected":1,"action":"revoke","at":clock+1},"admin")
        health=self.call("bookmark-health",{"at":clock+1},"operator")
        self.assertEqual(health,{"as_of":clock+1,"valid":1,"total":2,
                                 "by_status":{"access_changed":1,"current":1}})

    def test_rejects_bookmark_refresh_before_grant_is_restored(self):
        clock=1800000000
        request={"question":"travel claim","at":clock}
        first=self.call("bookmark-clause",request,"operator")
        change={"department":"campus-office","principal":"operator","at":clock+1}
        self.call("change-office-access",{**change,"expected":1,"action":"revoke"},"admin")
        new={**request,"citation":first["citation"],"at":clock+2}
        self.rejects("no_match","refresh-bookmark",new,"operator",404)
        self.call("change-office-access",{**change,"expected":2,"action":"grant",
                  "starts":clock+2,"ends":clock+3600},"admin")
        reissued=self.call("refresh-bookmark",new,"operator")
        self.assertTrue(reissued["changed"])
        self.assertNotEqual(reissued["citation"],first["citation"])
        self.assertEqual(reissued["source"],first["source"])
