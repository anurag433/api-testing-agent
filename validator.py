import json
from collections import defaultdict, Counter
from jsonschema import Draft202012Validator
from jsonschema.exceptions import SchemaError


SUPPORTED_KEYS = {
    "type",
    "properties",
    "required",
    "minimum",
    "maximum",
    "minLength",
    "maxLength",
    "enum",
    "items",
    "minItems",
    "maxItems",
    "uniqueItems",
    "additionalProperties",
    "title",
    "description",
    "default",
    "example",
    "examples",
    "writeOnly"
}


def check_supported_schema(schema):

    if not isinstance(schema, dict):
        raise ValueError(
            "Only object-form schemas are supported."
        )

    unknown = set(schema) - SUPPORTED_KEYS

    if unknown:
        raise ValueError(
            "Unsupported schema keywords: "
            + ", ".join(sorted(unknown))
        )

    for child in schema.get("properties", {}).values():

        check_supported_schema(child)

    if "items" in schema:

        check_supported_schema(schema["items"])

    extra = schema.get("additionalProperties")

    if isinstance(extra, dict):

        check_supported_schema(extra)


class ContractValidator:

    def __init__(
        self,
        contract,
        status_policy=None,
        non_blank_fields=()
    ):

        self.contract = contract

        self.schema = contract["request_schema"]

        self.status_policy = status_policy or {}

        self.non_blank_fields = non_blank_fields

        self.validator = None

        self.schema_warning = None

        if self.schema is not None:

            try:

                Draft202012Validator.check_schema(
                    self.schema
                )

                check_supported_schema(self.schema)

                if self.schema.get("type") != "object":

                    raise ValueError(
                        "Only JSON-object request bodies "
                        "are supported."
                    )

                self.validator = Draft202012Validator(
                    self.schema
                )

            except (ValueError, SchemaError) as error:

                self.schema_warning = str(error)

        for code in self.status_policy.values():

            if str(code) not in contract["responses"]:

                raise ValueError(
                    "Status policy contains an "
                    "undocumented code."
                )

    def inspect_body(self, body):

        if self.schema_warning:

            return "unknown", [self.schema_warning]

        if self.schema is None:

            return "not_applicable", []

        if body is None:

            if self.contract["request_body_required"]:

                return "invalid", [
                    "Required request body is missing."
                ]

            return "valid", []

        errors = [

            error.message

            for error in self.validator.iter_errors(body)
        ]

        for field in self.non_blank_fields:

            value = body.get(field)

            if isinstance(value, str) and not value.strip():

                errors.append(
                    f"{field} must not be blank."
                )

        body_state = "invalid" if errors else "valid"

        return body_state, errors

    def review_case(self, test):

        body_state, errors = self.inspect_body(test.body)

        expected = test.expected_status

        status = "verified"

        reason = "Passes current contract checks."

        if (
            test.method != self.contract["method"]
            or test.path != self.contract["path"]
        ):

            status = "rejected"

            reason = "Operation is outside the selected contract."

        elif self.schema is None and test.body is not None:

            status = "rejected"

            reason = "Request body is undocumented."

        elif (
            expected is not None
            and str(expected) not in self.contract["responses"]
        ):

            responses = self.contract["responses"]

            if (
                "default" in responses
                or f"{expected // 100}XX" in responses
            ):

                status = "needs_review"

                reason = "Only a default or range response is documented."

            else:

                status = "rejected"

                reason = "Expected HTTP status is undocumented."

        elif (
            body_state == "invalid"
            and test.category == "positive"
        ):

            status = "rejected"

            reason = "Positive test contains an invalid body."

        elif expected is None:

            status = "needs_review"

            reason = "Expected HTTP status is unknown."

        elif body_state not in ("valid", "invalid"):

            status = "needs_review"

            reason = "Request body cannot establish this expectation."

        elif (
            test.category == "negative"
            and body_state == "valid"
        ):

            status = "needs_review"

            reason = "Negative test may depend on a business rule."

        elif body_state not in self.status_policy:

            status = "needs_review"

            reason = "No reviewed status rule for this body state."

        elif expected != self.status_policy[body_state]:

            status = "rejected"

            reason = "Expected status conflicts with the reviewed rule."

        elif any(self.contract.get("security", [])):

            status = "needs_review"

            reason = "Authentication conditions need verification."

        return {
            "test_id": test.test_id,

            "quality_status": status,

            "body_state": body_state,

            "reason": reason,

            "schema_errors": errors
        }

    def fingerprint(self, test):

        normalized_body = json.dumps(
            test.body,
            sort_keys=True,
            allow_nan=False
        )

        return (
            test.method,
            test.path,
            normalized_body
        )

    def boundary_coverage(self, tests):

        fields = {}

        if self.validator is not None:

            for name, rules in self.schema.get(
                "properties", {}
            ).items():

                if rules.get("type") != "integer":

                    continue

                targets = set()

                low = rules.get("minimum")

                high = rules.get("maximum")

                if type(low) is int:

                    targets.update([low - 1, low])

                if type(high) is int:

                    targets.update([high, high + 1])

                if not targets:

                    continue

                values = set()

                for test in tests:

                    body = test.body or {}

                    value = body.get(name)

                    if (
                        type(value) in (int, float)
                        and value in targets
                    ):

                        values.add(int(value))

                fields[name] = {

                    "targets": sorted(targets),

                    "covered": sorted(values),

                    "missing": sorted(targets - values)
                }

        total = sum(

            len(field["targets"])

            for field in fields.values()
        )

        covered = sum(

            len(field["covered"])

            for field in fields.values()
        )

        percentage = (

            round(covered / total * 100, 2)

            if total else None
        )

        return {
            "total_targets": total,

            "covered_targets": covered,

            "percentage": percentage,

            "fields": fields
        }

    def review_plan(self, test_plan):

        tests = test_plan.test_cases

        reviews = [

            self.review_case(test)

            for test in tests
        ]

        groups = defaultdict(list)

        for index, test in enumerate(tests):

            groups[self.fingerprint(test)].append(index)

        for indices in groups.values():

            if len(indices) == 1:

                continue

            expectations = {

                tests[i].expected_status

                for i in indices
            }

            if len(expectations) > 1:

                for i in indices:

                    if reviews[i]["quality_status"] != "rejected":

                        reviews[i]["quality_status"] = "needs_review"

                        reviews[i]["reason"] = (
                            "Same request has different expectations."
                        )

                continue

            keep = next(

                (
                    i for i in indices

                    if reviews[i]["quality_status"] == "verified"
                ),

                indices[0]
            )

            for i in indices:

                if i != keep:

                    reviews[i]["quality_status"] = "rejected"

                    reviews[i]["reason"] = (
                        f"Duplicate of {tests[keep].test_id}."
                    )

        verified = [

            test

            for test, review in zip(tests, reviews)

            if review["quality_status"] == "verified"
        ]

        counts = Counter(

            review["quality_status"]

            for review in reviews
        )

        return {

            "total_tests": len(tests),

            "verified": counts["verified"],

            "rejected": counts["rejected"],

            "needs_review": counts["needs_review"],

            "reviews": reviews,

            "boundary_coverage": self.boundary_coverage(
                verified
            )
        }