"""Offline validation of the disabled first live experiment proposal."""
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Literal

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, ValidationError, field_validator, model_validator

from services.inference_gateway.gateway import DESTINATION, INPUT_CEILING, OUTPUT_CEILING, Settings


class SmokePlan(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, frozen=True)

    enabled: Literal[False]
    provider: Literal["openrouter"]
    workload: Literal["synthetic-inventory-v1"]
    endpoint: Literal[DESTINATION]
    configuration: Settings | None
    trials: Literal[1]
    max_requests: Literal[1]
    retries: Literal[0]
    max_input_tokens: Literal[INPUT_CEILING]
    max_output_tokens: Literal[OUTPUT_CEILING]
    max_spend_microusd: int = Field(ge=0, le=1_000_000_000)
    window_start: AwareDatetime | None
    window_end: AwareDatetime | None

    @field_validator("trials", "max_requests", "retries", "max_input_tokens", "max_output_tokens", mode="before")
    @classmethod
    def strict_limit(cls, value):
        if type(value) is not int:
            raise ValueError("Incorrect limit type")
        return value

    @field_validator("enabled", mode="before")
    @classmethod
    def disabled_only(cls, value):
        if value is not False:
            raise ValueError("Live execution must remain disabled")
        return value

    @model_validator(mode="after")
    def check_policy(self):
        if self.configuration is None:
            if self.max_spend_microusd or self.window_start or self.window_end:
                raise ValueError("An unconfigured proposal must have zero budget and no window")
            return self
        config = self.configuration
        if (config.route == "auto" or self.max_spend_microusd == 0
                or config.retries != 0 or config.requests_per_minute != 1
                or config.global_budget != self.max_spend_microusd
                or config.estimate > self.max_spend_microusd):
            raise ValueError("Configuration must fit the single-request cap and reservation")
        if (self.window_start is None or self.window_end is None
                or not timedelta(seconds=config.timeout_seconds) <= self.window_end - self.window_start <= timedelta(minutes=5)):
            raise ValueError("A bounded window must cover the request deadline")
        return self

    def window_open(self, now: datetime) -> bool:
        return (
            self.configuration is not None
            and now.utcoffset() is not None
            and self.window_start is not None and self.window_end is not None
            and self.window_start <= now and now + timedelta(seconds=self.configuration.timeout_seconds) <= self.window_end
        )


def main():
    import argparse

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("proposal", type=Path)
    arguments = parser.parse_args()
    try:
        with arguments.proposal.open("rb") as proposal:
            raw = proposal.read(16385)
        if len(raw) > 16384:
            raise ValueError
        plan = SmokePlan.model_validate_json(raw)
    except (ValidationError, ValueError, OSError):
        parser.exit(2, "Smoke proposal is invalid. Live execution remains disabled.\n")
    window = "open" if plan.window_open(datetime.now(timezone.utc)) else "closed"
    print(f"Proposal valid. Approval window {window}. Live execution disabled.")


if __name__ == "__main__":
    main()
