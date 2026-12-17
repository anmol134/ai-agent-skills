# AROCE RD019 | development candidate
RD019 is based on the pinned, private RD018 archive. It retains opt-in single-file keyword search. It fixes insufficient-budget continuation across the shared ranked, portable and keyword render paths. A budget-only placeholder is not an already retrieved passage. The returned cursor now points to the first unread match; continued use of the same budget can return the same cursor.

The default prompt policy, native-first model selection, explicit retrieval scope, command permissions, database schema and optional provider integration are unchanged. The optional Codex provider remains experimental. This archive is not a public or promoted stable release; exact-artifact test and platform details are in its separate validation evidence. RD017 documentation refers to a historical candidate, not this artifact.

Rollback: use the preserved earlier checkout; no database migration is performed by the RD019 search change.
