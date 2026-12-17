package com.hc03.patient.ui

import android.app.Application
import androidx.lifecycle.AndroidViewModel
import androidx.lifecycle.viewModelScope
import androidx.work.WorkManager
import com.hc03.patient.BuildConfig
import com.hc03.patient.data.CheckinOutbox
import com.hc03.patient.network.validatedPatientEndpoint
import java.time.LocalDate
import java.util.UUID
import org.json.JSONArray
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import com.hc03.patient.data.EnrollmentSession
import com.hc03.patient.data.LocalTelemetryStore
import com.hc03.patient.data.RegisteredLocalDevice
import com.hc03.patient.network.Hc03ApiClient
import com.hc03.patient.sync.BackgroundSyncWorker
import com.hc03.patient.sync.PatientReminderWorker
import com.hc03.patient.wearable.AdapterType
import com.hc03.patient.wearable.DiscoveredWearable
import com.hc03.patient.wearable.HealthConnectAdapter
import com.hc03.patient.wearable.HealthKitContractStub
import com.hc03.patient.wearable.MoyoungBleAdapter
import com.hc03.patient.wearable.Provenance
import com.hc03.patient.wearable.StandardBleSigAdapter
import com.hc03.patient.wearable.SyntheticTelemetryAdapter
import com.hc03.patient.wearable.WearableConnectionState
import com.hc03.patient.wearable.WearableSyncSnapshot
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.launch
import org.json.JSONObject
import java.time.Instant

data class PatientUiState(
    val serverUrl: String = BuildConfig.DEFAULT_SERVER_URL,
    val session: EnrollmentSession? = null,
    val activeDevice: RegisteredLocalDevice? = null,
    val selectedAdapter: AdapterType = AdapterType.MOYOUNG_BLE,
    val discoveredDevices: List<DiscoveredWearable> = emptyList(),
    val isScanning: Boolean = false,
    val isSyncing: Boolean = false,
    val connectionState: WearableConnectionState = WearableConnectionState.DISCONNECTED,
    val statusMessage: String = "Ready",
    val lastSyncSummary: String = "Not synced yet",
    val pendingBufferCount: Int = 0,
    val lastSnapshot: WearableSyncSnapshot? = null,
    val dashboardJson: JSONObject? = null,
    val healthConnectAvailable: Boolean = false,
    val healthConnectStatusText: String = "",
    val healthConnectGrantedCount: Int = 0,
    val healthKitNote: String = "",
    val errorMessage: String? = null,
    val loadingSession: Boolean = true,
    val confirmDischarge: Boolean = false,
    val busy: Boolean = false,
    val cached: Boolean = false,
    val checkinNotice: String? = null,
    val contactNotice: String? = null,
    val pendingCheckins: List<JSONObject> = emptyList()
)

class PatientViewModel(app: Application) : AndroidViewModel(app) {
    private val store = LocalTelemetryStore(app)
    private val api = Hc03ApiClient()
    private val outbox = CheckinOutbox(app)

    val moyoungAdapter = MoyoungBleAdapter(app)
    val standardSigAdapter = StandardBleSigAdapter(app)
    val healthConnectAdapter = HealthConnectAdapter(app)
    val syntheticAdapter = SyntheticTelemetryAdapter()
    val healthKitStub = HealthKitContractStub()

    private val _ui = MutableStateFlow(PatientUiState())
    val ui: StateFlow<PatientUiState> = _ui.asStateFlow()

    init {
        refreshLocalState()
        viewModelScope.launch {
            WorkManager.getInstance(app).getWorkInfosByTagFlow(CheckinOutbox.WorkTag).collect { jobs ->
                val session = _ui.value.session ?: return@collect
                val previous = _ui.value.pendingCheckins.size
                val pending = outbox.list(session.enrollmentId).values.toList()
                val notice = jobs.asReversed().firstNotNullOfOrNull { it.outputData.getString("notice") }
                _ui.value = _ui.value.copy(
                    pendingCheckins = pending,
                    checkinNotice = if (previous > pending.size) "Check-in sent to your care team."
                        else if (pending.isNotEmpty() && jobs.none { !it.state.isFinished }) notice
                        else _ui.value.checkinNotice
                )
                if (previous > pending.size) refreshDashboard()
            }
        }
    }

    fun refreshLocalState() {
        viewModelScope.launch {
            val sess = store.getSession()
            _ui.value = _ui.value.copy(
                serverUrl = store.getServerUrl(),
                session = sess,
                loadingSession = false,
                dashboardJson = _ui.value.dashboardJson ?: sess?.let { store.getCachedDashboard() },
                cached = _ui.value.dashboardJson == null && sess != null
            )
            val (hcOk, hcMsg) = healthConnectAdapter.checkAvailability()
            val hcGranted = healthConnectAdapter.getGrantedPermissions()
            val (_, hkMsg) = healthKitStub.checkAvailability()
            if (_ui.value.session?.patientToken != sess?.patientToken) return@launch
            _ui.value = _ui.value.copy(
                activeDevice = store.getActiveDevice(),
                pendingCheckins = sess?.let { outbox.list(it.enrollmentId).values.toList() }.orEmpty(),
                lastSyncSummary = store.getLastSyncSummary(),
                pendingBufferCount = store.pendingCount(),
                healthConnectAvailable = hcOk,
                healthConnectStatusText = hcMsg,
                healthConnectGrantedCount = hcGranted.size,
                healthKitNote = hkMsg
            )
            if (sess != null) {
                refreshDashboard()
            }
        }
    }

    fun setServerUrl(url: String) {
        if (_ui.value.session != null || _ui.value.busy) return
        runCatching { validatedPatientEndpoint(url) }.onSuccess {
            store.setServerUrl(it)
            _ui.value = _ui.value.copy(serverUrl = it, errorMessage = null)
        }.onFailure {
            _ui.value = _ui.value.copy(errorMessage = it.message ?: "Check the hospital server address.")
        }
    }

    fun selectAdapter(type: AdapterType) {
        _ui.value = _ui.value.copy(selectedAdapter = type, discoveredDevices = emptyList(), errorMessage = null)
    }

    fun enroll(codeOrQrJson: String, consentAccepted: Boolean, shareWearable: Boolean) {
        if (_ui.value.busy || _ui.value.session != null) return
        viewModelScope.launch {
            _ui.value = _ui.value.copy(busy = true, errorMessage = null, statusMessage = "Connecting to your hospital…")
            try {
                val parsedCode = if (codeOrQrJson.trim().startsWith("{")) {
                    JSONObject(codeOrQrJson.trim()).getString("code")
                } else {
                    codeOrQrJson.trim()
                }
                val prefs = mapOf(
                    "heart_rate" to shareWearable,
                    "spo2" to shareWearable,
                    "steps" to shareWearable,
                    "sleep" to shareWearable,
                    "checkins" to true
                )
                val sess = api.enrollWithCode(_ui.value.serverUrl, parsedCode, consentAccepted, prefs)
                store.saveSession(sess)
                BackgroundSyncWorker.schedulePeriodicSync(getApplication())
                PatientReminderWorker.schedule(getApplication())
                _ui.value = _ui.value.copy(
                    session = sess,
                    confirmDischarge = true,
                    statusMessage = "Your hospital enrollment is active."
                )
                refreshDashboard()
            } catch (e: Exception) {
                _ui.value = _ui.value.copy(errorMessage = e.message ?: "Could not connect to your hospital.")
            } finally {
                _ui.value = _ui.value.copy(busy = false)
            }
        }
    }

    fun scanDevices() {
        viewModelScope.launch {
            _ui.value = _ui.value.copy(isScanning = true, errorMessage = null, statusMessage = "Scanning for compatible devices...")
            try {
                val adapter = when (_ui.value.selectedAdapter) {
                    AdapterType.MOYOUNG_BLE -> moyoungAdapter
                    AdapterType.STANDARD_BLE_SIG -> standardSigAdapter
                    AdapterType.HEALTH_CONNECT -> healthConnectAdapter
                    AdapterType.SYNTHETIC_TELEMETRY -> syntheticAdapter
                    AdapterType.APPLE_HEALTHKIT_STUB -> healthKitStub
                }
                val (ok, msg) = adapter.checkAvailability()
                if (!ok) {
                    _ui.value = _ui.value.copy(isScanning = false, errorMessage = msg, statusMessage = msg)
                    return@launch
                }
                val found = adapter.discover(8_000L)
                _ui.value = _ui.value.copy(
                    isScanning = false,
                    discoveredDevices = found,
                    statusMessage = if (found.isEmpty()) "No compatible devices found nearby. Keep watch awake and disconnected from other phones."
                    else "Found ${found.size} compatible device(s)."
                )
            } catch (e: Exception) {
                _ui.value = _ui.value.copy(isScanning = false, errorMessage = e.message)
            }
        }
    }

    fun connectAndSyncDevice(target: DiscoveredWearable, triggerSpo2: Boolean = false) {
        viewModelScope.launch {
            val sess = _ui.value.session
            if (sess == null) {
                _ui.value = _ui.value.copy(errorMessage = "Please enroll with your care-team code first.")
                return@launch
            }
            if (!sess.consentGranted || sess.status != "active") {
                _ui.value = _ui.value.copy(errorMessage = "Monitoring is paused or consent is turned off in Privacy.")
                return@launch
            }
            _ui.value = _ui.value.copy(isSyncing = true, errorMessage = null)
            try {
                val adapter = when (target.adapterType) {
                    AdapterType.MOYOUNG_BLE -> moyoungAdapter
                    AdapterType.STANDARD_BLE_SIG -> standardSigAdapter
                    AdapterType.HEALTH_CONNECT -> healthConnectAdapter
                    AdapterType.SYNTHETIC_TELEMETRY -> syntheticAdapter
                    AdapterType.APPLE_HEALTHKIT_STUB -> healthKitStub
                }
                val snapshot = adapter.syncSnapshot(target, triggerOnDemandSpo2 = triggerSpo2) { st, msg ->
                    _ui.value = _ui.value.copy(connectionState = st, statusMessage = msg)
                }

                // Register device on backend (or reuse existing registration)
                if (_ui.value.session?.patientToken != sess.patientToken) return@launch
                val existing = store.getActiveDevice()?.takeIf {
                    it.adapterType == snapshot.adapterType && it.deviceIdentifier == snapshot.deviceIdentifier
                }
                val reg = existing?.copy(batteryPct = snapshot.batteryPct, capabilities = snapshot.capabilities.map { it.wireValue })
                    ?: api.registerDevice(
                    session = sess,
                    adapterType = snapshot.adapterType,
                    deviceName = snapshot.deviceName,
                    deviceIdentifier = snapshot.deviceIdentifier,
                    firmwareVersion = snapshot.firmwareVersion,
                    capabilities = snapshot.capabilities.map { it.wireValue },
                    provenance = snapshot.provenance,
                    batteryPct = snapshot.batteryPct
                )
                if (_ui.value.session?.patientToken != sess.patientToken) return@launch
                store.saveActiveDevice(reg)
                store.enqueueMeasurements(reg.backendDeviceId, snapshot.measurements)

                // Flush buffered batch to backend
                val pending = store.getPendingBatch(reg.backendDeviceId)
                var summaryText = "No new readings were collected."
                if (pending.isNotEmpty()) {
                    try {
                        val res = api.uploadTelemetryBatch(
                            session = sess,
                            device = reg,
                            measurements = pending.map { it.measurement },
                            batteryPct = snapshot.batteryPct,
                            connectionState = "disconnected"
                        )
                        store.markSynced(pending.map { it.id })
                        val ins = res.optInt("records_inserted", 0)
                        val dedup = res.optInt("records_deduplicated", 0)
                        summaryText = "Synced ${snapshot.deviceName}: $ins new, $dedup already recorded (${snapshot.provenance.wireValue})"
                    } catch (netErr: Exception) {
                        store.incrementRetry(pending.map { it.id })
                        summaryText = "Watch read OK (${snapshot.measurements.size} readings buffered offline — will auto-retry upload: ${netErr.message})"
                    }
                }
                if (_ui.value.session?.patientToken != sess.patientToken) return@launch
                store.setLastSyncSummary(summaryText)
                _ui.value = _ui.value.copy(
                    isSyncing = false,
                    activeDevice = reg,
                    lastSnapshot = snapshot,
                    lastSyncSummary = summaryText,
                    pendingBufferCount = store.pendingCount(),
                    statusMessage = summaryText
                )
                refreshDashboard()
            } catch (e: Exception) {
                _ui.value = _ui.value.copy(
                    isSyncing = false,
                    connectionState = WearableConnectionState.DISCONNECTED,
                    errorMessage = e.message ?: "Sync failed"
                )
            }
        }
    }

    fun flushPendingBuffer() {
        viewModelScope.launch {
            val sess = _ui.value.session ?: return@launch
            val dev = _ui.value.activeDevice ?: return@launch
            val pending = store.getPendingBatch(dev.backendDeviceId)
            if (pending.isEmpty()) {
                _ui.value = _ui.value.copy(statusMessage = "All local measurements are already uploaded.")
                return@launch
            }
            try {
                val res = api.uploadTelemetryBatch(sess, dev, pending.map { it.measurement }, dev.batteryPct, "disconnected")
                store.markSynced(pending.map { it.id })
                val msg = "Uploaded ${res.optInt("records_inserted", 0)} buffered readings at ${Instant.now()}"
                store.setLastSyncSummary(msg)
                _ui.value = _ui.value.copy(
                    pendingBufferCount = store.pendingCount(),
                    lastSyncSummary = msg,
                    statusMessage = msg,
                    errorMessage = null
                )
                refreshDashboard()
            } catch (e: Exception) {
                store.incrementRetry(pending.map { it.id })
                _ui.value = _ui.value.copy(errorMessage = "Upload failed (kept safely in offline queue): ${e.message}")
            }
        }
    }

    fun revokeActiveDevice() {
        viewModelScope.launch {
            val sess = _ui.value.session ?: return@launch
            val dev = _ui.value.activeDevice ?: return@launch
            try {
                api.revokeDevice(sess, dev.backendDeviceId)
                store.saveActiveDevice(null)
                _ui.value = _ui.value.copy(
                    activeDevice = null,
                    connectionState = WearableConnectionState.DISCONNECTED,
                    statusMessage = "Device disconnected and revoked."
                )
                refreshDashboard()
            } catch (e: Exception) {
                _ui.value = _ui.value.copy(errorMessage = e.message)
            }
        }
    }

    fun syncRegisteredDevice(triggerSpo2: Boolean = false) {
        val device = _ui.value.activeDevice ?: return
        connectAndSyncDevice(
            DiscoveredWearable(device.adapterType, device.deviceName, device.deviceIdentifier),
            triggerSpo2
        )
    }

    fun submitCheckin(
        feeling: Int, energy: String, discomfort: String, sleep: String, medication: String,
        symptom: String, notes: String
    ) {
        val session = _ui.value.session ?: return
        if (!session.consentGranted || !session.shareCheckins || session.status != "active") {
            _ui.value = _ui.value.copy(errorMessage = "Check-in sharing is paused. Open Privacy to review it.")
            return
        }
        if (_ui.value.busy) return
        _ui.value = _ui.value.copy(busy = true, errorMessage = null)
        val id = UUID.randomUUID().toString()
        val form = JSONObject()
            .put("client_submission_id", id)
            .put("recorded_on", LocalDate.now().toString())
            .put("feeling_score", feeling)
            .put("energy", energy)
            .put("discomfort", discomfort)
            .put("sleep_quality", sleep)
            .put("medication_status", medication)
            .put("symptoms", JSONArray(if (symptom.isBlank()) emptyList<String>() else listOf(symptom.trim())))
            .put("notes", notes.trim())
        viewModelScope.launch {
            try {
                withContext(Dispatchers.IO) { outbox.save(session.enrollmentId, id, form) }
                val context = getApplication<Application>()
                _ui.value = _ui.value.copy(
                    pendingCheckins = outbox.list(session.enrollmentId).values.toList(),
                    checkinNotice = "Saved on this phone. Lumera will send your check-in when connected."
                )
                outbox.send(context, session.enrollmentId, id)
            } catch (error: Exception) {
                _ui.value = _ui.value.copy(errorMessage = error.message ?: "Could not save your check-in.")
            } finally {
                _ui.value = _ui.value.copy(busy = false)
            }
        }
    }

    fun retryCheckins() {
        val session = _ui.value.session ?: return
        outbox.list(session.enrollmentId).keys.forEach {
            outbox.send(getApplication(), session.enrollmentId, it, retry = true)
        }
        _ui.value = _ui.value.copy(checkinNotice = "Waiting to send your saved check-ins.")
    }

    fun recordCareResponse(id: String, response: String) {
        patientAction {
            api.recordCareResponse(it, id, JSONObject()
                .put("response_date", LocalDate.now().toString()).put("response", response))
        }
    }

    fun sendContact(kind: String, message: String, requestId: String) {
        patientAction {
            api.contactCareTeam(it, JSONObject()
                .put("request_id", requestId).put("kind", kind).put("message", message.trim()))
            _ui.value = _ui.value.copy(contactNotice = "Your request was received by the hospital system.")
        }
    }

    private fun patientAction(action: suspend (EnrollmentSession) -> Unit) {
        val session = _ui.value.session ?: return
        if (_ui.value.busy) return
        _ui.value = _ui.value.copy(busy = true, errorMessage = null, contactNotice = null)
        viewModelScope.launch {
            try {
                action(session)
                refreshDashboard()
            } catch (error: Exception) {
                _ui.value = _ui.value.copy(errorMessage = error.message ?: "Could not reach your hospital. Try again when connected.")
            } finally {
                _ui.value = _ui.value.copy(busy = false)
            }
        }
    }

    fun confirmDischarge() {
        _ui.value = _ui.value.copy(confirmDischarge = false)
    }

    fun clearNotice() {
        _ui.value = _ui.value.copy(errorMessage = null, checkinNotice = null, contactNotice = null)
    }

    fun updateSharingAndMonitoring(
        consentGranted: Boolean,
        shareHr: Boolean,
        shareSpo2: Boolean,
        shareSteps: Boolean,
        shareSleep: Boolean,
        shareCheckins: Boolean,
        monitoringStatus: String? = null
    ) {
        viewModelScope.launch {
            val sess = _ui.value.session ?: return@launch
            val prefs = mapOf(
                "heart_rate" to shareHr,
                "spo2" to shareSpo2,
                "steps" to shareSteps,
                "sleep" to shareSleep,
                "checkins" to shareCheckins
            )
            try {
                val res = api.updateConsent(sess, consentGranted, prefs, monitoringStatus)
                val updated = sess.copy(
                    status = res.optString("status", monitoringStatus ?: sess.status),
                    consentGranted = consentGranted,
                    shareHr = shareHr,
                    shareSpo2 = shareSpo2,
                    shareSteps = shareSteps,
                    shareSleep = shareSleep,
                    shareCheckins = shareCheckins
                )
                store.saveSession(updated)
                if (updated.status == "active" && consentGranted) {
                    BackgroundSyncWorker.schedulePeriodicSync(getApplication())
                } else {
                    BackgroundSyncWorker.cancelPeriodicSync(getApplication())
                }
                _ui.value = _ui.value.copy(
                    session = updated,
                    statusMessage = "Privacy settings updated (${updated.status})."
                )
                refreshDashboard()
            } catch (e: Exception) {
                _ui.value = _ui.value.copy(errorMessage = e.message)
            }
        }
    }

    fun signOutLocal() {
        if (_ui.value.busy || _ui.value.isSyncing) return
        val context = getApplication<Application>()
        BackgroundSyncWorker.cancelPeriodicSync(context)
        PatientReminderWorker.cancel(context)
        WorkManager.getInstance(context).cancelAllWorkByTag(CheckinOutbox.WorkTag)
        outbox.clear()
        store.clearSession()
        _ui.value = PatientUiState(serverUrl = store.getServerUrl(), loadingSession = false)
        refreshLocalState()
    }

    fun refreshDashboard() {
        val session = _ui.value.session ?: return
        viewModelScope.launch {
            try {
                val dash = api.fetchPatientDashboard(session)
                if (_ui.value.session?.patientToken != session.patientToken) return@launch
                store.cacheDashboard(dash)
                val enrollment = dash.optJSONObject("enrollment")
                val sharing = enrollment?.optJSONObject("sharing_preferences")
                val updatedSession = session.copy(
                    status = enrollment?.optString("status", session.status) ?: session.status,
                    consentGranted = enrollment?.optInt("consent_granted", if (session.consentGranted) 1 else 0) != 0,
                    shareHr = sharing?.optBoolean("heart_rate", session.shareHr) ?: session.shareHr,
                    shareSpo2 = sharing?.optBoolean("spo2", session.shareSpo2) ?: session.shareSpo2,
                    shareSteps = sharing?.optBoolean("steps", session.shareSteps) ?: session.shareSteps,
                    shareSleep = sharing?.optBoolean("sleep", session.shareSleep) ?: session.shareSleep,
                    shareCheckins = sharing?.optBoolean("checkins", session.shareCheckins) ?: session.shareCheckins
                )
                store.saveSession(updatedSession)
                _ui.value = _ui.value.copy(dashboardJson = dash, cached = false, session = updatedSession)
            } catch (_: Exception) {
                if (_ui.value.session?.patientToken == session.patientToken) {
                    _ui.value = _ui.value.copy(cached = true)
                }
            }
        }
    }
}
