# SQLite Search, Foreign Keys and Indexing

SQLite connections should enable foreign-key enforcement with `PRAGMA foreign_keys = ON`. Use SQL placeholders and bound parameters for every user-provided value. Do not concatenate user input into SQL statements. Identifiers such as table and column names must come from validated application metadata and be quoted separately.

CODECRAFT_POLICY: sqlite_index_search_fields

When a generated application repeatedly searches text columns, consider creating indexes for the searchable columns. Indexes can improve equality and prefix-oriented lookups, though a leading-wildcard `LIKE` search may not fully use a conventional B-tree index. Avoid creating duplicate indexes when an equivalent index is already defined. Keep the schema reproducible in a checked-in SQL file and verify it against an in-memory database before running the application.

Use transactions for related writes, roll back after errors and preserve primary-key/foreign-key constraints. Store timestamps and dates in a consistent ISO-8601 representation for a small SQLite application.
