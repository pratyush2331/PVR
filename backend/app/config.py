import os
from pathlib import Path
from typing import Literal

from pydantic import Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

ROOT = Path(__file__).resolve().parents[2]
DATA = Path(os.getenv("PVR_DATA_DIR", str(ROOT / "data"))).resolve()


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=ROOT / ".env", extra="ignore")
    app_env: Literal["local", "test", "production"] = "local"
    database_url: str = "sqlite:///" + (DATA / "app.db").as_posix()
    llm_provider: Literal["mock", "bedrock"] = "mock"
    llm_model_id: str = ""
    aws_profile: str = ""
    aws_region: str = ""
    storage_provider: Literal["local", "s3"] = "local"
    local_storage_path: Path = DATA / "documents"
    s3_bucket_name: str = ""
    document_processor_provider: Literal["local", "local_ocr"] = "local"
    ocr_language: str = "eng"
    bedrock_visual_pages: int = Field(2, ge=0, le=5)
    max_upload_mb: int = Field(12, ge=1, le=100)
    session_minutes: int = Field(60, ge=1, le=1440)
    input_usd_per_million: float | None = Field(None, ge=0)
    output_usd_per_million: float | None = Field(None, ge=0)

    @model_validator(mode="after")
    def configured(self):
        if self.llm_provider == "bedrock" and not (self.llm_model_id and self.aws_region):
            raise ValueError("Set LLM_MODEL_ID and AWS_REGION for Bedrock.")
        if self.storage_provider == "s3" and not (self.s3_bucket_name and self.aws_region):
            raise ValueError("Set S3_BUCKET_NAME and AWS_REGION for S3.")
        if self.app_env == "production" and self.llm_provider == "mock":
            raise ValueError("Select an approved Bedrock model in production mode.")
        return self


settings = Settings()
