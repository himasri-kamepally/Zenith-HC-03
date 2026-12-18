package com.hc03.patient.ui

import androidx.compose.foundation.layout.*
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.outlined.Assignment
import androidx.compose.material.icons.outlined.Call
import androidx.compose.material.icons.outlined.CheckCircle
import androidx.compose.material.icons.outlined.Event
import androidx.compose.material.icons.outlined.LocalHospital
import androidx.compose.material.icons.outlined.Lock
import androidx.compose.material.icons.outlined.Mood
import androidx.compose.material.icons.outlined.MoodBad
import androidx.compose.material.icons.outlined.SentimentDissatisfied
import androidx.compose.material.icons.outlined.SentimentNeutral
import androidx.compose.material.icons.outlined.SentimentSatisfied
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import android.content.Intent
import android.net.Uri
import com.hc03.patient.BuildConfig
import java.time.LocalDate
import java.util.UUID

@Composable
internal fun EnrollmentPage(state: PatientUiState, model: PatientViewModel) = Page {
    var code by rememberSaveable { mutableStateOf("") }
    var accepted by rememberSaveable { mutableStateOf(false) }
    var wearable by rememberSaveable { mutableStateOf(false) }
    var editAddress by rememberSaveable { mutableStateOf(false) }
    var address by rememberSaveable(state.serverUrl) { mutableStateOf(state.serverUrl) }
    Title("Recovery starts here", "Use the invitation from your hospital to link your discharge record.")
    JourneyCard(null, 30, title = "30 days of follow-up")
    Panel {
        LineItem(Icons.Outlined.LocalHospital, "Your hospital invitation", "Find the enrollment code on your discharge paperwork.")
        OutlinedTextField(code, { code = it.take(512) }, Modifier.fillMaxWidth(),
            label = { Text("Enrollment code") }, singleLine = true, enabled = !state.busy)
    }
    Panel {
        LineItem(Icons.Outlined.Lock, "Data sharing", "Lumera shares the check-ins you submit and your care activity with your linked hospital.")
        Preference("I agree to share my recovery information with my hospital", accepted, { accepted = it })
        Preference("Also allow sharing wearable readings", wearable, { wearable = it })
        Detail("A watch is optional. You can review or pause sharing in Settings.")
    }
    Action(if (state.busy) "Connecting…" else "Link my discharge record",
        { model.enroll(code, accepted, wearable) }, enabled = accepted && code.trim().length >= 6 && !state.busy && !editAddress)
    TextButton({ editAddress = !editAddress }, enabled = !state.busy) {
        Text(if (editAddress) "Close server settings" else "Hospital connection settings")
    }
    if (editAddress) {
        OutlinedTextField(address, { address = it }, Modifier.fillMaxWidth(), label = { Text("Server address") }, singleLine = true)
        Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            if (BuildConfig.DEBUG) {
                OutlinedButton(onClick = { address = "http://127.0.0.1:8011" }) {
                    Text("Local USB")
                }
            }
            if (BuildConfig.CLOUD_PRESET_URL.isNotBlank()) {
                OutlinedButton(onClick = { address = BuildConfig.CLOUD_PRESET_URL }) {
                    Text("Hospital HTTPS")
                }
            }
        }
        OutlinedButton(onClick = { model.setServerUrl(address); if (model.ui.value.errorMessage == null) editAddress = false }) {
            Text("Save address")
        }
    }
    Detail(EmergencyHelp)
}

@Composable
internal fun DischargePage(state: PatientUiState, model: PatientViewModel, confirm: () -> Unit) = Page {
    val record = state.discharge()
    Title("Your linked discharge", state.dashboardJson.label("hospital_name") ?: "Hospital recovery enrollment")
    if (state.cached) OfflineNotice(model::refreshDashboard)
    Panel(Mist) {
        val discharge = displayDate(record.label("discharge_date"))
        LineItem(Icons.Outlined.LocalHospital, state.plan().label("patient_name") ?: "Your hospital record",
            state.plan().label("care_team") ?: record.label("department"))
        LineItem(Icons.Outlined.Event, discharge?.let { "Discharged $it" } ?: "Discharge date unavailable",
            "30-day program starting at discharge")
        record.label("encounter_id")?.let { Detail("Discharge reference · $it") }
    }
    Detail("If this record looks unfamiliar, contact the hospital that issued your invitation before sharing information.")
    Action("Continue to Home", confirm, Icons.Outlined.CheckCircle)
}

private val feelings = listOf("Unwell", "Tired", "Okay", "Good", "Great")

@Composable
internal fun CheckinPage(
    state: PatientUiState, model: PatientViewModel, history: () -> Unit, done: () -> Unit
) = Page {
    var feeling by rememberSaveable { mutableIntStateOf(0) }
    var energy by rememberSaveable { mutableStateOf("") }
    var discomfort by rememberSaveable { mutableStateOf("") }
    var sleep by rememberSaveable { mutableStateOf("") }
    var medication by rememberSaveable { mutableStateOf("") }
    var symptoms by rememberSaveable { mutableStateOf("") }
    var notes by rememberSaveable { mutableStateOf("") }
    val notice = state.checkinNotice
    if (notice != null) {
        Title("Your check-in", "You can review your previous check-ins any time.")
        Panel(Mist) { LineItem(Icons.Outlined.CheckCircle, "Check-in saved", notice) }
        Action("Back to recovery", done)
        OutlinedButton(onClick = history, modifier = Modifier.fillMaxWidth()) { Text("View check-in history") }
        return@Page
    }
    Title("How are you feeling today?", "Share how things have been since your last check-in.")
    MoodArt(feeling)
    val moods = listOf(
        Icons.Outlined.SentimentDissatisfied, Icons.Outlined.MoodBad, Icons.Outlined.SentimentNeutral,
        Icons.Outlined.SentimentSatisfied, Icons.Outlined.Mood
    )
    Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(4.dp)) {
        for (score in 5 downTo 1) {
            val label = feelings[score - 1]
            FilterChip(
                selected = score == feeling, onClick = { feeling = score },
                label = {
                    Column(Modifier.padding(vertical = 8.dp).fillMaxWidth(), horizontalAlignment = Alignment.CenterHorizontally) {
                        Icon(moods[score - 1], null, Modifier.size(23.dp))
                        Text(label, style = MaterialTheme.typography.labelMedium)
                    }
                },
                modifier = Modifier.weight(1f),
                colors = FilterChipDefaults.filterChipColors(selectedContainerColor = Lime)
            )
        }
    }
    Panel {
        SelectAnswer("Energy level", listOf("Low", "Moderate", "High"), energy, { energy = it })
        HorizontalDivider()
        SelectAnswer("Pain or discomfort", listOf("None", "Mild", "Moderate", "Severe"), discomfort, { discomfort = it })
        HorizontalDivider()
        SelectAnswer("Medication today", listOf("Taken", "Missed", "Not applicable"), medication, { medication = it })
        HorizontalDivider()
        SelectAnswer("Sleep quality", listOf("Poor", "Fair", "Good"), sleep, { sleep = it })
    }
    OutlinedTextField(symptoms, { symptoms = it.take(300) }, Modifier.fillMaxWidth(),
        label = { Text("Symptoms or concerns (optional)") }, minLines = 2, maxLines = 4)
    OutlinedTextField(notes, { notes = it.take(600) }, Modifier.fillMaxWidth(),
        label = { Text("Notes (optional)") }, minLines = 2, maxLines = 4)
    val session = state.session
    val canShare = session?.status == "active" && session.consentGranted && session.shareCheckins
    if (!canShare) Detail("Check-in sharing is paused. Review your privacy settings.")
    Action("Submit check-in", {
        model.submitCheckin(feeling, energy.lowercase(), discomfort.lowercase(), sleep.lowercase(),
            medication.lowercase().replace(' ', '_'), symptoms, notes)
    }, enabled = canShare && feeling > 0 && listOf(energy, discomfort, sleep, medication).all { it.isNotBlank() } && !state.busy)
    OutlinedButton(onClick = history, modifier = Modifier.fillMaxWidth()) { Text("View check-in history") }
}

@Composable
private fun SelectAnswer(title: String, options: List<String>, selected: String, select: (String) -> Unit) {
    var expanded by remember { mutableStateOf(false) }
    Box {
        LineItem(Icons.AutoMirrored.Outlined.Assignment, title, selected.ifBlank { "Choose an answer" }) { expanded = true }
        DropdownMenu(expanded = expanded, onDismissRequest = { expanded = false }) {
            options.forEach { option -> DropdownMenuItem(text = { Text(option) }, onClick = {
                select(option)
                expanded = false
            }) }
        }
    }
}

@Composable
internal fun CheckinHistoryPage(state: PatientUiState, model: PatientViewModel) = Page {
    Title("Previous check-ins")
    state.checkinNotice?.let { Detail(it) }
    if (state.pendingCheckins.isNotEmpty()) {
        Panel(Mist) {
            Section("Waiting to send")
            state.pendingCheckins.forEach { pending ->
                Detail(listOfNotNull(displayDate(pending.label("recorded_on")),
                    feelings.getOrNull(pending.optInt("feeling_score") - 1)).joinToString(" · "))
            }
            TextButton(model::retryCheckins) { Text("Retry sending") }
        }
    }
    if (state.checkins().isEmpty()) Detail("Your submitted check-ins will appear here.")
    state.checkins().forEach {
        Panel {
            Section(feelings.getOrNull(it.optInt("feeling_score") - 1) ?: "Check-in")
            displayDate(it.label("recorded_on") ?: it.label("submitted_at"))?.let { day -> Detail(day) }
            listOf("energy" to "Energy", "discomfort" to "Pain", "sleep_quality" to "Sleep",
                "medication_status" to "Medication").forEach { (key, label) ->
                it.label(key)?.let { value -> Detail("$label · ${value.pretty()}") }
            }
            val symptoms = it.optJSONArray("symptoms").labels()
            if (symptoms.isNotEmpty()) Detail(symptoms.joinToString())
            it.label("notes")?.let { note -> Detail(note) }
        }
    }
}

@Composable
internal fun ContactPage(state: PatientUiState, model: PatientViewModel) = Page {
    val context = LocalContext.current
    var isConcern by rememberSaveable { mutableStateOf(false) }
    var message by rememberSaveable { mutableStateOf("") }
    var requestId by rememberSaveable { mutableStateOf(UUID.randomUUID().toString()) }
    Title("Reach your care team", state.dashboardJson.label("hospital_name"))
    state.plan().label("care_team")?.let { Detail(it) }
    val phone = state.plan().label("hospital_phone")
    if (phone != null) {
        Action("Call hospital", {
            val call = Intent(Intent.ACTION_DIAL, Uri.fromParts("tel", phone, null))
            runCatching { context.startActivity(call) }
        }, Icons.Outlined.Call)
        Detail(phone)
    } else Detail("Use the number on your discharge paperwork to call the hospital.")
    Detail(EmergencyHelp)
    val notice = state.contactNotice
    if (notice != null) {
        Panel(Mist) { LineItem(Icons.Outlined.CheckCircle, "Request received", notice) }
    } else {
        Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            FilterChip(!isConcern, { isConcern = false; requestId = UUID.randomUUID().toString() }, { Text("Request callback") })
            FilterChip(isConcern, { isConcern = true; requestId = UUID.randomUUID().toString() }, { Text("Report concern") })
        }
        OutlinedTextField(message, { message = it.take(600); requestId = UUID.randomUUID().toString() },
            Modifier.fillMaxWidth(), label = { Text(if (isConcern) "Tell us your concern" else "Reason for callback (optional)") },
            minLines = 3, enabled = !state.busy)
        Action(if (isConcern) "Send concern" else "Request callback", {
            model.sendContact(if (isConcern) "concern" else "callback", message, requestId)
        }, enabled = !state.busy && (!isConcern || message.isNotBlank()))
    }
}

@Composable
internal fun Preference(label: String, checked: Boolean, update: (Boolean) -> Unit, enabled: Boolean = true) {
    Row(Modifier.fillMaxWidth().heightIn(min = 52.dp), verticalAlignment = Alignment.CenterVertically,
        horizontalArrangement = Arrangement.spacedBy(12.dp)) {
        Text(label, Modifier.weight(1f), fontWeight = FontWeight.Medium)
        Switch(checked, update, enabled = enabled,
            modifier = Modifier.semantics { contentDescription = label })
    }
}
