"""异常定义"""


class ApplicationError(Exception):
    """应用基础异常"""
    def __init__(self, code: str, message: str, status_code: int = 500):
        self.code = code
        self.message = message
        self.status_code = status_code
        super().__init__(self.message)


class RAGError(ApplicationError):
    """RAG 检索异常"""
    def __init__(self, message: str):
        super().__init__("RAG_ERROR", message, 500)


class AgentError(ApplicationError):
    """Agent 执行异常"""
    def __init__(self, message: str):
        super().__init__("AGENT_ERROR", message, 500)


class ValidationError(ApplicationError):
    """验证异常"""
    def __init__(self, message: str):
        super().__init__("VALIDATION_ERROR", message, 400)
