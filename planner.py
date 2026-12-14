import json

from pydantic import ValidationError
from llm import LLMService
from schemas import TestCase, TestPlan
from prompts import SYSTEM_PROMPT, build_test_prompt, RECOVERY_RULES

class TestPlanner:
    MAX_ATTEMPTS = 3
    def __init__(self, llm: LLMService):
        self.llm = llm

    @staticmethod
    def _reference_map(requirements, contract):
        """Create stable IDs for source facts, including their JSON paths."""
        facts = []

        def visit(value, path):
            if isinstance(value, dict):
                for key, child in value.items():
                    visit(child, f"{path}.{key}" if path else key)
            elif isinstance(value, list) and any(
                isinstance(item, (dict, list)) for item in value
            ):
                for index, child in enumerate(value):
                    visit(child, f"{path}[{index}]")
            else:
                facts.append(f"{path}: {json.dumps(value, ensure_ascii=False)}")

        if contract is not None:
            visit(contract, "")
        else:
            facts = [line.strip() for line in requirements.splitlines()
                     if line.strip()]

        return {f"R{i:03d}": fact for i, fact in enumerate(facts, 1)}

    @staticmethod
    def _read_only_fields(contract):
        schema = contract.get("request_schema") or {}
        if not isinstance(schema, dict):
            return set()
        return {name for name, field in schema.get("properties", {}).items()
                if isinstance(field, dict) and field.get("readOnly") is True}

    @staticmethod
    def _error_message(error):
        if isinstance(error, ValidationError):
            return "; ".join(
                f"{'.'.join(map(str, item['loc']))}: {item['msg']}"
                for item in error.errors(include_input=False, include_url=False)
            )
        return str(error)

    def generate_test_cases(self, method, path, requirements, number_of_tests=5):
        method = method.upper().strip()
        if method not in ["GET", "POST", "PUT", "PATCH", "DELETE"]:
            raise ValueError("Unsupported HTTP method")
        if not path.startswith("/") or path.startswith("//"):
            raise ValueError("Provide a relative API path.")
        if not requirements.strip():
            raise ValueError("API requirements cannot be empty.")
        if not 1 <= number_of_tests <= 8:
            raise ValueError("Generate between 1 and 8 tests.")
            
        try:
            parsed = json.loads(requirements)
        except json.JSONDecodeError:
            parsed = None
        contract = parsed if isinstance(parsed, dict) else None

        if contract is not None and method in {"POST", "PUT", "PATCH", "DELETE"}:
            if contract.get("request_schema") is None:
                warning = (f"{method} {path}: No JSON request schema is documented. "
                           "No write-operation tests generated. Complete the API "
                           "documentation or explicitly support bodyless operations later.")
                print(warning)
                return {
                    "test_plan": TestPlan(test_cases=[], warnings=[warning]),
                    "metrics": {
                        "text": "", "model": getattr(self.llm, "model", "Unknown"),
                        "latency": 0.0, "input_tokens": 0, "output_tokens": 0,
                        "total_tokens": 0, "attempts": 0
                    }
                }

        references = self._reference_map(requirements, contract)
        if not references:
            raise ValueError("No requirement references available.")
        catalog = "\n".join(f"{key}: {fact}" for key, fact in references.items())

        
        prompt = build_test_prompt(
            method=method, path=path, requirements=requirements,
            number_of_tests=number_of_tests
        )
        prompt += "\n\nREFERENCE IDS (choose one exact ID):\n" + catalog
        system_prompt = SYSTEM_PROMPT + "\n" + RECOVERY_RULES

        response_schema = TestPlan.model_json_schema()
        definition = response_schema.get("$defs", {}).get("TestCase", {})
        ref_schema = definition.get("properties", {}).get("requirement_ref")
        if ref_schema is not None and len(references) <= 200:
            ref_schema["enum"] = list(references)

        read_only = self._read_only_fields(contract or {})
        documented_statuses = set((contract or {}).get("responses", {}))
        feedback = ""
        best = None
        totals = dict.fromkeys(("input_tokens", "output_tokens", "total_tokens"), 0)
        total_latency = 0.0

        for attempt in range(1, self.MAX_ATTEMPTS + 1):
            print(f"Generation attempt {attempt}/{self.MAX_ATTEMPTS}")

            response = self.llm.generate(
                prompt=prompt + feedback,
                system_instruction=system_prompt,
                response_schema=response_schema
            )
            total_latency += response.get("latency", 0)
            for key in totals:
                value = response.get(key)
                totals[key] = (totals[key] + value
                               if totals[key] is not None and value is not None
                               else None)

            accepted, issues, warnings = [], [], []
            seen_ids = set()
            try:
                raw = json.loads(response["text"])
                if (not isinstance(raw, dict)
                        or set(raw) != {"test_cases", "warnings"}
                        or not isinstance(raw["test_cases"], list)
                        or not isinstance(raw["warnings"], list)
                        or not all(isinstance(w, str) for w in raw["warnings"])):
                    raise ValueError("Expected test_cases and warnings lists.")
                warnings = list(raw["warnings"])

                for index, item in enumerate(raw["test_cases"], 1):
                    try:
            
                        test = TestCase.model_validate(item)
                        if test.method != method or test.path != path:
                            raise ValueError("Test is outside the selected operation.")
                        if test.test_id in seen_ids:
                            raise ValueError("Duplicate test ID.")
                        if test.requirement_ref not in references:
                            raise ValueError("Use an exact supplied reference ID.")
                        if len(accepted) >= number_of_tests:
                            raise ValueError("Too many generated tests.")

                        body = test.body
                        if body is not None and not isinstance(body, dict):
                            raise ValueError("Request body must be a JSON object.")
                        json.dumps(body, allow_nan=False)
                        if body is not None and read_only.intersection(body):
                            raise ValueError("Request contains a response-only field.")
                        if (contract is not None
                                and contract.get("request_schema") is None
                                and body is not None):
                            raise ValueError("Request body is undocumented.")
                        update = {"requirement_ref": references[test.requirement_ref]}
                        if (contract is not None and test.expected_status is not None
                                and str(test.expected_status) not in documented_statuses):
                            warnings.append(
                                f"{test.test_id}: Undocumented expected HTTP status "
                                f"{test.expected_status}; changed to unknown for review."
                            )
                            update["expected_status"] = None
                    
                        data = test.model_dump()
                        data.update(update)
                        test = TestCase.model_validate(data)
                        seen_ids.add(test.test_id)
                        accepted.append(test)
                    except (ValidationError, ValueError, TypeError) as error:
                        issues.append(f"Test {index}: {self._error_message(error)}")
            except (ValueError, TypeError) as error:
                issues.append(f"Invalid test plan: {self._error_message(error)}")

            print(f"Accepted {len(accepted)} candidates; {len(issues)} validation issues.")
            candidate = (accepted, warnings, issues, response)

            if best is None or (len(accepted), -len(issues)) > (len(best[0]), -len(best[2])):
                best = candidate

            if not issues and (accepted or warnings):
                break
            feedback = ("\n\nCorrect these issues in a fresh complete test plan:\n"
                        + "\n".join(issues[:10] or ["No candidates or explanation returned."]))

        tests, warnings, issues, response = best
        warnings = list(warnings)
        warnings.extend(f"Discarded candidate: {issue}" for issue in issues)
        if len(tests) < number_of_tests:
            warnings.append(f"Returning {len(tests)} of {number_of_tests} requested tests.")
        if not tests:
            warnings.append("No valid test candidates. Nothing is ready for execution.")

        test_plan = TestPlan(test_cases=tests, warnings=warnings)
        metrics = dict(response, **totals, latency=round(total_latency, 2), attempts=attempt)
        return {"test_plan": test_plan, "metrics": metrics}
