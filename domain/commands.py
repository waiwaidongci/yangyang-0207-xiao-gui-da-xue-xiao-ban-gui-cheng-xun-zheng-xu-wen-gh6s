"""Expose the business operations through the CLI and authenticated JSON transport."""
from domain import archive, grants, retrieval, citations, dialog

ALL = ("viewer", "operator", "admin")
TEAM = ("operator", "admin")
ADMIN = ("admin",)

OPERATIONS = {
    'register-circular': (archive.register, ADMIN),
    'draft-circular': (archive.draft, TEAM),
    'write-clause': (archive.add_clause, TEAM),
    'sign-circular': (archive.publish, ADMIN),
    'withdraw-circular': (archive.withdraw, ADMIN),
    'circular-history': (archive.ledger, ADMIN),
    'change-office-access': (grants.change, ADMIN),
    'my-office-access': (grants.own_scope, ALL),
    'office-access-history': (grants.history, ADMIN),
    'find-clauses': (retrieval.search, ALL),
    'my-clause-history': (retrieval.run_history, ALL),
    'visible-clause-counts': (retrieval.coverage, ALL),
    'bookmark-clause': (citations.produce, ALL),
    'open-bookmark': (citations.inspect, ALL),
    'my-bookmarks': (citations.active_bookmarks, ALL),
    'check-citations': (citations.validate_bundle, ALL),
    'start-inquiry': (dialog.create, ALL),
    'ask-office': (dialog.ask, ALL),
    'inquiry-history': (dialog.history, ALL),
    'close-inquiry': (dialog.close, ALL),
    'office-renewal-queue': (grants.renewal_queue, ADMIN),
    'office-access-matrix': (grants.access_matrix, ADMIN),
    'office-topic-prefix': (retrieval.suggestions, ALL),
    'office-language-options': (retrieval.language_options, ALL),
    'bookmark-health': (citations.bookmark_health, ALL),
    'refresh-bookmark': (citations.refresh_same_clause, ALL),
}

NO_REPLAY = frozenset(OPERATIONS)

worker_once = dialog.archive_expired
