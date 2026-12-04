"""Settings for Features API - any environment variables starting with
`VEDA_FEATURES_` will overwrite the values of variables in this file
"""

from pydantic import Field
from pydantic_settings import BaseSettings


class FeatureLambdaSettings(BaseSettings):
    """settings that get loaded and bound to the Lambda service in /app.py"""

    # VEDA_FEATURES_ENV: a JSON object of extra environment variables for the Lambda
    features_env: dict = {}

    features_memory: int = 8192  # Mb

    features_timeout: int = 30  # seconds

    features_root_path: str = Field(
        "",
        description="Optional root path for all api endpoints",
    )

    custom_host: str = Field(
        "",  # TODO: put this back to None
        description=(
            "Complete url of custom host including subdomain. "
            "When provided, override host in api integration"
        ),
    )

    class Config:
        """model config"""

        env_file = ".env"
        env_prefix = "VEDA_"
        extra = "allow"


features_lambda_settings = FeatureLambdaSettings()
