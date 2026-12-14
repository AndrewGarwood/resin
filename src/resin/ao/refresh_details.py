"""
*`@file`* `ao/refresh_details`
"""
from dataclasses import dataclass
from datetime import datetime
from typing import (TypeAlias, Any)
from json import dumps
from lute import LogMsg, annotate


@dataclass(repr=False)
class RefreshDetails:
    ds_alias: str
    prompts_applied: tuple[str, ...] = ()
    responses: tuple[tuple[str, int], ...] = ()
    completion_verified: bool = False
    live_semantics_verified: bool = False

    def __init__(self,
        ds_alias: str,
        prompts_applied: tuple[str, ...] = (),
        responses: tuple[tuple[str, int], ...] = (),
        completion_verified: bool = False,
        live_semantics_verified: bool = False,
        last_data_update: Any | None = None,
        last_data_update_max: Any | None = None,
    ):
        self.ds_alias = ds_alias
        self.prompts_applied = prompts_applied
        self.responses = responses
        self.completion_verified = completion_verified
        self.live_semantics_verified = live_semantics_verified
        self._last_data_update = last_data_update
        self._last_data_update_max = last_data_update_max

    @property
    def last_data_update(self) -> datetime | None:
        """
        *`@raises`* `RuntimeError` if `self._last_data_update` is not `datetime` or `None`
        """
        if (self._last_data_update is not None 
            and not isinstance(self._last_data_update, datetime)
        ):
            raise RuntimeError(LogMsg(
                f"self._last_data_update is not instance of datetime or None",
                _last_data_update=annotate(self.last_data_update)
            ))
        return self._last_data_update
    
    @property
    def last_data_update_max(self) -> datetime | None:
        """
        *`@raises`* `RuntimeError` if `self._last_data_update_max` is not `datetime` or `None`
        """
        if (self._last_data_update_max is not None 
            and not isinstance(self._last_data_update_max, datetime)
        ):
            raise RuntimeError(LogMsg(
                f"self._last_data_update_max is not instance of datetime or None",
                _last_data_update_max=annotate(self.last_data_update_max)
            ))
        return self._last_data_update_max
    
    def to_dict(self) -> dict[str, Any]:
        _last_update_raw = self._last_data_update
        _last_update_serial = (
            _last_update_raw if _last_update_raw is None 
            else _last_update_raw.isoformat() if isinstance(_last_update_raw, datetime) 
            else str(_last_update_raw)
            )
        _last_max_raw = self._last_data_update_max
        _last_max_serial = (
            _last_max_raw if _last_max_raw is None 
            else _last_max_raw.isoformat() if isinstance(_last_max_raw, datetime) 
            else str(_last_max_raw)
        )
        return {
            "ds_alias": self.ds_alias,
            "last_data_update": _last_update_serial,
            "last_data_update_max": _last_max_serial,
            "prompts_applied": list(self.prompts_applied),
            "responses": list(self.responses),
            "completion_verified": self.completion_verified,
            "live_semantics_verified": self.live_semantics_verified,
        }

    def __str__(self):
        return "<AoRefreshDetails>" + dumps(self.to_dict(), indent=4)

__all__ = ["RefreshDetails"]