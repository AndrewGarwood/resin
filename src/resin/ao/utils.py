"""
*`@file`* `ao/utils`
"""

import time
from typing import Any, Callable, Sequence

from pywintypes import com_error
from pyqi import (require, export)
from lute import LogMsg
from resin._workbook.deadline import Deadline
from resin._workbook.exceptions import (
    ConnectionBindingError,
    ExcelComValueError
)
from resin._workbook.utils import is_excel_error_value
from resin.models._field.value_options import ValueRangeDict
from .constants import BUSY_HRESULTS, COM_ADD_IN_NAME, ANALYSIS_PLUGIN_ID
from .types import (AoResponseTuple, AoMacro, AoProp, AoCommandError)
from resin.utils import runtime





def require_ao_bool(value: object, /, label: str) -> bool:
    if isinstance(value, bool):
        return value
    if is_excel_error_value(value):
        raise ExcelComValueError(f"{label} returned an Excel error")
    if isinstance(value, (int, float)) and value in (0, 1):
        return bool(value)
    raise AoCommandError(f"{label} returned a non-boolean AO value")

def is_busy(error: Exception) -> bool:
    hresult = getattr(error, "hresult", None)
    if hresult is None and error.args:
        hresult = error.args[0]
    return isinstance(hresult, int) and hresult in BUSY_HRESULTS


def to_error_tuple(value: Any, /) -> AoResponseTuple:
    """ *`@returns`* `(response_code, message)` """
    while isinstance(value, (tuple, list)) and len(value) == 1:
        value = value[0]
    if value is None or value == "":
        return None, None
    if isinstance(value, Sequence) and not isinstance(value, (str, bytes, bytearray)):
        if len(value) >= 2:
            return (
                str(value[0]) if value[0] is not None else None, 
                str(value[1])
            )
    return str(value), None

def error_is_clear(value: Any, /) -> bool:
    code, message = to_error_tuple(value)
    return code in (None, "", "0", "0.0") and message in (None, "", "None")

def _probe_macro_readiness(
        excel: Any, 
        deadline: Deadline, 
        /, 
        *, 
        label = "AO macro readiness"
    ):
    while True:
        deadline.check(label)
        try:
            excel.Run(AoMacro.GET_PROPERTY.value, AoProp.LAST_ERROR.value)
        except Exception as e:
            if (not is_busy(e)):
                raise ConnectionBindingError(LogMsg.err(e,
                    "Encountered error not related to is_busy() when probing macro readiness"
                    )) from e
            deadline.pause()
        else:
            deadline.check(label)
            return


def ensure_sap_ao_ready(
    excel: Any,
    *,
    timeout_seconds: float = 90,
    poll_seconds: float = 1,
    addin_name: str = COM_ADD_IN_NAME,
    clock: Callable[[], float] = time.monotonic,
    sleep: Callable[[float], None] = time.sleep,
    pump: Callable[[], None] = runtime.pump_waiting_messages,
) -> None:
    """Connect the configured COM add-in and activate Analysis before probing."""
    deadline = Deadline(
        require.positive_number(timeout_seconds, "timeout_seconds"),
        clock=clock, sleep=sleep, pump=pump,
        poll_seconds=require.positive_number(poll_seconds, "poll_seconds"),
    )
    try:
        addin = excel.COMAddIns.Item(addin_name)
        if not bool(addin.Connect):
            addin.Connect = True
        if not bool(addin.Connect):
            raise ConnectionBindingError(f"AO add-in {addin_name!r} is not connected")
    except com_error as error:
        raise ConnectionBindingError(LogMsg.err(
            error, f"Cannot connect AO add-in {addin_name!r}"
        )) from error

    while True:
        deadline.check("AO Analysis plug-in activation")
        try:
            automation = addin.Object
            if automation is not None:
                if not automation.ActivatePlugin(ANALYSIS_PLUGIN_ID):
                    raise ConnectionBindingError(
                        f"AO add-in {addin_name!r} rejected Analysis plug-in activation"
                    )
                break
        except com_error as error:
            if not is_busy(error):
                raise ConnectionBindingError(LogMsg.err(
                    error, f"Cannot activate the Analysis plug-in in AO add-in {addin_name!r}"
                )) from error
        deadline.pause()

    _probe_macro_readiness(excel, deadline)

def compile_range_dict(value: ValueRangeDict, /, *, exclude: bool = False) -> str:
    """
    - in accordance with:
    [Syntax for Entering Values](https://help.sap.com/docs/SAP_ANALYSIS_OFFICE_CLOUD/b25c777a2c8c4e3da2f472cce24f289c/f2714a1f6c9b1014bf2c9a7eb0e91070.html)
    - *`@returns`* `f"!{_range}" if exclude else _range` where `_range = f"{value['lower']} - {value['upper']}"`
    """
    _range = f"{value['lower']} - {value['upper']}"
    return f"!{_range}" if exclude else _range

# TODO: handle escaping characters in a value. 
# b/c some, like `!` and `-` are interpreted by sapao  / used in syntax rules 

__all__ = export(
    is_busy, 
    error_is_clear, 
    ensure_sap_ao_ready, 
    to_error_tuple, 
    require_ao_bool,
    _probe_macro_readiness,
    compile_range_dict
)