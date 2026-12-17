package com.hc03.patient.ui

import android.Manifest
import android.content.Intent
import android.os.Build
import android.provider.Settings
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.layout.*
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.outlined.HelpOutline
import androidx.compose.material.icons.automirrored.outlined.Assignment
import androidx.compose.material.icons.outlined.Visibility
import androidx.compose.material.icons.outlined.Watch
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.unit.dp
import com.hc03.patient.sync.PatientReminderWorker
import com.hc03.patient.sync.Reminder
import androidx.core.app.NotificationManagerCompat

@Composable
internal fun SettingsPage(state: PatientUiState, model: PatientViewModel, record: () -> Unit, devices: () -> Unit) = Page {
    val context = LocalContext.current
    val session = state.session ?: return@Page
    Title("Settings", state.dashboardJson.label("hospital_name"))
    Panel {
        LineItem(Icons.AutoMirrored.Outlined.Assignment, "Hospital profile and discharge record", onClick = record)
        HorizontalDivider()
        LineItem(Icons.Outlined.Watch, "Devices and permissions", onClick = devices)
        HorizontalDivider()
        LineItem(Icons.Outlined.Visibility, "Android accessibility settings", "Text size, display size and screen reader") {
            runCatching { context.startActivity(Intent(Settings.ACTION_ACCESSIBILITY_SETTINGS)) }
        }
    }
    Section("Privacy and sharing")
    var consent by rememberSaveable(session.consentGranted) { mutableStateOf(session.consentGranted) }
    var checkins by rememberSaveable(session.shareCheckins) { mutableStateOf(session.shareCheckins) }
    var hr by rememberSaveable(session.shareHr) { mutableStateOf(session.shareHr) }
    var spo2 by rememberSaveable(session.shareSpo2) { mutableStateOf(session.shareSpo2) }
    var steps by rememberSaveable(session.shareSteps) { mutableStateOf(session.shareSteps) }
    var sleep by rememberSaveable(session.shareSleep) { mutableStateOf(session.shareSleep) }
    var active by rememberSaveable(session.status) { mutableStateOf(session.status == "active") }
    Panel {
        Detail("Choose what Lumera can send to your linked hospital. You can still see your care plan when sharing is paused.")
        Preference("Allow sharing with my care team", consent, { consent = it; if (!it) active = false })
        Preference("Daily check-ins", checkins, { checkins = it }, consent)
        Preference("Heart rate", hr, { hr = it }, consent)
        Preference("Blood oxygen", spo2, { spo2 = it }, consent)
        Preference("Steps", steps, { steps = it }, consent)
        Preference("Available sleep duration", sleep, { sleep = it }, consent)
        Preference("Keep monitoring active", active, { active = it }, consent)
        Action("Save privacy settings", {
            model.updateSharingAndMonitoring(consent, hr, spo2, steps, sleep, checkins, if (active) "active" else "paused")
        }, enabled = !state.isSyncing && !state.busy)
        if (state.statusMessage.startsWith("Privacy settings")) Detail(state.statusMessage)
    }
    Section("Notifications")
    val permission = rememberLauncherForActivityResult(ActivityResultContracts.RequestPermission()) {}
    var reminderSettings by remember {
        mutableStateOf(Reminder.entries.associateWith { PatientReminderWorker.enabled(context, it) })
    }
    Panel {
        if (!NotificationManagerCompat.from(context).areNotificationsEnabled()) {
            TextButton(onClick = {
                if (Build.VERSION.SDK_INT >= 33) permission.launch(Manifest.permission.POST_NOTIFICATIONS)
                else runCatching { context.startActivity(Intent(Settings.ACTION_APP_NOTIFICATION_SETTINGS)
                    .putExtra(Settings.EXTRA_APP_PACKAGE, context.packageName)) }
            }) { Text("Allow Android notifications") }
        }
        Reminder.entries.forEach { reminder ->
            Preference(reminder.label, reminderSettings[reminder] == true, { value ->
                PatientReminderWorker.setEnabled(context, reminder, value)
                reminderSettings = reminderSettings + (reminder to value)
            })
        }
        Detail("Android controls delivery time. Follow the schedules provided by your hospital.")
    }
    Section("Help and support")
    Panel {
        LineItem(Icons.AutoMirrored.Outlined.HelpOutline, "Hospital support")
        Detail("For questions about your discharge record, invitation or care plan, use Contact care team in Messages.")
        Detail(EmergencyHelp)
        Detail("Server · ${state.serverUrl}")
    }
    var signOut by rememberSaveable { mutableStateOf(false) }
    OutlinedButton({ signOut = true }, modifier = Modifier.fillMaxWidth(), enabled = !state.busy && !state.isSyncing) {
        Text("Sign out")
    }
    if (signOut) AlertDialog(
        onDismissRequest = { signOut = false },
        title = { Text("Sign out of Lumera?") },
        text = { Text("Saved information and unsent check-ins will be cleared from this phone. Ask your hospital for a new invitation to sign in again.") },
        confirmButton = { TextButton({ signOut = false; model.signOutLocal() }) { Text("Sign out") } },
        dismissButton = { TextButton({ signOut = false }) { Text("Cancel") } }
    )
}
