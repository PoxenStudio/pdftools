class AppError(Exception):
    exit_code = 1


class UsageError(AppError):
    exit_code = 2


class EngineUnavailable(AppError):
    exit_code = 3


class AllPagesFailed(AppError):
    exit_code = 4


class EpubBuildError(AppError):
    exit_code = 5


class PartialFailure(AppError):
    exit_code = 6


class FormulaRecognitionFailed(AppError):
    exit_code = 6


class ToolError(AppError):
    exit_code = 7
