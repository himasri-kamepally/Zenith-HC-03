package com.hc03.patient.data

import android.content.Context
import androidx.work.BackoffPolicy
import androidx.work.Constraints
import androidx.work.CoroutineWorker
import androidx.work.ExistingWorkPolicy
import androidx.work.NetworkType
import androidx.work.OneTimeWorkRequestBuilder
import androidx.work.WorkManager
import androidx.work.WorkerParameters
import androidx.work.workDataOf
import com.hc03.patient.network.Hc03ApiClient
import com.hc03.patient.network.PatientApiException
import org.json.JSONObject
import java.io.IOException
import java.util.concurrent.TimeUnit

class CheckinOutbox(context: Context) {
    private val preferences = context.getSharedPreferences("lumera_checkins", Context.MODE_PRIVATE)

    fun save(enrollmentId: String, id: String, form: JSONObject) {
        check(preferences.edit().putString("$enrollmentId/$id", form.toString()).commit()) {
            "Your check-in could not be saved on this device."
        }
    }

    fun list(enrollmentId: String): Map<String, JSONObject> =
        preferences.all.entries.filter { it.key.startsWith("$enrollmentId/") }.associate {
            it.key.substringAfter('/') to JSONObject(it.value as String)
        }

    fun remove(enrollmentId: String, id: String) {
        preferences.edit().remove("$enrollmentId/$id").apply()
    }

    fun clear() {
        preferences.edit().clear().apply()
    }

    fun send(context: Context, enrollmentId: String, id: String, retry: Boolean = false) {
        val request = OneTimeWorkRequestBuilder<CheckinUploadWorker>()
            .setInputData(workDataOf("enrollment" to enrollmentId, "id" to id))
            .setConstraints(Constraints.Builder().setRequiredNetworkType(NetworkType.CONNECTED).build())
            .setBackoffCriteria(BackoffPolicy.EXPONENTIAL, 15, TimeUnit.SECONDS)
            .addTag(WorkTag)
            .build()
        WorkManager.getInstance(context).enqueueUniqueWork(
            "$WorkTag/$enrollmentId/$id",
            if (retry) ExistingWorkPolicy.REPLACE else ExistingWorkPolicy.KEEP,
            request
        )
    }

    companion object {
        const val WorkTag = "lumera_checkin_upload"
    }
}

class CheckinUploadWorker(context: Context, parameters: WorkerParameters) : CoroutineWorker(context, parameters) {
    override suspend fun doWork(): Result {
        val session = LocalTelemetryStore(applicationContext).use { it.getSession() } ?: return Result.success()
        val id = inputData.getString("id") ?: return Result.failure()
        if (session.enrollmentId != inputData.getString("enrollment")) return Result.success()
        val outbox = CheckinOutbox(applicationContext)
        val form = outbox.list(session.enrollmentId)[id] ?: return Result.success()
        if (!session.consentGranted || !session.shareCheckins || session.status != "active") {
            return Result.failure(workDataOf("notice" to "Check-in sharing is paused. Review Privacy, then retry."))
        }
        return try {
            Hc03ApiClient().submitCheckin(session, form)
            outbox.remove(session.enrollmentId, id)
            Result.success(workDataOf("notice" to "Check-in sent to your care team."))
        } catch (error: PatientApiException) {
            if (error.code >= 500 || error.code == 429) Result.retry()
            else Result.failure(workDataOf("notice" to "The hospital could not accept this check-in. Review your connection and try again."))
        } catch (_: IOException) {
            Result.retry()
        }
    }
}
