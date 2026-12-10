from schemas import TestCase

test = TestCase(
    test_id="TC-001",
    name="Create valid task",
    method="POST",
    path="/api/todos/",
    category="positive",
    body_json='{"title": "Learn AI", "priority": 5}',
    expected_status=201,
    requirement_ref="Valid requests return HTTP 201.",
    description="Verify successful task creation."
)

print(test.model_dump_json(indent=4))

print("\nParsed request body:")
print(test.body)

print("\nExpected status:")
print(test.expected_status)
