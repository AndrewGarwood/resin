import unittest
from contextlib import nullcontext
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import ANY, MagicMock, Mock, PropertyMock, call, patch

from pywintypes import com_error

from resin._workbook.exceptions import ConnectionBindingError, RefreshTimeoutError
from resin.ao import Controller, ControllerOptions, WorkbookOptions
from resin.ao.types import AoCmd, AoMacro, RefreshActiveStatus
from resin.ao.utils import ensure_sap_ao_ready


class AOReadinessTests(unittest.TestCase):
    def setUp(self):
        self.elapsed = 0.0
        self.actions = Mock()
        self.addin = Mock(Connect=True)
        self.automation = SimpleNamespace(ActivatePlugin=self.actions.activate)
        self.actions.activate.return_value = True
        self.lookup = Mock(return_value=self.addin)
        self.excel = SimpleNamespace(
            COMAddIns=SimpleNamespace(Item=self.lookup),
            Run=self.actions.run,
        )

    def readiness(self):
        ensure_sap_ao_ready(
            self.excel,
            timeout_seconds=1,
            poll_seconds=0.25,
            addin_name="Configured.Analysis",
            clock=lambda: self.elapsed,
            sleep=self.advance,
            pump=self.actions.pump,
        )

    def advance(self, seconds):
        self.elapsed += seconds

    def test_waits_for_automation_and_activates_before_probing(self):
        busy = com_error(-2147418111, "Excel is busy", None, None)
        type(self.addin).Object = PropertyMock(side_effect=[None, busy, self.automation])

        self.readiness()

        self.lookup.assert_called_once_with("Configured.Analysis")
        self.assertEqual(self.elapsed, 0.5)
        self.assertEqual(
            [call[0] for call in self.actions.mock_calls],
            ["pump", "pump", "activate", "run"],
        )
        self.actions.activate.assert_called_once_with("com.sap.ip.bi.pioneer")
        self.actions.run.assert_called_once_with("SAPGetProperty", "LastError")

    def test_automation_timeout_stops_without_probing(self):
        self.addin.Object = None

        with self.assertRaises(RefreshTimeoutError):
            self.readiness()

        self.assertEqual(self.elapsed, 1)
        self.actions.activate.assert_not_called()
        self.actions.run.assert_not_called()

    def test_rejected_activation_stops_without_probing(self):
        self.addin.Object = self.automation
        self.actions.activate.return_value = False

        with self.assertRaisesRegex(ConnectionBindingError, "rejected"):
            self.readiness()

        self.actions.run.assert_not_called()


class AOControllerReadinessTests(unittest.TestCase):
    def setUp(self):
        staging = self.enterContext(TemporaryDirectory())
        self.calls = Mock()
        excel = SimpleNamespace(
            Workbooks=self.calls.Workbooks,
            Ready=True,
            CalculationState=0,
        )
        self.session = MagicMock(excel=excel, pid=123)
        self.session.__enter__.return_value = self.session
        self.controller = Controller(
            ControllerOptions.from_dict({"staging": staging}),
            session_factory=lambda: self.session,
            pump=lambda: None,
        )
        self.calls.ensure_ready.__name__ = "ensure_sap_ao_ready"
        self.enterContext(patch(
            "resin.ao.controller.ensure_sap_ao_ready", self.calls.ensure_ready
        ))

    def test_activates_on_temporary_workbook_before_enter_returns(self):
        with self.controller:
            self.calls.controller_ready()

        self.assertEqual(self.calls.mock_calls, [
            call.Workbooks.Add(),
            call.ensure_ready(
                self.session.excel,
                addin_name=self.controller.options.addin_name,
                timeout_seconds=ANY,
                poll_seconds=self.controller.options.poll_seconds,
                clock=self.controller._clock,
                sleep=self.controller._sleep,
                pump=self.controller._pump,
            ),
            call.Workbooks.Add().Close(SaveChanges=False),
            call.controller_ready(),
        ])

    def test_refresh_dispatches_before_requiring_a_connected_datasource(self):
        txn = SimpleNamespace(
            wb=Mock(),
            deadline=self.controller.deadline(1),
            last_timestamp=None,
            phase="open",
        )
        with (
            self.controller,
            patch.object(self.controller, "operation", return_value=nullcontext(txn)),
            patch.object(self.controller, "_timestamp", return_value=None),
            patch.object(self.controller, "_wait_datasource") as wait_datasource,
            patch.object(self.controller, "_checked") as checked,
            patch.object(self.controller, "_wait_completion", side_effect=StopIteration),
        ):
            with self.assertRaises(StopIteration):
                self.controller.refresh(WorkbookOptions("report.xlsx"))

        wait_datasource.assert_not_called()
        checked.assert_called_once()
        self.assertEqual(checked.call_args.args, (AoMacro.EXEC_CMD, str(AoCmd.REFRESH_DATA)))

    def test_resumes_variable_submission_before_reenabling_refresh(self):
        deadline = self.controller.deadline(1)
        for resume in (
            lambda: self.controller._refresh_status(RefreshActiveStatus.ACTIVE, deadline),
            lambda: self.controller._restore_refresh(deadline),
        ):
            with self.subTest(resume=resume), patch.object(self.controller, "_checked") as checked:
                resume()
                self.assertEqual([c.args for c in checked.call_args_list], [
                    (AoMacro.EXEC_CMD, str(AoCmd.PAUSE_VARIABLE_SUBMIT), "Off"),
                    (AoMacro.SET_REFRESH, "On"),
                ])
