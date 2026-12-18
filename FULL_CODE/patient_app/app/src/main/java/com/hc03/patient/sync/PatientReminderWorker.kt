package com.hc03.patient.sync

import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.content.Context
import android.content.Intent
import androidx.core.app.NotificationCompat
import androidx.core.app.NotificationManagerCompat
import androidx.work.CoroutineWorker
import androidx.work.ExistingPeriodicWorkPolicy
import androidx.work.PeriodicWorkRequestBuilder
import androidx.work.WorkManager
import androidx.work.WorkerParameters
import com.hc03.patient.MainActivity
import com.hc03.patient.data.CheckinOutbox
import com.hc03.patient.data.LocalTelemetryStore
import com.hc03.patient.network.Hc03ApiClient
import com.hc03.patient.ui.items
import com.hc03.patient.ui.label
import com.hc03.patient.ui.timeOrNull
import kotlinx.coroutines.CancellationException
import java.time.LocalDate
import java.time.ZonedDateTime
import java.util.concurrent.TimeUnit

enum class Reminder(val label: String) {
    Checkin("Daily check-in"), Medication("Medication reminders"), Appointment("Appointment reminders"),
    Plan("Care plan updates"), Sync("Wearable uploads"), Report("Recovery reports")
}

class PatientReminderWorker(context: Context, params: WorkerParameters) : CoroutineWorker(context, params) {
    override suspend fun doWork(): Result {
        val context = applicationContext
        val notifications = NotificationManagerCompat.from(context)
        if (!notifications.areNotificationsEnabled() || Reminder.entries.none { enabled(context, it) }) return Result.success()
        val now = ZonedDateTime.now()
        val today = now.toLocalDate().toString()
        val prefs = context.getSharedPreferences(Preferences, Context.MODE_PRIVATE)
        val enrollment = LocalTelemetryStore(context).use { store ->
            val session = store.getSession() ?: return Result.success()
            val dash = try {
                Hc03ApiClient().fetchPatientDashboard(session)
            } catch (cancelled: CancellationException) {
                throw cancelled
            } catch (_: Exception) {
                null
            }
            if (store.getSession()?.patientToken != session.patientToken) return Result.success()
            if (dash != null) store.cacheDashboard(dash)
            session to (dash ?: store.getCachedDashboard())
        }
        val (session, dashboard) = enrollment
        val items = dashboard?.optJSONObject("care_plan").items("items")
        val history = dashboard.items("patient_checkins")
        val responses = dashboard.items("care_responses")
        val channel = "lumera_recovery"
        context.getSystemService(NotificationManager::class.java).createNotificationChannel(
            NotificationChannel(channel, "Recovery reminders", NotificationManager.IMPORTANCE_DEFAULT)
        )
        val launch = PendingIntent.getActivity(context, 0, Intent(context, MainActivity::class.java),
            PendingIntent.FLAG_IMMUTABLE or PendingIntent.FLAG_UPDATE_CURRENT)

        fun notifyOnce(reminder: Reminder, marker: String, body: String) {
            if (!enabled(context, reminder)) return
            val key = "${session.enrollmentId}/${reminder.name}"
            if (prefs.getString(key, null) == marker) return
            val notification = NotificationCompat.Builder(context, channel)
                .setSmallIcon(android.R.drawable.ic_dialog_info)
                .setContentTitle("Lumera")
                .setContentText(body)
                .setVisibility(NotificationCompat.VISIBILITY_PRIVATE)
                .setContentIntent(launch)
                .setAutoCancel(true)
                .build()
            try {
                notifications.notify(reminder.ordinal + 100, notification)
                prefs.edit().putString(key, marker).apply()
            } catch (_: SecurityException) {
                // Android notification permission may have changed while work was running.
            }
        }

        val status = dashboard?.optJSONObject("enrollment").label("status") ?: session.status
        val discharge = dashboard?.optJSONObject("discharge_record").label("discharge_date")?.let {
            runCatching { LocalDate.parse(it.take(10)) }.getOrNull()
        }
        val inProgram = discharge?.let { now.toLocalDate() in it..it.plusDays(29) } ?: false
        if (status == "active" && inProgram && now.hour >= 9) {
            val submitted = history.any { (it.label("recorded_on") ?: it.label("submitted_at"))?.take(10) == today }
            val waiting = CheckinOutbox(context).list(session.enrollmentId).values.any { it.label("recorded_on") == today }
            if (session.shareCheckins && !submitted && !waiting) {
                notifyOnce(Reminder.Checkin, today, "Your daily check-in is available.")
            }
        }
        val scheduledMedication = items.filter { it.label("kind") == "medication" }.filter { item ->
            val at = timeOrNull(item.label("scheduled_at"))?.atZone(now.zone)
            val due = if (item.optBoolean("daily")) {
                inProgram && at != null && !at.toLocalTime().isAfter(now.toLocalTime())
            } else at != null && at.toLocalDate() == now.toLocalDate() && !now.isBefore(at)
            due && responses.none { it.label("item_id") == item.label("id") && it.label("response_date") == today }
        }
        if (status == "active" && scheduledMedication.isNotEmpty()) {
            val marker = "$today/${scheduledMedication.joinToString { it.optString("id") }}"
            notifyOnce(Reminder.Medication, marker, "Open Lumera to view your hospital medication schedule.")
        }
        items.firstOrNull {
            it.label("kind") == "appointment" && timeOrNull(it.label("scheduled_at"))?.let { instant ->
                instant.isAfter(now.toInstant()) && instant.isBefore(now.plusDays(1).toInstant())
            } == true
        }?.let { notifyOnce(Reminder.Appointment, "${it.label("id")}/${it.label("scheduled_at")}", "You have a hospital appointment within the next day.") }
        dashboard?.optJSONObject("care_plan").label("published_at")?.let {
            notifyOnce(Reminder.Plan, it, "Your hospital has published a care plan update.")
        }
        dashboard?.optJSONObject("last_device_sync")?.takeIf {
            it.label("provenance") == "hardware_test" && it.label("status") == "completed"
        }?.label("completed_at")?.let { notifyOnce(Reminder.Sync, it, "Lumera received a wearable upload.") }
        if (history.isNotEmpty() && now.hour >= 18 && inProgram) {
            notifyOnce(Reminder.Report, today, "Your recovery report is available in Lumera.")
        }
        return Result.success()
    }

    companion object {
        private const val Preferences = "lumera_notifications"
        private const val Work = "lumera_patient_reminders"
        fun enabled(context: Context, reminder: Reminder) =
            context.getSharedPreferences(Preferences, Context.MODE_PRIVATE).getBoolean(reminder.name, false)

        fun setEnabled(context: Context, reminder: Reminder, value: Boolean) {
            context.getSharedPreferences(Preferences, Context.MODE_PRIVATE).edit().putBoolean(reminder.name, value).apply()
            if (Reminder.entries.any { enabled(context, it) }) schedule(context) else cancel(context)
        }

        fun schedule(context: Context) {
            if (Reminder.entries.none { enabled(context, it) }) return
            WorkManager.getInstance(context).enqueueUniquePeriodicWork(
                Work, ExistingPeriodicWorkPolicy.KEEP,
                PeriodicWorkRequestBuilder<PatientReminderWorker>(30, TimeUnit.MINUTES).build()
            )
        }

        fun cancel(context: Context) {
            WorkManager.getInstance(context).cancelUniqueWork(Work)
            NotificationManagerCompat.from(context).cancelAll()
        }
    }
}
