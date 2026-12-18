package com.hc03.patient.wearable

import android.content.Context
import androidx.health.connect.client.HealthConnectClient
import androidx.health.connect.client.permission.HealthPermission
import androidx.health.connect.client.records.HeartRateRecord
import androidx.health.connect.client.records.OxygenSaturationRecord
import androidx.health.connect.client.records.RestingHeartRateRecord
import androidx.health.connect.client.records.SleepSessionRecord
import androidx.health.connect.client.records.StepsRecord
import androidx.health.connect.client.request.ReadRecordsRequest
import androidx.health.connect.client.time.TimeRangeFilter
import java.time.Duration
import java.time.Instant
import java.time.ZoneOffset
import java.time.format.DateTimeFormatter

/**
 * Android Health Connect adapter (Apache-2.0 AndroidX SDK).
 * Reads authorized steps, heart rate, resting HR, SpO2, and sleep sessions written by
 * manufacturer apps or Gadgetbridge, preserving original provenance (dataOrigin) and timestamps.
 */
class HealthConnectAdapter(private val context: Context) : WearableAdapter {
    override val adapterType: AdapterType = AdapterType.HEALTH_CONNECT
    override val displayName: String = "Android Health Connect"

    val requiredPermissions: Set<String> = setOf(
        HealthPermission.getReadPermission(StepsRecord::class),
        HealthPermission.getReadPermission(HeartRateRecord::class),
        HealthPermission.getReadPermission(RestingHeartRateRecord::class),
        HealthPermission.getReadPermission(OxygenSaturationRecord::class),
        HealthPermission.getReadPermission(SleepSessionRecord::class)
    )

    override suspend fun checkAvailability(): Pair<Boolean, String> {
        return when (HealthConnectClient.getSdkStatus(context)) {
            HealthConnectClient.SDK_AVAILABLE -> true to "Health Connect is available on this device."
            HealthConnectClient.SDK_UNAVAILABLE_PROVIDER_UPDATE_REQUIRED ->
                false to "Health Connect app update is required in Google Play."
            else -> false to "Health Connect is unavailable on this Android OS version."
        }
    }

    suspend fun getGrantedPermissions(): Set<String> {
        val (ok, _) = checkAvailability()
        if (!ok) return emptySet()
        return try {
            HealthConnectClient.getOrCreate(context).permissionController.getGrantedPermissions()
        } catch (_: Exception) {
            emptySet()
        }
    }

    override suspend fun discover(timeoutMs: Long): List<DiscoveredWearable> {
        val (ok, _) = checkAvailability()
        if (!ok) return emptyList()
        return listOf(
            DiscoveredWearable(
                adapterType = AdapterType.HEALTH_CONNECT,
                name = "Android Health Connect Store",
                identifier = "android-health-connect",
                advertisedServices = listOf("Steps", "HeartRate", "RestingHeartRate", "OxygenSaturation", "SleepSession"),
                isCompatibleCandidate = true,
                provenance = Provenance.HARDWARE_TEST
            )
        )
    }

    override suspend fun syncSnapshot(
        target: DiscoveredWearable,
        triggerOnDemandSpo2: Boolean,
        onStateChanged: (WearableConnectionState, String) -> Unit
    ): WearableSyncSnapshot {
        val (ok, msg) = checkAvailability()
        if (!ok) throw IllegalStateException(msg)
        val client = HealthConnectClient.getOrCreate(context)
        val granted = getGrantedPermissions()
        if (granted.isEmpty()) {
            throw IllegalStateException("Health Connect permissions not yet granted. Open Permissions to authorize.")
        }

        onStateChanged(WearableConnectionState.SYNCING, "Reading authorized Health Connect records...")
        val end = Instant.now()
        val start = end.minus(Duration.ofDays(7))
        val range = TimeRangeFilter.between(start, end)
        val measurements = mutableListOf<TelemetryMeasurement>()
        val caps = mutableListOf<WearableCapability>()
        val notes = mutableListOf<String>()
        val origins = mutableSetOf<String>()

        if (HealthPermission.getReadPermission(StepsRecord::class) in granted) {
            val resp = client.readRecords(ReadRecordsRequest(StepsRecord::class, timeRangeFilter = range))
            if (resp.records.isNotEmpty()) caps.add(WearableCapability.STEP_HISTORY)
            resp.records.forEach { rec ->
                val origin = rec.metadata.dataOrigin.packageName
                origins.add(origin)
                measurements.add(
                    TelemetryMeasurement(
                        sourceAdapter = AdapterType.HEALTH_CONNECT,
                        measurementType = "steps",
                        valueNum = rec.count.toDouble(),
                        unit = "count",
                        measuredAtIso = DateTimeFormatter.ISO_INSTANT.format(rec.endTime.atOffset(ZoneOffset.UTC)),
                        qualityStatus = "good",
                        sourceRecordId = "hc-steps-${rec.metadata.id}",
                        provenance = Provenance.HARDWARE_TEST,
                        metadata = mapOf("dataOrigin" to origin)
                    )
                )
            }
        } else {
            notes.add("Steps permission not granted.")
        }

        if (HealthPermission.getReadPermission(HeartRateRecord::class) in granted) {
            val resp = client.readRecords(ReadRecordsRequest(HeartRateRecord::class, timeRangeFilter = range))
            if (resp.records.isNotEmpty()) caps.add(WearableCapability.HEART_RATE_SPOT_HISTORY)
            resp.records.forEach { rec ->
                val origin = rec.metadata.dataOrigin.packageName
                origins.add(origin)
                rec.samples.forEachIndexed { idx, s ->
                    measurements.add(
                        TelemetryMeasurement(
                            sourceAdapter = AdapterType.HEALTH_CONNECT,
                            measurementType = "heart_rate",
                            valueNum = s.beatsPerMinute.toDouble(),
                            unit = "bpm",
                            measuredAtIso = DateTimeFormatter.ISO_INSTANT.format(s.time.atOffset(ZoneOffset.UTC)),
                            qualityStatus = "good",
                            sourceRecordId = "hc-hr-${rec.metadata.id}-$idx",
                            provenance = Provenance.HARDWARE_TEST,
                            metadata = mapOf("dataOrigin" to origin)
                        )
                    )
                }
            }
        }

        if (HealthPermission.getReadPermission(RestingHeartRateRecord::class) in granted) {
            val resp = client.readRecords(ReadRecordsRequest(RestingHeartRateRecord::class, timeRangeFilter = range))
            resp.records.forEach { rec ->
                val origin = rec.metadata.dataOrigin.packageName
                origins.add(origin)
                measurements.add(
                    TelemetryMeasurement(
                        sourceAdapter = AdapterType.HEALTH_CONNECT,
                        measurementType = "resting_heart_rate",
                        valueNum = rec.beatsPerMinute.toDouble(),
                        unit = "bpm",
                        measuredAtIso = DateTimeFormatter.ISO_INSTANT.format(rec.time.atOffset(ZoneOffset.UTC)),
                        qualityStatus = "good",
                        sourceRecordId = "hc-rhr-${rec.metadata.id}",
                        provenance = Provenance.HARDWARE_TEST,
                        metadata = mapOf("dataOrigin" to origin)
                    )
                )
            }
        }

        if (HealthPermission.getReadPermission(OxygenSaturationRecord::class) in granted) {
            val resp = client.readRecords(ReadRecordsRequest(OxygenSaturationRecord::class, timeRangeFilter = range))
            if (resp.records.isNotEmpty()) caps.add(WearableCapability.SPO2_HISTORY)
            resp.records.forEach { rec ->
                val origin = rec.metadata.dataOrigin.packageName
                origins.add(origin)
                measurements.add(
                    TelemetryMeasurement(
                        sourceAdapter = AdapterType.HEALTH_CONNECT,
                        measurementType = "spo2",
                        valueNum = rec.percentage.value,
                        unit = "%",
                        measuredAtIso = DateTimeFormatter.ISO_INSTANT.format(rec.time.atOffset(ZoneOffset.UTC)),
                        qualityStatus = "good",
                        sourceRecordId = "hc-spo2-${rec.metadata.id}",
                        provenance = Provenance.HARDWARE_TEST,
                        metadata = mapOf("dataOrigin" to origin)
                    )
                )
            }
        }

        if (HealthPermission.getReadPermission(SleepSessionRecord::class) in granted) {
            val resp = client.readRecords(ReadRecordsRequest(SleepSessionRecord::class, timeRangeFilter = range))
            if (resp.records.isNotEmpty()) caps.add(WearableCapability.SLEEP_HISTORY_HC)
            resp.records.forEach { rec ->
                val origin = rec.metadata.dataOrigin.packageName
                origins.add(origin)
                val minutes = Duration.between(rec.startTime, rec.endTime).toMinutes().toDouble()
                measurements.add(
                    TelemetryMeasurement(
                        sourceAdapter = AdapterType.HEALTH_CONNECT,
                        measurementType = "sleep_duration_min",
                        valueNum = minutes,
                        unit = "min",
                        measuredAtIso = DateTimeFormatter.ISO_INSTANT.format(rec.endTime.atOffset(ZoneOffset.UTC)),
                        qualityStatus = "fair",
                        sourceRecordId = "hc-sleep-${rec.metadata.id}",
                        provenance = Provenance.HARDWARE_TEST,
                        metadata = mapOf("dataOrigin" to origin, "estimation_method" to "companion_app_health_connect")
                    )
                )
            }
        }

        if (origins.isNotEmpty()) {
            notes.add("Origins observed: ${origins.joinToString(", ")}")
        } else {
            notes.add("No records found in Health Connect yet; companion apps (e.g., Da Fit, Gadgetbridge, Fitbit) only export supported metrics.")
        }

        onStateChanged(WearableConnectionState.DISCONNECTED, "Health Connect read finished")
        return WearableSyncSnapshot(
            adapterType = AdapterType.HEALTH_CONNECT,
            deviceName = "Android Health Connect",
            deviceIdentifier = "android-health-connect",
            firmwareVersion = null,
            batteryPct = null,
            capabilities = caps.distinct(),
            measurements = measurements,
            provenance = Provenance.HARDWARE_TEST,
            notes = notes
        )
    }
}
