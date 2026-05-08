from ..config import LLMConfig


try:
    import openai
    _OPENAI_AVAILABLE = True
except ImportError:
    _OPENAI_AVAILABLE = False


class LLMGenerator:
    """统一封装LLM调用"""

    def __init__(self, config: LLMConfig):
        self.config = config
        self._client = None

    @property
    def client(self):
        if self._client is None and _OPENAI_AVAILABLE and self.config.enabled:
            self._client = openai.OpenAI(
                api_key=self.config.api_key,
                base_url=self.config.base_url
            )
        return self._client

    def complete(self, prompt: str) -> str:
        """调用LLM生成内容"""
        if not self.config.enabled:
            return ""

        if not _OPENAI_AVAILABLE or self.client is None:
            return ""

        try:
            response = self.client.chat.completions.create(
                model=self.config.model,
                messages=[{"role": "user", "content": prompt}],
                max_tokens=self.config.max_tokens,
                temperature=self.config.temperature,
                timeout=self.config.timeout
            )
            return response.choices[0].message.content
        except Exception as e:
            # LLM调用失败时返回空字符串，规则引擎兜底
            print(f"LLM call failed: {e}")
            return ""
