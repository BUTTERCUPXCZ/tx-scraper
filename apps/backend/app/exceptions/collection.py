class CollectionError(Exception):
    """A registry entry that could not be collected. Nothing is persisted. `code` is safe to store and show."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
