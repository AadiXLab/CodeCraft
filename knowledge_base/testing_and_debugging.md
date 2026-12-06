# Testing and Debugging Generated Applications

Test generated code at several levels. Syntax checks catch invalid Python before imports. Database tests should execute the generated DDL in an in-memory SQLite database and check integrity and foreign-key constraints. API smoke tests should cover health, metadata and at least one create/list/update/delete flow where the schema permits it.

Keep the generated application's pytest configuration separate from the parent CodeCraft repository so nested tests are not collected accidentally. Run subprocesses with a fixed command, a known working directory and a timeout. Capture stdout and stderr for debugging. Do not execute arbitrary commands supplied by a language model or end user.
