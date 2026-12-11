from pydantic import BaseModel, ConfigDict, Field, model_validator


class _Raw(BaseModel):
    model_config = ConfigDict(extra="ignore")


class RawColumn(_Raw):
    name: str
    description: str = ""


class RawConfig(_Raw):
    materialized: str | None = None


class RawDependsOn(_Raw):
    nodes: list[str] = Field(default_factory=list)


class RawTestMetadata(_Raw):
    name: str
    test_kwargs: dict[str, object] = Field(default_factory=dict)

    @model_validator(mode="before")
    @classmethod
    def _rename_kwargs(cls, data: object) -> object:
        if isinstance(data, dict) and "kwargs" in data:
            return {**data, "test_kwargs": data["kwargs"]}
        return data


class RawNode(_Raw):
    unique_id: str
    name: str
    resource_type: str
    description: str = ""
    config: RawConfig = Field(default_factory=RawConfig)
    depends_on: RawDependsOn = Field(default_factory=RawDependsOn)
    columns: dict[str, RawColumn] = Field(default_factory=dict)
    attached_node: str | None = None
    column_name: str | None = None
    test_metadata: RawTestMetadata | None = None


class RawMetadata(_Raw):
    project_name: str | None = None


class RawManifest(_Raw):
    metadata: RawMetadata = Field(default_factory=RawMetadata)
    nodes: dict[str, RawNode] = Field(default_factory=dict)
    child_map: dict[str, list[str]] = Field(default_factory=dict)


class RawCatalogColumn(_Raw):
    type: str | None = None
    index: int = 0


class RawCatalogNode(_Raw):
    columns: dict[str, RawCatalogColumn] = Field(default_factory=dict)


class RawCatalog(_Raw):
    nodes: dict[str, RawCatalogNode] = Field(default_factory=dict)
