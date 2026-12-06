# Python and FastAPI Project Structure

Keep the FastAPI entry point separate from database connection code. Store generated application metadata in a JSON configuration file and keep the SQLite schema in a SQL file. Use a dedicated `backend` package with an `__init__.py` file so imports work consistently when tests run from the project root.

Use pathlib for filesystem paths instead of assuming the current working directory. Create the database directory before opening a SQLite file. Keep runtime data such as the SQLite database out of the source-file manifest. Pin broad compatible dependency ranges in `requirements.txt` and document the supported Python version and run commands in README.md.
