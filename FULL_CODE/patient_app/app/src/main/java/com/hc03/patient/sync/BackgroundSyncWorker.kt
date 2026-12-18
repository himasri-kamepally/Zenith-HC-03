package com.hc03.patient.sync

import android.content.Context
import androidx.work.BackoffPolicy
import androidx.work.Constraints
import androidx.work.CoroutineWorker
import androidx.work.ExistingPeriodicWorkPolicy
import androidx.work.NetworkType
import androidx.work.PeriodicWorkRequestBuilder
import androidx.work.WorkManager
import androidx.work.WorkerParameters
import com.hc03.patient.data.LocalTelemetryStore
import com.hc03.patient.network.Hc03ApiClient
import com.hc03.patient.wearable.AdapterType
import com.hc03.patient.wearable.DiscoveredWearable
import com.hc03.patient.wearable.HealthConnectAdapter
import java.time.Instant
import java.util.concurrent.TimeUnit

/**
 * Periodic Android WorkManager background sync worker.
 * Respects network/battery constraints and Android's 15-minute minimum periodic interval.
 * Flushes buffered local measurements with bounded retry and optionally refreshes Health Connect.
 */
class BackgroundSyncWorker(
    appContext: Context,
    params: WorkerParameters
) : CoroutineWorker(appContext, params) {

    override suspend fun doWork(): Result {
        val store = LocalTelemetryStore(applicationContext)
        val session = store.getSession() ?: return Result.success()
        if (!session.consentGranted || session.status != "active") return Result.success()
        val device = store.getActiveDevice() ?: return Result.success()

        val api = Hc03ApiClient()

        // If Health Connect is active and permitted, pull new records into local buffer first
        if (device.adapterType == AdapterType.HEALTH_CONNECT) {
            try {
                val hc = HealthConnectAdapter(applicationContext)
                val snap = hc.syncSnapshot(
                    DiscoveredWearable(
                        adapterType = AdapterType.HEALTH_CONNECT,
                        name = device.deviceName,
                        identifier = device.deviceIdentifier
                    )
                )
                store.enqueueMeasurements(device.backendDeviceId, snap.measurements)
            } catch (_: Exception) {
            }
        }

        val pending = store.getPendingBatch(device.backendDeviceId, limit = 250)
        if (pending.isEmpty()) {
            store.setLastSyncSummary("Background check at ${Instant.now()}: up to date")
            return Result.success()
        }

        return try {
            val res = api.uploadTelemetryBatch(
                session = session,
                device = device,
                measurements = pending.map { it.measurement },
                batteryPct = device.batteryPct,
                connectionState = "disconnected"
            )
            store.markSynced(pending.map { it.id })
            val ins = res.optInt("records_inserted", 0)
            val dedup = res.optInt("records_deduplicated", 0)
            store.setLastSyncSummary("Background sync OK ($ins new, $dedup dedup) at ${Instant.now()}")
            Result.success()
        } catch (exc: Exception) {
            store.incrementRetry(pending.map { it.id })
            store.setLastSyncSummary("Background sync paused/retry scheduled: ${exc.message}")
            Result.retry()
        }
    }

    companion object {
        private const val WORK_NAME = "hc03_periodic_wearable_sync"

        fun schedulePeriodicSync(context: Context) {
            val constraints = Constraints.Builder()
                .setRequiredNetworkType(NetworkType.CONNECTED)
                .setRequiresBatteryNotLow(true)
                .build()
            val req = PeriodicWorkRequestBuilder<BackgroundSyncWorker>(15, TimeUnit.MINUTES)
                .setConstraints(constraints)
                .setBackoffCriteria(BackoffPolicy.EXPONENTIAL, 5, TimeUnit.MINUTES)
                .build()
            WorkManager.getInstance(context).enqueueUniquePeriodicWork(
                WORK_NAME,
                ExistingPeriodicWorkPolicy.KEEP,
                req
            )
        }

        fun cancelPeriodicSync(context: Context) {
            WorkManager.getInstance(context).cancelUniqueWork(WORK_NAME)
        }
    }
}
