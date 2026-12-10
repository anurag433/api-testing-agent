import json
from pathlib import Path
from pydantic import ValidationError
from llm import LLMService
from planner import TestPlanner

def main():

    print("=" * 60)
    print("       SentinelAPI - AI Test Case Generator")
    print("=" * 60)

    try:
        llm = LLMService()
        planner = TestPlanner(llm)
        project_dir = Path(__file__).resolve().parent
        requirements_file = (
            project_dir / "api_requirements.txt"
        )
        requirements = requirements_file.read_text(
            encoding="utf-8"
        )

        method = input("Enter HTTP method [POST]: ").strip().upper() or "POST"

        path = input("Enter API endpoint [/api/todos/]: ").strip() or "/api/todos/"

        number_of_tests = int(input("Number of test cases [5]: ").strip() or "5")

        print("\nGenerating test cases...\n")

        result = planner.generate_test_cases(
            method=method,
            path=path,
            requirements=requirements,
            number_of_tests=number_of_tests
        )

        test_plan = result["test_plan"]
        metrics = result["metrics"]
        pos = 0
        neg =0 
        bound =0 
        for test in test_plan.test_cases:

            print("-" * 60)
            print("Test ID:", test.test_id)
            print("Name:", test.name)
            print("Method:", test.method)
            print("Endpoint:", test.path)
            print("Category:", test.category)
            print("Request Body:", test.body)
            expected = (
                test.expected_status
                if test.expected_status is not None
                else "Unknown - Review required"
            )

            print("Expected Status:", expected)
            print("Requirement:", test.requirement_ref)
            print("Description:", test.description)
            if test.category == 'positive':
                pos += 1 
            elif test.category == 'negative':
                neg += 1 
            elif test.category == 'boundary':
                bound +=1 
        print("-" * 60)
        print("\nTotal test cases:", len(test_plan.test_cases))
        if test_plan.warnings:
            print("\nWarnings:")

        print("\nExecution Metrics:")
        print("Model:", metrics["model"])
        print("Latency:", metrics["latency"], "seconds")
        print("Input Tokens:", metrics["input_tokens"])
        print("Output Tokens:", metrics["output_tokens"])
        print("Total Tokens:", metrics["total_tokens"])

        print("*" * 60)
        print("Positive:", pos)
        print("Negative:", neg)
        print("Boundary:", bound)
        print("*" * 60)
        
        output_data = test_plan.model_dump()

        # Convert encoded bodies into ordinary JSON objects

        for item, test in zip(
            output_data["test_cases"],
            test_plan.test_cases
        ):

            item.pop("body_json")
            item["body"] = test.body

        output_data["review_required"] = True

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

    except FileNotFoundError:
        print("API requirements file not found.")

    except ValidationError as error:
        print("Generated test plan failed validation.")
        print(error)

    except ValueError as error:
        print("Validation error:", error)

    except Exception as error:
        print("Error Type:", type(error).__name__)
        print("Error Message:", error)

if __name__ == "__main__":
    main()