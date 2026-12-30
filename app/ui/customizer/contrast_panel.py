"""Accessibility and contrast panel of the Theme Customizer.

The panel shows the WCAG 2.x contrast report of the unsaved theme: the ratio
of every checked foreground/background pair, the AA and AAA status and a
readable warning for every failing pair.  Low contrast never blocks editing
or saving.
"""

from __future__ import annotations

from PySide6.QtWidgets import (
    QFrame,
    QGridLayout,
    QLabel,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from app.themes import (
    TEXT_CONTRAST_PAIRS,
    WCAG_AA_NORMAL_TEXT,
    WCAG_AAA_NORMAL_TEXT,
    ContrastReport,
)
from app.ui.settings.pages.base import repolish

CONTRAST_HEADERS: tuple[str, ...] = ("Colour pair", "Ratio", "AA", "AAA")
"""Column headings of the contrast table."""


class ContrastPanel(QWidget):
    """WCAG contrast table and warnings for the theme that is being edited."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("contrastPanel")
        self.report: ContrastReport | None = None

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(8)

        self.summary_label = QLabel("No contrast report yet.", self)
        self.summary_label.setObjectName("emptyState")
        self.summary_label.setWordWrap(True)
        layout.addWidget(self.summary_label)

        self.table = QWidget(self)
        self.table.setObjectName("contrastTable")
        self.grid = QGridLayout(self.table)
        self.grid.setContentsMargins(0, 0, 0, 0)
        self.grid.setHorizontalSpacing(10)
        self.grid.setVerticalSpacing(4)
        for column, heading in enumerate(CONTRAST_HEADERS):
            label = QLabel(heading, self.table)
            label.setObjectName("filterLabel")
            self.grid.addWidget(label, 0, column)

        self.pair_labels: dict[tuple[str, str], QLabel] = {}
        self.ratio_labels: dict[tuple[str, str], QLabel] = {}
        self.aa_labels: dict[tuple[str, str], QLabel] = {}
        self.aaa_labels: dict[tuple[str, str], QLabel] = {}
        for row, (foreground, background) in enumerate(TEXT_CONTRAST_PAIRS, start=1):
            key = (foreground.value, background.value)
            pair_label = QLabel(f"{foreground.value} on {background.value}", self.table)
            pair_label.setObjectName("tokenLabel")
            ratio_label = QLabel("-", self.table)
            ratio_label.setObjectName("tokenRgb")
            aa_label = QLabel("-", self.table)
            aa_label.setObjectName("contrastBadge")
            aaa_label = QLabel("-", self.table)
            aaa_label.setObjectName("contrastBadge")
            self.grid.addWidget(pair_label, row, 0)
            self.grid.addWidget(ratio_label, row, 1)
            self.grid.addWidget(aa_label, row, 2)
            self.grid.addWidget(aaa_label, row, 3)
            self.pair_labels[key] = pair_label
            self.ratio_labels[key] = ratio_label
            self.aa_labels[key] = aa_label
            self.aaa_labels[key] = aaa_label
        self.grid.setColumnStretch(0, 1)

        self.scroll = QScrollArea(self)
        self.scroll.setObjectName("contrastScroll")
        self.scroll.setWidgetResizable(True)
        self.scroll.setFrameShape(QFrame.Shape.NoFrame)
        self.scroll.setWidget(self.table)
        self.scroll.setMinimumHeight(190)
        layout.addWidget(self.scroll)

        self.warning_label = QLabel("", self)
        self.warning_label.setObjectName("statusWarning")
        self.warning_label.setWordWrap(True)
        layout.addWidget(self.warning_label)

    # -- Properties -------------------------------------------------------

    @property
    def warnings(self) -> tuple[str, ...]:
        """The contrast warnings that are shown now."""
        if self.report is None:
            return ()
        return tuple(self.report.warnings)

    def aa_passed(self, foreground: str, background: str) -> bool | None:
        """Return the AA status of one pair, or ``None`` before a report is shown."""
        label = self.aa_labels.get((foreground, background))
        if label is None:
            return None
        return label.property("pass") == "true"

    def aaa_passed(self, foreground: str, background: str) -> bool | None:
        """Return the AAA status of one pair, or ``None`` before a report is shown."""
        label = self.aaa_labels.get((foreground, background))
        if label is None:
            return None
        return label.property("pass") == "true"

    # -- Operations -------------------------------------------------------

    def set_report(self, report: ContrastReport) -> None:
        """Show ``report``: ratio, AA and AAA status of every pair and warnings."""
        self.report = report
        total = len(report.checks)
        failures = len(report.failures)
        if failures == 0:
            self.summary_label.setText(
                f"All {total} checked colour pairs pass WCAG AA ({WCAG_AA_NORMAL_TEXT:g}:1)."
            )
        else:
            self.summary_label.setText(
                f"{failures} of {total} checked colour pairs are below WCAG AA "
                f"({WCAG_AA_NORMAL_TEXT:g}:1). Low contrast does not stop you from "
                "editing or saving the theme."
            )
        for check in report.checks:
            key = (check.foreground.value, check.background.value)
            ratio_label = self.ratio_labels.get(key)
            if ratio_label is None:
                continue
            ratio_label.setText(f"{check.ratio:.2f}:1")
            aa_label = self.aa_labels[key]
            aa_passed = check.ratio >= WCAG_AA_NORMAL_TEXT
            aa_label.setText("AA pass" if aa_passed else "AA fail")
            aa_label.setProperty("pass", "true" if aa_passed else "false")
            aa_label.setToolTip(
                f"Contrast {check.ratio:.2f}:1 against WCAG AA normal text "
                f"({WCAG_AA_NORMAL_TEXT:g}:1)."
            )
            repolish(aa_label)
            aaa_label = self.aaa_labels[key]
            aaa_passed = check.ratio >= WCAG_AAA_NORMAL_TEXT
            aaa_label.setText("AAA pass" if aaa_passed else "AAA fail")
            aaa_label.setProperty("pass", "true" if aaa_passed else "false")
            aaa_label.setToolTip(
                f"Contrast {check.ratio:.2f}:1 against WCAG AAA normal text "
                f"({WCAG_AAA_NORMAL_TEXT:g}:1)."
            )
            repolish(aaa_label)
        warnings = report.warnings
        if warnings:
            self.warning_label.setText("\n".join(warnings))
        else:
            self.warning_label.setText("No contrast warnings.")


__all__ = ["CONTRAST_HEADERS", "ContrastPanel"]
