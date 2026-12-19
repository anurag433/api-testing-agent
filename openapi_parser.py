import json
import yaml

from pathlib import Path

class OpenAPIParser:

    HTTP_METHODS = [
        "get", "post", "put", "patch", "delete"
    ]

    def __init__(self, file_path):

        self.file_path = Path(file_path)

        self.spec = self.load_spec()

    def load_spec(self):

        if not self.file_path.exists():
            raise FileNotFoundError(
                "OpenAPI file not found."
            )

        if self.file_path.stat().st_size > 2_000_000:
            raise ValueError("OpenAPI file is too large.")

        content = self.file_path.read_text(
            encoding="utf-8"
        )

        extension = self.file_path.suffix.lower()

        if extension == ".json":

            spec = json.loads(content)

        elif extension in [".yaml", ".yml"]:

            spec = yaml.safe_load(content)

        else:

            raise ValueError("Unsupported file format.")

        if not isinstance(spec, dict):
            raise ValueError("Invalid OpenAPI document.")

        version = str(spec.get("openapi", ""))

        if not version.startswith(("3.0.", "3.1.")):
            raise ValueError(
                "Only OpenAPI 3.0 and 3.1 are supported."
            )

        if not isinstance(spec.get("paths"), dict):
            raise ValueError("OpenAPI paths are missing.")

        return spec

    def get_api_info(self):

        info = self.spec.get("info", {})

        return {
            "title": info.get("title", "Unknown API"),
            "version": info.get("version", "Unknown"),
            "description": info.get("description", ""),
            "servers": self.spec.get("servers", [])
        }

    def get_endpoints(self):

        endpoints = []

        for path, operations in self.spec["paths"].items():

            if not path.startswith("/"):
                continue

            if "$ref" in operations:
                raise ValueError(
                    "Referenced path items are not supported yet."
                )

            for method, details in operations.items():

                if method.lower() in self.HTTP_METHODS:

                    endpoints.append({
                        "method": method.upper(),
                        "path": path,
                        "summary": details.get("summary", "")
                    })

        return endpoints

    def resolve_refs(self, data, seen=(), depth=0):

        if depth > 40:
            raise ValueError("Schema nesting is too deep.")

        if isinstance(data, dict):

            if "$ref" in data:

                ref = data["$ref"]

                if not ref.startswith("#/"):
                    raise ValueError(
                        "External references are not supported."
                    )

                if ref in seen:
                    raise ValueError(
                        f"Circular reference detected: {ref}"
                    )

                if len(data) > 1:
                    raise ValueError(
                        "$ref with sibling fields is not supported yet."
                    )

                target = self.spec

                for key in ref[2:].split("/"):

                    key = key.replace("~1", "/")
                    key = key.replace("~0", "~")

                    target = target[key]

                return self.resolve_refs(
                    target,
                    seen + (ref,),
                    depth + 1
                )

            return {
                key: self.resolve_refs(value, seen, depth + 1)

                for key, value in data.items()
            }

        if isinstance(data, list):

            return [
                self.resolve_refs(item, seen, depth + 1)

                for item in data
            ]

        return data

    def get_operation(self, method, path):

        method = method.lower()

        paths = self.spec["paths"]

        if path not in paths:
            raise ValueError("Endpoint not found.")

        path_item = paths[path]

        if method not in path_item:
            raise ValueError("HTTP operation not found.")

        operation = path_item[method]

        request_body = self.resolve_refs(
            operation.get("requestBody", {})
        )

        content = request_body.get("content", {})

        request_schema = content.get(
            "application/json", {}
        ).get("schema")

        # Combine path-level and operation-level parameters

        parameters = {}

        for source in [path_item, operation]:

            for parameter in source.get("parameters", []):

                parameter = self.resolve_refs(parameter)

                key = (
                    parameter["name"],
                    parameter["in"]
                )

                parameters[key] = parameter

        responses = {}

        for status, response in operation.get(
            "responses", {}
        ).items():

            response = self.resolve_refs(response)

            response_schema = response.get(
                "content", {}
            ).get(
                "application/json", {}
            ).get("schema")

            responses[str(status)] = {
                "description": response.get(
                    "description", ""
                ),
                "schema": response_schema
            }

        security = operation.get(
            "security",
            self.spec.get("security", [])
        )

        security_schemes = self.spec.get(
            "components", {}
        ).get("securitySchemes", {})

        selected_schemes = {
            name: self.resolve_refs(security_schemes[name])

            for requirement in security
            
            for name in requirement

            if name in security_schemes
        }

        return {
            "method": method.upper(),
            "path": path,
            "summary": operation.get("summary", ""),
            "description": operation.get("description", ""),
            "parameters": list(parameters.values()),
            "request_body_required": request_body.get(
                "required", False
            ),
            "request_content_types": list(content),
            "request_schema": request_schema,
            "responses": responses,
            "security": security,
            "security_schemes": selected_schemes
        }

    def build_requirements(self, contract):

        return json.dumps(
            contract,
            indent=4,
            ensure_ascii=False
        )