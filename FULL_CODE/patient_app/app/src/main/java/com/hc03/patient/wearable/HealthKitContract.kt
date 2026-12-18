package com.hc03.patient.wearable

/**
 * Contract interface preparing the HC-03 wearable architecture for future iOS Apple HealthKit support.
 * Not implemented on Android; explicitly reports unavailable on this platform.
 */
class HealthKitContractStub : WearableAdapter {
    override val adapterType: AdapterType = AdapterType.APPLE_HEALTHKIT_STUB
    override val displayName: String = "Apple HealthKit (iOS Planned)"

    override suspend fun checkAvailability(): Pair<Boolean, String> =
        false to "Apple HealthKit is an iOS-only planned adapter; not supported on Android."

    override suspend fun discover(timeoutMs: Long): List<DiscoveredWearable> = emptyList()

    override suspend fun syncSnapshot(
        target: DiscoveredWearable,
        triggerOnDemandSpo2: Boolean,
        onStateChanged: (WearableConnectionState, String) -> Unit
    ): WearableSyncSnapshot {
        throw UnsupportedOperationException("Apple HealthKit is not implemented on Android.")
    }
}
