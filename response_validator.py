
def validate_execution(test_case, execution_result):

    expected_status = test_case.get("expected_status")
    actual_status = execution_result.get("actual_status")

    result = {
        "test_id": test_case["test_id"],
        "name": test_case.get("name", ""),
        "method": test_case["method"],
        "path": test_case["path"],
        "expected_status": expected_status,
        "actual_status": actual_status,
        "elapsed_ms": execution_result["elapsed_ms"],
        "response_body": execution_result["response_body"],
        "reason": None,
        "status": None
    }

    # Network or execution error.
    if execution_result.get("execution_error"):

        result["status"] = "execution_error"
        result["reason"] = execution_result["execution_error"]

        return result

    # We cannot verify an unknown expected status.
    if expected_status is None:

        result["status"] = "needs_review"
        result["reason"] = (
            "Expected HTTP status is not documented."
        )

        return result

    # Compare actual and expected status.
    if actual_status == expected_status:

        result["status"] = "passed"
        result["reason"] = (
            "Actual status matches expected status."
        )

    else:

        result["status"] = "failed"
        result["reason"] = (
            f"Expected HTTP {expected_status}, "
            f"but received HTTP {actual_status}."
        )

    return result
