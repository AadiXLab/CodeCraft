# FastAPI CRUD and REST API Patterns

FastAPI endpoints should use explicit HTTP methods and clear response contracts. A successful resource-creation endpoint should return HTTP 201 Created. Read endpoints normally return HTTP 200. A missing resource should return HTTP 404, and invalid request data should return HTTP 422. Keep route handlers small and delegate persistence work to focused functions.

CODECRAFT_POLICY: rest_create_status_201

For collection endpoints, support bounded pagination with `limit` and `offset`; never allow an unbounded client-controlled result size. Validate request bodies before writing to the database. Return JSON objects with stable field names so a browser client can render records consistently. Use a health endpoint for local process checks and expose OpenAPI documentation for development.

When defining API paths, use predictable resource names such as `/api/expenses` and `/api/expenses/{expense_id}`. Keep create, list, read, update and delete semantics consistent across generated resources.
