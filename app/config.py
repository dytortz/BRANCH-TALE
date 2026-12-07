from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        # 关掉 model_ 保护命名空间，否则 model_version 这种字段会报警告
        protected_namespaces=(),
    )

    app_name: str = "StoryWeave"
    db_url: str = "sqlite:///./storyweave.db"

    # 缓存键的三段版本号：从第一天就占位，D4 起真正生效
    prompt_version: str = "v1"
    model_version: str = "deepseek-chat"
    graph_version: int = 1

    cache_backend: str = "memory"
    orch_impl: str = "pipeline"

    # D3：假流每字间隔，测试里置 0
    stream_delay_ms: int = 30

    # D4：真 LLM 调用参数
    llm_timeout_s: int = 60
    llm_max_tokens: int = 700
    llm_temperature: float = 0.8

    llm_api_key: str = ""
    llm_base_url: str = "https://api.deepseek.com"
    llm_model: str = "deepseek-chat"

    # D8：作者端口令；为空时仅本机可访问
    author_password: str = ""

    # D9：Chroma 存储目录与检索条数
    chroma_dir: str = "./chroma"
    rag_top_k: int = 5

    # D15：成本估算（元 / 百万 token）
    llm_price_in_per_m: float = 1.0
    llm_price_out_per_m: float = 2.0


settings = Settings()