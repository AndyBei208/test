from ..config import LLMConfig

# 尝试导入两种 SDK
try:
    import anthropic
    _ANTHROPIC_AVAILABLE = True
except ImportError:
    _ANTHROPIC_AVAILABLE = False

try:
    import openai
    _OPENAI_AVAILABLE = True
except ImportError:
    _OPENAI_AVAILABLE = False


class LLMGenerator:
    """统一封装 LLM 调用，支持 Anthropic / OpenAI 双协议"""

    def __init__(self, config: LLMConfig):
        self.config = config
        self._client = None

    @property
    def client(self):
        if self._client is not None:
            return self._client
        if not self.config.enabled:
            return None

        if self.config.provider == "anthropic":
            if not _ANTHROPIC_AVAILABLE:
                print("LLM: anthropic SDK not installed")
                return None
            if not self.config.api_key:
                print("LLM: no API key")
                return None
            self._client = anthropic.Anthropic(
                api_key=self.config.api_key,
                base_url=self.config.api_base,
            )
        else:
            if not _OPENAI_AVAILABLE:
                print("LLM: openai SDK not installed")
                return None
            if not self.config.api_key:
                print("LLM: no API key")
                return None
            self._client = openai.OpenAI(
                api_key=self.config.api_key,
                base_url=self.config.api_base,
            )
        return self._client

    def complete(self, prompt: str) -> str:
        """调用 LLM 生成内容"""
        if not self.config.enabled:
            return ""
        if self.client is None:
            return ""

        # 防止过长的 prompt
        MAX_PROMPT = 2000
        if len(prompt) > MAX_PROMPT:
            prompt = prompt[:MAX_PROMPT]
            print(f"LLM prompt truncated to {MAX_PROMPT} chars")

        try:
            if self.config.provider == "anthropic":
                response = self.client.messages.create(
                    model=self.config.model,
                    messages=[{"role": "user", "content": prompt}],
                    max_tokens=self.config.max_tokens,
                    temperature=self.config.temperature,
                    timeout=self.config.timeout,
                )
                # Anthropic 返回 content block list
                content = response.content
                if isinstance(content, list):
                    return "".join(
                        block.text for block in content
                        if hasattr(block, "text")
                    )
                return str(content)
            else:
                response = self.client.chat.completions.create(
                    model=self.config.model,
                    messages=[{"role": "user", "content": prompt}],
                    max_tokens=self.config.max_tokens,
                    temperature=self.config.temperature,
                    timeout=self.config.timeout,
                )
                return response.choices[0].message.content
        except Exception as e:
            print(f"LLM call failed: {e}")
            return ""
