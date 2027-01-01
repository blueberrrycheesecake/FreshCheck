
import os
from datetime import date
from dotenv import load_dotenv

load_dotenv()


class Settings:
    def __init__(self):
        self.llm_provider = os.getenv("LLM_PROVIDER", "").strip()
        self.llm_api_key = os.getenv("LLM_API_KEY", "").strip()
        self.llm_model = os.getenv("LLM_MODEL", "").strip()
        self.llm_base_url = os.getenv("LLM_BASE_URL", "").strip() or None
        self.tavily_api_key = os.getenv("TAVILY_API_KEY", "").strip()

        evaluation_date = os.getenv(
            "EVALUATION_DATE",
            date.today().isoformat()
        )

        try:
            self.evaluation_date = date.fromisoformat(evaluation_date)
        except ValueError as exc:
            raise ValueError(
                "EVALUATION_DATE must use YYYY-MM-DD format."
            ) from exc

    def validate_llm_settings(self):
        placeholders = {
            "",
            "your_provider",
            "put_your_key_here",
            "your_api_key_here",
            "put_a_current_supported_model_here",
            "your_model_here",
        }

        missing = []

        if self.llm_provider.lower() in placeholders:
            missing.append("LLM_PROVIDER")

        if self.llm_api_key in placeholders:
            missing.append("LLM_API_KEY")

        if self.llm_model in placeholders:
            missing.append("LLM_MODEL")

        if missing:
            raise ValueError(
                "Configure these values in .env: "
                + ", ".join(missing)
            )


settings = Settings()
