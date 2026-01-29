"""
Custom Exceptions for DissentGate

Defines exception hierarchy for the application.

Author: DissentGate Team
Date: 2026-01-29
"""


class DissentGateException(Exception):
    """Base exception for DissentGate."""
    pass


class DataPreprocessingError(DissentGateException):
    """Raised when data preprocessing fails."""
    pass


class DataLoadingError(DissentGateException):
    """Raised when data loading fails."""
    pass


class ModelTrainingError(DissentGateException):
    """Raised when model training fails."""
    pass


class ModelPredictionError(DissentGateException):
    """Raised when model prediction fails."""
    pass


class ConsensusError(DissentGateException):
    """Raised when consensus calculation fails."""
    pass


class ValidationError(DissentGateException):
    """Raised when validation fails."""
    pass


class ConfigurationError(DissentGateException):
    """Raised when configuration is invalid."""
    pass


class StorageError(DissentGateException):
    """Raised when storage operations fail."""
    pass
