import json

from pathlib import Path

from llm import LLMService
from planner import TestPlanner
from openapi_parser import OpenAPIParser
from validator import ContractValidator
from http_executor import HTTPExecutor
from response_validator import validate_execution

def read_documented_status(prompt, responses):
    """Accept a documented HTTP status, or Enter to skip."""
    while True:
        value = input(prompt).strip()
        if not value:
            return None
        try:
            code = int(value)
        except ValueError:
            print("Enter a numeric HTTP status or press Enter to skip.")
            continue
        if not 100 <= code <= 599 or str(code) not in responses:
            print("Status is not explicitly documented. Try again or press Enter to skip.")
            continue
        return code


def main():

    print("=" * 60)
    print("       SentinelAPI - Intelligent API Testing")
    print("=" * 60)

    try:

        project_dir = Path(__file__).resolve().parent

        filename = input(
            "OpenAPI file [openapi.yaml]: "
        ).strip() or "openapi.yaml"

        parser = OpenAPIParser(
            project_dir / filename
        )

        info = parser.get_api_info()

        print("\nAPI INFORMATION")

        print("Name:", info["title"])

        print("Version:", info["version"])

        endpoints = parser.get_endpoints()

        if not endpoints:

            print("No supported operations found.")

            return

        print("\nAVAILABLE API OPERATIONS")

        for index, endpoint in enumerate(
            endpoints,
            start=1
        ):

            print(
                f"{index}. "
                f"{endpoint['method']} "
                f"{endpoint['path']} "
                f"- {endpoint['summary']}"
            )

        choice = int(
            input("\nSelect API operation: ")
        )

        if not 1 <= choice <= len(endpoints):

            raise ValueError("Invalid operation selection.")

        selected = endpoints[choice - 1]

        method = selected["method"]

        path = selected["path"]

        contract = parser.get_operation(
            method,
            path
        )

        print("\nSELECTED API CONTRACT")

        print(json.dumps(contract, indent=4))

        if "{" in path or any(
            parameter.get("required", False)

            for parameter in contract["parameters"]
        ):

            raise ValueError(
                "Required parameter testing is not supported yet."
            )

        if (
            contract["request_content_types"]
            and contract["request_schema"] is None
        ):

            raise ValueError(
                "This operation has no supported JSON body schema."
            )

        requirements = parser.build_requirements(
            contract
        )

        number_of_tests = int(
            input("\nNumber of test cases [5]: ")
            .strip() or "5"
        )

        llm = LLMService()

        planner = TestPlanner(llm)

        print("\nGenerating AI test cases...\n")

        result = planner.generate_test_cases(
            method=method,
            path=path,
            requirements=requirements,
            number_of_tests=number_of_tests
        )

        test_plan = result["test_plan"]
        metrics = result["metrics"]

        # Define reviewed API behavior

        status_policy = {}
        non_blank_fields = []

        print("\nCONTRACT VALIDATION SETTINGS")
        print(
            "Only specify status rules that are "
            "supported by the API documentation."
        )

        if contract["request_schema"] is None:
            print("No request body schema; skipping body-based status rules.")
        else:
            responses = contract["responses"]
            print("Documented responses:", ", ".join(responses))
            use_policy = input(
                "Configure reviewed status rules? [y/N]: "
            ).strip().lower()

            if use_policy == "y":
                for body_state in ("valid", "invalid"):
                    code = read_documented_status(
                        f"Expected status for {body_state} bodies [Enter to skip]: ",
                        responses
                    )
                    if code is not None:
                        status_policy[body_state] = code

                fields = input(
                    "Documented non-blank fields (comma separated): "
                )
                non_blank_fields = [
                    field.strip()
                    for field in fields.split(",")
                    if field.strip()
                ]

        validator = ContractValidator(
            contract=contract,
            status_policy=status_policy,
            non_blank_fields=non_blank_fields
        )

        quality_report = validator.review_plan(test_plan)
        
        print("\nGENERATED TEST CASES")

        for test in test_plan.test_cases:

            print("-" * 60)

            print("Test ID:", test.test_id)

            print("Name:", test.name)

            print("Method:", test.method)

            print("Endpoint:", test.path)

            print("Category:", test.category)

            print("Request Body:", test.body)

            print(
                "Expected Status:",
                test.expected_status
                if test.expected_status is not None
                else "Unknown - Review required"
            )

            print("Requirement:", test.requirement_ref)

            print("Description:", test.description)

        if test_plan.warnings:

            print("\nWARNINGS")

            for warning in test_plan.warnings:

                print("-", warning)


        print("\n" + "=" * 60)

        print("TEST QUALITY REPORT")

        print("=" * 60)

        print(
            "Total Generated Tests:",
            quality_report["total_tests"]
        )

        print(
            "Verified Tests:",
            quality_report["verified"]
        )

        print(
            "Rejected Tests:",
            quality_report["rejected"]
        )

        print(
            "Needs Review:",
            quality_report["needs_review"]
        )


        for review in quality_report["reviews"]:

            print("-" * 60)

            print("Test ID:", review["test_id"])

            print("Quality:", review["quality_status"])

            print("Body State:", review["body_state"])

            print("Reason:", review["reason"])

            if review["schema_errors"]:

                print("Schema Errors:")

                for error in review["schema_errors"]:

                    print("-", error)


        coverage = quality_report["boundary_coverage"]

        print("\nBOUNDARY COVERAGE")

        print("Total Targets:", coverage["total_targets"])

        print("Covered Targets:", coverage["covered_targets"])

        print("Coverage:", coverage["percentage"])

        for field, details in coverage["fields"].items():

            print("\nField:", field)

            print("Targets:", details["targets"])

            print("Covered:", details["covered"])

            print("Missing:", details["missing"])

        print("\nTEST GENERATION SUMMARY")

        print("Total API Operations:", len(endpoints))

        print("Selected Operation:", method, path)

        print("Generated Tests:", len(test_plan.test_cases))

        print("Model:", metrics["model"])

        print("Latency:", metrics["latency"], "seconds")

        print("Input Tokens:", metrics["input_tokens"])

        print("Output Tokens:", metrics["output_tokens"])

        print("Total Tokens:", metrics["total_tokens"])

        output_data = test_plan.model_dump()

        for item, test in zip(
            output_data["test_cases"],
            test_plan.test_cases
        ):

            item.pop("body_json")

            item["body"] = test.body

        output_data["review_required"] = True
        output_data["quality_report"] = quality_report
        output_data["reviewed_status_policy"] = status_policy
        output_data["non_blank_fields"] = non_blank_fields

        output_data["api_name"] = info["title"]

        output_data["api_operation"] = {
            "method": method,
            "path": path
        }

        output_dir = project_dir / "outputs"

        output_dir.mkdir(exist_ok=True)

        output_file = output_dir / "test_cases.json"

        with output_file.open(
            "w",
            encoding="utf-8"
        ) as file:

            json.dump(
                output_data,
                file,
                indent=4,
                ensure_ascii=False
            )

        print("\nTest cases saved successfully.")

        print("File:", output_file)

        print("\n" + "=" * 60)
        print("DAY 5: HTTP TEST EXECUTION")
        print("=" * 60)

        with output_file.open("r", encoding="utf-8") as file:
            saved_data = json.load(file)

        test_cases = saved_data.get("test_cases", [])

        if not test_cases:
            print("No test cases available for execution.")

        else:
            base_url = input(
                "\nEnter API base URL "
                "[http://127.0.0.1:8000]: "
            ).strip() or "http://127.0.0.1:8000"

            mutation_methods = {"POST", "PUT", "PATCH", "DELETE"}

            has_mutations = any(
                test["method"].upper() in mutation_methods
                for test in test_cases
            )

            allow_mutations = False

            if has_mutations:
                print("\nWARNING: Mutation tests can modify API data.")
                print("Use a disposable test database.")

                approval = input(
                    "Type RUN to approve mutation tests: "
                ).strip()

                allow_mutations = approval == "RUN"

            executor = HTTPExecutor(base_url=base_url)

            try:
                execution_results = executor.execute_all(
                    test_cases,
                    allow_mutations=allow_mutations
                )

                final_results = []

                for test_case, execution_result in zip(
                    test_cases, execution_results
                ):
                    validation = validate_execution(
                        test_case,
                        execution_result
                    )
                    final_results.append(validation)
                print("\n" + "=" * 60)
                print("API EXECUTION REPORT")
                print("=" * 60)

                for result in final_results:
                    print("\nTest ID:", result["test_id"])
                    print(
                        "Endpoint:",
                        result["method"],
                        result["path"]
                    )
                    print(
                        "Expected Status:",
                        result["expected_status"]
                    )
                    print(
                        "Actual Status:",
                        result["actual_status"]
                    )
                    print("Result:", result["status"])
                    print("Reason:", result["reason"])

                report_file = output_dir / "execution_report.json"

                with report_file.open(
                    "w", encoding="utf-8"
                ) as file:
                    json.dump(
                        final_results,
                        file,
                        indent=4,
                        ensure_ascii=False
                    )
                print("\nExecution report saved:", report_file)
            finally:
                executor.close()

    except Exception as error:

        print("Error Type:", type(error).__name__)
        print("Error Message:", error)


if __name__ == "__main__":

    main()

