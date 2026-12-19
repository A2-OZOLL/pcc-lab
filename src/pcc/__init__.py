"""pcc-lab: a small proof-carrying code lab.

A tiny imperative language, a compiler to a toy bytecode, and a verifier that
emits a machine-checkable certificate for every claim it makes. The checker
verifies certificates without trusting the verifier.
"""

from .certificate import CERTIFICATE_VERSION, build_certificate, program_hash
from .checker import CheckReport, check_certificate
from .errors import (
    CheckError,
    LexError,
    ParseError,
    PCCError,
    Trap,
    TypeCheckError,
    VerificationError,
)
from .parser import parse_file, parse_source
from .types import typecheck
from .vcgen import VC, FragmentError, generate
from .verifier import Failure, VerificationResult, verify_file, verify_source

__version__ = "0.1.0"

__all__ = [
    "__version__",
    "CERTIFICATE_VERSION",
    "CheckError",
    "CheckReport",
    "Failure",
    "FragmentError",
    "LexError",
    "PCCError",
    "ParseError",
    "Trap",
    "TypeCheckError",
    "VC",
    "VerificationError",
    "VerificationResult",
    "build_certificate",
    "check_certificate",
    "generate",
    "parse_file",
    "parse_source",
    "program_hash",
    "typecheck",
    "verify_file",
    "verify_source",
]
