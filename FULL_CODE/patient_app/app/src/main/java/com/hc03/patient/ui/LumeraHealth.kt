package com.hc03.patient.ui

import android.Manifest
import android.os.Build
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.Canvas
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.outlined.DirectionsWalk
import androidx.compose.material.icons.outlined.*
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.geometry.Size
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.Path
import androidx.compose.ui.graphics.StrokeCap
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.unit.dp
import androidx.health.connect.client.PermissionController
import com.hc03.patient.wearable.AdapterType
import com.hc03.patient.wearable.Provenance
import com.hc03.patient.wearable.WearableCapability
import java.time.Duration
import java.time.Instant
import java.time.LocalDate
import java.time.ZoneId
import java.text.NumberFormat
import org.json.JSONObject

private data class RecordedReading(val value: Double, val whenRecorded: Instant, val source: String, val origin: String)

private fun PatientUiState.readings(types: Set<String>): List<RecordedReading> =
    dashboardJson.items("measurement_history").mapNotNull { row ->
        if (row.label("type") !in types) return@mapNotNull null
        val time = timeOrNull(row.label("measured_at")) ?: return@mapNotNull null
        val value = row.optDouble("value").takeIf { it.isFinite() } ?: return@mapNotNull null
        RecordedReading(value, time, row.optString("source_adapter"), row.optJSONObject("metadata").label("dataOrigin").orEmpty())
    }.sortedBy { it.whenRecorded }

private fun PatientUiState.steps(): List<RecordedReading> {
    val zone = ZoneId.systemDefault()
    return readings(setOf("steps")).groupBy { it.whenRecorded.atZone(zone).toLocalDate() }.toSortedMap().values.map { day ->
        val newest = day.last()
        if (newest.source == AdapterType.HEALTH_CONNECT.wireValue) {
            // Use only one origin so overlapping imports from several apps are not added twice.
            newest.copy(value = day.filter { it.source == newest.source && it.origin == newest.origin }.sumOf { it.value })
        } else newest
    }
}

@Composable
internal fun HealthPage(state: PatientUiState, model: PatientViewModel, connect: () -> Unit, reports: () -> Unit) = Page {
    val device = state.activeDevice?.takeIf { it.provenance == Provenance.HARDWARE_TEST }
    val lastSync = state.dashboardJson?.optJSONObject("last_device_sync")?.takeIf {
        it.label("provenance") == "hardware_test" && it.label("status") == "completed"
    }?.label("completed_at")
    val session = state.session
    if (state.cached) OfflineNotice(model::refreshDashboard)
    Panel(DeepTeal) {
        Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(12.dp)) {
            Box(Modifier.size(64.dp).background(Color(0xFF245356), RoundedCornerShape(19.dp)), contentAlignment = Alignment.Center) {
                Icon(Icons.Outlined.Watch, null, Modifier.size(40.dp), tint = Lime)
            }
            Column(Modifier.weight(1f), verticalArrangement = Arrangement.spacedBy(5.dp)) {
                Text(device?.deviceName ?: "Add a wearable", color = Color.White, style = MaterialTheme.typography.titleMedium)
                Detail(when {
                    state.isSyncing -> "Synchronizing…"
                    device == null -> "Optional for your recovery program"
                    else -> "Paired for manual sync"
                }, Color.White)
                device?.let {
                    Detail("Battery · ${it.batteryPct?.let { value -> "$value%" } ?: "Unavailable"}", Color.White)
                    Detail(displayTime(lastSync)?.let { stamp -> "Last upload · $stamp" } ?: "No confirmed upload", Color.White)
                }
            }
        }
        Action(
            if (device == null) "Connect a device" else if (state.isSyncing) "Syncing…" else "Sync now",
            if (device == null) connect else { { model.syncRegisteredDevice() } },
            if (device == null) Icons.Outlined.Bluetooth else Icons.Outlined.Sync, enabled = !state.isSyncing, lime = true
        )
    }
    if (state.isSyncing) LinearProgressIndicator(Modifier.fillMaxWidth())
    if (device != null && state.statusMessage != "Ready") Detail(state.statusMessage)
    if (device != null && state.pendingBufferCount > 0) {
        Panel(Mist) {
            Detail("${state.pendingBufferCount} readings waiting to upload")
            TextButton(model::flushPendingBuffer, enabled = !state.isSyncing) { Text("Retry upload") }
        }
    }
    if (session?.consentGranted == false) Detail("Sharing is paused. Review Privacy in Settings.")
    Metric("Heart rate", "bpm", state.readings(setOf("heart_rate", "resting_heart_rate")), Icons.Outlined.FavoriteBorder)
    HorizontalDivider()
    Metric("Blood oxygen", "%", state.readings(setOf("spo2")), Icons.Outlined.Air, decimals = true)
    HorizontalDivider()
    Metric("Recorded daily steps", "steps", state.steps(), Icons.AutoMirrored.Outlined.DirectionsWalk, bars = true)
    if (device != null) OutlinedButton(connect, Modifier.fillMaxWidth()) { Text("Manage devices and permissions") }
    OutlinedButton(reports, Modifier.fillMaxWidth()) { Text("View recovery reports") }
}

@Composable
private fun Metric(
    title: String, unit: String, history: List<RecordedReading>,
    icon: androidx.compose.ui.graphics.vector.ImageVector, bars: Boolean = false, decimals: Boolean = false
) {
    val recent = history.lastOrNull()
    Column(verticalArrangement = Arrangement.spacedBy(5.dp)) {
        Row(horizontalArrangement = Arrangement.spacedBy(9.dp), verticalAlignment = Alignment.CenterVertically) {
            Icon(icon, null, tint = DeepTeal)
            Section(title)
        }
        if (recent == null) {
            Detail("No readings available")
        } else {
            Text("${formatValue(recent.value, decimals)} $unit", style = MaterialTheme.typography.headlineMedium)
            val stale = Duration.between(recent.whenRecorded, Instant.now()).toHours() >= 24
            Detail("${if (stale) "Last available" else "Recorded"} · ${displayTime(recent.whenRecorded.toString())}")
            val trend = history.takeLast(if (bars) 7 else 16)
            if (trend.size > 1) {
                Canvas(Modifier.fillMaxWidth().height(63.dp).padding(horizontal = 4.dp, vertical = 6.dp)) {
                    val low = if (bars) 0.0 else trend.minOf { it.value } - 1.0
                    val range = (trend.maxOf { it.value } - low).coerceAtLeast(1.0)
                    if (bars) {
                        val slot = size.width / trend.size
                        trend.forEachIndexed { index, reading ->
                            val height = (reading.value / range).toFloat() * size.height
                            drawRect(Sage, Offset(index * slot + slot * .1f, size.height - height), Size(slot * .68f, height))
                        }
                    } else {
                        val line = Path()
                        trend.forEachIndexed { index, reading ->
                            val x = index.toFloat() / (trend.size - 1) * size.width
                            val y = size.height - ((reading.value - low) / range).toFloat() * size.height
                            if (index == 0) line.moveTo(x, y) else line.lineTo(x, y)
                        }
                        drawPath(line, Sage, style = Stroke(width = 2.dp.toPx(), cap = StrokeCap.Round))
                    }
                }
                var expanded by rememberSaveable(title) { mutableStateOf(false) }
                TextButton({ expanded = !expanded }) { Text(if (expanded) "Hide readings" else "View recent readings") }
                if (expanded) trend.asReversed().forEach { reading ->
                    Detail("${formatValue(reading.value, decimals)} $unit · ${displayTime(reading.whenRecorded.toString())}")
                }
            }
        }
    }
}

private fun formatValue(value: Double, decimals: Boolean) =
    NumberFormat.getNumberInstance().apply { maximumFractionDigits = if (decimals) 1 else 0 }.format(value)

@Composable
internal fun DevicePage(state: PatientUiState, model: PatientViewModel) = Page {
    val ble = rememberLauncherForActivityResult(ActivityResultContracts.RequestMultiplePermissions()) {
        model.refreshLocalState()
        model.scanDevices()
    }
    val healthConnect = rememberLauncherForActivityResult(PermissionController.createRequestPermissionResultContract()) {
        model.refreshLocalState()
        if (it.isNotEmpty()) model.scanDevices()
    }
    Title("Connect a device", "Wearables are optional. Readings are collected when you sync.")
    Panel {
        Section("Connection source")
        listOf(
            AdapterType.MOYOUNG_BLE to "Fire-Boltt / MoYoung watch",
            AdapterType.STANDARD_BLE_SIG to "Standard Bluetooth health device",
            AdapterType.HEALTH_CONNECT to "Android Health Connect"
        ).forEach { (adapter, label) ->
            Row(verticalAlignment = Alignment.CenterVertically) {
                RadioButton(state.selectedAdapter == adapter, { model.selectAdapter(adapter) }, enabled = !state.isScanning && !state.isSyncing)
                Text(label)
            }
        }
        if (state.selectedAdapter == AdapterType.HEALTH_CONNECT) {
            Detail(state.healthConnectStatusText)
            if (state.healthConnectAvailable) OutlinedButton(
                { healthConnect.launch(model.healthConnectAdapter.requiredPermissions) }
            ) { Text("Manage Health Connect permissions") }
        } else {
            OutlinedButton(onClick = {
                val permissions = if (Build.VERSION.SDK_INT >= 31) {
                    arrayOf(Manifest.permission.BLUETOOTH_SCAN, Manifest.permission.BLUETOOTH_CONNECT)
                } else arrayOf(Manifest.permission.ACCESS_FINE_LOCATION)
                ble.launch(permissions)
            }) { Text("Grant Bluetooth permission") }
        }
        Action(if (state.isScanning) "Looking for devices…" else "Find devices",
            model::scanDevices, enabled = !state.isScanning && !state.isSyncing)
        Detail(state.statusMessage)
    }
    if (state.isScanning || state.isSyncing) LinearProgressIndicator(Modifier.fillMaxWidth())
    state.discoveredDevices.forEach { device ->
        Panel(Mist) {
            LineItem(Icons.Outlined.Watch, device.name, device.identifier)
            Action("Connect and sync", { model.connectAndSyncDevice(device) }, enabled = !state.isSyncing)
        }
    }
    state.activeDevice?.takeIf { it.provenance == Provenance.HARDWARE_TEST }?.let { device ->
        var confirmDisconnect by rememberSaveable { mutableStateOf(false) }
        Panel {
            Section(device.deviceName)
            Detail(device.deviceIdentifier)
            device.firmwareVersion?.let { Detail("Firmware · $it") }
            device.capabilities.mapNotNull { value -> WearableCapability.entries.find { it.wireValue == value }?.label }
                .forEach { Detail(it) }
            if ("spo2_on_demand" in device.capabilities) OutlinedButton(
                { model.syncRegisteredDevice(triggerSpo2 = true) }, enabled = !state.isSyncing
            ) { Text("Measure blood oxygen") }
            OutlinedButton({ confirmDisconnect = true }, enabled = !state.isSyncing) { Text("Disconnect device") }
        }
        if (confirmDisconnect) AlertDialog(
            onDismissRequest = { confirmDisconnect = false }, title = { Text("Disconnect device?") },
            text = { Text("To share new readings from this device, connect it again.") },
            confirmButton = { TextButton({ confirmDisconnect = false; model.revokeActiveDevice() }) { Text("Disconnect") } },
            dismissButton = { TextButton({ confirmDisconnect = false }) { Text("Cancel") } }
        )
    }
}

@Composable
internal fun ReportsPage(state: PatientUiState) = Page {
    var weekly by rememberSaveable { mutableStateOf(false) }
    Title("Recovery reports", "Review the information you’ve shared and the care your hospital has scheduled.")
    Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
        FilterChip(!weekly, { weekly = false }, { Text("Daily") })
        FilterChip(weekly, { weekly = true }, { Text("Weekly") })
    }
    val today = LocalDate.now()
    val start = today.minusDays(if (weekly) 6 else 0)
    val zone = ZoneId.systemDefault()
    val checkins = state.checkins().filter {
        dateOrNull(it.label("recorded_on") ?: it.label("submitted_at"))?.let { day -> day in start..today } == true
    }
    val responses = state.responses().filter { dateOrNull(it.label("response_date"))?.let { day -> day in start..today } == true }
    val steps = state.steps().filter { it.whenRecorded.atZone(zone).toLocalDate() in start..today }
    val hr = state.readings(setOf("heart_rate", "resting_heart_rate")).filter { it.whenRecorded.atZone(zone).toLocalDate() in start..today }
    val spo2 = state.readings(setOf("spo2")).filter { it.whenRecorded.atZone(zone).toLocalDate() in start..today }
    Detail(listOfNotNull(displayDate(start.toString()), if (weekly) displayDate(today.toString()) else null).joinToString(" – "))
    if (state.cached) Detail("Showing the last available information from your hospital.")
    Panel {
        Section("Your check-ins")
        if (checkins.isEmpty()) Detail("No submitted check-ins for this period.")
        checkins.forEach { row ->
            val score = row.optInt("feeling_score", 0)
            Detail("${displayDate(row.label("recorded_on") ?: row.label("submitted_at")).orEmpty()} · ${listOf("Unwell", "Tired", "Okay", "Good", "Great").getOrNull(score - 1) ?: "Checked in"}")
            val symptoms = row.optJSONArray("symptoms").labels()
            if (symptoms.isNotEmpty()) Detail(symptoms.joinToString())
        }
    }
    Panel(Mist) {
        Section("Medication and care tasks")
        val taken = responses.count { it.label("response") == "taken" }
        val missed = responses.count { it.label("response") == "missed" }
        if (taken + missed > 0) Detail("Medication entries · $taken taken · $missed missed")
        else Detail("No medication entries recorded for this period.")
        Detail("Tasks marked complete · ${responses.count { it.label("response") == "done" }}")
    }
    Panel {
        Section("Recorded wearable readings")
        if (steps.isEmpty() && hr.isEmpty() && spo2.isEmpty()) Detail("No recorded wearable readings for this period.")
        if (steps.isNotEmpty()) Detail("Steps on ${steps.size} recorded day(s) · ${formatValue(steps.map { it.value }.average(), false)} average")
        if (hr.isNotEmpty()) Detail("Heart rate · ${formatValue(hr.map { it.value }.average(), false)} bpm average")
        if (spo2.isNotEmpty()) Detail("Blood oxygen · ${formatValue(spo2.map { it.value }.average(), true)}% average")
        displayTime(listOfNotNull(steps.lastOrNull(), hr.lastOrNull(), spo2.lastOrNull()).maxOfOrNull {
            it.whenRecorded
        }?.toString())?.let { Detail("Latest reading · $it") }
    }
    Panel(Mist) {
        Section("Next appointment")
        val appointment = state.nextAppointment()
        Detail(appointment?.let { listOfNotNull(it.label("title"), it.schedule()).joinToString(" · ") } ?: appointmentFallback(state))
    }
    Panel {
        Section("Hospital updates")
        val messages = state.items("message").takeLast(5)
        if (messages.isEmpty()) Detail("No hospital updates available.")
        messages.asReversed().forEach { message -> Detail(message.optString("title")) }
    }
}
