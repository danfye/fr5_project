"""fr5lab.plotting: the three-way figures and their error figures, in the SPH-ANCF paper style."""

import dataclasses
import tempfile
import unittest
from pathlib import Path

import matplotlib
import numpy as np
from PIL import Image

from fr5lab.experiments.kinematics import compare
from fr5lab.experiments.kinematics.theory import joint_center_table
from fr5lab.plotting import kinematics, style
from fr5lab.trajectory import cycloidal_trajectory

START = (6.545, -59.43, 35.74, -67.68, -85.87, -136.24)
LAG_S = 0.07
OFFSET_MM = 0.001


def theory_table():
    return joint_center_table(cycloidal_trajectory(START, (15.0, 0, 0, 0, 0, 0), 2.0))


def delayed(table, lag_s):
    """The same motion recorded lag_s later, with rest before and after as a measurement has."""
    step = float(np.median(np.diff(table.time_s)))
    pad = int(round(0.3 / step))
    time_s = np.concatenate([table.time_s[0] - step * np.arange(pad, 0, -1), table.time_s,
                             table.time_s[-1] + step * np.arange(1, pad + 1)]) + lag_s

    def extend(values):
        return np.concatenate([np.repeat(values[:1], pad, axis=0), values, np.repeat(values[-1:], pad, axis=0)])

    still = {name: np.concatenate([np.zeros_like(getattr(table, name)[:pad]), getattr(table, name),
                                   np.zeros_like(getattr(table, name)[:pad])])
             for name in ("qd_deg_s", "velocities_mm_s", "omegas_rad_s", "qdd_deg_s2", "accelerations_mm_s2")}
    return dataclasses.replace(table, time_s=time_s, q_deg=extend(table.q_deg), centers_mm=extend(table.centers_mm),
                               **still)


class ThreeWayTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.theory = theory_table()
        cls.simulation = dataclasses.replace(cls.theory, centers_mm=cls.theory.centers_mm + OFFSET_MM)
        cls.measured = delayed(cls.theory, LAG_S)

    def test_errors_and_lag(self):
        position = kinematics.three_way(self.theory, "position", "J4", self.simulation, [self.measured]).summary()
        self.assertAlmostEqual(position["simulation_rms"], OFFSET_MM * np.sqrt(3), places=9)
        self.assertAlmostEqual(position["lags_s"][0], LAG_S, places=3)
        self.assertLess(position["measured_rms"][0], 0.01)
        self.assertAlmostEqual(position["theory_peak"], 150.85, places=1)
        velocity = kinematics.three_way(self.theory, "velocity", "J4", self.simulation, [self.measured]).summary()
        self.assertEqual(velocity["simulation_rms"], 0.0)
        self.assertLess(velocity["measured_rms"][0], 0.05)

    def test_displacement_starts_at_zero(self):
        data = kinematics.three_way(self.theory, "position", "J4")
        self.assertEqual(data.magnitude(data.theory)[0], 0.0)

    def test_figures_written_in_paper_size(self):
        font_size = matplotlib.rcParams["font.size"]
        with tempfile.TemporaryDirectory() as tmp:
            summaries = kinematics.write_figures(Path(tmp), self.theory, "J4", self.simulation, [self.measured] * 3)
            self.assertEqual([s["quantity"] for s in summaries], ["position", "velocity", "acceleration"])
            for summary in summaries:
                self.assertEqual(len(summary["measured_rms"]), 3)
                with Image.open(summary["path"]) as image:
                    self.assertEqual(image.size[0], int(style.FIGSIZE[0] * style.DPI))
                    self.assertGreater(image.size[1], int(style.FIGSIZE[1] * style.DPI))
        self.assertEqual(matplotlib.rcParams["font.size"], font_size, "paper_rc must not leak into global rcParams")

    def test_theory_without_acceleration_or_platforms(self):
        without = dataclasses.replace(self.theory, qdd_deg_s2=None, accelerations_mm_s2=None)
        with tempfile.TemporaryDirectory() as tmp:
            summaries = kinematics.write_figures(Path(tmp), without, "J3")
            self.assertEqual([s["quantity"] for s in summaries], ["position", "velocity"])
            self.assertIsNone(summaries[0]["simulation_rms"])
            self.assertEqual(sorted(p.name for p in Path(tmp).iterdir()),
                             ["J3_position_three_way.png", "J3_velocity_three_way.png"])

    def test_compare_picks_simulation_and_fitted_measurement(self):
        platforms = {"chrono": self.simulation, "actual": self.simulation, "actual_fit": self.measured}
        with tempfile.TemporaryDirectory() as tmp:
            summaries = compare.save_three_way_figures(Path(tmp), self.theory, platforms, "J4")
            self.assertEqual(len(summaries), 3)
            self.assertAlmostEqual(summaries[0]["lags_s"][0], LAG_S, places=3)
            self.assertEqual(compare.save_three_way_figures(Path(tmp), self.theory, {}, "J4"), [])

    def test_legend_quotes_the_statistic_each_criterion_judges(self):
        for quantity, measured in (("position", "实验测量 max"), ("velocity", "实验测量 RMS")):
            with style.paper_rc():
                data = kinematics.three_way(self.theory, quantity, "J4", self.simulation, [self.measured])
                fig = kinematics.figure(data)
                errors = next(ax for ax in fig.axes if ax.get_yscale() == "log")
                labels = [text.get_text() for text in errors.get_legend().get_texts()]
                self.assertEqual(len(labels), 2, labels)          # statistic and threshold share an entry
                self.assertTrue(labels[0].startswith(measured), labels)
                self.assertTrue(labels[1].startswith("仿真计算 max"), labels)
                self.assertTrue(all(" ≤ " in label for label in labels), labels)
                self.assertNotIn("mm", "".join(labels))         # units are on the axis
                # The threshold lines count as data: the legend may not hide them.
                self.assertFalse(style.legend_overlaps_data(fig, errors, errors.get_legend()))

    def test_a_failed_run_is_not_printed_as_within_its_threshold(self):
        far = dataclasses.replace(self.measured, centers_mm=self.measured.centers_mm + 5.0)
        with style.paper_rc():
            data = kinematics.three_way(self.theory, "position", "J4", self.simulation, [far])
            fig = kinematics.figure(data)
            errors = next(ax for ax in fig.axes if ax.get_yscale() == "log")
            label = errors.get_legend().get_texts()[0].get_text()
        self.assertRegex(label, r"^实验测量 max [\d.]+ > 0\.5 超差$")

    def test_a_slow_motion_shows_its_acceleration_error_without_a_verdict(self):
        slow = joint_center_table(cycloidal_trajectory(START, (15.0, 0, 0, 0, 0, 0), 4.0))
        with style.paper_rc():
            data = kinematics.three_way(slow, "acceleration", "J4", slow, [delayed(slow, LAG_S)])
            self.assertLess(data.theory_peak, 120.0)
            fig = kinematics.figure(data)
            errors = next(ax for ax in fig.axes if ax.get_yscale() == "log")
            labels = [text.get_text() for text in errors.get_legend().get_texts()]
        self.assertRegex(labels[0], r"^实验测量 RMS \S+（不作判定）$")
        black = [line for line in errors.lines if line.get_color() == style.MEASURED_THRESHOLD["color"]]
        self.assertEqual([line.get_linewidth() for line in black], [style.SIMULATION_THRESHOLD["linewidth"]])

    def test_a_run_whose_lag_is_not_found_is_drawn_as_recorded_without_a_verdict(self):
        def part(first_s, last_s, shift_s=0.0):
            """What was recorded between two times, as if the rest had been lost."""
            table = self.measured
            keep = (table.time_s >= first_s) & (table.time_s <= last_s)
            cut = {field.name: getattr(table, field.name)[keep] for field in dataclasses.fields(table)
                   if isinstance(getattr(table, field.name), np.ndarray) and len(getattr(table, field.name)) == len(keep)}
            return dataclasses.replace(table, **{**cut, "time_s": cut["time_s"] + shift_s})

        # Too short to align; and no sample at the theory times at all.
        for run, statistic in ((part(0.0, 0.5), r"[\d.]+"), (part(0.0, 0.5, shift_s=9.0), "—")):
            for quantity in ("position", "velocity", "acceleration"):
                with self.subTest(quantity=quantity, statistic=statistic), style.paper_rc():
                    data = kinematics.three_way(self.theory, quantity, "J4", self.simulation, [run])
                    self.assertEqual(data.lags_s, [None])
                    judged = data.summary()
                    self.assertIsNone(judged["measured_judgements"][0]["passed"])
                    self.assertIsNone(judged["lag_judgements"][0]["value"])
                    self.assertTrue(judged["simulation_judgement"]["passed"])
                    fig = kinematics.figure(data)
                    fig.canvas.draw()
                    errors = next(ax for ax in fig.axes if ax.get_yscale() == "log")
                    self.assertRegex(errors.get_legend().get_texts()[0].get_text(),
                                     rf"^实验测量 (max|RMS) {statistic}（不作判定）$")

    def test_format_value(self):
        self.assertEqual(kinematics.format_value(5.6e-5), "5.6×10⁻⁵")
        self.assertEqual(kinematics.format_value(6.873), "6.87")
        self.assertEqual(kinematics.format_value(float("nan")), "—")


class StyleTest(unittest.TestCase):
    def test_font_list_is_an_explicit_family(self):
        params = style.rc_params()
        self.assertIsInstance(params["font.family"], list)
        self.assertEqual(params["font.family"][-1], "DejaVu Serif")
        self.assertEqual(params["axes.labelsize"], 21)
        self.assertEqual(params["xtick.labelsize"], 19)

    def test_legend_cleared_on_log_axis(self):
        with style.paper_rc():
            fig, ax = style.new_figure()
            time_s = np.linspace(0, 2, 200)
            ax.plot(time_s, 10 ** (np.sin(time_s) + 1), label="曲线")
            style.set_log_limits(ax, 10 ** (np.sin(time_s) + 1), headroom_decades=0.0)
            legend = style.inside_legend(ax)
            style.legend_clear_of_data(fig, ax, legend)
            self.assertFalse(style.legend_overlaps_data(fig, ax, legend))

    def test_constant_curve_gets_a_fixed_band(self):
        time_s = np.linspace(0, 2, 50)
        for values, centre in ((1e-14 * np.sin(time_s), 0.0), (6.545 + 1e-14 * np.sin(time_s), 6.545)):
            with style.paper_rc():
                fig, ax = style.new_figure()
                ax.plot(time_s, values)
                style.set_padded_limits(ax, time_s, values, y_headroom=0.12)
                fig.canvas.draw()
                low, high = ax.get_ylim()
                self.assertAlmostEqual(high - low, style.FLAT_BAND * 1.12)
                self.assertAlmostEqual(low, centre - 0.5 * style.FLAT_BAND)
                self.assertEqual(ax.yaxis.get_major_formatter().get_offset(), "")

    def test_wide_legend_drops_columns(self):
        with style.paper_rc():
            fig, ax = style.new_figure()
            time_s = np.linspace(0, 2, 50)
            ax.plot(time_s, time_s, label="理论（基点法）很长的图例文字")
            ax.plot(time_s, 2 * time_s, label="实测（5 点滑动平均）很长的图例文字")
            legend = style.inside_legend(ax, ncol=2)
            fig.canvas.draw()
            self.assertLessEqual(legend.get_window_extent().x1, ax.get_window_extent().x1)


if __name__ == "__main__":
    unittest.main()
