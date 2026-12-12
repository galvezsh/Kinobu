"""Kinobu's errors: a stable code (tests check it), a plain message and what the user can do."""

E_ROOT = "E-ROOT"
E_SESSION = "E-SESSION"
E_CHECK = "E-CHECK"
E_NOT_INSTALLED = "E-NOT-INSTALLED"
E_DOWNGRADE = "E-DOWNGRADE"
E_TOO_OLD = "E-TOO-OLD"
E_NO_VERSION = "E-NO-VERSION"
E_LOCK = "E-LOCK"
E_SUDO = "E-SUDO"
E_APT = "E-APT"
E_DOWNLOAD = "E-DOWNLOAD"
E_CHECKSUM = "E-CHECKSUM"
E_KEY = "E-KEY"
E_SIGNATURE = "E-SIGNATURE"
E_VERIFY = "E-VERIFY"
E_COMMAND = "E-COMMAND"
E_TTY = "E-TTY"
E_USAGE = "E-USAGE"
E_FILE = "E-FILE"
E_UPDATE = "E-UPDATE"


class KinobuError(Exception):
    """A failure with a code, a message for people new to Linux and an optional hint."""

    def __init__(self, code: str, message: str, hint: str = "") -> None:
        """Keep the code, the message and the hint."""
        super().__init__(f"{code}: {message}")
        self.code = code
        self.message = message
        self.hint = hint


class VerifyError(KinobuError):
    """A change was applied but the check still finds it different."""

    def __init__(self, step_id: str, what: str) -> None:
        """Name the step and what is still different."""
        super().__init__(E_VERIFY, f"{what} (step {step_id}) did not hold after the change")
        self.step_id = step_id
