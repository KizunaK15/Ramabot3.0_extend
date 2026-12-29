#!/usr/bin/env python3
"""Low-overhead CSV logger for RAMABOT V3 Mode 3 evaluation runs."""

import argparse
import csv
import datetime as dt
import json
import math
import os
import queue
import signal
import subprocess
import sys
import threading
import time
from pathlib import Path


DETECTOR_PARAMETERS = (
    "model_name",
    "input_size",
    "input_height",
    "conf_threshold",
    "nms_threshold",
    "min_distance",
    "max_distance",
    "depth_scale",
    "depth_offset",
    "lock_acquire_frames",
    "predict_timeout",
    "lock_timeout",
    "spatial_gate_base",
    "spatial_gate_max",
    "hist_min_similarity",
)
FOLLOWER_PARAMETERS = (
    "standoff_distance",
    "distance_deadband",
    "yaw_deadband",
    "kp_linear",
    "kp_angular",
    "max_linear_vel",
    "max_reverse_vel",
    "max_angular_vel",
    "max_linear_accel",
    "max_linear_decel",
    "max_angular_accel",
    "max_angular_decel",
    "rate",
    "target_timeout",
)

CSV_SCHEMAS = {
    "uji1_frames.csv": (
        "session_id", "run_id", "trial", "frame_idx", "infer_seq", "yolo_inference",
        "distance_gt_m", "people_expected", "detection_count", "depth_valid_count",
        "mean_confidence", "target_confidence", "z_raw_m", "z_corrected_m",
        "abs_error_m", "ape_pct", "fps_tracking", "fps_cnn", "infer_ms", "state",
        "target_id", "wall_time_utc", "monotonic_ns",
    ),
    "uji2_events.csv": (
        "session_id", "run_id", "trial", "clothing_condition", "event_seq", "event_type",
        "event_source", "state", "previous_state", "previous_target_id", "target_id",
        "hist_similarity", "spatial_gate_m", "confidence", "recovery_latency_s",
        "occlusion_duration_s", "note", "wall_time_utc", "ros_stamp_ns", "monotonic_ns",
    ),
    "uji3_control.csv": (
        "session_id", "run_id", "trial", "parameter_set", "parameter_source",
        "d_ref_m", "kv", "kw", "v_max_mps", "target_id", "state", "target_active",
        "target_x_odom_m", "target_y_odom_m", "robot_x_odom_m", "robot_y_odom_m",
        "robot_yaw_rad", "distance_m", "distance_error_m", "angle_error_rad",
        "cmd_linear_mps", "cmd_angular_rps", "odom_linear_mps", "odom_angular_rps",
        "wall_time_utc", "ros_stamp_ns", "monotonic_ns",
    ),
    "uji3_summary.csv": (
        "session_id", "run_id", "trial", "parameter_set", "parameter_source",
        "d_ref_m", "kv", "kw", "v_max_mps", "sample_count", "mean_error_m",
        "mean_abs_error_m", "rms_error_m", "min_dist_m", "overshoot_m",
        "distance_zero_crossings", "angle_zero_crossings", "oscillation_count",
    ),
    "uji4_sync.csv": (
        "session_id", "run_id", "trial", "source", "sequence", "state", "target_id",
        "lock_status_raw", "frame_id", "child_frame_id", "target_x_odom_m",
        "target_y_odom_m", "target_active", "cmd_linear_mps", "cmd_angular_rps",
        "odom_x_m", "odom_y_m", "odom_yaw_rad", "odom_linear_mps", "odom_angular_rps",
        "wall_time_utc", "ros_stamp_ns", "monotonic_ns",
    ),
    "resources.csv": (
        "session_id", "run_id", "trial", "wall_time_utc", "monotonic_ns",
        "cpu_total_pct", "ram_used_mb", "temperature_c",
    ),
}


def utc_now_iso():
    return dt.datetime.now(dt.timezone.utc).isoformat(timespec="milliseconds")


def _submit_failure_message(recorder):
    if recorder.error is not None:
        return "CSV writer failed: {}".format(recorder.error)
    return "CSV queue is full."


def _finite_float(value):
    try:
        result = float(value)
    except (TypeError, ValueError):
        return None
    return result if math.isfinite(result) else None


def calculate_error_metrics(distance_gt_m, distance_system_m):
    """Return absolute distance error and absolute percentage error."""
    ground_truth = _finite_float(distance_gt_m)
    measured = _finite_float(distance_system_m)
    if ground_truth is None or ground_truth <= 0.0:
        raise ValueError("distance_gt_m must be a finite value greater than zero")
    if measured is None:
        return {"abs_error_m": None, "ape_pct": None}
    absolute_error = abs(ground_truth - measured)
    return {
        "abs_error_m": absolute_error,
        "ape_pct": absolute_error / ground_truth * 100.0,
    }


def count_zero_crossings(values):
    previous_sign = 0
    crossings = 0
    for value in values:
        number = _finite_float(value)
        if number is None:
            continue
        sign = 1 if number > 0.0 else -1 if number < 0.0 else 0
        if sign and previous_sign and sign != previous_sign:
            crossings += 1
        if sign:
            previous_sign = sign
    return crossings


def summarize_control(rows, d_ref_m):
    distances = []
    distance_errors = []
    angle_errors = []
    for row in rows:
        distance = _finite_float(row.get("distance_m"))
        error = _finite_float(row.get("distance_error_m"))
        angle = _finite_float(row.get("angle_error_rad"))
        if distance is not None and error is not None and angle is not None:
            distances.append(distance)
            distance_errors.append(error)
            angle_errors.append(angle)

    sample_count = len(distance_errors)
    if sample_count:
        mean_error = sum(distance_errors) / sample_count
        mean_abs_error = sum(abs(value) for value in distance_errors) / sample_count
        rms_error = math.sqrt(sum(value * value for value in distance_errors) / sample_count)
        min_distance = min(distances)
        reference = _finite_float(d_ref_m)
        overshoot = max(0.0, reference - min_distance) if reference is not None else None
    else:
        mean_error = mean_abs_error = rms_error = min_distance = overshoot = None

    distance_crossings = count_zero_crossings(distance_errors)
    angle_crossings = count_zero_crossings(angle_errors)
    return {
        "sample_count": sample_count,
        "mean_error_m": mean_error,
        "mean_abs_error_m": mean_abs_error,
        "rms_error_m": rms_error,
        "min_dist_m": min_distance,
        "overshoot_m": overshoot,
        "distance_zero_crossings": distance_crossings,
        "angle_zero_crossings": angle_crossings,
        "oscillation_count": distance_crossings + angle_crossings,
    }


def parse_lock_status(value):
    parts = str(value).split(":")
    state = parts[0] if parts else ""
    target_id = None
    for part in parts[1:]:
        if part.startswith("ID="):
            try:
                target_id = int(part[3:])
            except ValueError:
                target_id = None
            break
    return state, target_id


def initialize_csv_schemas(out_dir, filenames=None):
    """Create CSV headers, or validate an existing file before appending."""
    directory = Path(out_dir)
    directory.mkdir(parents=True, exist_ok=True)
    selected = tuple(filenames) if filenames is not None else tuple(CSV_SCHEMAS)
    paths = {}
    for filename in selected:
        if filename not in CSV_SCHEMAS:
            raise ValueError("Unknown CSV schema: {}".format(filename))
        path = directory / filename
        fields = list(CSV_SCHEMAS[filename])
        if path.exists() and path.stat().st_size:
            with path.open("r", newline="", encoding="utf-8") as stream:
                existing_header = next(csv.reader(stream), [])
            if existing_header != fields:
                raise ValueError("CSV header mismatch in {}".format(path))
        else:
            with path.open("w", newline="", encoding="utf-8") as stream:
                csv.writer(stream).writerow(fields)
        paths[filename] = path
    return paths


def _wrap_angle(angle):
    return math.atan2(math.sin(angle), math.cos(angle))


def _yaw_from_quaternion(qx, qy, qz, qw):
    return math.atan2(
        2.0 * (qw * qz + qx * qy),
        1.0 - 2.0 * (qy * qy + qz * qz),
    )


class ControlSummaryAccumulator:
    def __init__(self):
        self.count = 0
        self.sum_error = 0.0
        self.sum_abs_error = 0.0
        self.sum_squared_error = 0.0
        self.min_distance = None
        self.distance_crossings = 0
        self.angle_crossings = 0
        self._previous_distance_sign = 0
        self._previous_angle_sign = 0

    @staticmethod
    def _record_crossing(value, previous_sign):
        sign = 1 if value > 0.0 else -1 if value < 0.0 else 0
        crossed = int(bool(sign and previous_sign and sign != previous_sign))
        return previous_sign if sign == 0 else sign, crossed

    def add(self, distance_m, distance_error_m, angle_error_rad):
        distance = _finite_float(distance_m)
        distance_error = _finite_float(distance_error_m)
        angle_error = _finite_float(angle_error_rad)
        if distance is None or distance_error is None or angle_error is None:
            return
        self.count += 1
        self.sum_error += distance_error
        self.sum_abs_error += abs(distance_error)
        self.sum_squared_error += distance_error * distance_error
        self.min_distance = distance if self.min_distance is None else min(self.min_distance, distance)
        self._previous_distance_sign, crossing = self._record_crossing(
            distance_error, self._previous_distance_sign
        )
        self.distance_crossings += crossing
        self._previous_angle_sign, crossing = self._record_crossing(
            angle_error, self._previous_angle_sign
        )
        self.angle_crossings += crossing

    def summary(self, d_ref_m):
        if self.count:
            mean_error = self.sum_error / self.count
            mean_abs_error = self.sum_abs_error / self.count
            rms_error = math.sqrt(self.sum_squared_error / self.count)
            overshoot = max(0.0, float(d_ref_m) - self.min_distance)
        else:
            mean_error = mean_abs_error = rms_error = self.min_distance = overshoot = None
        return {
            "sample_count": self.count,
            "mean_error_m": mean_error,
            "mean_abs_error_m": mean_abs_error,
            "rms_error_m": rms_error,
            "min_dist_m": self.min_distance,
            "overshoot_m": overshoot,
            "distance_zero_crossings": self.distance_crossings,
            "angle_zero_crossings": self.angle_crossings,
            "oscillation_count": self.distance_crossings + self.angle_crossings,
        }


def _common_row(event, session_id, run_id, trial):
    return {
        "session_id": session_id,
        "run_id": run_id,
        "trial": trial,
        "wall_time_utc": event.get("wall_time_utc"),
        "monotonic_ns": event.get("monotonic_ns"),
    }


class EvaluationProcessor:
    """Convert primitive callback records into CSV rows on the writer thread."""

    def __init__(self, args, session_id, run_id, parameters, parameter_sources, d_ref_m):
        self.args = args
        self.session_id = session_id
        self.run_id = run_id
        self.parameters = parameters
        self.parameter_sources = parameter_sources
        self.d_ref_m = d_ref_m
        self.stats_count = 0
        self.last_infer_seq = None
        self.inference_count = 0
        self.latest_stats = {}
        self.latest_state = None
        self.latest_target_id = None
        self.latest_odom = None
        self.latest_cmd = None
        self.last_event = None
        self.previous_state = None
        self.previous_target_id = None
        self.occlusion_start_ns = None
        self.occlusion_end_ns = None
        self.summary = ControlSummaryAccumulator()

    def _parameter_source_label(self, node_name):
        source = self.parameter_sources.get(node_name, {})
        labels = []
        if source.get("ros_parameters"):
            labels.append("ros_parameters")
        if source.get("yaml_fallback"):
            labels.append("yaml_fallback")
        return "+".join(labels) if labels else "unavailable"

    def handle(self, event):
        kind = event.get("kind")
        if kind == "stats":
            return self._handle_stats(event)
        if kind == "lock_status":
            return self._handle_lock_status(event)
        if kind == "target_pose":
            return self._handle_target_pose(event)
        if kind == "cmd_vel":
            self.latest_cmd = event
            return self._sync_rows(event)
        if kind == "odom":
            self.latest_odom = event
            return self._sync_rows(event)
        if kind == "manual":
            return self._handle_manual(event)
        if kind == "resource":
            row = _common_row(event, self.session_id, self.run_id, self.args.trial)
            row.update({
                "cpu_total_pct": event.get("cpu_total_pct"),
                "ram_used_mb": event.get("ram_used_mb"),
                "temperature_c": event.get("temperature_c"),
            })
            return [("resources.csv", row)]
        if kind == "finish":
            return self._finish_rows()
        return []

    def _handle_stats(self, event):
        data = event.get("data") or {}
        self.latest_stats = data
        rows = []
        if self.args.command == "uji1":
            if self.inference_count >= self.args.frames:
                return rows
            self.stats_count += 1
            yolo = data.get("yolo_inference") is True
            seq = data.get("infer_seq")
            try:
                seq = int(seq)
            except (TypeError, ValueError):
                seq = None
            if yolo and seq is not None and seq != self.last_infer_seq:
                self.last_infer_seq = seq
                self.inference_count += 1
            corrected = _finite_float(data.get("z_corrected_m"))
            metrics = calculate_error_metrics(self.args.distance, corrected)
            row = _common_row(event, self.session_id, self.run_id, self.args.trial)
            row.update({
                "frame_idx": self.stats_count,
                "infer_seq": seq,
                "yolo_inference": yolo,
                "distance_gt_m": self.args.distance,
                "people_expected": self.args.people,
                "detection_count": data.get("detection_count", 0),
                "depth_valid_count": data.get("depth_valid_count", 0),
                "mean_confidence": data.get("mean_confidence"),
                "target_confidence": data.get("target_confidence"),
                "z_raw_m": data.get("z_raw_m"),
                "z_corrected_m": corrected,
                "abs_error_m": metrics["abs_error_m"],
                "ape_pct": metrics["ape_pct"],
                "fps_tracking": data.get("fps"),
                "fps_cnn": data.get("cnn_fps"),
                "infer_ms": data.get("infer_ms"),
                "state": data.get("state"),
                "target_id": data.get("target_id"),
            })
            rows.append(("uji1_frames.csv", row))
        if self.args.command == "uji2":
            event_name = str(data.get("event") or "")
            if event_name.startswith(("AUTO_SWITCH", "REID_RECOVERED")) and event_name != self.last_event:
                self.last_event = event_name
                rows.append(self._event_row(
                    event, event_name.split(":", 1)[0], "auto",
                    state=data.get("state"), target_id=data.get("target_id"),
                    recovery_latency_s=self._consume_recovery_latency(event.get("monotonic_ns")),
                ))
        return rows

    def _handle_lock_status(self, event):
        state, target_id = parse_lock_status(event.get("status_text", ""))
        self.latest_state = state
        self.latest_target_id = target_id
        rows = []
        if self.args.command == "uji2":
            if state != self.previous_state:
                rows.append(self._event_row(
                    event, "STATE_TRANSITION", "auto", state=state,
                    previous_state=self.previous_state, target_id=target_id,
                ))
                if state == "LOCKED" and self.previous_state != "LOCKED":
                    latency = self._consume_recovery_latency(event.get("monotonic_ns"))
                    if latency is not None:
                        rows.append(self._event_row(
                            event, "LOCK_RECOVERED_AUTO", "auto", state=state,
                            previous_state=self.previous_state, target_id=target_id,
                            recovery_latency_s=latency,
                        ))
            if target_id != self.previous_target_id:
                rows.append(self._event_row(
                    event, "TARGET_ID_CHANGE", "auto", state=state,
                    previous_state=self.previous_state,
                    previous_target_id=self.previous_target_id, target_id=target_id,
                ))
            self.previous_state = state
            self.previous_target_id = target_id
        if self.args.command in ("uji3", "uji4"):
            rows.extend(self._sync_rows(event, state=state, target_id=target_id))
        return rows

    def _handle_target_pose(self, event):
        rows = []
        if self.args.command == "uji3":
            rows.append(("uji3_control.csv", self._control_row(event)))
        if self.args.command in ("uji3", "uji4"):
            rows.extend(self._sync_rows(event))
        return rows

    def _control_row(self, event):
        odom = self.latest_odom or {}
        cmd = self.latest_cmd or {}
        target_x = _finite_float(event.get("x"))
        target_y = _finite_float(event.get("y"))
        target_active = _finite_float(event.get("z"))
        state = self.latest_state
        distance = distance_error = angle_error = yaw = None
        if target_x is not None and target_y is not None and odom.get("x") is not None and odom.get("y") is not None:
            yaw = _yaw_from_quaternion(
                odom.get("qx", 0.0), odom.get("qy", 0.0),
                odom.get("qz", 0.0), odom.get("qw", 1.0),
            )
            dx = target_x - odom["x"]
            dy = target_y - odom["y"]
            distance = math.hypot(dx, dy)
            angle_error = _wrap_angle(math.atan2(dy, dx) - yaw)
            distance_error = distance - self.d_ref_m
            if target_active is not None and target_active > 0.0 and state in ("LOCKED", "PREDICT"):
                self.summary.add(distance, distance_error, angle_error)

        follower = self.parameters.get("safe_follower", {})
        row = _common_row(event, self.session_id, self.run_id, self.args.trial)
        row.update({
            "parameter_set": self.args.parameter_set,
            "parameter_source": self._parameter_source_label("safe_follower"),
            "d_ref_m": self.d_ref_m,
            "kv": follower.get("kp_linear"),
            "kw": follower.get("kp_angular"),
            "v_max_mps": follower.get("max_linear_vel"),
            "target_id": self.latest_target_id,
            "state": state,
            "target_active": bool(target_active is not None and target_active > 0.0),
            "target_x_odom_m": target_x,
            "target_y_odom_m": target_y,
            "robot_x_odom_m": odom.get("x"),
            "robot_y_odom_m": odom.get("y"),
            "robot_yaw_rad": yaw,
            "distance_m": distance,
            "distance_error_m": distance_error,
            "angle_error_rad": angle_error,
            "cmd_linear_mps": cmd.get("linear"),
            "cmd_angular_rps": cmd.get("angular"),
            "odom_linear_mps": odom.get("linear"),
            "odom_angular_rps": odom.get("angular"),
            "ros_stamp_ns": event.get("ros_stamp_ns"),
        })
        return row

    def _sync_rows(self, event, state=None, target_id=None):
        if self.args.command not in ("uji3", "uji4"):
            return []
        kind = event.get("kind")
        source = {
            "target_pose": "target_pose",
            "cmd_vel": "cmd_vel",
            "odom": "odom",
            "lock_status": "lock_status",
        }.get(kind)
        if source is None:
            return []
        if state is None:
            state = self.latest_state
        if target_id is None:
            target_id = self.latest_target_id
        row = {
            "session_id": self.session_id,
            "run_id": self.run_id,
            "trial": self.args.trial,
            "source": source,
            "sequence": event.get("sequence"),
            "state": state,
            "target_id": target_id,
            "lock_status_raw": event.get("status_text"),
            "frame_id": event.get("frame_id"),
            "child_frame_id": event.get("child_frame_id"),
            "wall_time_utc": event.get("wall_time_utc"),
            "ros_stamp_ns": event.get("ros_stamp_ns"),
            "monotonic_ns": event.get("monotonic_ns"),
        }
        if kind == "target_pose":
            row.update({
                "target_x_odom_m": event.get("x"),
                "target_y_odom_m": event.get("y"),
                "target_active": (
                    _finite_float(event.get("z")) is not None
                    and float(event["z"]) > 0.0
                ),
            })
        elif kind == "cmd_vel":
            row.update({
                "cmd_linear_mps": event.get("linear"),
                "cmd_angular_rps": event.get("angular"),
            })
        elif kind == "odom":
            yaw = _yaw_from_quaternion(
                event.get("qx", 0.0), event.get("qy", 0.0),
                event.get("qz", 0.0), event.get("qw", 1.0),
            )
            row.update({
                "odom_x_m": event.get("x"),
                "odom_y_m": event.get("y"),
                "odom_yaw_rad": yaw,
                "odom_linear_mps": event.get("linear"),
                "odom_angular_rps": event.get("angular"),
            })
        return [("uji4_sync.csv", row)]

    def _event_row(
        self, event, event_type, event_source, state=None, previous_state=None,
        previous_target_id=None, target_id=None, recovery_latency_s=None,
        occlusion_duration_s=None, note=None,
    ):
        stats = self.latest_stats
        row = _common_row(event, self.session_id, self.run_id, self.args.trial)
        row.update({
            "clothing_condition": self.args.clothing,
            "event_seq": event.get("sequence"),
            "event_type": event_type,
            "event_source": event_source,
            "state": state or self.latest_state,
            "previous_state": previous_state,
            "previous_target_id": previous_target_id,
            "target_id": target_id if target_id is not None else self.latest_target_id,
            "hist_similarity": stats.get("hist_similarity"),
            "spatial_gate_m": stats.get("spatial_gate_m"),
            "confidence": stats.get("target_confidence"),
            "recovery_latency_s": recovery_latency_s,
            "occlusion_duration_s": occlusion_duration_s,
            "note": note,
            "ros_stamp_ns": event.get("ros_stamp_ns"),
        })
        return "uji2_events.csv", row

    def _handle_manual(self, event):
        event_type = event.get("event_type")
        now_ns = event.get("monotonic_ns")
        recovery_latency = None
        occlusion_duration = None
        if event_type == "OCCLUSION_START":
            self.occlusion_start_ns = now_ns
            self.occlusion_end_ns = None
        elif event_type == "OCCLUSION_END":
            self.occlusion_end_ns = now_ns
            if self.occlusion_start_ns is not None:
                occlusion_duration = max(0, now_ns - self.occlusion_start_ns) / 1e9
        elif event_type in ("ID_SWITCH_CONFIRMED", "LOCK_RECOVERED_MANUAL"):
            if event_type == "LOCK_RECOVERED_MANUAL":
                recovery_latency = self._consume_recovery_latency(now_ns)
        row = self._event_row(
            event, event_type, "operator", recovery_latency_s=recovery_latency,
            occlusion_duration_s=occlusion_duration, note=event.get("note"),
        )
        return [row]

    def _consume_recovery_latency(self, now_ns):
        start_ns = self.occlusion_end_ns or self.occlusion_start_ns
        if start_ns is None or now_ns is None:
            return None
        latency = max(0, now_ns - start_ns) / 1e9
        self.occlusion_start_ns = None
        self.occlusion_end_ns = None
        return latency

    def _finish_rows(self):
        if self.args.command != "uji3":
            return []
        follower = self.parameters.get("safe_follower", {})
        row = {
            "session_id": self.session_id,
            "run_id": self.run_id,
            "trial": self.args.trial,
            "parameter_set": self.args.parameter_set,
            "parameter_source": self._parameter_source_label("safe_follower"),
            "d_ref_m": self.d_ref_m,
            "kv": follower.get("kp_linear"),
            "kw": follower.get("kp_angular"),
            "v_max_mps": follower.get("max_linear_vel"),
        }
        row.update(self.summary.summary(self.d_ref_m))
        return [("uji3_summary.csv", row)]


class CsvBatchWriter:
    def __init__(self, out_dir, filenames, processor, max_queue=4096, flush_batch=64):
        self.processor = processor
        self.queue = queue.Queue(maxsize=max_queue)
        self.dropped_rows = 0
        self.error = None
        self.flush_batch = flush_batch
        self.paths = initialize_csv_schemas(out_dir, filenames)
        self.streams = {}
        self.writers = {}
        for filename, path in self.paths.items():
            stream = path.open("a", newline="", encoding="utf-8")
            self.streams[filename] = stream
            self.writers[filename] = csv.DictWriter(stream, fieldnames=CSV_SCHEMAS[filename])
        self.thread = threading.Thread(target=self._run, name="vision-eval-csv-writer", daemon=True)
        self.stop_event = threading.Event()
        self.thread.start()

    def submit(self, event):
        if self.error is not None:
            return False
        try:
            self.queue.put_nowait(event)
            return True
        except queue.Full:
            self.dropped_rows += 1
            return False

    def _write_rows(self, rows):
        for filename, row in rows:
            writer = self.writers.get(filename)
            if writer is None:
                raise ValueError("No CSV writer registered for {}".format(filename))
            writer.writerow(row)

    def _flush(self):
        for stream in self.streams.values():
            stream.flush()

    def _run(self):
        pending = 0
        last_flush = time.monotonic()
        try:
            while not self.stop_event.is_set() or not self.queue.empty():
                try:
                    event = self.queue.get(timeout=0.1)
                except queue.Empty:
                    event = None
                try:
                    if event is not None and self.error is None:
                        self._write_rows(self.processor.handle(event))
                        pending += 1
                    if pending >= self.flush_batch or (
                        pending and time.monotonic() - last_flush >= 1.0
                    ):
                        self._flush()
                        pending = 0
                        last_flush = time.monotonic()
                except Exception as exc:
                    self.error = exc
                finally:
                    if event is not None:
                        self.queue.task_done()
        except Exception as exc:
            self.error = self.error or exc
        finally:
            try:
                self._flush()
            except OSError as exc:
                self.error = self.error or exc

    def close(self):
        if self.thread.is_alive():
            self.queue.put({"kind": "finish"})
            self.queue.join()
            self.stop_event.set()
            self.thread.join()
        for stream in self.streams.values():
            try:
                stream.flush()
                os.fsync(stream.fileno())
            finally:
                stream.close()
        if self.error is not None:
            raise RuntimeError("CSV writer failed: {}".format(self.error)) from self.error


def _selected_schemas(command, resources):
    selected = {
        "uji1": ["uji1_frames.csv"],
        "uji2": ["uji2_events.csv"],
        "uji3": ["uji3_control.csv", "uji3_summary.csv", "uji4_sync.csv"],
        "uji4": ["uji4_sync.csv"],
    }[command]
    if resources:
        selected.append("resources.csv")
    return selected


def build_parser():
    parser = argparse.ArgumentParser(description="Logger evaluasi ROS 2 RAMABOT V3 Mode 3")
    subparsers = parser.add_subparsers(dest="command", required=True)

    for command in ("uji1", "uji2", "uji3", "uji4"):
        sub = subparsers.add_parser(command)
        sub.add_argument("--trial", required=True, help="ID percobaan")
        sub.add_argument("--out-dir", default=None, help="Root output; default ~/ramabot_experiments/sesi_YYYYMMDD/vision_eval")
        sub.add_argument("--resources", action="store_true", help="Sampel CPU/RAM/suhu setiap 1 Hz")
        if command == "uji1":
            sub.add_argument("--distance", required=True, type=float, help="Jarak ground-truth dalam meter")
            sub.add_argument("--people", required=True, type=int, help="Jumlah orang yang diharapkan")
            sub.add_argument("--frames", type=int, default=100, help="Jumlah inferensi YOLO unik")
        elif command == "uji2":
            sub.add_argument("--clothing", required=True, choices=("similar", "different"))
        elif command == "uji3":
            sub.add_argument(
                "--parameter-set", required=True,
                choices=("optimal", "conservative", "aggressive"),
            )
            sub.add_argument("--d-ref", type=float, default=None, help="Override hanya untuk referensi error")
        elif command == "uji4":
            sub.add_argument("--bag", action="store_true", help="Rekam topik sinkron ke rosbag2")
    return parser


def _validate_args(args, parser):
    if args.command == "uji1":
        if not math.isfinite(args.distance) or args.distance <= 0.0:
            parser.error("--distance harus lebih besar dari nol")
        if args.people < 1:
            parser.error("--people harus minimal 1")
        if args.frames < 1:
            parser.error("--frames harus minimal 1")
    if args.command == "uji3" and args.d_ref is not None:
        if not math.isfinite(args.d_ref) or args.d_ref <= 0.0:
            parser.error("--d-ref harus lebih besar dari nol")


def _find_parameter_files():
    paths = []
    try:
        from ament_index_python.packages import get_package_share_directory
        paths.append(Path(get_package_share_directory("rama_vision_follow")) / "config" / "vision_follow_params.yaml")
    except (ImportError, LookupError):
        pass
    source_path = Path(__file__).resolve().parent.parent / "config" / "vision_follow_params.yaml"
    if source_path.is_file():
        paths.append(source_path)
    unique = []
    for path in paths:
        if path.is_file() and path not in unique:
            unique.append(path)
    return unique


def load_config_parameters():
    import yaml

    config = {"crowd_detector": {}, "safe_follower": {}}
    sources = []
    candidates = _find_parameter_files()
    override_path = Path.home() / "ramabot_waypoints" / "vision_runtime_override.yaml"
    if override_path.is_file():
        candidates.append(override_path)
    for path in candidates:
        with path.open("r", encoding="utf-8") as stream:
            payload = yaml.safe_load(stream) or {}
        for node_name in config:
            node_config = payload.get(node_name) or {}
            parameters = node_config.get("ros__parameters") or {}
            config[node_name].update(parameters)
        sources.append(str(path))
    return config, sources


def _parameter_value_to_python(value, parameter_type):
    mapping = {
        parameter_type.PARAMETER_BOOL: value.bool_value,
        parameter_type.PARAMETER_INTEGER: value.integer_value,
        parameter_type.PARAMETER_DOUBLE: value.double_value,
        parameter_type.PARAMETER_STRING: value.string_value,
        parameter_type.PARAMETER_BOOL_ARRAY: list(value.bool_array_value),
        parameter_type.PARAMETER_INTEGER_ARRAY: list(value.integer_array_value),
        parameter_type.PARAMETER_DOUBLE_ARRAY: list(value.double_array_value),
        parameter_type.PARAMETER_STRING_ARRAY: list(value.string_array_value),
    }
    return mapping.get(value.type)


def _query_parameters(node, remote_name, names, rclpy, get_parameters_type, parameter_type):
    client = node.create_client(get_parameters_type, "/{}/get_parameters".format(remote_name))
    if not client.wait_for_service(timeout_sec=1.0):
        return {}, "service unavailable"
    request = get_parameters_type.Request()
    request.names = list(names)
    future = client.call_async(request)
    rclpy.spin_until_future_complete(node, future, timeout_sec=2.0)
    if not future.done():
        return {}, "query timed out"
    response = future.result()
    if response is None:
        return {}, "empty parameter response"
    values = {}
    for name, value in zip(names, response.values):
        decoded = _parameter_value_to_python(value, parameter_type)
        if decoded is not None:
            values[name] = decoded
    return values, None


def read_parameter_snapshot(node, config, rclpy):
    from rcl_interfaces.msg import ParameterType
    from rcl_interfaces.srv import GetParameters

    names = {
        "crowd_detector": tuple(dict.fromkeys(DETECTOR_PARAMETERS + tuple(config["crowd_detector"].keys()))),
        "safe_follower": tuple(dict.fromkeys(FOLLOWER_PARAMETERS + tuple(config["safe_follower"].keys()))),
    }
    snapshot = {}
    sources = {}
    errors = {}
    for remote_name in ("crowd_detector", "safe_follower"):
        values = dict(config.get(remote_name, {}))
        remote_values, error = _query_parameters(
            node, remote_name, names[remote_name], rclpy, GetParameters, ParameterType
        )
        values.update(remote_values)
        snapshot[remote_name] = values
        sources[remote_name] = {
            "ros_parameters": sorted(remote_values),
            "yaml_fallback": sorted(set(config.get(remote_name, {})) - set(remote_values)),
        }
        if error:
            errors[remote_name] = error
    return snapshot, sources, errors


PRESET_LIMITS = {"kp_linear": 1.20, "kp_angular": 2.20, "max_linear_vel": 0.60, "max_angular_vel": 1.65}


def load_uji3_preset(parameter_set):
    """Baca empat nilai kendali dari config/vision_eval_presets.yaml."""
    import yaml

    for params_path in _find_parameter_files():
        path = params_path.with_name("vision_eval_presets.yaml")
        if path.is_file():
            break
    else:
        raise RuntimeError("vision_eval_presets.yaml tidak ditemukan.")
    presets = (yaml.safe_load(path.read_text(encoding="utf-8")) or {}).get("presets") or {}
    values = (presets.get(parameter_set) or {}).get("safe_follower") or {}
    result = {}
    for name, limit in PRESET_LIMITS.items():
        value = _finite_float(values.get(name))
        if value is None or not 0.0 < value <= limit:
            raise RuntimeError("Preset {} tidak valid: {}={}".format(parameter_set, name, values.get(name)))
        result[name] = value
    return result


def set_follower_gains(node, values, rclpy, executor=None):
    """Kirim nilai ke safe_follower yang sedang berjalan."""
    from rcl_interfaces.msg import Parameter, ParameterType, ParameterValue
    from rcl_interfaces.srv import SetParameters

    client = node.create_client(SetParameters, "/safe_follower/set_parameters")
    if not client.wait_for_service(timeout_sec=6.0):
        raise RuntimeError("safe_follower tidak aktif. Nyalakan Mode Vision dulu.")
    request = SetParameters.Request()
    request.parameters = [
        Parameter(name=name, value=ParameterValue(type=ParameterType.PARAMETER_DOUBLE, double_value=float(value)))
        for name, value in values.items()
    ]
    future = client.call_async(request)
    rclpy.spin_until_future_complete(node, future, executor=executor, timeout_sec=3.0)
    if not future.done() or future.result() is None or not all(r.successful for r in future.result().results):
        raise RuntimeError("Setelan kendali gagal dikirim ke safe_follower.")


def read_follower_gains(node, parameter_set, rclpy):
    """Baca nilai aktif sebelum preset dikirim; nilai ini yang dipasang lagi setelah rekaman."""
    from rcl_interfaces.msg import ParameterType
    from rcl_interfaces.srv import GetParameters

    preset = load_uji3_preset(parameter_set)
    names = tuple(preset) + ("live_gain_update",)
    for _ in range(6):  # node kadang terlambat terdeteksi
        before, error = _query_parameters(node, "safe_follower", names, rclpy, GetParameters, ParameterType)
        if not error:
            break
    if error:
        raise RuntimeError("safe_follower tidak menjawab ({}). Nyalakan Mode Vision dulu.".format(error))
    if before.pop("live_gain_update", None) is not True or set(before) != set(preset):
        raise RuntimeError("safe_follower masih versi lama. Matikan lalu nyalakan lagi Mode Vision.")
    for name in ("conservative", "aggressive"):  # sisa rekaman yang mati paksa bukan nilai awal yang sah
        if all(abs(before[key] - value) < 1e-6 for key, value in load_uji3_preset(name).items()):
            raise RuntimeError("Preset {} masih tertinggal di safe_follower. Nyalakan ulang Mode Vision.".format(name))
    return before


def apply_uji3_preset(node, parameter_set, rclpy):
    """Terapkan preset dan pastikan aktif. Pemulihan nilai awal dilakukan pemanggil di blok finally."""
    from rcl_interfaces.msg import ParameterType
    from rcl_interfaces.srv import GetParameters

    preset = load_uji3_preset(parameter_set)
    if parameter_set == "aggressive":
        print("PERINGATAN: preset aggressive hanya untuk area uji kosong, bukan demo.", flush=True)
    set_follower_gains(node, preset, rclpy)
    after, error = _query_parameters(node, "safe_follower", tuple(preset), rclpy, GetParameters, ParameterType)
    if error or any(abs(after.get(name, -1.0) - value) > 1e-6 for name, value in preset.items()):
        raise RuntimeError("Setelan kendali tidak terpasang dengan benar. Rekaman dibatalkan.")
    print("Setelan {} aktif: {}".format(parameter_set, preset), flush=True)


def restore_follower_gains(values):
    """Kembalikan setelan awal memakai konteks baru, karena SIGINT menutup konteks utama."""
    import rclpy
    from rclpy.executors import SingleThreadedExecutor
    from rclpy.signals import SignalHandlerOptions

    context = rclpy.context.Context()
    rclpy.init(context=context, signal_handler_options=SignalHandlerOptions.NO)
    try:
        node = rclpy.create_node("vision_eval_restore", context=context)
        executor = SingleThreadedExecutor(context=context)
        set_follower_gains(node, values, rclpy, executor)
        print("Setelan dikembalikan: {}".format(values), flush=True)
        node.destroy_node()
    finally:
        rclpy.shutdown(context=context)


def _run_id(command, trial):
    timestamp = dt.datetime.now().astimezone().strftime("%Y%m%dT%H%M%S%f%z")
    return "{}_T{}_{}".format(command, trial, timestamp)


def _write_manifest(run_dir, manifest):
    path = Path(run_dir) / "manifest.json"
    temp_path = path.with_name(".manifest-{}.tmp".format(os.getpid()))
    with temp_path.open("w", encoding="utf-8") as stream:
        json.dump(manifest, stream, indent=2, ensure_ascii=False, sort_keys=True)
        stream.write("\n")
        stream.flush()
        os.fsync(stream.fileno())
    os.replace(str(temp_path), str(path))


def _resource_values(previous_cpu):
    cpu_total_pct = None
    current_cpu = None
    try:
        with open("/proc/stat", "r", encoding="ascii") as stream:
            values = [int(value) for value in stream.readline().split()[1:8]]
        current_cpu = (sum(values), values[3] + values[4])
        if previous_cpu is not None:
            total_delta = current_cpu[0] - previous_cpu[0]
            idle_delta = current_cpu[1] - previous_cpu[1]
            if total_delta > 0:
                cpu_total_pct = max(0.0, min(100.0, (total_delta - idle_delta) * 100.0 / total_delta))
    except (OSError, ValueError, IndexError):
        current_cpu = None

    ram_used_mb = None
    try:
        memory = {}
        with open("/proc/meminfo", "r", encoding="ascii") as stream:
            for line in stream:
                key, value = line.split(":", 1)
                memory[key] = int(value.strip().split()[0])
        if "MemTotal" in memory and "MemAvailable" in memory:
            ram_used_mb = (memory["MemTotal"] - memory["MemAvailable"]) / 1024.0
    except (OSError, ValueError, IndexError):
        pass

    temperatures = []
    for path in Path("/sys/class/thermal").glob("thermal_zone*/temp"):
        try:
            raw = float(path.read_text(encoding="ascii").strip())
            temperatures.append(raw / 1000.0 if abs(raw) > 200.0 else raw)
        except (OSError, ValueError):
            continue
    return {
        "cpu_total_pct": cpu_total_pct,
        "ram_used_mb": ram_used_mb,
        "temperature_c": max(temperatures) if temperatures else None,
    }, current_cpu


class ResourceSampler:
    def __init__(self, recorder):
        self.recorder = recorder
        self.stop_event = threading.Event()
        self.thread = threading.Thread(target=self._run, name="vision-eval-resources", daemon=True)

    def start(self):
        self.thread.start()

    def stop(self):
        self.stop_event.set()
        self.thread.join(timeout=2.0)

    def _run(self):
        previous_cpu = None
        while not self.stop_event.is_set():
            started = time.monotonic()
            values, previous_cpu = _resource_values(previous_cpu)
            event = {
                "kind": "resource",
                "wall_time_utc": utc_now_iso(),
                "monotonic_ns": time.monotonic_ns(),
            }
            event.update(values)
            if not self.recorder.submit(event):
                print(
                    "WARNING: resource sample dropped ({}).".format(
                        _submit_failure_message(self.recorder)
                    ),
                    file=sys.stderr,
                )
            self.stop_event.wait(max(0.0, 1.0 - (time.monotonic() - started)))


class TerminalHotkeyReader:
    KEY_EVENTS = {
        "o": "OCCLUSION_START",
        "e": "OCCLUSION_END",
        "s": "ID_SWITCH_CONFIRMED",
        "r": "LOCK_RECOVERED_MANUAL",
        "q": "TEST_END",
    }

    def __init__(self, recorder, node, stop_event):
        self.recorder = recorder
        self.node = node
        self.stop_event = stop_event
        self.thread = threading.Thread(target=self._run, name="vision-eval-hotkeys", daemon=True)

    def start(self):
        print("Hotkeys: o=oklusi mulai, e=oklusi selesai, s=konfirmasi ID switch, r=lock pulih, q=simpan & selesai")
        self.thread.start()

    def stop(self):
        self.stop_event.set()
        if self.thread.is_alive():
            self.thread.join(timeout=0.5)

    def _record_key(self, key):
        event_type = self.KEY_EVENTS.get(key.lower())
        if event_type is None:
            return
        now_ns = time.monotonic_ns()
        event = {
            "kind": "manual",
            "event_type": event_type,
            "wall_time_utc": utc_now_iso(),
            "monotonic_ns": now_ns,
            "sequence": now_ns,
        }
        if not self.recorder.submit(event):
            self.node.get_logger().warning(
                "Hotkey event dropped: {}".format(_submit_failure_message(self.recorder))
            )
        if event_type == "TEST_END":
            self.stop_event.set()

    @staticmethod
    def _read_non_tty_key():
        raw_stream = getattr(getattr(sys.stdin, "buffer", None), "raw", None)
        value = raw_stream.read(1) if raw_stream is not None else sys.stdin.read(1)
        if isinstance(value, bytes):
            return value.decode("ascii", errors="ignore")
        return value

    def _run(self):
        if not sys.stdin.isatty():
            if os.name == "nt":
                while not self.stop_event.is_set():
                    key = self._read_non_tty_key()
                    if not key:
                        return
                    self._record_key(key)
                return

            import select

            print("Uji 2 menerima event o/e/s/r dari stdin non-TTY.", file=sys.stderr)
            while not self.stop_event.is_set():
                readable, _, _ = select.select([sys.stdin], [], [], 0.1)
                if readable:
                    key = self._read_non_tty_key()
                    if not key:
                        return
                    self._record_key(key)
            return

        if os.name == "nt":
            import msvcrt

            while not self.stop_event.is_set():
                if msvcrt.kbhit():
                    self._record_key(msvcrt.getwch())
                else:
                    self.stop_event.wait(0.05)
            return

        import select
        import termios
        import tty

        fd = sys.stdin.fileno()
        previous = termios.tcgetattr(fd)
        try:
            tty.setcbreak(fd)
            while not self.stop_event.is_set():
                readable, _, _ = select.select([sys.stdin], [], [], 0.1)
                if readable:
                    self._record_key(sys.stdin.read(1))
        finally:
            termios.tcsetattr(fd, termios.TCSADRAIN, previous)


def _start_rosbag(run_dir, trial):
    bag_dir = Path(run_dir) / "bags"
    bag_dir.mkdir(parents=True, exist_ok=True)
    bag_name = bag_dir / "uji4_T{}_{}".format(
        trial, dt.datetime.now().astimezone().strftime("%Y%m%dT%H%M%S")
    )
    log_path = Path(run_dir) / "rosbag_record.log"
    log_stream = log_path.open("w", encoding="utf-8")
    topics = (
        "/human_detection/target_pose",
        "/cmd_vel",
        "/odom",
        "/human_detection/lock_status",
    )
    try:
        proc = subprocess.Popen(
            ["ros2", "bag", "record", "-o", str(bag_name)] + list(topics),
            stdout=log_stream,
            stderr=subprocess.STDOUT,
        )
    except OSError:
        log_stream.close()
        raise
    time.sleep(0.25)
    if proc.poll() is not None:
        log_stream.close()
        raise RuntimeError("ros2 bag record exited early; inspect {}".format(log_path))
    return proc, log_stream, str(bag_name)


def _stop_rosbag(proc, log_stream):
    if proc is None:
        return
    if proc.poll() is None:
        if os.name == "nt":
            proc.terminate()
        else:
            proc.send_signal(signal.SIGINT)
        try:
            proc.wait(timeout=8.0)
        except subprocess.TimeoutExpired:
            proc.terminate()
            proc.wait(timeout=3.0)
    log_stream.close()


def _make_ros_node(args):
    import rclpy
    from geometry_msgs.msg import PoseStamped, Twist
    from nav_msgs.msg import Odometry
    from rclpy.node import Node
    from rclpy.qos import HistoryPolicy, QoSProfile, ReliabilityPolicy
    from std_msgs.msg import String

    class VisionEvalLoggerNode(Node):
        def __init__(self):
            super().__init__("vision_eval_logger")
            self.recorder = None
            self._sequences = {}

        def start_subscriptions(self):
            qos = QoSProfile(
                reliability=ReliabilityPolicy.RELIABLE,
                history=HistoryPolicy.KEEP_LAST,
                depth=10,
            )
            if args.command in ("uji1", "uji2"):
                self.create_subscription(String, "/human_detection/stats", self._stats_cb, qos)
            if args.command in ("uji2", "uji3", "uji4"):
                self.create_subscription(String, "/human_detection/lock_status", self._lock_cb, qos)
            if args.command in ("uji3", "uji4"):
                self.create_subscription(PoseStamped, "/human_detection/target_pose", self._pose_cb, qos)
                self.create_subscription(Twist, "/cmd_vel", self._cmd_cb, qos)
                self.create_subscription(Odometry, "/odom", self._odom_cb, qos)

        def _base_event(self, kind, ros_stamp_ns=None):
            return {
                "kind": kind,
                "wall_time_utc": utc_now_iso(),
                "ros_stamp_ns": ros_stamp_ns,
                "monotonic_ns": time.monotonic_ns(),
            }

        def _submit(self, event):
            if self.recorder is None:
                return
            if not self.recorder.submit(event):
                self.get_logger().warning(
                    "Telemetry row dropped: {}".format(
                        _submit_failure_message(self.recorder)
                    ),
                    throttle_duration_sec=2.0,
                )

        def _next_sequence(self, source):
            value = self._sequences.get(source, 0) + 1
            self._sequences[source] = value
            return value

        def _stats_cb(self, msg):
            try:
                data = json.loads(msg.data)
            except (TypeError, json.JSONDecodeError):
                self.get_logger().warning(
                    "Invalid JSON on /human_detection/stats.",
                    throttle_duration_sec=5.0,
                )
                return
            scalar_fields = (
                "t", "yolo_inference", "infer_seq", "detection_count", "depth_valid_count",
                "mean_confidence", "target_confidence", "z_raw_m", "z_corrected_m",
                "hist_similarity", "spatial_gate_m", "fps", "cnn_fps", "infer_ms",
                "state", "target_id", "event",
            )
            event = self._base_event("stats")
            event["sequence"] = self._next_sequence("stats")
            event["data"] = {key: data.get(key) for key in scalar_fields}
            self._submit(event)

        def _lock_cb(self, msg):
            event = self._base_event("lock_status")
            event["sequence"] = self._next_sequence("lock_status")
            event["status_text"] = str(msg.data)
            self._submit(event)

        def _pose_cb(self, msg):
            stamp = msg.header.stamp.sec * 1_000_000_000 + msg.header.stamp.nanosec
            event = self._base_event("target_pose", stamp)
            event.update({
                "sequence": self._next_sequence("target_pose"),
                "frame_id": str(msg.header.frame_id),
                "x": float(msg.pose.position.x),
                "y": float(msg.pose.position.y),
                "z": float(msg.pose.position.z),
            })
            self._submit(event)

        def _cmd_cb(self, msg):
            event = self._base_event("cmd_vel")
            event.update({
                "sequence": self._next_sequence("cmd_vel"),
                "linear": float(msg.linear.x),
                "angular": float(msg.angular.z),
            })
            self._submit(event)

        def _odom_cb(self, msg):
            stamp = msg.header.stamp.sec * 1_000_000_000 + msg.header.stamp.nanosec
            pose = msg.pose.pose
            twist = msg.twist.twist
            event = self._base_event("odom", stamp)
            event.update({
                "sequence": self._next_sequence("odom"),
                "frame_id": str(msg.header.frame_id),
                "child_frame_id": str(msg.child_frame_id),
                "x": float(pose.position.x),
                "y": float(pose.position.y),
                "qx": float(pose.orientation.x),
                "qy": float(pose.orientation.y),
                "qz": float(pose.orientation.z),
                "qw": float(pose.orientation.w),
                "linear": float(twist.linear.x),
                "angular": float(twist.angular.z),
            })
            self._submit(event)

    return VisionEvalLoggerNode()


def _build_run_directory(args):
    if args.out_dir:
        root = Path(args.out_dir).expanduser()
    else:
        root = (
            Path.home()
            / "ramabot_experiments"
            / "sesi_{}".format(dt.datetime.now().strftime("%Y%m%d"))
            / "vision_eval"
        )
    run_id = _run_id(args.command, args.trial)
    run_dir = root / run_id
    run_dir.mkdir(parents=True, exist_ok=False)
    return root, run_dir, run_id


def main(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)
    _validate_args(args, parser)
    config, config_files = load_config_parameters()
    root, run_dir, run_id = _build_run_directory(args)

    import rclpy
    import rclpy.executors

    rclpy.init()
    node = None
    recorder = None
    resource_sampler = None
    hotkeys = None
    bag_proc = None
    bag_log = None
    manifest = None
    gains_after = None
    try:
        node = _make_ros_node(args)
        if args.command == "uji3":
            gains_after = read_follower_gains(node, args.parameter_set, rclpy)
            apply_uji3_preset(node, args.parameter_set, rclpy)
        parameters, parameter_sources, parameter_errors = read_parameter_snapshot(node, config, rclpy)
        follower_parameters = parameters.get("safe_follower", {})
        d_ref_m = args.d_ref if args.command == "uji3" and args.d_ref is not None else None
        if args.command == "uji3" and d_ref_m is None:
            d_ref_m = _finite_float(follower_parameters.get("standoff_distance"))
            if d_ref_m is None:
                raise RuntimeError(
                    "Cannot resolve actual standoff_distance; supply --d-ref or make the follower parameter service/config available."
                )

        session_id = run_id
        processor = EvaluationProcessor(
            args, session_id, run_id, parameters, parameter_sources, d_ref_m
        )
        recorder = CsvBatchWriter(
            run_dir, _selected_schemas(args.command, args.resources), processor
        )
        node.recorder = recorder
        node.start_subscriptions()

        manifest = {
            "schema_version": 1,
            "session_id": session_id,
            "run_id": run_id,
            "output_root": str(root),
            "run_directory": str(run_dir),
            "started_at_utc": utc_now_iso(),
            "cli_arguments": vars(args),
            "config_files": config_files,
            "parameters": parameters,
            "parameter_sources": parameter_sources,
            "parameter_query_errors": parameter_errors,
            "resources_enabled": bool(args.resources),
            "resolved_d_ref_m": d_ref_m,
        }
        _write_manifest(run_dir, manifest)

        if args.resources:
            resource_sampler = ResourceSampler(recorder)
            resource_sampler.start()
        if args.command == "uji2":
            stop_event = threading.Event()
            hotkeys = TerminalHotkeyReader(recorder, node, stop_event)
            hotkeys.start()
        if args.command == "uji4" and args.bag:
            bag_proc, bag_log, bag_path = _start_rosbag(run_dir, args.trial)
            manifest["rosbag_path"] = bag_path
            _write_manifest(run_dir, manifest)

        print("Output: {}".format(run_dir))
        try:
            while rclpy.ok():
                if args.command == "uji1" and processor.inference_count >= args.frames:
                    break
                if args.command == "uji2" and hotkeys is not None and hotkeys.stop_event.is_set():
                    break
                rclpy.spin_once(node, timeout_sec=0.1)
        except (KeyboardInterrupt, rclpy.executors.ExternalShutdownException):
            pass
    finally:
        if gains_after:
            # Pulihkan paling awal; SIGINT/SIGTERM susulan tidak boleh memotongnya (maksimum sekitar 9 detik)
            signal.signal(signal.SIGINT, signal.SIG_IGN)
            signal.signal(signal.SIGTERM, signal.SIG_IGN)
            try:
                restore_follower_gains(gains_after)
            except Exception as exc:
                print("PERINGATAN: setelan belum kembali ({}). Nyalakan ulang Mode Vision.".format(exc), flush=True)
        try:
            if hotkeys is not None:
                hotkeys.stop()
            if resource_sampler is not None:
                resource_sampler.stop()
            if bag_proc is not None:
                _stop_rosbag(bag_proc, bag_log)
        finally:
            try:
                if recorder is not None:
                    recorder.close()
                    manifest["dropped_queue_events"] = recorder.dropped_rows
                    manifest["finished_at_utc"] = utc_now_iso()
                    _write_manifest(run_dir, manifest)
            finally:
                if node is not None:
                    node.destroy_node()
                if rclpy.ok():
                    rclpy.shutdown()
                if manifest is None:
                    try:
                        run_dir.rmdir()  # rekaman batal, folder masih kosong
                    except OSError:
                        pass


if __name__ == "__main__":
    main()
