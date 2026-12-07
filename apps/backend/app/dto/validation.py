from dataclasses import dataclass, field


@dataclass(frozen=True)
class CheckResult:
    """One docs/08 check. `severity` says what a failure means: quarantine the version, or ask for review."""

    check_key: str
    outcome: str  # pass | fail | warn | not_checked
    severity: str = "quarantine"
    evidence: dict = field(default_factory=dict)

    @property
    def quarantines(self) -> bool:
        return self.outcome == "fail" and self.severity == "quarantine"
