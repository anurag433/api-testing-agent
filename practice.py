import json

from schemas import TestCase, TestPlan

from openapi_parser import OpenAPIParser

from validator import ContractValidator


parser = OpenAPIParser("openapi.yaml")

contract = parser.get_operation(
    "POST",
    "/api/todos/"
)


def create_test(
    test_id,
    body,
    category,
    expected_status
):

    return TestCase(

        test_id=test_id,

        name=f"Practice test {test_id}",

        method="POST",

        path="/api/todos/",

        category=category,

        body_json=json.dumps(body),

        expected_status=expected_status,

        requirement_ref="Practice fixture",

        description="Testing the local validator."
    )


test_plan = TestPlan(

    test_cases=[

        create_test(
            "TC-001",
            {
                "title": "Learn AI",
                "priority": 1
            },
            "boundary",
            201
        ),

        create_test(
            "TC-002",
            {
                "title": "Learn AI",
                "priority": 11
            },
            "boundary",
            400
        ),

        create_test(
            "TC-003",
            {
                "title": "Learn AI",
                "priority": 15
            },
            "positive",
            201
        ),

        create_test(
            "TC-004",
            {
                "priority": 11,
                "title": "Learn AI"
            },
            "negative",
            400
        ),

        create_test(
            "TC-005",
            {
                "title": "Learn AI",
                "priority": 0
            },
            "boundary",
            None
        )
    ],

    warnings=[]
)


validator = ContractValidator(

    contract=contract,

    status_policy={
        "valid": 201,
        "invalid": 400
    },

    non_blank_fields=["title"]
)


report = validator.review_plan(test_plan)

print(json.dumps(report, indent=4))