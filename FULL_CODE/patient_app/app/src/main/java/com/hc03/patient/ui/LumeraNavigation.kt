package com.hc03.patient.ui

import androidx.activity.compose.BackHandler
import androidx.compose.foundation.layout.*
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.outlined.Assignment
import androidx.compose.material.icons.automirrored.filled.ArrowBack
import androidx.compose.material.icons.automirrored.filled.ArrowForward
import androidx.compose.material.icons.outlined.*
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import org.json.JSONObject
import java.time.LocalDate
import java.time.Instant

private enum class Destination(val title: String) {
    Home("Home"), Health("Health & Wearables"), Care("Care Plan"), Messages("Messages"),
    Checkin("Daily Check-In"), History("Check-in history"), Reports("Recovery reports"),
    Settings("Settings"), Devices("Connect a device"), Contact("Contact care team"),
    Record("Your discharge record"), Enrollment("Hospital enrollment")
}

@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun PatientRootScreen(model: PatientViewModel) {
    val state by model.ui.collectAsState()
    var tab by rememberSaveable { mutableStateOf(Destination.Home) }
    var page by rememberSaveable { mutableStateOf<Destination?>(null) }
    var parent by rememberSaveable { mutableStateOf<Destination?>(null) }
    val signedIn = state.session != null
    val destination = if (!signedIn) Destination.Enrollment else page ?: tab
    fun open(target: Destination) {
        model.clearNotice()
        parent = page
        page = target
    }
    fun back() {
        model.clearNotice()
        if (page != null) {
            page = parent
            parent = null
        } else tab = Destination.Home
    }
    LaunchedEffect(signedIn) {
        if (signedIn) {
            tab = Destination.Home
            page = if (state.confirmDischarge) Destination.Record else null
            parent = null
        } else {
            page = null
            tab = Destination.Home
        }
    }
    val appBarColors = TopAppBarDefaults.topAppBarColors(containerColor = PaperBg)
    BackHandler(signedIn && (page != null || tab != Destination.Home)) { back() }
    Scaffold(
        containerColor = PaperBg,
        topBar = {
            if (destination in listOf(Destination.Home, Destination.Enrollment)) {
                TopAppBar(
                    colors = appBarColors,
                    title = {
                        Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                            LumeraMark()
                            Text("Lumera", color = DeepTeal, fontWeight = FontWeight.Bold)
                        }
                    },
                    actions = {
                        if (signedIn) IconButton(onClick = {
                            model.clearNotice()
                            page = null
                            parent = null
                            tab = Destination.Messages
                        }) { Icon(Icons.Outlined.Notifications, "Messages and updates", tint = DeepTeal) }
                    }
                )
            } else {
                CenterAlignedTopAppBar(
                    title = { Text(destination.title, style = MaterialTheme.typography.titleLarge, fontWeight = FontWeight.SemiBold) },
                    navigationIcon = {
                        IconButton(onClick = { back() }) {
                            Icon(Icons.AutoMirrored.Filled.ArrowBack, "Back")
                        }
                    },
                    actions = {
                        if (destination in listOf(Destination.Health, Destination.Messages, Destination.Care)) {
                            IconButton(onClick = { open(Destination.Settings) }) {
                                Icon(Icons.Outlined.Settings, "Settings")
                            }
                        }
                    },
                    colors = appBarColors
                )
            }
        },
        bottomBar = {
            if (signedIn && destination != Destination.Record) {
                NavigationBar(containerColor = PaperCard, tonalElevation = 1.dp) {
                    val color = NavigationBarItemDefaults.colors(indicatorColor = Lime, selectedIconColor = DeepTeal)
                    listOf(
                        Triple(Destination.Home, "Home", Icons.Outlined.Home),
                        Triple(Destination.Health, "Health", Icons.Outlined.FavoriteBorder),
                        Triple(Destination.Care, "Care", Icons.Outlined.Spa),
                        Triple(Destination.Messages, "Messages", Icons.Outlined.ChatBubbleOutline)
                    ).forEach { (root, label, icon) ->
                        NavigationBarItem(
                            selected = root == tab,
                            onClick = {
                                model.clearNotice()
                                tab = root
                                page = null
                                parent = null
                                model.refreshDashboard()
                            },
                            icon = { Icon(icon, null) },
                            label = { Text(label) },
                            colors = color
                        )
                    }
                }
            }
        },
        snackbarHost = {
            val snackbar = remember { SnackbarHostState() }
            LaunchedEffect(state.errorMessage) {
                state.errorMessage?.let { snackbar.showSnackbar(it, withDismissAction = true, duration = SnackbarDuration.Long) }
            }
            SnackbarHost(snackbar)
        }
    ) { padding ->
        Box(Modifier.fillMaxSize().padding(padding)) {
            if (state.loadingSession) {
                CircularProgressIndicator(Modifier.align(Alignment.Center))
            } else key(destination, state.session?.enrollmentId) {
                when (destination) {
                    Destination.Enrollment -> EnrollmentPage(state, model)
                    Destination.Record -> DischargePage(state, model) { model.confirmDischarge(); back() }
                    Destination.Home -> HomePage(state, { open(Destination.Checkin) }, {
                        tab = Destination.Care
                        page = null
                    }, { tab = Destination.Health }, { open(Destination.Contact) },
                        { open(Destination.Reports) }, { open(Destination.Settings) },
                        { tab = Destination.Messages }, model::refreshDashboard)
                    Destination.Health -> HealthPage(state, model, { open(Destination.Devices) }, { open(Destination.Reports) })
                    Destination.Care -> CarePage(state, model, { open(Destination.Checkin) }, { open(Destination.Contact) })
                    Destination.Messages -> MessagesPage(state, { open(Destination.Contact) }, model::refreshDashboard)
                    Destination.Checkin -> CheckinPage(state, model, { open(Destination.History) }) { back() }
                    Destination.History -> CheckinHistoryPage(state, model)
                    Destination.Reports -> ReportsPage(state)
                    Destination.Settings -> SettingsPage(state, model, { open(Destination.Record) }, { open(Destination.Devices) })
                    Destination.Devices -> DevicePage(state, model)
                    Destination.Contact -> ContactPage(state, model)
                }
            }
        }
    }
}

private val dashboardItemComparator = compareBy<JSONObject> { timeOrNull(it.label("scheduled_at")) ?: Instant.MAX }

internal fun PatientUiState.plan() = dashboardJson?.optJSONObject("care_plan")
internal fun PatientUiState.discharge() = dashboardJson?.optJSONObject("discharge_record")
internal fun PatientUiState.items(kind: String) = plan().items("items").filter { it.label("kind") == kind }
internal fun PatientUiState.responses() = dashboardJson.items("care_responses")
internal fun PatientUiState.checkins() = dashboardJson.items("patient_checkins")
internal fun PatientUiState.response(id: String?, day: LocalDate = LocalDate.now()) =
    responses().firstOrNull { it.label("item_id") == id && it.label("response_date") == day.toString() }?.label("response")
internal fun JSONObject.isTodayTask(): Boolean {
    if (optBoolean("daily")) return true
    val scheduled = timeOrNull(label("scheduled_at")) ?: return label("scheduled_at") == null
    return scheduled.atZone(java.time.ZoneId.systemDefault()).toLocalDate() == LocalDate.now()
}
internal fun JSONObject.schedule() = displayTime(label("scheduled_at")) ?: label("schedule")
internal fun PatientUiState.appointments() = items("appointment").sortedWith(dashboardItemComparator)
internal fun PatientUiState.nextAppointment() = appointments().firstOrNull {
    timeOrNull(it.label("scheduled_at"))?.let { time -> time >= Instant.now() } ?: true
}
private fun PatientUiState.todayCheckin() = checkins().any {
    dateOrNull(it.label("recorded_on") ?: it.label("submitted_at")) == LocalDate.now()
}

@Composable
private fun HomePage(
    state: PatientUiState, checkin: () -> Unit, care: () -> Unit, health: () -> Unit,
    contact: () -> Unit, reports: () -> Unit, settings: () -> Unit, messages: () -> Unit,
    refresh: () -> Unit
) = Page {
    val name = state.plan().label("patient_name")?.substringBefore(' ')
    Title(if (name == null) "Welcome to Lumera" else "Hello, $name",
        state.dashboardJson.label("hospital_name")?.let { "Your post-discharge care from $it" })
    if (state.cached) OfflineNotice(refresh)
    val discharged = dateOrNull(state.discharge().label("discharge_date"))
    val duration = state.dashboardJson?.optInt("monitoring_days", 30) ?: 30
    JourneyCard(dayOfJourney(discharged, LocalDate.now(), duration), duration)
    Section("Today’s checklist")
    val tasks = (state.items("medication") + state.items("task")).filter { it.isTodayTask() }
    Panel {
        tasks.forEach { item ->
            val status = state.response(item.label("id"))
            val icon = when {
                status == "taken" || status == "done" -> Icons.Outlined.CheckCircle
                item.label("kind") == "medication" -> Icons.Outlined.Medication
                else -> Icons.Outlined.TaskAlt
            }
            LineItem(icon, item.optString("title"), status?.pretty() ?: item.schedule(), care)
            HorizontalDivider()
        }
        LineItem(
            if (state.todayCheckin()) Icons.Outlined.CheckCircle else Icons.AutoMirrored.Outlined.Assignment,
            "Complete your daily check-in",
            when {
                state.todayCheckin() -> "Sent to your care team"
                state.pendingCheckins.isNotEmpty() -> "Saved on this phone"
                else -> "Today"
            },
            checkin
        )
    }
    Section("Upcoming appointment")
    Panel(Mist) {
        val appointment = state.nextAppointment()
        LineItem(Icons.Outlined.Event, appointment?.optString("title") ?: "Follow-up appointment",
            appointment?.schedule() ?: appointment?.label("instructions")
                ?: appointmentFallback(state), care)
    }
    Action(if (state.todayCheckin()) "Open daily check-in" else "Check in today", checkin, Icons.AutoMirrored.Filled.ArrowForward)
    state.items("message").lastOrNull()?.let { update ->
        Panel { LineItem(Icons.Outlined.Notifications, update.optString("title"), "From your hospital", messages) }
    }
    Panel {
        LineItem(Icons.Outlined.Phone, "Contact care team", onClick = contact)
        HorizontalDivider()
        LineItem(Icons.Outlined.Watch, "Health & Wearables",
            state.activeDevice?.deviceName ?: "Optional · No device connected", health)
        HorizontalDivider()
        LineItem(Icons.Outlined.Description, "Recovery reports", onClick = reports)
        HorizontalDivider()
        LineItem(Icons.Outlined.Settings, "Settings", onClick = settings)
    }
}

@Composable
internal fun OfflineNotice(refresh: () -> Unit) {
    Panel(Mist) {
        Detail("Couldn’t refresh from your hospital. Saved information may be out of date.")
        TextButton(onClick = refresh) { Text("Try again") }
    }
}

internal fun appointmentFallback(state: PatientUiState) =
    if (state.discharge().label("followup_scheduled_clean")?.lowercase() in setOf("yes", "scheduled", "1", "1.0", "true"))
        "A follow-up is recorded. Ask your hospital for the date and time."
    else "No appointment details have been shared in Lumera."

@Composable
private fun CarePage(state: PatientUiState, model: PatientViewModel, checkin: () -> Unit, contact: () -> Unit) = Page {
    Title("Your care plan", state.dashboardJson.label("hospital_name") ?: "Your hospital’s post-discharge instructions")
    if (state.cached) OfflineNotice(model::refreshDashboard)
    val plan = state.plan()
    if (plan.label("published_at") != null) Detail("Published by your hospital · ${displayTime(plan.label("published_at")).orEmpty()}")
    val instructions = state.items("instruction")
    if (instructions.isNotEmpty()) {
        Section("Discharge instructions")
        instructions.forEach { Panel(Mist) { Section(it.optString("title")); it.label("instructions")?.let { text -> Detail(text) } } }
    } else Detail("Your hospital hasn’t shared discharge instructions in Lumera. Refer to the instructions you received at discharge.")
    Section("Recovery timeline")
    Panel {
        LineItem(Icons.Outlined.CheckCircle, "Daily symptom check-in",
            if (state.todayCheckin()) "Sent to your care team" else "Share how you’re feeling", checkin)
        state.items("task").forEach { task ->
            HorizontalDivider()
            LineItem(Icons.Outlined.TaskAlt, task.optString("title"), task.schedule())
            task.label("instructions")?.let { Detail(it) }
            val status = state.response(task.label("id"))
            if (status != null) Detail(status.pretty())
            else if (task.isTodayTask()) TextButton(
                onClick = { model.recordCareResponse(task.getString("id"), "done") },
                enabled = !state.busy
            ) { Text("Mark complete") }
        }
    }
    Section("Medication")
    val medications = state.items("medication")
    if (medications.isEmpty()) {
        val count = state.discharge()?.optInt("n_discharge_medications", -1) ?: -1
        Panel(Mist) {
            Detail(if (count >= 0) "Your discharge record lists $count medications. Names and schedules have not been shared in Lumera."
                else "Medication details have not been shared in Lumera.")
            Detail("Use the instructions from your hospital.")
        }
    }
    medications.forEach { medication ->
        Panel {
            LineItem(Icons.Outlined.Medication, medication.optString("title"), medication.schedule())
            medication.label("instructions")?.let { Detail(it) }
            state.response(medication.label("id"))?.let { Detail("Today · ${it.pretty()}") }
            if (medication.isTodayTask()) Row(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                TextButton({ model.recordCareResponse(medication.getString("id"), "taken") }, enabled = !state.busy) { Text("Mark taken") }
                TextButton({ model.recordCareResponse(medication.getString("id"), "missed") }, enabled = !state.busy) { Text("Mark missed") }
            }
            val history = state.responses().filter { it.label("item_id") == medication.label("id") }.take(7)
            if (history.isNotEmpty()) {
                Detail("Recent adherence")
                history.forEach { Detail("${displayDate(it.label("response_date")) ?: "Unknown date"} · ${it.optString("response").pretty()}") }
            }
        }
    }
    Section("Follow-up appointments")
    if (state.appointments().isEmpty()) Panel(Mist) { Detail(appointmentFallback(state)) }
    state.appointments().forEach {
        Panel(Mist) {
            LineItem(Icons.Outlined.Event, it.optString("title"), it.schedule())
            it.label("instructions")?.let { text -> Detail(text) }
        }
    }
    Action("Contact care team", contact, Icons.Outlined.Phone)
}

@Composable
private fun MessagesPage(state: PatientUiState, contact: () -> Unit, refresh: () -> Unit) = Page {
    Title("Your care team", state.dashboardJson.label("hospital_name"))
    state.plan().label("care_team")?.let { Detail(it) }
    if (state.cached) OfflineNotice(refresh)
    Action("Contact care team", contact, Icons.Outlined.Phone)
    Section("Hospital updates")
    val updates = state.items("message")
    if (updates.isEmpty()) Panel(Mist) { Detail("No messages from your hospital yet.") }
    updates.asReversed().forEach { message ->
        Panel {
            LineItem(Icons.Outlined.ChatBubbleOutline, message.optString("title"), message.schedule())
            message.label("instructions")?.let { Detail(it) }
        }
    }
    Section("Approved care reviews")
    val reviews = state.dashboardJson.items("approved_reviews")
    if (reviews.isEmpty()) Detail("No approved care reviews to display.")
    reviews.forEach { review ->
        Panel {
            Section("Care-team review approved")
            displayTime(review.label("reviewed_at"))?.let { Detail(it) }
        }
    }
    Section("Your requests")
    val requests = state.dashboardJson.items("contact_requests")
    if (requests.isEmpty()) Detail("You haven’t sent a callback request or recovery concern.")
    requests.forEach {
        val kind = if (it.label("kind") == "callback") "Callback request" else "Recovery concern"
        Panel {
            LineItem(Icons.Outlined.Phone, kind, it.label("status")?.pretty())
            it.label("message")?.let { message -> Detail(message) }
            displayTime(it.label("received_at"))?.let { timestamp -> Detail(timestamp) }
        }
    }
    Detail(EmergencyHelp)
}
