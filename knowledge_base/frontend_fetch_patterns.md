# Browser Forms and Fetch API Patterns

Use semantic HTML forms with associated labels and appropriate input types. Keep API calls in a small helper that checks `response.ok` before parsing the response. Display useful error messages instead of silently ignoring failed requests. Encode path parameters and query parameters with browser URL utilities.

For list pages, use a search input and request bounded results from the API. After create, update or delete operations, refresh the displayed list and dashboard counts. Show a visible loading state while requests are pending and a simple empty state when no records exist. Keep HTML structure, CSS styling and JavaScript behavior in separate files.

Treat browser-side validation as a usability aid only; the backend must validate all incoming values independently.
