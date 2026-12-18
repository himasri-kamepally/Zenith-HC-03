package com.hc03.patient

import android.Manifest
import android.os.Build
import android.os.Bundle
import androidx.activity.ComponentActivity
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.compose.setContent
import androidx.activity.result.contract.ActivityResultContracts
import androidx.activity.viewModels
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.*
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.health.connect.client.PermissionController
import com.hc03.patient.ui.*
import com.hc03.patient.wearable.AdapterType
import com.hc03.patient.wearable.Provenance

class MainActivity : ComponentActivity() {
    private val vm: PatientViewModel by viewModels()

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        setContent {
            Hc03PatientTheme {
                PatientRootScreen(vm)
            }
        }
    }
}

@Composable
fun PatientRootScreen(vm: PatientViewModel) {
    val state by vm.ui.collectAsState()
    var tab by remember { mutableIntStateOf(0) }

    val blePerms = remember {
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.S) {
            arrayOf(Manifest.permission.BLUETOOTH_SCAN, Manifest.permission.BLUETOOTH_CONNECT)
        } else {
            arrayOf(Manifest.permission.ACCESS_FINE_LOCATION)
        }
    }
    val blePermLauncher = rememberLauncherForActivityResult(
        ActivityResultContracts.RequestMultiplePermissions()
    ) { vm.refreshLocalState() }

    val hcPermLauncher = rememberLauncherForActivityResult(
        PermissionController.createRequestPermissionResultContract()
    ) { vm.refreshLocalState() }

    Scaffold(
        containerColor = PaperBg,
        bottomBar = {
            NavigationBar(containerColor = PaperCard) {
                NavigationBarItem(
                    selected = tab == 0,
                    onClick = { tab = 0 },
                    icon = { Icon(Icons.Default.Home, contentDescription = "Home") },
                    label = { Text("Home") }
                )
                NavigationBarItem(
                    selected = tab == 1,
                    onClick = { tab = 1 },
                    icon = { Icon(Icons.Default.Watch, contentDescription = "Watch") },
                    label = { Text("Watch") }
                )
                NavigationBarItem(
                    selected = tab == 2,
                    onClick = { tab = 2 },
                    icon = { Icon(Icons.Default.Favorite, contentDescription = "Check-in") },
                    label = { Text("Check-in") }
                )
                NavigationBarItem(
                    selected = tab == 3,
                    onClick = { tab = 3 },
                    icon = { Icon(Icons.Default.Description, contentDescription = "Reports") },
                    label = { Text("Reports") }
                )
                NavigationBarItem(
                    selected = tab == 4,
                    onClick = { tab = 4 },
                    icon = { Icon(Icons.Default.Lock, contentDescription = "Privacy") },
                    label = { Text("Privacy") }
                )
            }
        }
    ) { padding ->
        Column(
            modifier = Modifier
                .fillMaxSize()
                .padding(padding)
                .padding(horizontal = 16.dp, vertical = 12.dp)
        ) {
            // Clear non-emergency disclaimer banner
            Card(
                colors = CardDefaults.cardColors(containerColor = WarnAmberBg),
                shape = RoundedCornerShape(12.dp),
                modifier = Modifier.fillMaxWidth()
            ) {
                Text(
                    text = "Follow-up support only — NOT an emergency service. Call emergency care for chest pain or severe breathlessness.",
                    color = WarnAmber,
                    fontSize = 12.sp,
                    lineHeight = 16.sp,
                    modifier = Modifier.padding(10.dp)
                )
            }

            if (state.errorMessage != null) {
                Spacer(Modifier.height(8.dp))
                Card(
                    colors = CardDefaults.cardColors(containerColor = DangerRedBg),
                    modifier = Modifier.fillMaxWidth()
                ) {
                    Text(
                        text = state.errorMessage ?: "",
                        color = DangerRed,
                        fontSize = 13.sp,
                        modifier = Modifier.padding(10.dp)
                    )
                }
            }

            Spacer(Modifier.height(10.dp))

            when (tab) {
                0 -> HomeRecoveryTab(state, vm, onGoWatch = { tab = 1 }, onGoCheckin = { tab = 2 }, onGoPrivacy = { tab = 4 })
                1 -> WatchSyncTab(
                    state = state,
                    vm = vm,
                    onRequestBlePermissions = { blePermLauncher.launch(blePerms) },
                    onRequestHcPermissions = {
                        hcPermLauncher.launch(vm.healthConnectAdapter.requiredPermissions)
                    }
                )
                2 -> CheckinTab(state, vm)
                3 -> ReportsTab(state, vm)
                4 -> PrivacyAndEnrollmentTab(state, vm)
            }
        }
    }
}

@Composable
fun HomeRecoveryTab(
    state: PatientUiState,
    vm: PatientViewModel,
    onGoWatch: () -> Unit,
    onGoCheckin: () -> Unit,
    onGoPrivacy: () -> Unit
) {
    LazyColumn(verticalArrangement = Arrangement.spacedBy(12.dp)) {
        item {
            Text(
                text = "Your Recovery Home",
                fontSize = 24.sp,
                fontWeight = FontWeight.Bold,
                color = InkPrimary
            )
            Text(
                text = state.statusMessage,
                fontSize = 13.sp,
                color = InkSecondary
            )
        }

        if (state.session == null) {
            item {
                Card(colors = CardDefaults.cardColors(containerColor = PaperCard), shape = RoundedCornerShape(14.dp)) {
                    Column(Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(10.dp)) {
                        Text("Step 1: Connect to Your Care Team", fontWeight = FontWeight.Bold, fontSize = 18.sp)
                        Text(
                            "Enter the 8-character enrollment code provided by your hospital coordinator at discharge.",
                            color = InkSecondary,
                            fontSize = 14.sp
                        )
                        Button(
                            onClick = onGoPrivacy,
                            modifier = Modifier.fillMaxWidth().height(52.dp),
                            shape = RoundedCornerShape(12.dp)
                        ) {
                            Text("Enter Enrollment Code", fontSize = 16.sp)
                        }
                    }
                }
            }
        } else {
            item {
                val dev = state.activeDevice
                val isSynth = dev?.provenance == Provenance.SYNTHETIC
                Card(colors = CardDefaults.cardColors(containerColor = PaperCard), shape = RoundedCornerShape(14.dp)) {
                    Column(Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                        Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.SpaceBetween, modifier = Modifier.fillMaxWidth()) {
                            Text(
                                text = dev?.deviceName ?: "No watch connected yet",
                                fontWeight = FontWeight.Bold,
                                fontSize = 17.sp
                            )
                            if (dev != null) {
                                Text(
                                    text = if (isSynth) "SYNTHETIC DEMO" else "HARDWARE MODE",
                                    color = if (isSynth) WarnAmber else OkGreen,
                                    fontSize = 11.sp,
                                    fontWeight = FontWeight.Bold,
                                    modifier = Modifier
                                        .background(if (isSynth) WarnAmberBg else OkGreenBg, RoundedCornerShape(6.dp))
                                        .padding(horizontal = 8.dp, vertical = 4.dp)
                                )
                            }
                        }
                        Text("Battery: ${dev?.batteryPct?.let { "$it%" } ?: "Unknown"}  ·  Status: ${state.connectionState.wireValue}", color = InkSecondary, fontSize = 14.sp)
                        Text("Last sync: ${state.lastSyncSummary}", color = InkSecondary, fontSize = 13.sp)
                        if (state.pendingBufferCount > 0) {
                            Text("${state.pendingBufferCount} reading(s) waiting offline for upload", color = WarnAmber, fontSize = 13.sp)
                        }
                        Spacer(Modifier.height(4.dp))
                        Row(horizontalArrangement = Arrangement.spacedBy(8.dp), modifier = Modifier.fillMaxWidth()) {
                            Button(
                                onClick = onGoWatch,
                                modifier = Modifier.weight(1f).height(50.dp),
                                shape = RoundedCornerShape(12.dp)
                            ) {
                                Text(if (dev == null) "Connect Watch" else "Sync Watch")
                            }
                            OutlinedButton(
                                onClick = onGoCheckin,
                                modifier = Modifier.weight(1f).height(50.dp),
                                shape = RoundedCornerShape(12.dp)
                            ) {
                                Text("Daily Check-in")
                            }
                        }
                    }
                }
            }

            // Recent synced metrics summary (plain language)
            item {
                val analytics = state.dashboardJson?.optJSONObject("analytics_summary")
                val recent = analytics?.optJSONObject("recent")
                Card(colors = CardDefaults.cardColors(containerColor = PaperCard), shape = RoundedCornerShape(14.dp)) {
                    Column(Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(6.dp)) {
                        Text("Recent Readings", fontWeight = FontWeight.Bold, fontSize = 17.sp)
                        val stepsText = recent?.takeIf { !it.isNull("steps_daily") }?.optDouble("steps_daily")?.toInt()?.toString() ?: "No recent steps"
                        val spo2Text = recent?.takeIf { !it.isNull("spo2_mean_pct") }?.optDouble("spo2_mean_pct")?.toString()?.let { "$it%" } ?: "No recent SpO2"
                        val hrText = recent?.takeIf { !it.isNull("resting_hr_bpm") }?.optDouble("resting_hr_bpm")?.toString()?.let { "$it bpm (quiet)" }
                            ?: recent?.takeIf { !it.isNull("ambulatory_hr_bpm") }?.optDouble("ambulatory_hr_bpm")?.toString()?.let { "$it bpm (mixed)" }
                            ?: "No recent HR"

                        Text("• Daily steps (recent avg): $stepsText", fontSize = 15.sp)
                        Text("• Blood oxygen (SpO2): $spo2Text", fontSize = 15.sp)
                        Text("• Heart rate: $hrText", fontSize = 15.sp)
                    }
                }
            }

            // Care-plan reminders
            item {
                val reminders = state.dashboardJson?.optJSONArray("care_reminders")
                Card(colors = CardDefaults.cardColors(containerColor = PaperCard), shape = RoundedCornerShape(14.dp)) {
                    Column(Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(6.dp)) {
                        Text("Your Care Plan Reminders", fontWeight = FontWeight.Bold, fontSize = 17.sp)
                        if (reminders == null || reminders.length() == 0) {
                            Text("Follow your hospital discharge sheet and complete your daily check-in.", color = InkSecondary)
                        } else {
                            for (i in 0 until reminders.length()) {
                                val r = reminders.getJSONObject(i)
                                Text("• ${r.optString("category")} (${r.optString("status")})", fontWeight = FontWeight.Medium)
                            }
                        }
                    }
                }
            }
        }
    }
}

@Composable
fun WatchSyncTab(
    state: PatientUiState,
    vm: PatientViewModel,
    onRequestBlePermissions: () -> Unit,
    onRequestHcPermissions: () -> Unit
) {
    LazyColumn(verticalArrangement = Arrangement.spacedBy(12.dp)) {
        item {
            Text("Connect & Sync Your Watch", fontSize = 22.sp, fontWeight = FontWeight.Bold)
            Text("Choose how your watch shares data. Physical hardware tests stay isolated from synthetic demos.", color = InkSecondary, fontSize = 13.sp)
        }

        item {
            Card(colors = CardDefaults.cardColors(containerColor = PaperCard), shape = RoundedCornerShape(14.dp)) {
                Column(Modifier.padding(14.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                    Text("1. Connection Source", fontWeight = FontWeight.Bold, fontSize = 16.sp)
                    listOf(
                        AdapterType.MOYOUNG_BLE,
                        AdapterType.STANDARD_BLE_SIG,
                        AdapterType.HEALTH_CONNECT,
                        AdapterType.SYNTHETIC_TELEMETRY
                    ).forEach { adapter ->
                        Row(
                            verticalAlignment = Alignment.CenterVertically,
                            modifier = Modifier.fillMaxWidth()
                        ) {
                            RadioButton(
                                selected = state.selectedAdapter == adapter,
                                onClick = { vm.selectAdapter(adapter) }
                            )
                            Column {
                                Text(adapter.displayLabel, fontWeight = FontWeight.Medium)
                                if (adapter == AdapterType.SYNTHETIC_TELEMETRY) {
                                    Text("For isolated clinical simulation only", fontSize = 11.sp, color = WarnAmber)
                                }
                            }
                        }
                    }

                    Text("Future iOS parity: ${state.healthKitNote}", fontSize = 11.sp, color = InkSecondary)

                    Row(horizontalArrangement = Arrangement.spacedBy(8.dp), modifier = Modifier.fillMaxWidth()) {
                        OutlinedButton(onClick = onRequestBlePermissions, modifier = Modifier.weight(1f)) {
                            Text("Grant Bluetooth", fontSize = 12.sp)
                        }
                        if (state.healthConnectAvailable) {
                            OutlinedButton(onClick = onRequestHcPermissions, modifier = Modifier.weight(1f)) {
                                Text("Health Connect (${state.healthConnectGrantedCount})", fontSize = 12.sp)
                            }
                        }
                    }

                    Button(
                        onClick = { vm.scanDevices() },
                        enabled = !state.isScanning && !state.isSyncing,
                        modifier = Modifier.fillMaxWidth().height(50.dp),
                        shape = RoundedCornerShape(12.dp)
                    ) {
                        Text(if (state.isScanning) "Scanning..." else "Scan / Find Devices", fontSize = 15.sp)
                    }
                    if (state.isScanning || state.isSyncing) {
                        LinearProgressIndicator(modifier = Modifier.fillMaxWidth())
                    }
                    Text(
                        text = state.statusMessage,
                        fontSize = 13.sp,
                        color = InkSecondary
                    )
                }
            }
        }

        items(state.discoveredDevices) { dev ->
            Card(colors = CardDefaults.cardColors(containerColor = PaperCard), shape = RoundedCornerShape(14.dp)) {
                Column(Modifier.padding(14.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                    Text(dev.name, fontWeight = FontWeight.Bold, fontSize = 16.sp)
                    Text("${dev.identifier} ${dev.rssi?.let { "· RSSI $it dBm" } ?: ""}", color = InkSecondary, fontSize = 13.sp)
                    Row(horizontalArrangement = Arrangement.spacedBy(8.dp), modifier = Modifier.fillMaxWidth()) {
                        Button(
                            onClick = { vm.connectAndSyncDevice(dev, triggerSpo2 = false) },
                            enabled = !state.isSyncing,
                            modifier = Modifier.weight(1f).height(48.dp)
                        ) {
                            Text(if (state.isSyncing) "Syncing..." else "Connect & Sync")
                        }
                        if (dev.adapterType == AdapterType.MOYOUNG_BLE) {
                            OutlinedButton(
                                onClick = { vm.connectAndSyncDevice(dev, triggerSpo2 = true) },
                                enabled = !state.isSyncing,
                                modifier = Modifier.weight(1f).height(48.dp)
                            ) {
                                Text("Measure SpO2")
                            }
                        }
                    }
                }
            }
        }

        if (state.activeDevice != null) {
            item {
                Card(colors = CardDefaults.cardColors(containerColor = PaperSubtle), shape = RoundedCornerShape(14.dp)) {
                    Column(Modifier.padding(14.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                        Text("Active Device Management", fontWeight = FontWeight.Bold)
                        Text("${state.activeDevice?.deviceName} (${state.activeDevice?.provenance?.wireValue})")
                        Row(horizontalArrangement = Arrangement.spacedBy(8.dp), modifier = Modifier.fillMaxWidth()) {
                            OutlinedButton(onClick = { vm.flushPendingBuffer() }, modifier = Modifier.weight(1f)) {
                                Text("Upload Buffer (${state.pendingBufferCount})")
                            }
                            OutlinedButton(
                                onClick = { vm.revokeActiveDevice() },
                                colors = ButtonDefaults.outlinedButtonColors(contentColor = DangerRed),
                                modifier = Modifier.weight(1f)
                            ) {
                                Text("Disconnect & Revoke")
                            }
                        }
                    }
                }
            }
        }
    }
}

@Composable
fun CheckinTab(state: PatientUiState, vm: PatientViewModel) {
    var score by remember { mutableIntStateOf(4) }
    var medTaken by remember { mutableStateOf(true) }
    var callbackReq by remember { mutableStateOf(false) }
    var reason by remember { mutableStateOf("") }
    val allSymptoms = listOf("Fatigue", "Shortness of breath", "Swelling", "Dizziness", "Poor sleep")
    val selected = remember { mutableStateListOf<String>() }

    LazyColumn(verticalArrangement = Arrangement.spacedBy(12.dp)) {
        item {
            Text("Daily Recovery Check-in", fontSize = 22.sp, fontWeight = FontWeight.Bold)
            Text("Tell your nurse how you feel today. Takes less than 30 seconds.", color = InkSecondary)
        }
        item {
            Card(colors = CardDefaults.cardColors(containerColor = PaperCard), shape = RoundedCornerShape(14.dp)) {
                Column(Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(12.dp)) {
                    Text("How are you feeling today? (1 = Very unwell, 5 = Great)", fontWeight = FontWeight.Bold)
                    Row(horizontalArrangement = Arrangement.spacedBy(8.dp), modifier = Modifier.fillMaxWidth()) {
                        (1..5).forEach { n ->
                            FilledTonalButton(
                                onClick = { score = n },
                                colors = ButtonDefaults.filledTonalButtonColors(
                                    containerColor = if (score == n) DeepTeal else PaperSubtle,
                                    contentColor = if (score == n) androidx.compose.ui.graphics.Color.White else InkPrimary
                                ),
                                modifier = Modifier.weight(1f).height(48.dp)
                            ) {
                                Text("$n", fontWeight = FontWeight.Bold)
                            }
                        }
                    }

                    Text("Any new or worsening symptoms?", fontWeight = FontWeight.Bold)
                    allSymptoms.forEach { sym ->
                        Row(verticalAlignment = Alignment.CenterVertically) {
                            Checkbox(
                                checked = sym in selected,
                                onCheckedChange = { c -> if (c) selected.add(sym) else selected.remove(sym) }
                            )
                            Text(sym, fontSize = 15.sp)
                        }
                    }

                    Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.SpaceBetween, modifier = Modifier.fillMaxWidth()) {
                        Text("Took prescribed medications today?", fontSize = 15.sp)
                        Switch(checked = medTaken, onCheckedChange = { medTaken = it })
                    }

                    Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.SpaceBetween, modifier = Modifier.fillMaxWidth()) {
                        Text("Request a care-team callback?", fontSize = 15.sp, fontWeight = FontWeight.Bold)
                        Switch(checked = callbackReq, onCheckedChange = { callbackReq = it })
                    }

                    if (callbackReq) {
                        OutlinedTextField(
                            value = reason,
                            onValueChange = { reason = it },
                            label = { Text("What would you like to discuss?") },
                            modifier = Modifier.fillMaxWidth()
                        )
                    }

                    Button(
                        onClick = {
                            vm.submitCheckin(
                                feelingScore = score,
                                symptoms = selected.toList(),
                                medicationTaken = medTaken,
                                callbackRequested = callbackReq,
                                callbackReason = reason.ifBlank { null },
                                notes = ""
                            )
                        },
                        enabled = state.session != null,
                        modifier = Modifier.fillMaxWidth().height(54.dp),
                        shape = RoundedCornerShape(12.dp)
                    ) {
                        Text(if (callbackReq) "Send Check-in & Request Callback" else "Save Daily Check-in", fontSize = 16.sp)
                    }
                }
            }
        }
    }
}

@Composable
fun ReportsTab(state: PatientUiState, vm: PatientViewModel) {
    val dash = state.dashboardJson
    val weekly = dash?.optJSONObject("weekly_report")
    val daily = dash?.optJSONObject("daily_report")

    LazyColumn(verticalArrangement = Arrangement.spacedBy(12.dp)) {
        item {
            Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceBetween, verticalAlignment = Alignment.CenterVertically) {
                Text("Recovery Summaries", fontSize = 22.sp, fontWeight = FontWeight.Bold)
                TextButton(onClick = { vm.refreshDashboard() }) { Text("Refresh") }
            }
        }
        listOf("Weekly Summary" to weekly, "Today's Summary" to daily).forEach { (title, rep) ->
            item {
                Card(colors = CardDefaults.cardColors(containerColor = PaperCard), shape = RoundedCornerShape(14.dp)) {
                    Column(Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                        Text(rep?.optString("headline", title) ?: title, fontWeight = FontWeight.Bold, fontSize = 17.sp)
                        if (rep == null) {
                            Text("Enroll and sync your watch to view your recovery summaries.", color = InkSecondary)
                        } else {
                            Text(
                                "Period: ${rep.optString("period_start")} to ${rep.optString("period_end")} · Source: ${rep.optString("provenance_label")}",
                                fontSize = 12.sp,
                                color = InkSecondary
                            )
                            val pts = rep.optJSONArray("summary_points")
                            if (pts != null) {
                                for (i in 0 until pts.length()) {
                                    Text("• ${pts.getString(i)}", fontSize = 15.sp)
                                }
                            }
                            Text(rep.optString("checkin_note"), fontSize = 14.sp, color = DeepTeal)
                        }
                    }
                }
            }
        }
    }
}

@Composable
fun PrivacyAndEnrollmentTab(state: PatientUiState, vm: PatientViewModel) {
    var urlInput by remember(state.serverUrl) { mutableStateOf(state.serverUrl) }
    var codeInput by remember { mutableStateOf("") }
    var consentChecked by remember { mutableStateOf(true) }

    val sess = state.session
    var shareHr by remember(sess) { mutableStateOf(sess?.shareHr ?: true) }
    var shareSpo2 by remember(sess) { mutableStateOf(sess?.shareSpo2 ?: true) }
    var shareSteps by remember(sess) { mutableStateOf(sess?.shareSteps ?: true) }
    var shareSleep by remember(sess) { mutableStateOf(sess?.shareSleep ?: true) }
    var shareCheckins by remember(sess) { mutableStateOf(sess?.shareCheckins ?: true) }

    LazyColumn(verticalArrangement = Arrangement.spacedBy(12.dp)) {
        item {
            Text("Enrollment & Privacy", fontSize = 22.sp, fontWeight = FontWeight.Bold)
        }
        item {
            Card(colors = CardDefaults.cardColors(containerColor = PaperCard), shape = RoundedCornerShape(14.dp)) {
                Column(Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(10.dp)) {
                    Text("Hospital Connection (USB Tunnel / LAN)", fontWeight = FontWeight.Bold)
                    OutlinedTextField(
                        value = urlInput,
                        onValueChange = { urlInput = it },
                        label = { Text("Hospital Backend URL (e.g. http://127.0.0.1:8011)") },
                        modifier = Modifier.fillMaxWidth()
                    )
                    Button(onClick = { vm.setServerUrl(urlInput) }, modifier = Modifier.fillMaxWidth()) {
                        Text("Save Connection Address")
                    }
                }
            }
        }

        if (sess == null) {
            item {
                Card(colors = CardDefaults.cardColors(containerColor = PaperCard), shape = RoundedCornerShape(14.dp)) {
                    Column(Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(10.dp)) {
                        Text("Enroll with Care-Team Code", fontWeight = FontWeight.Bold, fontSize = 17.sp)
                        OutlinedTextField(
                            value = codeInput,
                            onValueChange = { codeInput = it },
                            label = { Text("Enrollment Code (e.g. HC3-XXXX-YYYY)") },
                            modifier = Modifier.fillMaxWidth()
                        )
                        Row(verticalAlignment = Alignment.CenterVertically) {
                            Checkbox(checked = consentChecked, onCheckedChange = { consentChecked = it })
                            Text("I consent to share selected post-discharge recovery readings with my hospital care team.", fontSize = 13.sp)
                        }
                        Button(
                            onClick = { vm.enroll(codeInput, consentChecked) },
                            enabled = codeInput.isNotBlank() && consentChecked,
                            modifier = Modifier.fillMaxWidth().height(52.dp)
                        ) {
                            Text("Activate Enrollment")
                        }
                    }
                }
            }
        } else {
            item {
                Card(colors = CardDefaults.cardColors(containerColor = PaperCard), shape = RoundedCornerShape(14.dp)) {
                    Column(Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                        Text("Active Enrollment: ${sess.enrollmentId}", fontWeight = FontWeight.Bold)
                        Text("Status: ${sess.status} · Patient Ref: ${sess.entityPatientId}", color = InkSecondary, fontSize = 13.sp)
                        listOf(
                            Triple("Share Heart Rate", shareHr) { v: Boolean -> shareHr = v },
                            Triple("Share Blood Oxygen (SpO2)", shareSpo2) { v: Boolean -> shareSpo2 = v },
                            Triple("Share Daily Steps", shareSteps) { v: Boolean -> shareSteps = v },
                            Triple("Share Sleep Estimates", shareSleep) { v: Boolean -> shareSleep = v },
                            Triple("Share Check-ins", shareCheckins) { v: Boolean -> shareCheckins = v }
                        ).forEach { (label, checked, onChange) ->
                            Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceBetween, verticalAlignment = Alignment.CenterVertically) {
                                Text(label)
                                Switch(checked = checked, onCheckedChange = onChange)
                            }
                        }
                        Button(
                            onClick = { vm.updateSharingAndMonitoring(true, shareHr, shareSpo2, shareSteps, shareSleep, shareCheckins, "active") },
                            modifier = Modifier.fillMaxWidth()
                        ) {
                            Text("Save Sharing Preferences")
                        }
                        Row(horizontalArrangement = Arrangement.spacedBy(8.dp), modifier = Modifier.fillMaxWidth()) {
                            OutlinedButton(
                                onClick = {
                                    val next = if (sess.status == "paused") "active" else "paused"
                                    vm.updateSharingAndMonitoring(next == "active", shareHr, shareSpo2, shareSteps, shareSleep, shareCheckins, next)
                                },
                                modifier = Modifier.weight(1f)
                            ) {
                                Text(if (sess.status == "paused") "Resume Monitoring" else "Pause Monitoring")
                            }
                            OutlinedButton(
                                onClick = { vm.signOutLocal() },
                                colors = ButtonDefaults.outlinedButtonColors(contentColor = DangerRed),
                                modifier = Modifier.weight(1f)
                            ) {
                                Text("Disconnect App")
                            }
                        }
                    }
                }
            }
        }
    }
}
