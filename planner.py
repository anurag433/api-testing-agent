from llm import LLMService
from schemas import TestPlan
from prompts import SYSTEM_PROMPT, build_test_prompt

class TestPlanner:
    def __init__(self, llm: LLMService):
        self.llm = llm 

    def generate_test_cases(self, method, path, requirements, number_of_tests= 5):

        method = method.upper().strip()
        if method not in ["GET", "POST", "PUT", "PATCH", "DELETE"]:
            raise ValueError ("Unsupported HTTP method")

        if not path.startswith("/") or path.startswith("//"):
            raise ValueError("Provide a relative API path.")

        if not requirements.strip():
            raise ValueError("API requirements cannot be empty.")

        if not 1 <= number_of_tests <= 8:
            raise ValueError("Generate between 1 and 8 tests.")

        prompt = build_test_prompt(
            method=method,
            path=path,
            requirements=requirements,
            number_of_tests=number_of_tests
        )

        response = self.llm.generate(
            prompt=prompt,
            system_instruction=SYSTEM_PROMPT,
            response_schema=TestPlan.model_json_schema()
        )

        test_plan = TestPlan.model_validate_json(
            response["text"]
        )

        if len(test_plan.test_cases) > number_of_tests:
            raise ValueError("AI generated too many tests.")

        for test in test_plan.test_cases:

            if test.method != method or test.path != path:
                raise ValueError(
                    "AI generated a test outside the requested endpoint."
                )

            reference = test.requirement_ref.strip()

            if not reference or reference not in requirements:
                raise ValueError(
                    f"{test.test_id}: Invalid requirement reference."
                )

        return {
            "test_plan": test_plan,
            "metrics": response
        }

        
