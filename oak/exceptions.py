"""OAK Agent 自定义异常体系"""


class OAKError(Exception):
    """OAK 异常基类"""
    pass


class IngestionError(OAKError):
    """摄入失败"""
    pass


class DigestionError(OAKError):
    """消化失败"""
    pass


class FermentationError(OAKError):
    """发酵失败"""
    pass


class VaultError(OAKError):
    """仓库操作失败"""
    pass


class LLMError(OAKError):
    """LLM 调用失败"""
    pass


class ConfigError(OAKError):
    """配置错误"""
    pass
