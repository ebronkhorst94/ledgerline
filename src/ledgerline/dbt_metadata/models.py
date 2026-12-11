from pydantic import BaseModel, ConfigDict


class TestDoc(BaseModel):
    __test__ = False
    model_config = ConfigDict(frozen=True)

    name: str
    accepted_values: tuple[str, ...] | None = None
    to_model: str | None = None
    to_field: str | None = None

    @property
    def label(self) -> str:
        if self.name == "accepted_values" and self.accepted_values is not None:
            return f"accepted_values: [{', '.join(self.accepted_values)}]"
        if self.name == "relationships" and self.to_model and self.to_field:
            return f"relationships -> {self.to_model}.{self.to_field}"
        return self.name


class ColumnDoc(BaseModel):
    model_config = ConfigDict(frozen=True)

    name: str
    data_type: str | None
    description: str
    tests: tuple[TestDoc, ...]


class ModelDoc(BaseModel):
    model_config = ConfigDict(frozen=True)

    unique_id: str
    name: str
    description: str
    materialized: str
    upstream: tuple[str, ...]
    downstream: tuple[str, ...]
    columns: tuple[ColumnDoc, ...]


class DbtProject(BaseModel):
    model_config = ConfigDict(frozen=True)

    models: tuple[ModelDoc, ...]
    project_name: str | None = None
