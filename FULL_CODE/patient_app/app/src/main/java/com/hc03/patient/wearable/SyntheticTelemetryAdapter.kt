package com.hc03.patient.wearable

import java.time.Instant
import java.time.ZoneOffset
import java.time.format.DateTimeFormatter
import java.time.temporal.ChronoUnit

/**
 * Isolated synthetic telemetry adapter for demonstration and clinical decision-support testing.
 * Always marks provenance = Provenance.SYNTHETIC so it never mixes with hardware_test streams.
 */
class SyntheticTelemetryAdapter : WearableAdapter {
    override val adapterType: AdapterType = AdapterType.SYNTHETIC_TELEMETRY
    override val displayName: String = "Synthetic Recovery Stream (Demo)"

    override suspend fun checkAvailability(): Pair<Boolean, String> =
        true to "Synthetic demonstration stream ready (strictly isolated from hardware measurements)."

    override suspend fun discover(timeoutMs: Long): List<DiscoveredWearable> = listOf(
        DiscoveredWearable(
            adapterType = AdapterType.SYNTHETIC_TELEMETRY,
            name = "Synthetic Demo Watch (Cardiorespiratory Drift)",
            identifier = "synth-cardiorespiratory-drift",
            isCompatibleCandidate = true,
            provenance = Provenance.SYNTHETIC
        ),
        DiscoveredWearable(
            adapterType = AdapterType.SYNTHETIC_TELEMETRY,
            name = "Synthetic Demo Watch (Stable Recovery)",
            identifier = "synth-stable-recovery",
            isCompatibleCandidate = true,
            provenance = Provenance.SYNTHETIC
        )
    )

    override suspend fun syncSnapshot(
        target: DiscoveredWearable,
        triggerOnDemandSpo2: Boolean,
        onStateChanged: (WearableConnectionState, String) -> Unit
    ): WearableSyncSnapshot {
        onStateChanged(WearableConnectionState.SYNCING, "Generating isolated synthetic 7-day scenario...")
        val isDrift = target.identifier.contains("drift")
        val scenario = if (isDrift) "cardiorespiratory_drift" else "stable_recovery"
        val now = Instant.now().truncatedTo(ChronoUnit.HOURS)
        val start = now.minus(6, ChronoUnit.DAYS)
        val out = mutableListOf<TelemetryMeasurement>()

        for (d in 0 until 7) {
            val day = start.plus(d.toLong(), ChronoUnit.DAYS)
            val steps = if (isDrift) {
                when {
                    d <= 2 -> 2300.0 - d * 80.0
                    d <= 4 -> 1350.0 - (d - 3) * 300.0
                    d == 5 -> 520.0
                    else -> 380.0
                }
            } else {
                1800.0 + d * 420.0
            }
            val spo2 = if (isDrift) {
                when {
                    d <= 2 -> 96.5
                    d <= 4 -> 93.0
                    else -> 90.5
                }
            } else {
                97.5
            }
            val quietHr = if (isDrift) {
                when {
                    d <= 2 -> 72.0 + d
                    d <= 4 -> 82.0 + (d - 3) * 2
                    else -> 88.0
                }
            } else {
                72.0 - d * 0.5
            }
            val dayTs = DateTimeFormatter.ISO_INSTANT.format(day.atOffset(ZoneOffset.UTC))
            val quietTs = DateTimeFormatter.ISO_INSTANT.format(day.minus(12, ChronoUnit.HOURS).atOffset(ZoneOffset.UTC))

            out.add(
                TelemetryMeasurement(
                    sourceAdapter = AdapterType.SYNTHETIC_TELEMETRY,
                    measurementType = "steps",
                    valueNum = steps,
                    unit = "count",
                    measuredAtIso = dayTs,
                    qualityStatus = "good",
                    sourceRecordId = "app-synth-$scenario-d$d-steps",
                    provenance = Provenance.SYNTHETIC
                )
            )
            out.add(
                TelemetryMeasurement(
                    sourceAdapter = AdapterType.SYNTHETIC_TELEMETRY,
                    measurementType = "spo2",
                    valueNum = spo2,
                    unit = "%",
                    measuredAtIso = dayTs,
                    qualityStatus = "good",
                    sourceRecordId = "app-synth-$scenario-d$d-spo2",
                    provenance = Provenance.SYNTHETIC
                )
            )
            out.add(
                TelemetryMeasurement(
                    sourceAdapter = AdapterType.SYNTHETIC_TELEMETRY,
                    measurementType = "resting_heart_rate",
                    valueNum = quietHr,
                    unit = "bpm",
                    measuredAtIso = quietTs,
                    qualityStatus = "good",
                    sourceRecordId = "app-synth-$scenario-d$d-rhr",
                    provenance = Provenance.SYNTHETIC
                )
            )
        }

        onStateChanged(WearableConnectionState.CONNECTED, "Synthetic scenario generated")
        return WearableSyncSnapshot(
            adapterType = AdapterType.SYNTHETIC_TELEMETRY,
            deviceName = target.name,
            deviceIdentifier = target.identifier,
            firmwareVersion = "SIM-1.0.0",
            batteryPct = 88,
            capabilities = listOf(
                WearableCapability.STEP_HISTORY,
                WearableCapability.SPO2_HISTORY,
                WearableCapability.HEART_RATE_HISTORY_5MIN
            ),
            measurements = out,
            provenance = Provenance.SYNTHETIC,
            notes = listOf("SYNTHETIC TELEMETRY ONLY — isolated from physical hardware diagnostics.")
        )
    }
}
