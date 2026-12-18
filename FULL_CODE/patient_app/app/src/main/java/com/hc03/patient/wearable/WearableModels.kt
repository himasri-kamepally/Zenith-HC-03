package com.hc03.patient.wearable

enum class AdapterType(val wireValue: String, val displayLabel: String) {
    MOYOUNG_BLE("moyoung_ble", "MoYoung / Fire-Boltt BLE"),
    STANDARD_BLE_SIG("standard_ble_sig", "Standard Bluetooth LE Health"),
    HEALTH_CONNECT("health_connect", "Android Health Connect"),
    SYNTHETIC_TELEMETRY("synthetic_telemetry", "Synthetic Demo Stream"),
    APPLE_HEALTHKIT_STUB("apple_healthkit_stub", "Apple HealthKit (iOS Planned)")
}

enum class Provenance(val wireValue: String) {
    HARDWARE_TEST("hardware_test"),
    SYNTHETIC("synthetic")
}

enum class WearableCapability(val wireValue: String, val label: String) {
    BATTERY("battery", "Battery status"),
    LIVE_STEPS("live_steps", "Live step count"),
    STEP_HISTORY("step_history", "Past daily steps"),
    HEART_RATE_HISTORY_5MIN("hr_history_5min", "Periodic heart rate (5-min buckets)"),
    HEART_RATE_SPOT_HISTORY("hr_spot_history", "Stored spot heart rate"),
    HEART_RATE_LIVE_SIG("hr_live_sig", "Standard BLE live heart rate (0x2A37)"),
    SPO2_HISTORY("spo2_history", "Stored blood oxygen (SpO2)"),
    SPO2_ON_DEMAND("spo2_on_demand", "On-demand SpO2 measurement"),
    SLEEP_HISTORY_HC("sleep_history_hc", "Health Connect sleep sessions")
}

enum class WearableConnectionState(val wireValue: String) {
    DISCONNECTED("disconnected"),
    CONNECTING("connecting"),
    CONNECTED("connected"),
    SYNCING("syncing"),
    PAUSED("paused")
}

data class DiscoveredWearable(
    val adapterType: AdapterType,
    val name: String,
    val identifier: String,
    val rssi: Int? = null,
    val advertisedServices: List<String> = emptyList(),
    val isCompatibleCandidate: Boolean = true,
    val provenance: Provenance = Provenance.HARDWARE_TEST
)

data class TelemetryMeasurement(
    val sourceAdapter: AdapterType,
    val measurementType: String,
    val valueNum: Double?,
    val valueText: String? = null,
    val unit: String,
    val measuredAtIso: String,
    val qualityStatus: String = "unknown",
    val sourceRecordId: String,
    val provenance: Provenance,
    val metadata: Map<String, String> = emptyMap()
)

data class WearableSyncSnapshot(
    val adapterType: AdapterType,
    val deviceName: String,
    val deviceIdentifier: String,
    val firmwareVersion: String?,
    val batteryPct: Int?,
    val capabilities: List<WearableCapability>,
    val measurements: List<TelemetryMeasurement>,
    val provenance: Provenance,
    val notes: List<String> = emptyList()
)

interface WearableAdapter {
    val adapterType: AdapterType
    val displayName: String

    suspend fun checkAvailability(): Pair<Boolean, String>
    suspend fun discover(timeoutMs: Long = 8000L): List<DiscoveredWearable>
    suspend fun syncSnapshot(
        target: DiscoveredWearable,
        triggerOnDemandSpo2: Boolean = false,
        onStateChanged: (WearableConnectionState, String) -> Unit = { _, _ -> }
    ): WearableSyncSnapshot
}
