class JobError(Exception):
    """A job request that cannot be carried out; nothing was written. `code` is safe to store and show."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
