"""
Custom Exceptions - DissentGate

Defines custom exception classes for error handling.

Author: DissentGate Team
Date: 2026-01-29
"""


class DissentGateException(Exception):
    """Base exception for all DissentGate errors."""
    pass


class DataException(DissentGateException):
    """Base exception for data-related errors."""
    pass


class DataLoadingError(DataException):
    """Raised when data loading fails."""
    pass


class DataPreprocessingError(DataException):
    """Raised when data preprocessing fails."""
    pass


class DataValidationError(DataException):
    """Raised when data validation fails."""
    pass


class ModelException(DissentGateException):
    """Base exception for model-related errors."""
    pass


class ModelTrainingError(ModelException):
    """Raised when model training fails."""
    pass


class ModelPredictionError(ModelException):
    """Raised when prediction fails."""
    pass


class AgentException(ModelException):
    """Raised when agent-related operations fail."""
    pass


class ConsensusException(DissentGateException):
    """Base exception for consensus-related errors."""
    pass


class ConsensusVotingError(ConsensusException):
    """Raised when consensus voting fails."""
    pass


class ReputationError(ConsensusException):
    """Raised when reputation management fails."""
    pass


class WeightUpdateError(ReputationError):
    """Raised when weight update fails."""
    pass


class ConfigException(DissentGateException):
    """Raised when configuration is invalid."""
    pass


class DatabaseException(DissentGateException):
    """Base exception for database-related errors."""
    pass


# Alias for compatibility
DatabaseError = DatabaseException
