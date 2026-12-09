"""PENGUIN VALIDATOR — native data validation for PENGUIN AI.

One rule vocabulary, one error shape. Expected invalid input comes back as a
:class:`ValidationResult` with structured errors; it does not raise. The package
is deterministic, free of I/O, and uses the standard library only.
"""

from .errors import ValidationError, ValidationResult, codes
from .limits import (
    DEFAULT_MAX_BYTES,
    DEFAULT_MAX_DEPTH,
    DEFAULT_MAX_PATTERN_SUBJECT,
    MAX_PATTERN_LENGTH,
)
from .rules import (
    NO_DEFAULT,
    AllOfRule,
    AnyOfRule,
    BooleanRule,
    EnumRule,
    IntegerRule,
    ListRule,
    MappingRule,
    NumberRule,
    OptionalRule,
    RelativePathRule,
    Rule,
    StringRule,
    all_of,
    any_of,
    boolean,
    enum,
    integer,
    list_of,
    mapping,
    number,
    optional,
    relative_path,
    string,
)
from .validators import Validator, validate

__version__ = "0.1.0"

__all__ = [
    "validate",
    "Validator",
    "ValidationResult",
    "ValidationError",
    "codes",
    "Rule",
    "StringRule",
    "IntegerRule",
    "NumberRule",
    "BooleanRule",
    "ListRule",
    "MappingRule",
    "EnumRule",
    "RelativePathRule",
    "AllOfRule",
    "AnyOfRule",
    "OptionalRule",
    "string",
    "integer",
    "number",
    "boolean",
    "list_of",
    "mapping",
    "enum",
    "relative_path",
    "all_of",
    "any_of",
    "optional",
    "NO_DEFAULT",
    "DEFAULT_MAX_BYTES",
    "DEFAULT_MAX_DEPTH",
    "DEFAULT_MAX_PATTERN_SUBJECT",
    "MAX_PATTERN_LENGTH",
]
