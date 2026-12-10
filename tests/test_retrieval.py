"""Regression tests for retrieval."""
from tests.desk import Desk


class RetrievalTests(Desk):
    def test_ranks_heading_and_clause_coverage(self):
        request={"question":"travel claim deadlines","at":1800000000,"audience":"staff"}
        result=self.call("find-clauses",request,"operator")
        self.assertEqual(result["state"],"matched")
        self.assertEqual(result["hits"][0]["subject"],"travel claim")
        self.assertGreater(result["hits"][0]["weight"],result["hits"][1]["weight"])
        self.assertEqual(result["hits"][0]["version"],1)
        self.assertEqual(result["hits"][0]["grant_marker"],"campus-office:1")

    def test_degrades_on_punctuation_only(self):
        request={"question":"  ？！…  ","at":1800000000,"locale":"zh"}
        result=self.call("find-clauses",request)
        self.assertEqual(result["state"],"unreadable_question")
        self.assertEqual(result["hits"],[])
        stats=self.call("my-clause-history",{"at":1800000000})
        self.assertEqual(stats["items"][0]["token"],result["token"])
        self.assertEqual(stats["items"][0]["hit_count"],0)

    def test_does_not_disclose_restricted_term(self):
        request={"question":"reimbursement coded voucher","at":1800000000}
        viewer=self.call("find-clauses",request)
        office=self.call("find-clauses",request,"operator")
        self.assertEqual(viewer["hits"],[])
        self.assertEqual(viewer["state"],"no_evidence")
        self.assertTrue(office["hits"])
        self.assertEqual({item["code"] for item in office["hits"]},{"TRV-12"})

    def test_finds_chinese_compound_terms(self):
        request={"question":"报告厅开放预约","at":1800000000,"locale":"zh","audience":"student"}
        result=self.call("find-clauses",request)
        self.assertEqual(result["state"],"matched")
        self.assertEqual(result["hits"][0]["code"],"HALL-7")
        self.assertIn("预约",result["hits"][0]["matches"])
        self.assertEqual(result["hits"][0]["number"],2)

    def test_does_not_mix_student_with_staff(self):
        request={"question":"travel claim reimbursement voucher","at":1800000000}
        student=self.call("find-clauses",{**request,"audience":"student"},"operator")
        staff=self.call("find-clauses",{**request,"audience":"staff"},"operator")
        self.assertEqual(student["hits"],[])
        self.assertTrue(staff["hits"])
        self.assertTrue(all(item["audience"]=="staff" for item in staff["hits"]))

    def test_lists_only_own_recent_runs(self):
        now=1800000000
        body={"question":"hall booking","at":now}
        old=self.call("find-clauses",{**body,"at":now-1})
        new=self.call("find-clauses",body)
        self.call("find-clauses",{**body,"question":"travel claim"},"operator")
        history=self.call("my-clause-history",{"at":now,"limit":2})
        self.assertEqual([row["token"] for row in history["items"]],[new["token"],old["token"]])
        self.assertTrue(all("question" not in row for row in history["items"]))

    def test_deduplicates_visible_search_coverage(self):
        body={"at":1800000000,"locale":"en","audience":"staff"}
        viewer=self.call("visible-clause-counts",body)
        operator=self.call("visible-clause-counts",body,"operator")
        self.assertEqual(viewer["by_department"],{"facilities":1})
        self.assertEqual(operator["by_department"],{"campus-office":3,"facilities":1})
        self.assertEqual(viewer["locale"],"en")

    def test_does_not_suggest_restricted_topics(self):
        body={"prefix":"TRAVEL","at":1800000000,"audience":"staff"}
        public=self.call("office-topic-prefix",body)
        privileged=self.call("office-topic-prefix",body,"operator")
        self.assertEqual(public["suggestions"],[])
        expected=["travel approval","travel claim"]
        self.assertEqual([row["topic"] for row in privileged["suggestions"]],expected)
        self.assertEqual([row["clauses"] for row in privileged["suggestions"]],[1,1])

    def test_separates_language_menu_and_audience(self):
        body={"at":1800000000,"audience":"student"}
        student=self.call("office-language-options",body,"operator")
        staff=self.call("office-language-options",{**body,"audience":"staff"},"operator")
        self.assertEqual(student["options"],[
            {"locale":"en","clauses":1,"circulars":1},
            {"locale":"zh","clauses":1,"circulars":1},
        ])
        self.assertEqual(staff["options"],[{"locale":"en","clauses":4,"circulars":2}])
