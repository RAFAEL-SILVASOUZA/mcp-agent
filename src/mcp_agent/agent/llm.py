import os
from langchain_openai import ChatOpenAI

_DEFAULT_LLM_URL = "http://192.168.18.223:1234/v1"


def get_llm_url() -> str:
    return os.environ.get("LOCAL_LLM_URL", _DEFAULT_LLM_URL)


def get_llm() -> ChatOpenAI:
    # Per-request timeout to LM Studio. Local models routinely take well over
    # 30s to generate one response on long-context tasks — too low a value
    # surfaces as "APITimeoutError: Request timed out." mid-task.
    request_timeout = float(os.environ.get("LLM_REQUEST_TIMEOUT", "300"))
    return ChatOpenAI(
        base_url=get_llm_url(),
        api_key=os.environ.get("LOCAL_LLM_API_KEY", "local"),
        model=os.environ.get("LOCAL_LLM_MODEL", "local-model"),
        temperature=0,
        max_retries=1,
        timeout=request_timeout,
    )
