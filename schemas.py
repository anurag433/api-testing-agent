import json
from typing import Literal
from pydantic import BaseModel, ConfigDict, field_validator, model_validator

class TestCase(BaseModel):
    model_config = ConfigDict(
        extra= "forbid",
        strict=True
    )
    test_id : str 
    name : str
    method: Literal["GET", "POST", "PUT", "PATCH", "DELETE"]
    path : str
    category: Literal["positive", "negative", "boundary"]
    body_json : str | None
    expected_status: int | None
    requirement_ref: str
    description: str

    @field_validator("expected_status")
    @classmethod

    def validate_status(cls, value):
        if value is not None and not 100 <= value <= 599:
            raise ValueError(
                "HTTP status must be between 100 and 599."
            )
        return value

    @field_validator("body_json")
    @classmethod

    def validate_body(cls, value):
        if value is None:
            return value
        try:
            body = json.loads(value)
        except ValueError:
            raise ValueError("Request body must be valid JSON.")

        if not isinstance(body, dict):
            raise ValueError("Request body must be a JSON object.")

        return value

    @property
    def body(self):
        if self.body_json is None:
            return None
        return json.loads(self.body_json)

class TestPlan(BaseModel):

    model_config = ConfigDict(
        extra="forbid",
        strict=True
    )

    test_cases: list[TestCase]
    warnings: list[str]

    @model_validator(mode="after")

    def validate_unique_ids(self):
        ids = [
            test.test_id
            for test in self.test_cases
        ]
        if len(ids) != len(set(ids)):
            raise ValueError("Duplicate test IDs are not allowed.")

        return self