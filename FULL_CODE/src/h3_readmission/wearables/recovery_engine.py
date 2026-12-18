"""Longitudinal wearable recovery analytics engine and grounded report generator for HC-03.

All policies are versioned demonstration heuristics (not clinically validated diagnostic rules)
and never replace or mutate the frozen discharge-time CatBoost probability.
"""

from __future__ import annotations

import statistics
import uuid
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from typing import Any

RECOVERY_POLICY_VERSION = "1.1.0"

POLICY_DISCLAIMER = (
    "DEMONSTRATION POLICY ONLY: Longitudinal wearable signals and operational priority indicators "
    "are unvalidated decision-support heuristics, not clinical diagnoses, emergency alerts, or "
    "calibrated readmission probabilities."
)

LONGITUDINAL_MODEL_REQUIREMENTS = (
    "Training a validated dynamic post-discharge readmission model requires a linked longitudinal cohort "
    "with timestamped post-discharge outcome labels (unplanned 7/14/30-day ED visit or readmission, censored "
    "for death/loss to follow-up), prospective wear-time/missingness indicators, device-agnostic sensor "
    "calibration benchmarks, and temporal holdout validation separate from discharge-time features."
)

SYNTHETIC_SCENARIOS = {
    "stable_recovery": "Stable post-discharge recovery (consistent wear, steady SpO2 96-98%, improving daily steps, normalizing HR)",
    "cardiorespiratory_drift": "Cardiorespiratory recovery drift (SpO2 dipping to 90-92%, rising quiet-window HR +14 bpm, sharp drop in daily steps, patient fatigue check-in)",
}


def _parse_iso(ts: str) -> datetime | None:
    try:
        dt = datetime.fromisoformat(ts.replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(timezone.utc)
    except Exception:
        return None


def normalize_measurement(row: dict[str, Any]) -> dict[str, Any]:
    """Normalize unit variants and detect obvious sensor/value errors without dropping provenance."""
    mtype = str(row["measurement_type"])
    unit = str(row["unit"]).strip().lower()
    val = row.get("value_num")
    quality = str(row.get("quality_status", "unknown"))
    flags: list[str] = []

    if val is None:
        return {**row, "normalized_value": None, "normalized_unit": unit, "is_valid": False, "quality_flags": ["missing_value"]}

    v = float(val)
    norm_unit = unit

    # Unit normalization (e.g. km -> m for distance, ratio -> % for SpO2)
    if mtype == "distance_m" and unit in ("km", "kilometers"):
        v *= 1000.0
        norm_unit = "m"
        flags.append("unit_converted_km_to_m")
    elif mtype == "spo2" and unit in ("ratio", "fraction") and 0.0 <= v <= 1.0:
        v *= 100.0
        norm_unit = "%"
        flags.append("unit_converted_ratio_to_pct")

    if quality == "sensor_error":
        return {**row, "normalized_value": None, "normalized_unit": norm_unit, "is_valid": False, "quality_flags": ["sensor_error_flag"]}

    # Plausibility bounds
    if mtype in ("heart_rate", "resting_heart_rate") and not (25.0 <= v <= 240.0):
        return {**row, "normalized_value": None, "normalized_unit": norm_unit, "is_valid": False, "quality_flags": ["hr_out_of_bounds"]}
    if mtype == "spo2" and not (50.0 <= v <= 100.0):
        return {**row, "normalized_value": None, "normalized_unit": norm_unit, "is_valid": False, "quality_flags": ["spo2_out_of_bounds"]}
    if mtype in ("steps", "distance_m", "sleep_duration_min") and v < 0:
        return {**row, "normalized_value": None, "normalized_unit": norm_unit, "is_valid": False, "quality_flags": ["negative_activity_value"]}

    return {**row, "normalized_value": v, "normalized_unit": norm_unit, "is_valid": True, "quality_flags": flags}


def build_synthetic_scenario_measurements(
    enrollment_id: str,
    device_id: str,
    entity_patient_id: str,
    scenario_name: str = "cardiorespiratory_drift",
    days: int = 7,
    now_utc: datetime | None = None,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Generate clearly labeled synthetic 7-day telemetry and check-in fixtures (never mixed with hardware_test)."""
    now = (now_utc or datetime.now(timezone.utc)).replace(minute=0, second=0, microsecond=0)
    start_day = now - timedelta(days=days - 1)
    measurements: list[dict[str, Any]] = []
    checkins: list[dict[str, Any]] = []

    for d_idx in range(days):
        day_dt = start_day + timedelta(days=d_idx)
        day_str = day_dt.strftime("%Y-%m-%d")

        if scenario_name == "stable_recovery":
            steps_val = 1800 + d_idx * 420
            spo2_vals = [97.0, 98.0, 97.0]
            hr_quiet_vals = [72.0 - d_idx * 0.6, 70.0 - d_idx * 0.5]
            hr_day_vals = [84.0, 88.0, 82.0]
            sleep_min = 390.0 + d_idx * 8.0
        else:
            # cardiorespiratory_drift: Days 0-2 stable baseline, Days 4-6 worsening trend
            if d_idx <= 2:
                steps_val = 2300 - d_idx * 80
                spo2_vals = [96.0, 97.0, 96.0]
                hr_quiet_vals = [72.0, 73.0, 74.0]
                hr_day_vals = [82.0, 85.0, 84.0]
                sleep_min = 400.0
            elif d_idx <= 4:
                steps_val = 1350 - (d_idx - 3) * 300
                spo2_vals = [93.0, 94.0, 92.0]
                hr_quiet_vals = [81.0, 84.0]
                hr_day_vals = [92.0, 96.0, 94.0]
                sleep_min = 315.0
            else:
                steps_val = 520 if d_idx == 5 else 380
                spo2_vals = [91.0, 90.0, 92.0]
                hr_quiet_vals = [86.0, 89.0]
                hr_day_vals = [98.0, 104.0, 99.0]
                sleep_min = 260.0

        # Quiet-window HR (05:00 & 06:00 UTC) vs general daytime HR (11:00, 15:00, 19:00 UTC)
        for idx, (hr_hour, hr_v, mtype) in enumerate(
            [
                (5, hr_quiet_vals[0], "resting_heart_rate"),
                (6, hr_quiet_vals[1], "resting_heart_rate"),
                (11, hr_day_vals[0], "heart_rate"),
                (15, hr_day_vals[1], "heart_rate"),
                (19, hr_day_vals[2], "heart_rate"),
            ]
        ):
            ts = day_dt.replace(hour=hr_hour).isoformat()
            measurements.append(
                {
                    "source_adapter": "synthetic_telemetry",
                    "measurement_type": mtype,
                    "value_num": round(hr_v, 1),
                    "unit": "bpm",
                    "measured_at": ts,
                    "quality_status": "good",
                    "source_record_id": f"synth-{scenario_name}-{day_str}-{mtype}-{idx}",
                    "provenance": "synthetic",
                    "metadata": {"scenario": scenario_name, "day_index": d_idx, "window": "quiet" if mtype == "resting_heart_rate" else "active"},
                }
            )

        for idx, (s_hour, sp_v) in enumerate([(8, spo2_vals[0]), (14, spo2_vals[1]), (21, spo2_vals[2])]):
            ts = day_dt.replace(hour=s_hour).isoformat()
            measurements.append(
                {
                    "source_adapter": "synthetic_telemetry",
                    "measurement_type": "spo2",
                    "value_num": round(sp_v, 1),
                    "unit": "%",
                    "measured_at": ts,
                    "quality_status": "good",
                    "source_record_id": f"synth-{scenario_name}-{day_str}-spo2-{idx}",
                    "provenance": "synthetic",
                    "metadata": {"scenario": scenario_name, "day_index": d_idx},
                }
            )

        measurements.append(
            {
                "source_adapter": "synthetic_telemetry",
                "measurement_type": "steps",
                "value_num": float(steps_val),
                "unit": "count",
                "measured_at": day_dt.replace(hour=22).isoformat(),
                "quality_status": "good",
                "source_record_id": f"synth-{scenario_name}-{day_str}-steps",
                "provenance": "synthetic",
                "metadata": {"scenario": scenario_name, "day_index": d_idx},
            }
        )
        measurements.append(
            {
                "source_adapter": "synthetic_telemetry",
                "measurement_type": "sleep_duration_min",
                "value_num": float(sleep_min),
                "unit": "min",
                "measured_at": day_dt.replace(hour=7).isoformat(),
                "quality_status": "fair",
                "source_record_id": f"synth-{scenario_name}-{day_str}-sleep",
                "provenance": "synthetic",
                "metadata": {"scenario": scenario_name, "estimation_method": "accelerometer_movement_estimate"},
            }
        )

    # Latest check-in aligned with scenario
    if scenario_name == "stable_recovery":
        checkins.append(
            {
                "checkin_id": f"chk-{uuid.uuid4().hex[:10]}",
                "enrollment_id": enrollment_id,
                "entity_patient_id": entity_patient_id,
                "submitted_at": now.isoformat(),
                "feeling_score": 4,
                "symptoms": [],
                "medication_taken": True,
                "callback_requested": False,
                "callback_reason": None,
                "notes": "Feeling steadier today and walking around home.",
                "provenance": "synthetic",
            }
        )
    else:
        checkins.append(
            {
                "checkin_id": f"chk-{uuid.uuid4().hex[:10]}",
                "enrollment_id": enrollment_id,
                "entity_patient_id": entity_patient_id,
                "submitted_at": now.isoformat(),
                "feeling_score": 2,
                "symptoms": ["shortness_of_breath_on_exertion", "fatigue", "ankle_swelling"],
                "medication_taken": True,
                "callback_requested": True,
                "callback_reason": "More tired on stairs and mild ankle swelling since yesterday",
                "notes": "Synthetic demonstration check-in for cardiorespiratory drift.",
                "provenance": "synthetic",
            }
        )

    return measurements, checkins


def analyze_longitudinal_recovery(
    measurements: list[dict[str, Any]],
    checkins: list[dict[str, Any]],
    devices: list[dict[str, Any]],
    provenance_filter: str | None = None,
    now_utc: datetime | None = None,
) -> dict[str, Any]:
    """Compute personal baseline, daily/weekly trends, data coverage, and unvalidated review signals."""
    now = now_utc or datetime.now(timezone.utc)
    filtered = [m for m in measurements if not provenance_filter or m.get("provenance") == provenance_filter]
    normalized = [normalize_measurement(m) for m in filtered]
    valid = [m for m in normalized if m["is_valid"]]
    invalid = [m for m in normalized if not m["is_valid"]]

    provenances_present = sorted({str(m.get("provenance", "unknown")) for m in filtered})
    adapters_present = sorted({str(m.get("source_adapter", "unknown")) for m in filtered})

    # Stale sync & delayed sync detection
    latest_measured: datetime | None = None
    latest_synced: datetime | None = None
    delayed_sync_count = 0
    for m in valid:
        mt = _parse_iso(str(m["measured_at"]))
        st = _parse_iso(str(m.get("synced_at") or m["measured_at"]))
        if mt and (latest_measured is None or mt > latest_measured):
            latest_measured = mt
        if st and (latest_synced is None or st > latest_synced):
            latest_synced = st
        if mt and st and (st - mt) > timedelta(hours=12):
            delayed_sync_count += 1

    hours_since_last_measurement = round((now - latest_measured).total_seconds() / 3600.0, 2) if latest_measured else None
    stale_data = hours_since_last_measurement is None or hours_since_last_measurement > 24.0

    # Group by day (UTC date) and measurement_type
    daily_buckets: dict[str, dict[str, list[float]]] = defaultdict(lambda: defaultdict(list))
    for m in valid:
        mt = _parse_iso(str(m["measured_at"]))
        if mt is None:
            continue
        day = mt.strftime("%Y-%m-%d")
        daily_buckets[day][str(m["measurement_type"])].append(float(m["normalized_value"]))

    sorted_days = sorted(daily_buckets.keys())
    daily_series: list[dict[str, Any]] = []
    for d in sorted_days:
        b = daily_buckets[d]
        steps_list = b.get("steps", [])
        hr_all = b.get("heart_rate", [])
        hr_rest = b.get("resting_heart_rate", [])
        spo2_list = b.get("spo2", [])
        sleep_list = b.get("sleep_duration_min", [])
        daily_series.append(
            {
                "date": d,
                "steps_total": round(sum(steps_list), 1) if steps_list else None,
                "steps_observed": len(steps_list) > 0,
                "resting_hr_samples": len(hr_rest),
                "resting_hr_mean": round(statistics.mean(hr_rest), 1) if hr_rest else None,
                "resting_hr_median": round(statistics.median(hr_rest), 1) if hr_rest else None,
                "ambulatory_hr_samples": len(hr_all),
                "ambulatory_hr_mean": round(statistics.mean(hr_all), 1) if hr_all else None,
                "ambulatory_hr_median": round(statistics.median(hr_all), 1) if hr_all else None,
                "spo2_min": round(min(spo2_list), 1) if spo2_list else None,
                "spo2_mean": round(statistics.mean(spo2_list), 1) if spo2_list else None,
                "sleep_est_min": round(sum(sleep_list), 1) if sleep_list else None,
                "_hr_rest_values": hr_rest,
                "_hr_amb_values": hr_all,
            }
        )

    # Personal baseline (earliest up to 3 observed days) vs recent window (last 2 observed days)
    baseline_days = daily_series[: min(3, max(1, len(daily_series) // 2))] if len(daily_series) >= 2 else daily_series
    recent_days = daily_series[-min(2, len(daily_series)):] if daily_series else []

    def _mean_field(rows: list[dict[str, Any]], key: str) -> float | None:
        vals = [float(r[key]) for r in rows if r.get(key) is not None]
        return round(statistics.mean(vals), 1) if vals else None

    def _min_field(rows: list[dict[str, Any]], key: str) -> float | None:
        vals = [float(r[key]) for r in rows if r.get(key) is not None]
        return round(min(vals), 1) if vals else None

    baseline = {
        "days_count": len(baseline_days),
        "resting_hr_bpm": _mean_field(baseline_days, "resting_hr_median"),
        "ambulatory_hr_bpm": _mean_field(baseline_days, "ambulatory_hr_median"),
        "steps_daily": _mean_field(baseline_days, "steps_total"),
        "spo2_mean_pct": _mean_field(baseline_days, "spo2_mean"),
        "sleep_est_min": _mean_field(baseline_days, "sleep_est_min"),
    }
    recent = {
        "days_count": len(recent_days),
        "resting_hr_bpm": _mean_field(recent_days, "resting_hr_median"),
        "ambulatory_hr_bpm": _mean_field(recent_days, "ambulatory_hr_median"),
        "steps_daily": _mean_field(recent_days, "steps_total"),
        "spo2_min_pct": _min_field(recent_days, "spo2_min"),
        "spo2_mean_pct": _mean_field(recent_days, "spo2_mean"),
        "sleep_est_min": _mean_field(recent_days, "sleep_est_min"),
    }

    # Comparable deltas & missingness transparency
    hr_rest_delta = (
        round(recent["resting_hr_bpm"] - baseline["resting_hr_bpm"], 1)
        if recent["resting_hr_bpm"] is not None and baseline["resting_hr_bpm"] is not None
        else None
    )
    hr_amb_delta = (
        round(recent["ambulatory_hr_bpm"] - baseline["ambulatory_hr_bpm"], 1)
        if recent["ambulatory_hr_bpm"] is not None and baseline["ambulatory_hr_bpm"] is not None
        else None
    )
    steps_pct_change = (
        round(((recent["steps_daily"] - baseline["steps_daily"]) / baseline["steps_daily"]) * 100.0, 1)
        if recent["steps_daily"] is not None and baseline["steps_daily"] is not None and baseline["steps_daily"] > 0
        else None
    )
    spo2_delta = (
        round(recent["spo2_mean_pct"] - baseline["spo2_mean_pct"], 1)
        if recent["spo2_mean_pct"] is not None and baseline["spo2_mean_pct"] is not None
        else None
    )

    # Coverage metrics
    expected_window_days = max(1, len(sorted_days))
    if sorted_days:
        d0 = datetime.strptime(sorted_days[0], "%Y-%m-%d")
        d1 = datetime.strptime(sorted_days[-1], "%Y-%m-%d")
        expected_window_days = max(1, (d1 - d0).days + 1)

    days_with_hr = sum(1 for r in daily_series if r["resting_hr_mean"] is not None or r["ambulatory_hr_mean"] is not None)
    days_with_steps = sum(1 for r in daily_series if r["steps_observed"])
    days_with_spo2 = sum(1 for r in daily_series if r["spo2_mean"] is not None)
    days_with_sleep = sum(1 for r in daily_series if r["sleep_est_min"] is not None)

    coverage = {
        "window_days_span": expected_window_days,
        "days_with_any_data": len(sorted_days),
        "days_with_hr": days_with_hr,
        "days_with_steps": days_with_steps,
        "days_with_spo2": days_with_spo2,
        "days_with_sleep_est": days_with_sleep,
        "coverage_pct": round((len(sorted_days) / expected_window_days) * 100.0, 1) if expected_window_days else 0.0,
        "valid_records": len(valid),
        "invalid_or_error_records": len(invalid),
        "delayed_sync_records": delayed_sync_count,
        "hours_since_last_measurement": hours_since_last_measurement,
        "stale_data": stale_data,
    }

    missing_information: list[str] = []
    if days_with_hr == 0:
        missing_information.append("No valid heart rate measurements recorded in window.")
    elif sum(1 for r in daily_series if r["resting_hr_mean"] is not None) == 0:
        missing_information.append("Quiet-window resting HR not separated; only mixed ambulatory HR available.")
    if days_with_spo2 == 0:
        missing_information.append("No blood oxygen (SpO2) observations available.")
    if days_with_steps == 0:
        missing_information.append("No step count records available (distinct from recorded zero steps).")
    if days_with_sleep == 0:
        missing_information.append("No sleep duration records available (sleep parsing unverified on some watch firmwares).")
    else:
        missing_information.append("Sleep duration values are movement-derived estimates, not polysomnography or clinical sleep staging.")
    if stale_data:
        missing_information.append("Measurements are stale (>24h since last observation) or absent; verify device wearing and sync.")
    if invalid:
        missing_information.append(f"{len(invalid)} measurement(s) excluded due to sensor-error or plausibility bounds.")

    # Latest check-in & callback requests
    latest_checkin = checkins[0] if checkins else None
    callback_requested = any(bool(c.get("callback_requested")) for c in checkins[:3])

    # Unvalidated demonstration review signals with sustained vs transient HR excursion filtering
    # Strip internal sample lists before serializing daily_series
    transient_hr_spikes_filtered = 0
    recent_rest_samples = sum(int(r.get("resting_hr_samples", 0)) for r in recent_days)
    sustained_rest_days = sum(
        1 for r in recent_days
        if r.get("resting_hr_median") is not None
        and baseline["resting_hr_bpm"] is not None
        and (float(r["resting_hr_median"]) - float(baseline["resting_hr_bpm"])) >= 10.0
    )
    sustained_amb_days = sum(
        1 for r in recent_days
        if r.get("ambulatory_hr_median") is not None
        and baseline["ambulatory_hr_bpm"] is not None
        and (float(r["ambulatory_hr_median"]) - float(baseline["ambulatory_hr_bpm"])) >= 12.0
    )
    for r in daily_series:
        amb_vals = r.pop("_hr_amb_values", [])
        rest_vals = r.pop("_hr_rest_values", [])
        base_amb_ref = baseline["ambulatory_hr_bpm"] or baseline["resting_hr_bpm"]
        if base_amb_ref is not None and len(amb_vals) >= 2:
            # Isolated spikes (+20 bpm above baseline while daily median stays near baseline)
            day_med = float(r["ambulatory_hr_median"])
            if (day_med - float(base_amb_ref)) < 12.0:
                transient_hr_spikes_filtered += sum(1 for v in amb_vals if (v - float(base_amb_ref)) >= 20.0)
        if baseline["resting_hr_bpm"] is not None and len(rest_vals) >= 2:
            day_rmed = float(r["resting_hr_median"])
            if (day_rmed - float(baseline["resting_hr_bpm"])) < 10.0:
                transient_hr_spikes_filtered += sum(1 for v in rest_vals if (v - float(baseline["resting_hr_bpm"])) >= 20.0)

    # Also detect a single isolated elevated sample on a single-day stream (< 2 days, no corroborating factors)
    has_other_adverse = bool(
        (recent["spo2_min_pct"] is not None and recent["spo2_min_pct"] <= 92.0)
        or (steps_pct_change is not None and steps_pct_change <= -40.0)
        or callback_requested
        or (latest_checkin and int(latest_checkin.get("feeling_score", 5)) <= 2)
    )

    review_signals: list[dict[str, Any]] = []
    if recent["spo2_min_pct"] is not None and recent["spo2_min_pct"] <= 92.0:
        review_signals.append(
            {
                "signal_id": "SIG-SPO2-LOW",
                "severity": "high",
                "title": "Low SpO2 observation in recent window",
                "evidence": f"Minimum recorded SpO2 was {recent['spo2_min_pct']}% (<= 92% demonstration review threshold; baseline mean {baseline['spo2_mean_pct']}%).",
                "policy_note": "Demonstration heuristic; requires clinician verification and pulse-ox recheck if symptomatic.",
            }
        )
    if hr_rest_delta is not None and hr_rest_delta >= 10.0 and recent_rest_samples >= 2 and (sustained_rest_days >= 2 or has_other_adverse):
        review_signals.append(
            {
                "signal_id": "SIG-RESTING-HR-RISE",
                "severity": "moderate",
                "title": "Sustained quiet-window heart rate elevation relative to baseline",
                "evidence": (
                    f"Recent quiet-window HR median {recent['resting_hr_bpm']} bpm "
                    f"(+{hr_rest_delta} bpm vs baseline {baseline['resting_hr_bpm']} bpm across {sustained_rest_days} day(s))."
                ),
                "policy_note": "Sustained across multiple quiet-window samples; excludes isolated brief excursions.",
            }
        )
    elif hr_amb_delta is not None and hr_amb_delta >= 12.0 and (sustained_amb_days >= 2 or (sustained_amb_days >= 1 and has_other_adverse)):
        review_signals.append(
            {
                "signal_id": "SIG-AMBULATORY-HR-RISE",
                "severity": "moderate",
                "title": "Sustained mixed/ambulatory heart rate trend",
                "evidence": (
                    f"Recent mixed HR median {recent['ambulatory_hr_bpm']} bpm "
                    f"(+{hr_amb_delta} bpm vs baseline {baseline['ambulatory_hr_bpm']} bpm across {sustained_amb_days} day(s))."
                ),
                "policy_note": "Median-filtered multi-day elevation; confirm activity context during outreach.",
            }
        )
    elif (hr_amb_delta is not None and hr_amb_delta >= 12.0) or (hr_rest_delta is not None and hr_rest_delta >= 10.0):
        # Single isolated day/sample elevation filtered as non-sustained excursion
        transient_hr_spikes_filtered = max(1, transient_hr_spikes_filtered)
    if steps_pct_change is not None and steps_pct_change <= -40.0:
        review_signals.append(
            {
                "signal_id": "SIG-ACTIVITY-DROP",
                "severity": "moderate",
                "title": "Substantial drop in recorded daily step count",
                "evidence": f"Recent daily steps {recent['steps_daily']} ({steps_pct_change}% vs baseline {baseline['steps_daily']}).",
                "policy_note": "Verify whether drop reflects symptom-limited mobility vs watch non-wear.",
            }
        )
    if callback_requested and latest_checkin:
        review_signals.append(
            {
                "signal_id": "SIG-PATIENT-CALLBACK",
                "severity": "high",
                "title": "Patient requested care-team callback",
                "evidence": f"Check-in feeling {latest_checkin.get('feeling_score')}/5; reason: {latest_checkin.get('callback_reason') or 'requested via app'}.",
                "policy_note": "Direct patient outreach request.",
            }
        )
    elif latest_checkin and int(latest_checkin.get("feeling_score", 5)) <= 2:
        review_signals.append(
            {
                "signal_id": "SIG-LOW-CHECKIN-SCORE",
                "severity": "moderate",
                "title": "Low patient self-reported recovery score",
                "evidence": f"Latest check-in score {latest_checkin.get('feeling_score')}/5; symptoms={latest_checkin.get('symptoms')}.",
                "policy_note": "Patient-reported symptom context.",
            }
        )
    if stale_data and len(devices) > 0:
        review_signals.append(
            {
                "signal_id": "SIG-STALE-SYNC",
                "severity": "low",
                "title": "Stale or missing recent wearable synchronization",
                "evidence": f"Hours since last measurement: {hours_since_last_measurement if hours_since_last_measurement is not None else 'never synced'}.",
                "policy_note": "Check patient device battery, Bluetooth connectivity, or monitoring preferences.",
            }
        )

    # Overall qualitative change summary (never a clinical probability!)
    high_count = sum(1 for s in review_signals if s["severity"] == "high")
    mod_count = sum(1 for s in review_signals if s["severity"] == "moderate")
    if high_count > 0:
        recovery_status = "review_recommended_urgent"
        change_summary = "Notable adverse wearable or patient-reported changes since early post-discharge baseline; clinician review recommended."
    elif mod_count > 0:
        recovery_status = "review_recommended"
        change_summary = "Moderate recovery drift or activity reduction observed; nurse/care-team verification recommended."
    elif len(valid) == 0:
        recovery_status = "insufficient_data"
        change_summary = "Insufficient wearable measurements to assess longitudinal trends."
    else:
        recovery_status = "stable_observed"
        change_summary = "Observed wearable trends and check-ins remain broadly consistent with early post-discharge baseline."

    return {
        "policy_version": RECOVERY_POLICY_VERSION,
        "policy_disclaimer": POLICY_DISCLAIMER,
        "provenances_present": provenances_present,
        "adapters_present": adapters_present,
        "recovery_status": recovery_status,
        "change_summary": change_summary,
        "baseline": baseline,
        "recent": recent,
        "deltas": {
            "resting_hr_delta_bpm": hr_rest_delta,
            "ambulatory_hr_delta_bpm": hr_amb_delta,
            "steps_pct_change": steps_pct_change,
            "spo2_delta_pct": spo2_delta,
        },
        "coverage": coverage,
        "daily_series": daily_series,
        "noise_filtering": {
            "transient_hr_spikes_filtered": transient_hr_spikes_filtered,
            "sustained_resting_hr_days": sustained_rest_days,
            "sustained_ambulatory_hr_days": sustained_amb_days,
            "note": (
                "Brief momentary heart rate spikes (e.g., excitement, walking, or single isolated readings) "
                "are excluded using daily medians and multi-day/symptom corroboration so healthy patients are not falsely escalated."
            ),
        },
        "review_signals": review_signals,
        "missing_information": missing_information,
        "latest_checkin": latest_checkin,
        "callback_requested": callback_requested,
        "longitudinal_model_requirements": LONGITUDINAL_MODEL_REQUIREMENTS,
    }


def generate_grounded_report(
    enrollment: dict[str, Any],
    patient_record: dict[str, Any],
    analytics: dict[str, Any],
    existing_interventions: list[dict[str, Any]],
    proposed_changes: list[dict[str, Any]],
    window_type: str = "weekly",
    audience: str = "clinician",
) -> dict[str, Any]:
    """Generate a strictly grounded daily or weekly recovery summary for patient or clinician."""
    series = analytics.get("daily_series", [])
    if window_type == "daily" and series:
        period_start = series[-1]["date"]
        period_end = series[-1]["date"]
        window_days = series[-1:]
    elif series:
        period_start = series[0]["date"]
        period_end = series[-1]["date"]
        window_days = series
    else:
        today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
        period_start = today
        period_end = today
        window_days = []

    provenances = analytics.get("provenances_present", [])
    provenance_label = ", ".join(provenances) if provenances else "none"
    is_synthetic = "synthetic" in provenances
    is_hardware = "hardware_test" in provenances

    cov = analytics.get("coverage", {})
    baseline = analytics.get("baseline", {})
    recent = analytics.get("recent", {})
    deltas = analytics.get("deltas", {})

    if audience == "patient":
        headline = (
            "Your 7-day recovery summary"
            if window_type == "weekly"
            else f"Your daily check-in & wearable summary ({period_end})"
        )
        plain_changes: list[str] = []
        if recent.get("steps_daily") is not None:
            plain_changes.append(f"Recent daily steps averaged {int(round(recent['steps_daily']))} steps.")
        if recent.get("spo2_mean_pct") is not None:
            plain_changes.append(f"Recent blood oxygen readings averaged {recent['spo2_mean_pct']}% (minimum {recent.get('spo2_min_pct')}%).")
        if recent.get("resting_hr_bpm") is not None:
            plain_changes.append(f"Quiet-time heart rate averaged {recent['resting_hr_bpm']} bpm.")
        elif recent.get("ambulatory_hr_bpm") is not None:
            plain_changes.append(f"Recorded heart rate averaged {recent['ambulatory_hr_bpm']} bpm.")
        if not plain_changes:
            plain_changes.append("No recent watch readings were received for this period.")

        return {
            "report_id": f"rep-{uuid.uuid4().hex[:10]}",
            "audience": "patient",
            "window_type": window_type,
            "period_start": period_start,
            "period_end": period_end,
            "provenance_label": provenance_label,
            "is_synthetic_demo": is_synthetic,
            "is_hardware_test": is_hardware,
            "headline": headline,
            "summary_points": plain_changes,
            "checkin_note": (
                f"Latest check-in score: {analytics['latest_checkin'].get('feeling_score')}/5"
                if analytics.get("latest_checkin")
                else "No daily check-in submitted yet."
            ),
            "care_reminders": [
                iv["category"] + " (" + iv["status"] + ")"
                for iv in existing_interventions[:4]
            ],
            "missing_data_note": analytics.get("missing_information", [])[:3],
            "safety_notice": "This app supports post-discharge follow-up and is NOT an emergency monitoring service. Seek urgent medical care for chest pain, severe breathlessness, or emergencies.",
        }

    # Clinician-facing report
    frozen_risk = patient_record.get("model_predictions", {}).get("calibrated_risk_score")
    return {
        "report_id": f"rep-{uuid.uuid4().hex[:10]}",
        "audience": "clinician",
        "window_type": window_type,
        "period_start": period_start,
        "period_end": period_end,
        "entity_patient_id": enrollment["entity_patient_id"],
        "encounter_id": enrollment["encounter_id"],
        "frozen_discharge_risk_score": frozen_risk,
        "frozen_model_version": patient_record.get("model_predictions", {}).get("model_version"),
        "provenance_label": provenance_label,
        "is_synthetic_demo": is_synthetic,
        "is_hardware_test": is_hardware,
        "experimental_notice": (
            "SYNTHETIC DEMONSTRATION TELEMETRY" if is_synthetic else "ISOLATED HARDWARE DIAGNOSTIC DATA"
        ),
        "available_measurements_count": cov.get("valid_records", 0),
        "measurement_coverage": cov,
        "baseline_vs_recent": {
            "baseline": baseline,
            "recent": recent,
            "deltas": deltas,
        },
        "observed_changes": analytics.get("change_summary"),
        "review_signals": analytics.get("review_signals", []),
        "missing_information": analytics.get("missing_information", []),
        "patient_reported": analytics.get("latest_checkin"),
        "existing_care_actions": [
            {
                "recommendation_id": iv["recommendation_id"],
                "category": iv["category"],
                "responsible_role": iv["responsible_role"],
                "status": iv["status"],
                "deferred_reason": iv.get("deferred_reason"),
            }
            for iv in existing_interventions
        ],
        "proposed_review_tasks": [
            {
                "proposal_id": p["proposal_id"],
                "proposal_type": p["proposal_type"],
                "recommended_action": p["recommended_action"],
                "recommended_role": p["recommended_role"],
                "status": p["status"],
                "priority_label": p["priority_label"],
            }
            for p in proposed_changes
        ],
        "daily_window_rows": window_days,
        "policy_version": RECOVERY_POLICY_VERSION,
        "policy_disclaimer": POLICY_DISCLAIMER,
    }
